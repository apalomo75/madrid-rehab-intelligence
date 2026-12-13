"""Build private queues and allowlisted BOTDOT hand-off archives from S71."""

import csv
import re
import zipfile
from collections import Counter
from contextlib import closing
from urllib.parse import urlsplit

import pyarrow.parquet as pq

from madrid_rehab.acquisition.documentary import normalize
from madrid_rehab.gap_analysis.model import administrative, municipalities
from madrid_rehab.gap_analysis.workflow import csv_file, json_file, professional_export
from madrid_rehab.session65_raw import stable_id
from madrid_rehab.session70 import WORK as S70
from madrid_rehab.session71 import MASTER, ROOT, WORK as S71, readonly

OUT = ROOT / "data/private/botdot_campaigns/session_72"
REPORT = ROOT / "reports/session_72"
GAPS = ROOT / "reports/session_71"
PRIVATE = ROOT / "data/private/session_72/queues"
DATE_FIELDS = re.compile(
    r"fecha|plazo|vencimiento|^inicio$|^fin$|^hasta$|^desde$|^apertura|^cierre", re.I
)
OFFICIAL_HOSTS = {
    "www.boe.es",
    "www.bocm.es",
    "www.madrid.es",
    "datos.madrid.es",
    "sede.madrid.es",
    "www.comunidad.madrid",
    "sede.comunidad.madrid",
    "www.infosubvenciones.es",
}
CAMPAIGNS = {
    "A_rehabilitadores": ("rehabilitators", 567, "professionals_v1", ["phone", "email", "website"]),
    "B_administradores": ("administrators", 388, "professionals_v1", ["phone", "email", "website"]),
    "C_auxiliares": ("auxiliaries", 164, "professionals_v1", ["phone", "email", "website"]),
    "D_comunidades": ("community", 5836, "communities_v1", ["nif", "case_id", "municipality"]),
    "E_territorio": (
        "territory",
        41148,
        "territory_v1",
        ["key", "scope", "municipality_ine", "evidence"],
    ),
    "F_programas": (
        "programme",
        160,
        "grants_v1",
        ["date", "status", "effective_period", "official_act"],
    ),
}
ORDER = (
    "F_programas",
    "A_rehabilitadores",
    "B_administradores",
    "C_auxiliares",
    "E_territorio",
    "D_comunidades",
)


def records(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def public_pointer(value):
    """Keep only already captured public HTTPS pointers without IDs in queries."""
    parsed = urlsplit(value or "")
    return (
        value
        if parsed.scheme == "https"
        and parsed.netloc in OFFICIAL_HOSTS
        and not parsed.query
        and not parsed.fragment
        and parsed.path not in ("", "/")
        else ""
    )


def past_reservations():
    prior = set()
    for path in OUT.parent.glob("session_*/*.zip"):
        if path.parent == OUT:
            continue
        with zipfile.ZipFile(path) as archive:
            if "targets.csv" in archive.namelist():
                rows = csv.DictReader(archive.read("targets.csv").decode("utf-8-sig").splitlines())
                prior.update(row["task_id"] for row in rows if row.get("task_id"))
    return prior


def professional_targets(db, proposals):
    allowlist = professional_export(db)
    for row in proposals:
        known = allowlist.get(row["entity_id"])
        if not known or row["entity_type"] == "administrator_individual":
            continue
        url = public_pointer(known["url"])
        if url:
            yield {
                "task_id": row["task_id"],
                "entity_id": row["entity_id"],
                "name": known["published_name"],
                "municipality": known["municipality"],
                "entity_type": row["entity_type"],
                "source_hint": url,
                "evidence": "corporate identifier and municipal source",
                "reuse_terms": known["terms"],
                "territorial_batch": known["municipality"] or "sin municipio",
                "next_action": "Cotejar identidad jurídica y buscar un canal corporativo oficial.",
            }


def territory_queue(db):
    for ns, key, scope, source_key in db.execute("""
        SELECT namespace,key_id,scope,source_key FROM s65_territorial_key k
        WHERE namespace IN ('RC14','INSPIRE_AD')
          AND NOT EXISTS(SELECT 1 FROM s65_local_key_match m WHERE m.key_id=k.key_id)
          AND NOT EXISTS(SELECT 1 FROM s66_relationship r
                     WHERE r.predicate='historical_territorial_identifier' AND r.target=k.key_id)
        ORDER BY namespace,scope,key_id
    """):
        yield {
            "task_id": stable_id("gap-v1", ns, key),
            "type": ns,
            "scope": scope,
            "key": source_key,
            "next_action": "Cotejar la clave exacta y el ámbito en la fuente oficial.",
        }
    verified = {
        r[0]
        for r in db.execute("""
        SELECT record_id FROM s66_relationship WHERE evidence='verified' AND predicate='madrid_cadma_ndp'
        UNION SELECT observation_id FROM s65_documentary_relationship
        WHERE evidence_level='verified' AND relation_type='madrid_cadma_ndp'
    """)
    }
    _, acts = administrative(db, municipalities())
    for row in acts:
        if row["id"] not in verified:
            yield {
                "task_id": stable_id("gap-v1", "ndp", row["id"]),
                "type": "NDP",
                "scope": row["code"],
                "key": row["id"],
                "municipality": row["municipality"],
                "source_url": row["url"],
                "case_id": row["case_id"],
                "address": row["address"],
                "next_action": "Cotejar expediente, dirección y ámbito con el callejero oficial.",
            }


def programme_queues(db):
    for table, workspace in (("s70_dataset", S70), ("s71_dataset", S71)):
        for path, sha, dataset in db.execute(
            f"SELECT file,source_hash,dataset FROM {table} WHERE family='programme_schedule' ORDER BY file"
        ):
            file = pq.ParquetFile(workspace / path)
            columns = file.schema_arrow.names
            dates = [c for c in columns if DATE_FIELDS.search(c)]
            pointers = [c for c in columns if re.search(r"fuente|url", c, re.I)]
            context = [
                c
                for c in columns
                if re.search(r"programa|fase|estado|expediente|municipio|ámbito|ambito", c, re.I)
            ]
            for batch in file.iter_batches(
                columns=list(dict.fromkeys(["_source_locator", *dates, *pointers, *context]))
            ):
                for row in batch.to_pylist():
                    if any(row[key] is not None and str(row[key]).strip() for key in dates):
                        continue
                    locator = row.pop("_source_locator")
                    yield {
                        "task_id": stable_id("gap-v1", "programme-date", sha, dataset, locator),
                        "sha256": sha,
                        "dataset": dataset,
                        "locator": locator,
                        "source_hint": next(
                            (
                                url
                                for key in pointers
                                if (
                                    url := public_pointer(
                                        row[key] if isinstance(row[key], str) else ""
                                    )
                                )
                            ),
                            "",
                        ),
                        "context": {key: row[key] for key in context},
                    }


def instructions(adapter):
    return (
        "Investigar exclusivamente los objetivos listados mediante fuentes autorizadas. "
        "Devolver resultados con task_id, URL de evidencia, fecha de consulta, localizador, "
        "términos y resultado de la comprobación. Preservar el identificador original y el ámbito. "
        "Mantener candidatos y conflictos en el manifiesto sin declararlos resueltos. "
        "Empaquetar originales autorizados y un JSONL por fuente y adaptador. "
        f"Para estas filas el adaptador esperado es {adapter}. "
        "Separar manifest.json y los resultados de revisión. La aprobación local por SHA-256 "
        "se crea tras revisar el recurso, con url, terms y adapter. "
        "En programas aportar actos fechados y fases literales. No deducir fechas del título. "
        "En prospección corporativa mantener display_name, role, tax_id corporativo y "
        "los canales publicados que tengan respaldo documental. No incluir datos personales. "
        "En territorio distinguir la parcela del portal, validar los dos extremos y conservar la fuente. "
        "En ayudas, una convocatoria no equivale a una concesión."
    )


def write_package(name, targets, baseline, adapter, fields, held):
    out = OUT / name
    out.mkdir(mode=0o700, exist_ok=True)
    cid = stable_id("gap-campaign-s72", name, *(row["task_id"] for row in targets))
    json_file(
        out / "campaign_manifest.json",
        {
            "campaign_id": cid,
            "source": "S71",
            "targets": len(targets),
            "status": "ready" if targets else "no_shareable_targets",
            "research_performed": False,
        },
    )
    csv_file(out / "targets.csv", targets, ("task_id",))
    hints = sorted({row["source_hint"] for row in targets if row.get("source_hint")})
    csv_file(
        out / "source_hints.csv",
        [{"url": url, "scope": "public pointer already captured"} for url in hints],
        ("url", "scope"),
    )
    json_file(
        out / "required_fields.json",
        {
            "expected": fields,
            "adapter": adapter,
            "approval_by_sha256": ["url", "terms", "adapter"],
            "documentary_jsonl": ["kind", "key", "status", "date", "municipality", "payload"],
            "professional_jsonl": ["display_name", "role", "tax_id", "phone", "email", "website"],
            "evidence": ["task_id", "source_url", "source_date", "locator", "reuse_terms"],
        },
    )
    json_file(
        out / "baseline_metrics.json",
        {"s71_universe": baseline, "exported": len(targets), "internal_only": held},
    )
    (out / "instructions.md").write_text(f"# {name}\n\n{instructions(adapter)}\n", encoding="utf-8")
    artifact = out.with_suffix(".zip")
    temporary = artifact.with_suffix(".tmp")
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(out.iterdir()):
            archive.write(path, path.name)
    temporary.chmod(0o600)
    temporary.replace(artifact)
    with zipfile.ZipFile(artifact) as archive:
        if archive.testzip() or len(archive.namelist()) != 6:
            raise ValueError(f"Malformed campaign {name}")
        exported = list(csv.DictReader(archive.read("targets.csv").decode().splitlines()))
        if len(exported) != len(targets) or len({row["task_id"] for row in exported}) != len(
            targets
        ):
            raise ValueError(f"Nonunique or incomplete targets {name}")
    return {
        "campaign": name,
        "baseline": baseline,
        "exported": len(targets),
        "internal_only": held,
        "status": "ready" if targets else "no_shareable_targets",
    }


def main():
    import sqlite3

    for folder in (OUT, PRIVATE, REPORT):
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    prior = past_reservations()
    result = []
    with closing(readonly(MASTER)) as db:
        db.row_factory = sqlite3.Row
        for name in ORDER:
            family, baseline, adapter, fields = CAMPAIGNS[name]
            targets = []
            if name[0] in "ABC":
                universe = [
                    r
                    for r in records(GAPS / f"{family}_missing_data.csv")
                    if r["any_contact"] == "False"
                ]
                targets = list(professional_targets(db, universe))
            elif name.startswith("D"):
                universe = sorted(
                    (
                        r
                        for r in records(GAPS / "communities_pending_identity.csv")
                        if not r["nif"] and r["verified_identity_resolution"] == "False"
                    ),
                    key=lambda r: (
                        r["priority"] != "alta",
                        not bool(public_pointer(r["source_url"])),
                        r["municipality"],
                        r["task_id"],
                    ),
                )
            elif name.startswith("E"):
                universe = list(territory_queue(db))
                if Counter(r["type"] for r in universe) != {
                    "RC14": 30709,
                    "INSPIRE_AD": 2357,
                    "NDP": 8082,
                }:
                    raise ValueError("S71 territory universes changed")
            else:
                universe = list(programme_queues(db))
                by_source = {}
                for row in universe:
                    if row["source_hint"]:
                        by_source.setdefault(row["source_hint"], []).append(row)
                targets = [
                    {
                        "task_id": stable_id("gap-v1", "official-programme-source", url),
                        "source_hint": url,
                        "references_in_s71": len(rows),
                        "next_action": "Localizar actos y plazos explícitos de programas en la publicación.",
                    }
                    for url, rows in sorted(by_source.items())
                ]
            if len(universe) != baseline or len({r["task_id"] for r in universe}) != baseline:
                raise ValueError(f"S71 baseline changed for {name}: {len(universe)}")
            csv_file(PRIVATE / f"{name}.csv", universe)
            targets = sorted(
                (r for r in targets if r["task_id"] not in prior),
                key=lambda r: (r.get("territorial_batch", ""), r["task_id"]),
            )
            for index, row in enumerate(targets):
                row["batch"] = 1 + index // 35
            exported_rows = sum(r.get("references_in_s71", 1) for r in targets)
            result.append(
                write_package(name, targets, baseline, adapter, fields, baseline - exported_rows)
            )
    notes = {
        "F": "Acto oficial y fechas explícitas. Buen encaje con el calendario. Vigencia desconocida.",
        "A": "Identidad corporativa reutilizable. Valor comercial alto en directorio. Canal sin verificar.",
        "B": "Identidad corporativa reutilizable cuando consta. Los profesionales individuales quedan en revisión.",
        "C": "Especialidad y zona útiles. Identidad y condiciones deben acreditarse.",
        "E": "Priorizar clave exacta. RC14, AD y expediente-NDP permanecen en colas distintas.",
        "D": "Priorizar expediente y dirección documentados en la cola interna. Proteger beneficiarios y viviendas.",
    }
    by_name = {r["campaign"]: r for r in result}
    ordered = [
        *filter(lambda name: by_name[name]["exported"], ORDER),
        *filter(lambda name: not by_name[name]["exported"], ORDER),
    ]
    csv_file(
        REPORT / "botdot_campaign_priorities.csv",
        [
            {"priority": index, **by_name[name], "reason": notes[name[0]]}
            for index, name in enumerate(ordered, 1)
        ],
    )
    sample, status = normalize(
        {
            "kind": "grant_programme",
            "key": "SINTETICO-1",
            "status": "convocatoria",
            "date": "2026-01-01",
        },
        {"url": "https://www.bocm.es/", "adapter": "grants_v1"},
    )
    if not sample or status != "documentary_integrated":
        raise ValueError("Return schema not accepted")
    json_file(
        REPORT / "campaign_validation.json",
        {
            "archives": result,
            "crc_and_unique_targets": True,
            "synthetic_documentary_contract": status,
            "research_performed": False,
            "excluded_prior_reservations": len(prior),
        },
    )
    print(result)


if __name__ == "__main__":
    main()
