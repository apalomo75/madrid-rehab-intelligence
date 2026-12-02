"""Private, bounded review of the official 2023 Ascensores cohort and SNPSAP."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from collections import Counter, defaultdict
from dataclasses import asdict, fields
from decimal import Decimal
from pathlib import Path

from . import address_search, bdns, rehabilita_documental, territorial_pilot as pilot

ROOT = Path("data/private/session_46/communities")
ANNEX = "https://sede.comunidad.madrid/medias/ascensores2023listadobeneficiariospdf/download"
ORDER = "https://www.bocm.es/boletin/CM_Orden_BOCM/2024/01/18/BOCM-20240118-13.PDF"
CALL = "698177"
S41 = Path("data/processed/territorial_s41/s41_final_02/vinculos_privados.json")
S40 = Path("data/processed/territorial_pilot/s40_final_01/concesiones.json")
REGION = "region:28"
MADRID = "municipality:28079"
BATCH_LIMIT = 5
DISCLOSURE_MIN = 3
STOP_CODES = {"http_403", "http_429", "http_503", "http_401"}
TRANSIENT = {"error_red", "http_500", "http_502", "http_504"}
ROW = re.compile(
    r"^\s*(\d+-PRA\S+/2023)\s+\S+\s+([A-Z]\d{8})\s+"
    r"([^\n]+?)\s{2,}(28\d{3})\s+(SI|NO)\s*(\d[\d.,]*)?\s*$"
)
MONEY = re.compile(r"(?:[\d]+|\d{1,3}(?:\.\d{3})+)(?:,\d{1,2})?")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, data):
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False
    ) as handle:
        tmp = Path(handle.name)
        try:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def parse_annex(text, checked_on):
    """Retain only explicit community rows with a valid entity NIF H."""
    result = []
    issues = Counter()
    for page, block in enumerate(text.split("\f"), start=1):
        lines = block.splitlines()
        for index, line in enumerate(lines):
            if not re.match(r"^\s*\d+-PRA\S+/2023", line):
                continue
            match = ROW.match(line)
            if not match:
                issues["unparsed_project_row"] += 1
                continue
            case, raw_nif, address, postcode, conditional, amount = match.groups()
            nif = bdns.normalize_nif(raw_nif)
            following = lines[index + 1] if index + 1 < len(lines) else ""
            preceding = lines[index - 1] if index else ""
            if (
                nif is None
                or not nif.startswith("H")
                or "COMUNIDAD DE" not in preceding
                or "PROPIETARIOS" not in following
            ):
                issues["non_h_or_unvalidated_community"] += 1
                continue
            if amount is None:
                amount = following.split()[-1]
            if not MONEY.fullmatch(amount):
                issues["amount_unparsed"] += 1
                continue
            amount_cents = int(Decimal(amount.replace(".", "").replace(",", ".")) * 100)
            result.append(
                {
                    "nif": nif,
                    "denominacion": "Comunidad de propietarios",
                    "tipo_entidad": "comunidad_propietarios",
                    "fuente_identificacion": ANNEX,
                    "fecha_consulta": checked_on,
                    "condiciones_reutilizacion": "Análisis privado de subvenciones; agregados únicamente",
                    "direccion_documentada": " ".join(address.split()),
                    "codigo_postal": postcode,
                    "expediente": case,
                    "condicionada": conditional == "SI",
                    "importe_centimos": amount_cents,
                    "fecha_resolucion": "2023-12-22",
                    "pagina": page,
                    "direccion_tipo": "actuacion",
                    "fecha_actualizacion_fuente": "2024-01-22",
                }
            )
    if not result or len({row["expediente"] for row in result}) != len(result):
        raise ValueError("Anexo sin filas inequívocas")
    return result, dict(issues)


def capture(
    input_doc,
    progress,
    *,
    client,
    limit=BATCH_LIMIT,
    eligible_nifs=None,
    sleep=time.sleep,
):
    """Fetch complete pages per verified NIF and checkpoint after each attempt."""
    if not 1 <= limit <= BATCH_LIMIT:
        raise ValueError("Límite de lote inválido")
    completed = progress.setdefault("completed", {})
    failures = progress.setdefault("failures", {})
    source_rows = input_doc["records"]
    fields_by_name = {f.name for f in fields(pilot.Community)}
    cohorts = {}
    for row in source_rows:
        if row["fuente_identificacion"] != ANNEX:
            raise ValueError("Fuente fuera de la cohorte revisada")
        candidate = {key: value for key, value in row.items() if key in fields_by_name}
        candidate.pop("direccion_documentada", None)
        candidate.pop("codigo_postal", None)
        checked = pilot.communities([candidate])[0]
        if checked["calidad_identificacion"] == "comunidad_identificada":
            cohorts[checked["nif"]] = row["codigo_postal"]
    pending = [
        nif
        for nif in cohorts
        if nif not in completed and (eligible_nifs is None or nif in eligible_nifs)
    ]
    # Spread the first batch across distinct documented postal codes where possible.
    selected = list(
        {code: nif for nif, code in reversed([(n, cohorts[n]) for n in pending])}.values()
    )
    selected += [n for n in pending if n not in selected]
    seen = set()
    for nif in selected[:limit]:
        if nif in seen:
            continue
        seen.add(nif)
        progress["attempted_nifs"] = list(dict.fromkeys([*progress.get("attempted_nifs", []), nif]))
        result, stats, issues = pilot.capture(
            client,
            [{"nif": nif, "calidad_identificacion": "comunidad_identificada"}],
            bdns.utc_now(),
        )
        if TRANSIENT.intersection(stats):
            progress["retries"] = progress.get("retries", 0) + 1
            sleep(4)
            result, stats, issues = pilot.capture(
                client,
                [{"nif": nif, "calidad_identificacion": "comunidad_identificada"}],
                bdns.utc_now(),
            )
        if stats.get("completadas"):
            completed[nif] = {"grants": [asdict(grant) for grant in result], "issues": issues}
            failures.pop(nif, None)
        else:
            failures[nif] = stats
        progress["session_requests"] = client.requests
        yield progress
        if STOP_CODES.intersection(stats):
            break


def unique_grants(progress):
    grants, conflicting, repeated = {}, set(), 0
    for nif, batch in progress["completed"].items():
        for row in batch["grants"]:
            key = row["id_concesion"]
            if row["nif_beneficiario"] != nif:
                raise ValueError("Beneficiario ajeno a la consulta")
            previous = grants.setdefault(key, row)
            if previous is not row:
                repeated += 1
                if row != previous:
                    conflicting.add(key)
    return (
        [row for key, row in grants.items() if key not in conflicting],
        repeated,
        len(conflicting),
    )


def _exact_madrid_address(row, search):
    # The published postcode only limits which address index is searched.
    if not re.fullmatch(r"280(?:0[1-9]|[1-4]\d|5[0-5])", row["codigo_postal"]):
        return False, None
    street, number, complement = rehabilita_documental.postal_keys(row["direccion_documentada"])
    if not street or not number:
        return False, None
    matches, total = search("28079", street, number, complement)
    if not matches or total != len(matches):
        return False, None
    if any((hit["number_key"], hit["complement_key"]) != (number, complement) for hit in matches):
        return False, None
    accesses = {hit["access_id"] for hit in matches}
    if len(accesses) != 1 or None in accesses or "" in accesses:
        return False, None
    if any(hit["status"] != "confirmed" for hit in matches):
        return True, None
    refs = {tuple(json.loads(hit["refs"])) for hit in matches}
    if len(refs) != 1:
        return True, None
    (parcel_refs,) = refs
    if len(parcel_refs) == 1 and parcel_refs[0]:
        return True, parcel_refs[0]
    return True, None


def official_grant_links(grants, official, search=address_search.search):
    """Emit selective evidence in the private ledger, never in the app summary."""
    links = []
    for grant in grants:
        if grant["id_convocatoria"] != CALL:
            continue
        nif = grant["nif_beneficiario"]
        candidates = [
            row
            for row in official[nif]
            if row["importe_centimos"] == grant["importe"]
            and row["fecha_resolucion"] == grant["fecha_concesion"]
        ]
        if len(candidates) != 1 or len(official[nif]) != 1:
            continue
        row = candidates[0]
        located, parcel = _exact_madrid_address(row, search)
        links.append(
            {
                "id_concesion": grant["id_concesion"],
                "nif": nif,
                "expediente": row["expediente"],
                "tipo": "convocatoria_nif_importe_fecha",
                "fuente": ANNEX,
                "pagina": row["pagina"],
                "direccion_actuacion": row["direccion_documentada"],
                "codigo_postal_actuacion": row["codigo_postal"],
                "municipio_actuacion": "28079" if located else None,
                "referencia_catastral": parcel,
            }
        )
    return links


def summarize(
    rows, progress, *, previous=(), known_links=(), search=address_search.search, ledger=None
):
    official = defaultdict(list)
    for row in rows:
        official[row["nif"]].append(row)
    grants, repeated, conflicts = unique_grants(progress)
    geography = defaultdict(dict)

    def add(area, grant, nif, plan=False):
        geography[area][grant] = (nif, plan)

    links = official_grant_links(grants, official, search)
    if ledger is not None:
        ledger.extend(links)
    for link in links:
        add(REGION, link["id_concesion"], link["nif"])
        if link["municipio_actuacion"] == "28079":
            add(MADRID, link["id_concesion"], link["nif"])
    new_linked = len(geography[REGION])
    new_parcels = sum(bool(link["referencia_catastral"]) for link in links)
    previous_by_id = {row["id_concesion"]: row for row in previous}
    for record in known_links:
        geo = record["geografia"]
        grant = record["bdns"]
        key = grant["id_concesion"]
        if (
            record["calidad_documental"] == "A"
            and record["duplicado_bdns_plan_confirmado"]
            and geo["precision"] in {"direccion_actuacion", "parcela_confirmada"}
            and key in previous_by_id
        ):
            add(REGION, key, grant["nif_beneficiario"], plan=True)
            if geo.get("municipio") == "28079":
                add(MADRID, key, grant["nif_beneficiario"], plan=True)

    def anonymize(records):
        community_count = len({nif for nif, _ in records.values()})
        if community_count < DISCLOSURE_MIN:
            return dict.fromkeys(("linked_grants", "linked_communities", "duplicate_plan_grants"))
        duplicate_count = sum(plan for _, plan in records.values())
        return {
            "linked_grants": len(records),
            "linked_communities": community_count,
            "duplicate_plan_grants": duplicate_count if duplicate_count >= DISCLOSURE_MIN else None,
        }

    return {
        "schema_version": 1,
        "source": ANNEX,
        "metrics": {
            "communities_verified": len(official),
            "communities_identified": len(official),
            "annex_records": len(rows),
            "duplicated_nif_rows": len(rows) - len(official),
            "postal_codes_observed": len({row["codigo_postal"] for row in rows}),
            "nifs_attempted": len(progress.get("attempted_nifs", [])),
            "nifs_completed": len(progress["completed"]),
            "nifs_queried": len(progress["completed"]),
            "grants_recovered": len(grants),
            "grants_retrieved": len(grants),
            "relevant_grants": sum(row["id_convocatoria"] == CALL for row in grants),
            "grants_ascensores_2023": sum(row["id_convocatoria"] == CALL for row in grants),
            "grants_documented_addresses": new_linked,
            "grants_documented_parcels": new_parcels,
            "grants_municipality_verified": sum(
                bool(link["municipio_actuacion"]) for link in links
            ),
            "grants_previous_replayed": len(previous),
            "grants_previous_overlap": len(
                set(previous_by_id) & {r["id_concesion"] for r in grants}
            ),
            "duplicate_result_rows": repeated,
            "conflicting_result_ids": conflicts,
            "documents_plan_links_previous": sum(plan for _, plan in geography[REGION].values()),
            "bdns_requests": progress.get("requests_total", 0),
            "bdns_retries": progress.get("retries", 0),
        },
        "areas": {area: anonymize(values) for area, values in geography.items()},
    }


def load_summary(*, public=False):
    """Load only disclosure-controlled aggregates. The public route performs no reads."""
    if public or os.environ.get("MADRID_REHAB_PUBLIC") == "1":
        return {}
    try:
        result = read_json(ROOT / "summary.json")
    except FileNotFoundError:
        return {}
    if result.get("schema_version") != 1:
        raise ValueError("Resumen privado incompatible")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annex-pdf", type=Path, help="PDF oficial íntegro guardado localmente")
    parser.add_argument(
        "--query", action="store_true", help="Ejecutar un lote BDNS de hasta cinco NIF"
    )
    parser.add_argument("--limit", type=int, default=BATCH_LIMIT, choices=range(1, BATCH_LIMIT + 1))
    parser.add_argument(
        "--madrid-postal", action="store_true", help="Limitar al puente postal exacto"
    )
    args = parser.parse_args()
    if os.environ.get("MADRID_REHAB_PUBLIC") == "1":
        parser.error("El proceso requiere modo privado")
    if args.madrid_postal and not args.query:
        parser.error("El filtro postal requiere --query")
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (ROOT / ".capture.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error("Ya hay un proceso de captura o replay en curso")
        _run(args, parser)


def _run(args, parser):
    input_path, checkpoint_path = ROOT / "annex.json", ROOT / "checkpoint.json"
    if args.annex_pdf:
        if input_path.exists():
            parser.error("El inventario ya existe")
        payload = subprocess.run(
            ["pdftotext", "-layout", str(args.annex_pdf), "-"], check=True, capture_output=True
        ).stdout.decode()
        records, issues = parse_annex(payload, bdns.utc_now()[:10])
        write_json(
            input_path,
            {
                "source": ANNEX,
                "order": ORDER,
                "issues": issues,
                "records": records,
                "sha256": hashlib.sha256(args.annex_pdf.read_bytes()).hexdigest(),
            },
        )
    source = read_json(input_path)
    progress = (
        read_json(checkpoint_path)
        if checkpoint_path.exists()
        else {"completed": {}, "attempted_nifs": [], "source_sha256": source["sha256"]}
    )
    if progress["source_sha256"] != source["sha256"]:
        parser.error("El checkpoint corresponde a otro documento")
    if args.query:
        requests_before = progress.get("requests_total", 0)
        eligible = None
        if args.madrid_postal:
            eligible = set()
            occurrences = Counter(row["nif"] for row in source["records"])
            for row in source["records"]:
                nif = row["nif"]
                if (
                    nif not in progress["completed"]
                    and occurrences[nif] == 1
                    and _exact_madrid_address(row, address_search.search)[1]
                ):
                    eligible.add(nif)
                if len(eligible) >= args.limit:
                    break
        for state in capture(
            source,
            progress,
            client=bdns.BDNSClient(),
            limit=args.limit,
            eligible_nifs=eligible,
        ):
            state["requests_total"] = requests_before + state["session_requests"]
            write_json(checkpoint_path, state)
    ledger = []
    summary = summarize(
        source["records"],
        progress,
        previous=read_json(S40) if S40.exists() else (),
        known_links=read_json(S41) if S41.exists() else (),
        ledger=ledger,
    )
    write_json(ROOT / "links.json", ledger)
    if (pilot.PLAN / "cases.parquet").exists() and (pilot.PRTR / "grants.parquet").exists():
        new_grants, _, _ = unique_grants(progress)
        comparison = pilot.existing_audit([pilot.Grant(**row) for row in new_grants])
        write_json(ROOT / "comparison.json", comparison)
    write_json(ROOT / "summary.json", summary)
    print(json.dumps({**summary["metrics"], "annex_issues": source["issues"]}))


if __name__ == "__main__":
    main()
