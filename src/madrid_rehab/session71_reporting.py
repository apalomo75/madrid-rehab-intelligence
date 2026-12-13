"""Reproduce the private closure, query checks and gap reports after validation."""

import json
import re
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date

import pyarrow.parquet as pq

from madrid_rehab.acquisition.archive import blob_path
from madrid_rehab.gap_analysis.model import csv_rows
from madrid_rehab.gap_analysis.workflow import attachment_config, csv_file, report
from madrid_rehab.session70 import WORK as S70
from madrid_rehab.session70_reporting import FEATURE_BY_FAMILY
from madrid_rehab.session71 import (
    MASTER,
    PREVIOUS,
    REPORT,
    ROOT,
    STORE,
    WORK,
    readonly,
    records,
    save,
)
from madrid_rehab.session71_features import feature_rows

SOURCES = ROOT / "config/gap_municipal_research_session68.csv"
DATE = re.compile(r"(?<!\d)(?:19|20)\d{2}(?!\d)")
PLACES = (
    "codigo_ine",
    "ine",
    "municipio",
    "codigo_barrio",
    "codigo_distrito",
    "seccion_censal",
    "rc14",
    "ndp",
    "zona",
    "ambito",
)
KNOWN_HINTS = {
    "RC14": "Catastro, INSPIRE CP/AD",
    "INSPIRE_AD": "Catastro, INSPIRE AD",
    "canon_act": "Callejero CADMA y documento municipal del expediente",
    "community": "BOAM, BOCM y anexos municipales publicados",
    "grants": "BDNS, BOCM y portales municipales registrados",
    "ite": "Padrones y edictos municipales ya inventariados",
    "contacts": "Canales profesionales de primera parte y directorios ya registrados",
}


def covered_resources(db):
    resolutions = {row["route"]: dict(row) for row in db.execute("SELECT * FROM s71_resource")}
    catalog = defaultdict(list)
    for row in db.execute("SELECT * FROM s71_dataset ORDER BY family,dataset"):
        catalog[row["source_hash"]].append(dict(row))
    states = defaultdict(Counter)
    for sha, state, count in db.execute(
        "SELECT source_hash,state,count(*) FROM s71_disposition GROUP BY 1,2"
    ):
        states[sha][state] = count
    resources = []
    for row in records(PREVIOUS / "resource_semantic_coverage.csv"):
        prior = int(row["s70_semantic"])
        total = int(row["structured_rows"] or 0)
        new = resolutions.get(row["route"])
        added = new["added"] if new else 0
        remaining = total - prior - added
        sha = row["sha256"]
        if new and (
            new["prior"] != prior or new["original"] != total or sum(states[sha].values()) != added
        ):
            raise ValueError(f"Unbalanced source {row['route']}")
        resources.append(
            row
            | {
                "s71_added": added,
                "s71_semantic": prior + added,
                "s71_remaining": remaining,
                "s71_status": "consultable" if total and not remaining else row["s70_status"],
                "s71_adapter": "normalized indicator leaves"
                if new and row["format"] == "json"
                else "typed Parquet remainder"
                if new
                else "",
                "s71_families": sorted({d["family"] for d in catalog.get(sha, [])}),
                "s71_access": [d["file"] for d in catalog.get(sha, [])],
                "s71_row_states": dict(states[sha]) if new else {},
                "s71_resolution": new["reason"] if new else row["s70_status"],
            }
        )
    csv_file(REPORT / "final_semantic_coverage.csv", resources)
    csv_file(REPORT / "resource_resolution.csv", [r for r in resources if int(r["s70_remaining"])])
    return resources


def query_families(db):
    families = defaultdict(list)
    archive = set(row[0] for row in db.execute("SELECT DISTINCT sha256 FROM s69_archive_resource"))
    verified_locators = defaultdict(set)
    for sha, dataset, locator in db.execute(
        "SELECT source_hash,dataset,locator FROM s71_disposition"
    ):
        verified_locators[sha, dataset].add(locator)
    for table, workspace in (("s70_dataset", S70), ("s71_dataset", WORK)):
        for row in db.execute(f"SELECT * FROM {table} ORDER BY family,file"):
            root = workspace / row["file"]
            file = pq.ParquetFile(root)
            columns = file.schema_arrow.names
            sha = row["source_hash"]
            date_columns = [
                column
                for column in columns
                if re.search(r"fecha|periodo|anualidad|ejercicio|^anio", column)
            ][:6]
            place_columns = [column for column in PLACES if column in columns]
            selected = ["_source_locator", *date_columns, *place_columns]
            locator_set = (
                verified_locators.get((sha, row["dataset"])) if table == "s71_dataset" else None
            )
            if locator_set:
                selected += ["document_locator"] if "document_locator" in columns else []
                observed = set()
                for batch in file.iter_batches(
                    columns=[selected[-1] if "document_locator" in columns else "_source_locator"]
                ):
                    observed.update(batch.column(0).to_pylist())
                if observed != locator_set:
                    raise ValueError(f"Sidecar row provenance mismatch: {root}")
            sample = next(file.iter_batches(columns=selected, batch_size=128)).to_pylist()
            if (
                not sample
                or file.metadata.num_rows != row["rows"]
                or sha not in archive
                or not blob_path(STORE, sha).is_file()
            ):
                raise ValueError(f"Failed query or provenance audit: {root}")
            years = set()
            place_fields = set()
            for item in sample:
                for column in date_columns:
                    years.update(DATE.findall(str(item[column] or "")))
                place_fields.update(
                    column for column in place_columns if item[column] not in ("", None)
                )
            families[row["family"]].append(
                {
                    "sidecar_rows": row["rows"],
                    "path": str(root.relative_to(ROOT)),
                    "sha": sha,
                    "dataset": row["dataset"],
                    "sample_locator": sample[0]["_source_locator"],
                    "place_fields": place_fields,
                    "years": years,
                    "state": row["state"],
                    "unit": row["unit"],
                    "schema": row["schema_text"],
                    "keys": row["key_columns"],
                    "missing_keys": row["missing_keys"],
                }
            )
    report_rows = []
    for family, layers in sorted(families.items()):
        scope = sorted({field for layer in layers for field in layer["place_fields"]})
        years = sorted({year for layer in layers for year in layer["years"]})
        example = layers[0]
        report_rows.append(
            {
                "family": family,
                "datasets_queried": len(layers),
                "sidecar_rows": sum(layer["sidecar_rows"] for layer in layers),
                "units": sorted({layer["unit"] for layer in layers}),
                "states": sorted({layer["state"] for layer in layers}),
                "schemas": sorted({layer["schema"] for layer in layers}),
                "keys": [json.loads(k) for k in sorted({layer["keys"] for layer in layers})],
                "verified_originals": len({layer["sha"] for layer in layers}),
                "sample_date_years": years,
                "sample_territorial_fields": scope,
                "join_readiness": "requires stated scope and evidence"
                if scope
                else "source-local only or scope unprofiled",
                "rows_missing_declared_keys": sum(layer["missing_keys"] for layer in layers),
                "example_path": example["path"],
                "example_sha256": example["sha"],
                "example_dataset": example["dataset"],
                "example_locator": example["sample_locator"],
                "query_status": "ok",
                "use": FEATURE_BY_FAMILY.get(family, "Auditoría de campañas y procedencia"),
            }
        )
    csv_file(REPORT / "family_query_validation.csv", report_rows)
    return report_rows


def scoped_documentary_gaps(db):
    """Count absence of populated fields in the documented unit of each sidecar."""
    requests = {
        "programme_schedule": (
            "no_explicit_date_value",
            r"fecha|plazo|vencimiento|^inicio$|^fin$|^hasta$|^desde$|^apertura|^cierre",
        ),
        "energy_aggregate": (
            "no_explicit_territorial_value",
            r"^(?:codigo_ine|ine|municipio|ambito|seccion_censal|codigo_barrio|codigo_distrito|rc14)$",
        ),
    }
    totals = defaultdict(Counter)
    for table, workspace in (("s70_dataset", S70), ("s71_dataset", WORK)):
        for family, path, rows in db.execute(
            f"SELECT family,file,rows FROM {table} WHERE family IN ('programme_schedule','energy_aggregate')"
        ):
            _, pattern = requests[family]
            file = pq.ParquetFile(workspace / path)
            columns = [c for c in file.schema_arrow.names if re.search(pattern, c, re.I)]
            totals[family]["denominator"] += rows
            if not columns:
                totals[family]["affected"] += rows
                continue
            for batch in file.iter_batches(columns=columns):
                totals[family]["affected"] += sum(
                    not any(value is not None and str(value).strip() for value in row.values())
                    for row in batch.to_pylist()
                )
    return [
        {
            "family": family,
            "gap": requests[family][0],
            "affected": count["affected"],
            "denominator": count["denominator"],
            "unit": "sidecar row with declared fields or schema absence",
        }
        for family, count in sorted(totals.items())
    ]


def gaps_and_priorities(db, features, family_rows):
    metrics = report(MASTER, REPORT, date(2026, 12, 12), attachment_config(None), csv_rows(SOURCES))
    gaps = []
    for row in family_rows:
        if row["rows_missing_declared_keys"]:
            gaps.append(
                {
                    "family": row["family"],
                    "gap": "missing_declared_keys",
                    "affected": row["rows_missing_declared_keys"],
                    "unit": "sidecar row",
                }
            )
    for family in (
        "professional_identity_review",
        "programme_schedule",
        "territorial_review",
        "energy_series",
        "energy_aggregate",
        "event_index",
    ):
        row = next(item for item in family_rows if item["family"] == family)
        gaps.append(
            {
                "family": family,
                "gap": {
                    "professional_identity_review": "identity review pool, includes alternate occurrences",
                    "programme_schedule": "deadline completeness requires phase-specific rules",
                    "territorial_review": "location associations require evidence for promotion",
                    "energy_series": "historical series completeness denominator unavailable",
                    "energy_aggregate": "compare only like units, populations and periods",
                    "event_index": "chronology completeness denominator unavailable",
                }[family],
                "affected": row["sidecar_rows"]
                if family == "professional_identity_review"
                else None,
                "unit": "source observation, no implied unique identity",
            }
        )
    relation_pending = db.execute(
        "SELECT count(*) FROM s70_event_portal_evidence WHERE status='candidate'"
    ).fetchone()[0]
    gaps.append(
        {
            "family": "territorial_link",
            "gap": "candidate event–portal link",
            "affected": relation_pending,
            "unit": "source association",
        }
    )
    for feature in features:
        if feature["viabilidad"] in {"C", "D", "E"}:
            gaps.append(
                {
                    "family": feature["funcionalidad"],
                    "gap": feature["requisitos"],
                    "affected": 1,
                    "unit": "feature",
                }
            )
    csv_file(REPORT / "new_gap_categories.csv", [*gaps, *scoped_documentary_gaps(db)])

    priority_input = [
        (
            "canon_act",
            metrics["documentary_acts_without_verified_ndp_in_compared_relations"],
            "Expedientes observados sin NDP verificado",
            "ID de expediente y fuente",
            "NDP con evidencia de dirección",
            "Cronología por portal",
        ),
        (
            "community",
            metrics["community_references_without_h"],
            "Referencias de comunidad sin NIF vinculado",
            "Expediente, dirección y fuente cuando constan",
            "NIF H publicado con la misma referencia",
            "Reconciliación privada de comunidades",
        ),
        (
            "RC14",
            metrics["territorial_totals"]["RC14"]["unreconciled"],
            "Claves RC14 sin correspondencia exacta",
            "RC14 y ámbito",
            "Identificador de parcela en fuente competente",
            "Mapa parcelario y evidencia territorial",
        ),
        (
            "INSPIRE_AD",
            metrics["territorial_totals"]["INSPIRE_AD"]["unreconciled"],
            "Identificadores AD sin cotejo exacto",
            "Clave AD e INE",
            "Versión, número, sufijo y fuente oficial",
            "Buscador de direcciones",
        ),
        (
            "grants",
            metrics["municipal_coverage"]["grants"],
            "Municipios sin evidencia integrada de ayudas",
            "INE",
            "Relación de programas, ejercicios y publicaciones",
            "Observatorio de ayudas",
        ),
        (
            "ite",
            metrics["municipal_coverage"]["ite"],
            "Municipios sin evidencia ITE/IEE integrada",
            "INE",
            "Padrón o edicto, ámbito, fecha y estado",
            "Observatorio de inspección",
        ),
    ]
    for role, details in metrics["professionals"].items():
        priority_input.append(
            (
                "contacts",
                details["without_any"],
                f"{role} sin canal profesional",
                "ID interno, razón social o web",
                "Canal profesional de primera parte con fecha",
                "Directorio profesional",
            )
        )
    priorities = [
        {
            "priority": number,
            "gap": gap,
            "affected": affected,
            "scope": "Provincia de Madrid",
            "identifiers": ids,
            "evidence_requested": requested,
            "known_source": KNOWN_HINTS[category],
            "value": feature,
            "difficulty": "Alta" if category in {"canon_act", "community", "RC14"} else "Media",
            "unlocks": feature,
        }
        for number, (category, affected, gap, ids, requested, feature) in enumerate(
            priority_input, 1
        )
    ]
    csv_file(REPORT / "botdot_next_research_priorities.csv", priorities)
    strategic = records(REPORT / "strategic_gap_rankings.csv")
    csv_file(
        REPORT / "strategic_gap_rankings.csv",
        [
            *strategic,
            {
                "category": "event_portal_review",
                "territory": "Ámbito de los recursos",
                "affected": relation_pending,
                "reason": "Relaciones candidatas",
                "source": "s70_event_portal_evidence",
                "recommendation": "Cotejar ambos extremos y el localizador",
            },
        ],
    )


def main():
    validation_path = REPORT / "integration_validation.json"
    validation = json.loads(validation_path.read_bytes())
    if not validation["ok"]:
        raise ValueError("Validate S71 before generating the closure reports")
    with closing(readonly(MASTER)) as db:
        import sqlite3

        db.row_factory = sqlite3.Row
        rows = covered_resources(db)
        families = query_families(db)
        features = list(feature_rows())
        csv_file(REPORT / "web_features_prioritized.csv", features)
        if sum(int(row["structured_rows"] or 0) for row in rows) != 2727356:
            raise ValueError("Unexpected change to the original archive denominator")
        reachable = sum(row["s71_semantic"] for row in rows)
        pending = sum(row["s71_remaining"] for row in rows)
        new_families = sorted(
            set(row["family"] for row in families)
            - set(row[0] for row in db.execute("SELECT DISTINCT family FROM s70_dataset"))
        )
        validation |= {
            "members": len(rows),
            "structured_occurrences": reachable + pending,
            "semantic_occurrences": reachable,
            "pending_occurrences": pending,
            "fully_semantic_members": sum(row["s71_status"] == "consultable" for row in rows),
            "members_without_structured_rows": sum(
                not int(row["structured_rows"] or 0) for row in rows
            ),
            "families_queried": len(families),
            "new_families": new_families,
            "incremental_occurrences": sum(row["s71_added"] for row in rows),
        }
        save(validation_path, validation)
        save(
            REPORT / "checkpoint_status.json",
            {
                "state": "validated_partial" if pending else "validated_complete",
                "output": str(MASTER),
                "validation": str(validation_path),
                "pending_occurrences": pending,
                "families_queried": len(families),
                "rebuild_reports": "PYTHONPATH=src .venv/bin/python -m madrid_rehab.session71_reporting",
            },
        )
        gaps_and_priorities(db, features, families)
    print(validation)


if __name__ == "__main__":
    main()
