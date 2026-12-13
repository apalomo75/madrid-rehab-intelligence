"""Generate the private resource balance and semantic totals after S69 validation."""

from __future__ import annotations

import csv
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing

from madrid_rehab.acquisition.archive import blob_path
from madrid_rehab.acquisition.readers import read
from madrid_rehab.session65_master import attach_readonly, save_json
from madrid_rehab.session65_raw import write_report
from madrid_rehab.session69 import BASE, OUT, ROOT, SESSION, STORE

ACTIVE_STATES = {
    "new_identity",
    "enriched",
    "documentary_integrated",
    "documentary_enriched",
    "territorial_evidence",
}


def by_historical_hash():
    result = Counter()
    path = ROOT / "reports/session_67/zip_row_reconciliation.csv"
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["original"]:
                result[row["sha256"]] += int(row["original"])
    return result


def reporting():
    master = SESSION / "master_session69.sqlite"
    validation = json.loads((OUT / "integration_validation.json").read_bytes())
    original = json.loads((SESSION / "manifest.json").read_bytes())
    existing = by_historical_hash()
    with closing(sqlite3.connect(master.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        attach_readonly(db, BASE, "baseline")
        raw = {r["route"]: r for r in db.execute("SELECT * FROM acq_resource")}
        by_resource = defaultdict(Counter)
        typed = defaultdict(Counter)
        for route, state, n in db.execute("""
             WITH first_resource AS (SELECT sha256,min(route) AS route FROM acq_resource GROUP BY sha256)
             SELECT r.route,CASE WHEN t.sha256 IS NOT NULL AND r.route=f.route THEN t.disposition
                                 WHEN t.sha256 IS NOT NULL THEN 'duplicate_resource_occurrence'
                                 ELSE o.state END,count(*)
             FROM acq_occurrence o JOIN acq_resource r ON r.id=o.resource_id
             LEFT JOIN first_resource f ON f.sha256=r.sha256
             LEFT JOIN s69_interpretation t ON t.sha256=r.sha256 AND t.dataset=o.dataset AND t.locator=o.locator
             WHERE o.state NOT IN ('object_pending','document')
             GROUP BY 1,2
        """):
            by_resource[route][state] = n
        historical = defaultdict(Counter)
        for sha, state, n in db.execute(
            "SELECT source_sha256,state,count(*) FROM s69_historical_ledger GROUP BY 1,2"
        ):
            historical[sha][state] = n
        for sha, state, n in db.execute(
            "SELECT sha256,disposition,count(*) FROM s69_interpretation GROUP BY 1,2"
        ):
            typed[sha][state] = n
        ledger = []
        totals = Counter()
        unknown = []
        for resource in original["resources"]:
            route = json.dumps(resource["route"], ensure_ascii=False, separators=(",", ":"))
            sha = resource["sha256"]
            fmt = resource["format"]
            count = None
            states = Counter()
            error = ""
            if row := raw.get(route):
                count = row["rows"]
                states = by_resource[route]
                error = row["error"] or ""
                name = resource["route"][-1].casefold()
                pending = states.get("category_pending", 0)
                if pending and any(
                    token in name
                    for token in (
                        "no_reimportar",
                        "no_importar",
                        "_vista_",
                        "_auditoria_",
                        "_resumen_",
                    )
                ):
                    states["alternative_or_control"] = states.pop("category_pending")
                elif pending and any(
                    token in name
                    for token in ("solo_revision", "pendientes_no_publicar", "revision_privada")
                ):
                    states["reference_review"] = states.pop("category_pending")
            elif sha in existing:
                count = existing[sha]
                states["historical_exact_resource"] = count
            elif sha in historical:
                states = historical[sha]
                count = sum(states.values())
            elif (
                fmt in {"csv", "tsv", "json", "jsonl", "geojson", "parquet", "xlsx", "sqlite"}
                and sha
            ):
                try:
                    count = sum(
                        state not in {"object_pending", "document"}
                        for _, _, _, state in read(blob_path(STORE, sha), fmt)
                    )
                    states["historical_original_not_mapped"] = count
                except (ValueError, OSError, sqlite3.Error, TypeError) as exc:
                    unknown.append(route)
                    error = str(exc)
            if count is not None and count != sum(states.values()):
                raise ValueError(f"Unbalanced source rows: {route}")
            totals.update(states)
            semantic = sum(states[state] for state in ACTIVE_STATES)
            ledger.append(
                (
                    route,
                    sha,
                    fmt,
                    count,
                    semantic,
                    json.dumps(states, ensure_ascii=False, sort_keys=True),
                    error,
                )
            )
        fields = [
            "route",
            "sha256",
            "format",
            "structured_rows",
            "semantic_occurrences",
            "primary_states",
            "read_error",
        ]
        write_report(OUT / "row_reconciliation.csv", fields, ledger)
        write_report(
            OUT / "pending_resources.csv",
            fields,
            (
                r
                for r in ledger
                if r[6]
                or any(
                    key in json.loads(r[5])
                    for key in (
                        "category_pending",
                        "identity_review",
                        "reference_review",
                        "documentary_pending",
                        "documentary_review",
                        "schema_review",
                        "territorial_review",
                        "historical_original_row_pending_comparison",
                        "historical_original_not_mapped",
                        "read_error",
                    )
                )
            ),
        )
        category_rows = [
            dict(r)
            for r in db.execute("""SELECT kind,status,count(*) AS records
            FROM s66_record r JOIN s66_source s ON s.source_id=r.first_source_id
            WHERE s.batch='acquisition_documentary' GROUP BY 1,2 ORDER BY 1,2""")
        ]
        locations = dict(db.execute("SELECT identity_match,count(*) FROM s69_location GROUP BY 1"))
        publications = {
            r["category"]: r["identities"]
            for r in db.execute(
                """
            SELECT i.category,count(DISTINCT i.target) AS identities
            FROM s69_interpretation i JOIN baseline.commercial_entity e ON e.entity_id=i.target
            WHERE i.disposition='enriched' GROUP BY i.category
        """
            )
        }
        write_report(
            OUT / "new_data_categories.csv",
            ["family", "status", "records"],
            ((r["kind"], r["status"], r["records"]) for r in category_rows),
        )
        metrics = json.loads((OUT / "before_after_metrics.json").read_bytes())
        metrics.update(
            {
                "supplemental_categories": category_rows,
                "territorial_identity_matches": locations,
                "existing_s66_professional_identities_enriched": publications,
            }
        )
        save_json(OUT / "before_after_metrics.json", metrics)
        denominator = sum(totals.values())
        semantic = sum(totals[k] for k in ACTIVE_STATES)
        validation.update(
            {
                "structured_rows_counted": denominator,
                "structured_state_counts": dict(totals),
                "semantic_occurrences": semantic,
                "semantic_share_of_counted_rows": semantic / denominator if denominator else None,
                "unread_resources_in_historical_census": unknown,
                "original_members_preserved": sum(bool(r["sha256"]) for r in original["resources"]),
            }
        )
        save_json(OUT / "integration_validation.json", validation)


if __name__ == "__main__":
    reporting()
