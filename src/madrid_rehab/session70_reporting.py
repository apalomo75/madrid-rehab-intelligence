"""Semantic coverage accounting and private analytic inventory for S70."""

import csv
import hashlib
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date

import pyarrow.parquet as pq

from madrid_rehab.acquisition.archive import blob_path
from madrid_rehab.session70 import (
    BASE,
    DESTINATION,
    REPORT,
    ROOT,
    SESSION,
    STORE,
    WORK,
    WORKING,
    csv_report,
    digest,
    input_records,
    readonly,
    save,
)

FEATURES = (
    (
        "housing_stock / housing_aggregate / housing_geometry / municipality_reference",
        "Comparador de parque",
        "Analista territorial",
        "Distribución de antigüedad y alturas por ámbito",
        "INE, barrio y ámbito del snapshot",
        "Viable en interno",
        "Alturas derivadas de partes. Sin censo de ascensores.",
    ),
    (
        "energy_aggregate / energy_certificate / energy_series / energy_geometry",
        "Observatorio de energía",
        "Analista energético",
        "Cobertura y distribución de registros observados por periodo y alcance",
        "Código de certificado o RC14 según capa",
        "Viable en interno",
        "Los certificados de vivienda y las muestras no califican el bloque. Vigencia no comprobada.",
    ),
    (
        "urban_act / grant_stage / grant_document / grant_publication / inspection_obligation / inspection_registry / event_index / building_evidence / contract_evidence / documentary_sweep",
        "Cronología documental",
        "Técnico municipal",
        "Actos y fechas publicados por expediente o dirección",
        "Expediente, programa, fuente, NDP con vínculo verificado",
        "Viable por expediente; ficha inmueble parcial",
        "Publicación, obligación, concesión, pago y ejecución son eventos distintos.",
    ),
    (
        "territorial_link / portal_geometry / energy_location / portal_reference / portal_index / case_location / territorial_review / grant_portal_evidence",
        "Mapa con revisión de enlaces",
        "Analista territorial",
        "Referencias de ubicación y situaciones sin pin",
        "Identificador NDP o AD conservado con método; RC14 solo como parcela",
        "Viable en interno",
        "Las referencias colectivas CEE no son el alcance físico.",
    ),
    (
        "programme_schedule / programme_geometry / programme_eligibility / programme_location / regulatory_context",
        "Calendario territorial de programas",
        "Equipo comercial",
        "Ámbitos publicados, hitos y base de los importes",
        "Zona, adenda, ejercicio y fuente",
        "Viable en interno tras revisión de vigencia",
        "Dentro de un perímetro no significa beneficiario. Importes por fase no sumables.",
    ),
    (
        "professional_link / professional_evidence / professional_channel / professional_identity_review / professional_location / professional_location_review / institutional_contact",
        "Directorio con evidencia de papel",
        "Equipo comercial",
        "Distingue sede, servicio, cobertura y rol publicado",
        "Identificador fuente; conciliación jurídica adicional",
        "Viable como revisión interna",
        "Una mención no acredita encargo actual. Canales sujetos a revisión de reutilización.",
    ),
    (
        "building_comparison / building_comparison_geometry / roof_indicator / review_queue / planning_protection",
        "Mesa de cotejo tipológico",
        "Equipo de calidad",
        "Compara candidatos, referencias y señales de cubierta",
        "Parcela, fecha de imagen y ancla",
        "Viable para revisar hipótesis",
        "No estima necesidad, accesibilidad ni material por analogía.",
    ),
    (
        "source_control / source_register / source_register_note / package_index",
        "Auditoría de cobertura",
        "Equipo de datos",
        "Localizadores, huecos y volúmenes por extracto",
        "Hash, conjunto y fila",
        "Viable en interno",
        "No interpreta ausencia de evidencia como ausencia del fenómeno.",
    ),
)


FEATURE_BY_FAMILY = {family: row[1] for row in FEATURES for family in row[0].split(" / ")}


def proposed_use(path, fmt):
    """Propose a review destination for inventory items without a typed layer."""
    name = path.rsplit("/", 1)[-1].casefold()
    if fmt in {"txt", "md", "zip", "sql", "py"}:
        return "Documentación, estructura o código original no ejecutado"
    hints = (
        (
            (
                "manifest",
                "audit",
                "validaci",
                "bitacora",
                "recuento",
                "fuentes",
                "control",
                "cobertura",
            ),
            "Control de extracción, reutilización o cobertura",
        ),
        (("cee", "energet", "rieecm"), "Observatorio energético o registral"),
        (
            ("geojson", "portal", "parcela", "catastro", "rc14", "huella", "direccion"),
            "Mapa y revisión de enlaces",
        ),
        (
            ("ayuda", "bdns", "errp", "ascensor", "resolucion", "concesion", "plan"),
            "Calendario o cronología documental",
        ),
        (
            ("rehabilitador", "profesional", "administrador", "contacto", "alias", "oficina"),
            "Directorio, papel publicado o identidad pendiente",
        ),
        (
            ("ite", "padron", "obra", "expediente", "licencia", "actua"),
            "Actos administrativos e historial documental",
        ),
        (("revision", "cotejo", "candid", "pista", "comparable"), "Mesa de revisión documental"),
    )
    for tokens, purpose in hints:
        if any(token in name for token in tokens):
            return purpose
    if fmt == "sqlite":
        return "Reconciliación de tablas históricas y sus alternativas"
    return "Clasificación funcional pendiente de revisar"


def coverage(db, validated=True):
    catalog = defaultdict(list)
    for row in db.execute("SELECT * FROM s70_dataset ORDER BY family,file"):
        catalog[row["source_hash"]].append(dict(row))
    indexed = {row["route"]: row for row in db.execute("SELECT * FROM s70_resource")}
    alternatives = dict(
        db.execute(
            "SELECT source_hash,count(*) FROM s70_historical_semantic_link GROUP BY source_hash"
        )
    )
    manifest = json.loads((SESSION / "manifest.json").read_bytes())
    source = {
        json.dumps(r["route"], ensure_ascii=False, separators=(",", ":")): r
        for r in manifest["resources"]
    }
    errors = json.loads((WORK / "errors.json").read_bytes())
    with (ROOT / "reports/session_69/pending_resources.csv").open(newline="") as stream:
        pending_before = {row["route"] for row in csv.DictReader(stream)}
    prior_direct = Counter()
    prior_counts = Counter()
    with (ROOT / "reports/session_67/zip_row_reconciliation.csv").open(newline="") as stream:
        for old in csv.DictReader(stream):
            prior_direct[old["sha256"]] += int(old["s66_direct"] or 0)
            prior_counts[old["sha256"]] += int(old["original"] or 0)
    files = []
    ledger = []
    checked = {}
    totals = Counter()
    for old in input_records():
        route = old["route"]
        raw = source[route]
        sha = old["sha256"]
        if sha and sha not in checked:
            path = blob_path(STORE, sha)
            checked[sha] = path.is_file() and digest(path) == sha
        count = int(old["structured_rows"] or 0)
        before = int(old["semantic_occurrences"])
        states = Counter(json.loads(old["primary_states"]))
        datasets = catalog.get(sha, []) if route in indexed else []
        if datasets:
            states = Counter()
            if indexed[route]["state"] == "duplicate_with_semantic_provenance":
                states["duplicate_with_semantic_provenance"] = count
            else:
                for dataset in datasets:
                    states[dataset["state"]] += dataset["rows"]
        direct = 0
        if (
            not datasets
            and states.get("historical_exact_resource") == count
            and prior_counts[sha] == count
            and checked.get(sha)
        ):
            direct = prior_direct[sha]
            states["historical_exact_resource"] -= direct
            states["s67_direct_observation_preserved"] = direct
        equivalent = (
            alternatives.get(sha, 0)
            if not datasets and checked.get(sha) and states["historical_exact_resource"]
            else 0
        )
        if equivalent:
            if states["historical_exact_resource"] < equivalent:
                raise ValueError(f"Too many historical equivalents: {route}")
            states["historical_exact_resource"] -= equivalent
            states["historical_verified_typed_alternative"] += equivalent
        if count != sum(states.values()):
            raise ValueError(f"Unbalanced {route}")
        totals.update(states)
        covered = count if datasets else before + equivalent
        error = errors.get(route) or old["read_error"]
        state = (
            "consultable"
            if covered and covered == count
            else "partial"
            if covered
            else "pending"
            if count or error
            else "document_or_container"
        )
        families = sorted({d["family"] for d in datasets})
        parsed = json.loads(route)
        files.append(
            {
                **old,
                "resource_id": hashlib.sha256(route.encode()).hexdigest(),
                "lot": parsed[0].split("/")[0],
                "bytes": raw["bytes"],
                "original_hash_valid": checked.get(sha, False),
                "s70_semantic": covered,
                "s70_remaining": count - covered,
                "s70_status": state,
                "s67_direct_observations": direct,
                "s67_typed_alternatives": equivalent,
                "s69_pending_register": route in pending_before,
                "family": " | ".join(families),
                "units": " | ".join(d["unit"] for d in datasets),
                "keys": " | ".join(d["key_columns"] for d in datasets),
                "access": ("s70_historical_semantic_link" if equivalent else "")
                or " | ".join(d["file"] for d in datasets)
                or (
                    "s65_resource / s65_observation + S67 row ledger"
                    if direct
                    else "S69"
                    if before
                    else ""
                ),
                "usage": "private; original terms require per-source review",
                "functional_use": (
                    " | ".join(
                        dict.fromkeys(FEATURE_BY_FAMILY.get(family, family) for family in families)
                    )
                    if datasets
                    else proposed_use(parsed[-1], old["format"])
                ),
                "functional_classification": "reviewed_contract"
                if datasets
                else "proposed_from_inventory",
                "pending_reason": error
                or (
                    "semantic adapter or historical reconciliation required"
                    if state in {"pending", "partial"}
                    else ""
                ),
            }
        )
        ledger.append(
            {
                "route": route,
                "sha256": sha,
                "structured_rows": count,
                "s69_semantic": before,
                "s70_semantic": covered,
                "remaining": count - covered,
                "primary_states": dict(states),
                "locator": "dataset + _source_locator"
                if datasets
                else "s70_historical_semantic_link"
                if equivalent
                else "S67 row ledger + observation_id"
                if direct
                else "S69 ledger / original",
            }
        )
    csv_report("resource_semantic_coverage.csv", files)
    csv_report("row_semantic_coverage.csv", ledger)
    unresolved = sorted(
        (r for r in files if r["s70_status"] in {"pending", "partial"}),
        key=lambda r: (-r["s70_remaining"], r["route"]),
    )
    csv_report("remaining_semantic_gaps.csv", unresolved)
    csv_report("new_categories.csv", [d for datasets in catalog.values() for d in datasets])
    s69 = sum(r["s69_semantic"] for r in ledger)
    s70 = sum(r["s70_semantic"] for r in ledger)
    structured = sum(r["structured_rows"] for r in ledger)
    baseline_gap = json.loads((ROOT / "reports/session_69/gap_summary.json").read_bytes())
    canonical = {
        **{name: data["total"] for name, data in baseline_gap["professionals"].items()},
        **{
            name: baseline_gap[name]
            for name in ("communities_h", "canonical_grant_events", "canonical_bdns")
        },
    }
    summary = {
        "package_sha256": manifest["package_id"],
        "members": len(files),
        "members_with_original_hash_confirmed": sum(r["original_hash_valid"] for r in files),
        "structured_occurrences": structured,
        "semantic_occurrences_S69": s69,
        "semantic_occurrences_S70": s70,
        "semantic_pct_S70": round(100 * s70 / structured, 4),
        "semantic_pending_occurrences": structured - s70,
        "consultable_aggregate_occurrences": totals["aggregate"],
        "typed_alternative_occurrences": totals["alternative"]
        + totals["historical_verified_typed_alternative"],
        "typed_candidate_occurrences": totals["candidate"],
        "s67_direct_observations_in_resources_without_new_typed_layer": sum(
            r["s67_direct_observations"] for r in files
        ),
        "document_or_container_members": sum(
            r["s70_status"] == "document_or_container" for r in files
        ),
        "fully_semantic_members": sum(r["s70_status"] == "consultable" for r in files),
        "partial_members": sum(r["s70_status"] == "partial" for r in files),
        "pending_members": len(unresolved),
        "pending_s69_resolved": sum(
            r["s69_pending_register"] and r["s70_status"] == "consultable" for r in files
        ),
        "typed_routes": len(indexed),
        "typed_datasets": sum(map(len, catalog.values())),
        "typed_families": len({d["family"] for values in catalog.values() for d in values}),
        "territorial_source_bridge_status": dict(
            db.execute("SELECT status,count(*) FROM s70_event_portal_evidence GROUP BY status")
        ),
        "primary_states": dict(totals),
        "state_counts_unit": "source occurrences",
        "original_hash_failures": [sha for sha, valid in checked.items() if not valid],
        "canonical_changes": 0,
        "canonical_S69": canonical,
        "canonical_S70": canonical if validated else None,
    }
    save(REPORT / "before_after_metrics.json", summary)
    if summary["original_hash_failures"]:
        raise ValueError("Original package member hash verification failed")
    save(
        REPORT / "checkpoint_status.json",
        {
            "status": ("validated_partial" if unresolved else "validated")
            if validated
            else "integration_checkpoint",
            "database": str(DESTINATION if validated else WORKING),
            "parent": str(BASE),
            "typed_resources": len(indexed),
            "remaining_resources": len(unresolved),
            "resume": "PYTHONPATH=src .venv/bin/python -m madrid_rehab.session70 --validate",
            "report": "PYTHONPATH=src .venv/bin/python -m madrid_rehab.session70_reporting",
        },
    )
    return summary


def relationships(db):
    rows = []
    for name in (
        "territorial_link",
        "energy_location",
        "professional_link",
        "professional_location",
    ):
        for dataset in db.execute(
            "SELECT source_hash,file,unit,state,rows FROM s70_dataset WHERE family=?", (name,)
        ):
            sha, file, unit, state, count = dataset
            columns = pq.ParquetFile(WORK / file).schema_arrow.names
            values = Counter()
            identifiers = []
            if name == "territorial_link":
                fields = ["evento_id", "portal_id"]
                if "metodo" in columns:
                    fields.append("metodo")
                table = pq.read_table(WORK / file, columns=fields)
                records = table.to_pylist()
                values.update(r.get("metodo") or "unqualified crosswalk" for r in records)
                identifiers = ["evento_id", "portal_id"]
                unique = len({(r["evento_id"], r["portal_id"]) for r in records})
            else:
                unique = None
                values[state] = count
            rows.append(
                {
                    "sha256": sha,
                    "file": file,
                    "family": name,
                    "unit": unit,
                    "state": state,
                    "occurrences": count,
                    "unique_pairs_in_dataset": unique,
                    "verified_new_links": 0,
                    "method_counts": dict(values),
                    "join_keys": identifiers,
                }
            )
    for state, total in db.execute(
        "SELECT status,count(*) FROM s70_event_portal_evidence GROUP BY status"
    ):
        rows.append(
            {
                "sha256": "",
                "file": "s70_event_portal_evidence",
                "family": "territorial_link",
                "unit": "source event and matched portal identifier",
                "state": state,
                "occurrences": total,
                "unique_pairs_in_dataset": total,
                "verified_new_links": 0,
                "method_counts": {},
                "join_keys": ["event_id", "portal_id", "municipality_code"],
            }
        )
    csv_report("data_relationships.csv", rows)
    return rows


def gaps_after(summary):
    from madrid_rehab.gap_analysis.model import csv_rows
    from madrid_rehab.gap_analysis.workflow import attachment_config, csv_file, report

    research = csv_rows(ROOT / "config/gap_municipal_research_session68.csv")
    after = report(DESTINATION, REPORT, date(2026, 12, 12), attachment_config(None), research)
    before = json.loads((ROOT / "reports/session_69/gap_summary.json").read_bytes())
    gaps = []
    for family, metrics in after["professionals"].items():
        gaps.append(
            {
                "family": family,
                "unit": "identity",
                "gap": "without_any",
                "S69": before["professionals"][family]["without_any"],
                "S70": metrics["without_any"],
            }
        )
    for key in (
        "community_references_without_h",
        "documentary_acts_without_verified_ndp_in_compared_relations",
    ):
        gaps.append(
            {
                "family": "canonical",
                "unit": "reference",
                "gap": key,
                "S69": before[key],
                "S70": after[key],
            }
        )
    for row in after["semantic_sidecar_gaps"]:
        gaps.append(
            {
                "family": row["family"],
                "unit": "source occurrence",
                "gap": f"missing declared key ({row['state']})",
                "S69": None,
                "S70": row["occurrences_missing_declared_keys"],
            }
        )
    gaps.append(
        {
            "family": "archive",
            "unit": "source occurrence",
            "gap": "pending semantic representation",
            "S69": summary["structured_occurrences"] - summary["semantic_occurrences_S69"],
            "S70": summary["semantic_pending_occurrences"],
        }
    )
    csv_file(REPORT / "semantic_gap_comparison.csv", gaps)
    with (REPORT / "strategic_gap_rankings.csv").open(newline="") as stream:
        baseline_rank = [
            row | {"rank_scope": "S68 weighted categories"} for row in csv.DictReader(stream)
        ]
    archive_rank = []
    for gap in sorted(
        (g for g in gaps if g["unit"] == "source occurrence" and g["S70"]),
        key=lambda g: (-g["S70"], g["family"], g["gap"]),
    ):
        archive_rank.append(
            {
                "task_id": hashlib.sha256(f"{gap['family']}/{gap['gap']}".encode()).hexdigest(),
                "category": gap["family"],
                "territory": "Ámbito de la fuente",
                "affected": gap["S70"],
                "reason": gap["gap"],
                "source": "s70_dataset / remaining_semantic_gaps.csv",
                "recommendation": "Revisar el localizador y el contrato de la fuente.",
                "rank_scope": "S70 source occurrence count",
            }
        )
    csv_file(REPORT / "strategic_gap_rankings.csv", [*baseline_rank, *archive_rank])


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--gaps", action="store_true")
    mode.add_argument("--checkpoint", action="store_true")
    args = parser.parse_args()
    if (
        not args.checkpoint
        and not json.loads((REPORT / "integration_validation.json").read_bytes())["ok"]
    ):
        raise ValueError("Validate S70 before reporting")
    with closing(readonly(WORKING if args.checkpoint else DESTINATION)) as db:
        db.row_factory = sqlite3.Row
        summary = coverage(db, validated=not args.checkpoint)
        relationships(db)
    if args.gaps:
        gaps_after(summary)
    csv_report(
        "web_feature_matrix.csv",
        [
            dict(
                zip(
                    ("families", "feature", "user", "question", "join", "viability", "limits"),
                    row,
                    strict=True,
                )
            )
            for row in FEATURES
        ],
    )
    print(
        json.dumps(
            {key: value for key, value in summary.items() if key != "primary_states"},
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
