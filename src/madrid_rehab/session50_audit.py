"""Reproducible read-only S49-to-S50 data growth audit."""

import argparse
import hashlib
import json
import os
import sqlite3
from pathlib import Path

from . import session49_expansion

ROOT = Path("data/private/session_50")
BASE_DB = Path("data/private/session_49/master_08.sqlite")
MASTER_DB = ROOT / "master_01.sqlite"
BDNS_METRICS = ROOT / "bdns/metrics.json"
BDNS_CHECKPOINT = ROOT / "bdns/checkpoint.json"
AGENT_C_QUEUE = ROOT / "bdns/agent_c_queue.json"
AGENT_C = ROOT / "communities/agent_c_communities.json"
ADMIN_DATA = ROOT / "admins/agent_a_admins.json"
REHAB_DATA = ROOT / "rehabilitators/agent_b_rehabilitators.json"
OUTPUT = Path("reports/session_50/final_metrics.json")


def _sha(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _open(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True)


def _contacts(db: sqlite3.Connection, role: str) -> dict:
    row = db.execute(
        """SELECT count(*),
          sum(CASE WHEN phone IS NOT NULL AND phone != '' THEN 1 ELSE 0 END),
          sum(CASE WHEN email IS NOT NULL AND email != '' THEN 1 ELSE 0 END),
          sum(CASE WHEN website IS NOT NULL AND website != '' THEN 1 ELSE 0 END)
          FROM professional WHERE role=?""",
        (role,),
    ).fetchone()
    return dict(zip(("entities", "phone", "email", "website"), row, strict=True))


def _territory(db: sqlite3.Connection, role: str, kind: str) -> int:
    relation_type = f"professional_territory:{kind}"
    return db.execute(
        """SELECT count(DISTINCT r.to_id) FROM relation r
        JOIN professional p ON p.id=r.from_id
        WHERE p.role=? AND r.type=? AND r.to_id LIKE 'municipality:%'""",
        (role, relation_type),
    ).fetchone()[0]


def audit(output: Path = OUTPUT) -> dict:
    if output.exists():
        raise FileExistsError(f"Audit output already exists: {output}")
    inputs = (
        BASE_DB,
        MASTER_DB,
        BDNS_METRICS,
        BDNS_CHECKPOINT,
        AGENT_C_QUEUE,
        AGENT_C,
        ADMIN_DATA,
        REHAB_DATA,
    )
    for path in inputs:
        if not path.is_file():
            raise FileNotFoundError(path)
    baseline, current = _open(BASE_DB), _open(MASTER_DB)
    try:
        baseline_admins = _contacts(baseline, "administrator")
        current_admins = _contacts(current, "administrator")
        baseline_rehabs = _contacts(baseline, "contractor")
        current_rehabs = _contacts(current, "contractor")
        baseline_community = baseline.execute("SELECT count(*) FROM community").fetchone()[0]
        current_community = current.execute("SELECT count(*) FROM community").fetchone()[0]
        baseline_events = baseline.execute("SELECT count(*) FROM grant_event").fetchone()[0]
        current_events = current.execute("SELECT count(*) FROM grant_event").fetchone()[0]
        baseline_bdns = baseline.execute(
            "SELECT count(*) FROM grant_event WHERE id LIKE 'bdns:%'"
        ).fetchone()[0]
        current_bdns = current.execute(
            "SELECT count(*) FROM grant_event WHERE id LIKE 'bdns:%'"
        ).fetchone()[0]

        def property_counts(db: sqlite3.Connection) -> dict:
            return {
                "grants_with_documented_address": db.execute(
                    "SELECT count(DISTINCT from_id) FROM relation WHERE type='grant_property' AND to_id LIKE 'address:%'"
                ).fetchone()[0],
                "grants_with_confirmed_parcel": db.execute(
                    "SELECT count(DISTINCT from_id) FROM relation WHERE type='grant_property' AND quality='confirmed_parcel' AND to_id LIKE 'parcel:%'"
                ).fetchone()[0],
            }

        admin_rows = json.loads(ADMIN_DATA.read_text(encoding="utf-8"))["records"]
        rehab_rows = json.loads(REHAB_DATA.read_text(encoding="utf-8"))["companies"]
        c_queue = json.loads(AGENT_C_QUEUE.read_text(encoding="utf-8"))
        bdns_metrics = json.loads(BDNS_METRICS.read_text(encoding="utf-8"))
        cp = json.loads(BDNS_CHECKPOINT.read_text(encoding="utf-8"))
        _, ascensores_nifs, other_official_nifs = session49_expansion._source_nifs()
        official_nifs = ascensores_nifs | other_official_nifs
        verified_h_nifs = official_nifs | set(c_queue["new_nifs_vs_s49_master"])
        baseline_properties = property_counts(baseline)
        current_properties = property_counts(current)
        values = {
            "schema_version": 1,
            "session": 50,
            "checked_on": "2026-12-01",
            "baseline_s49": {
                "administrators": baseline_admins,
                "rehabilitators": baseline_rehabs,
                "community_rows": baseline_community,
                "verified_h_nif_identities": len(official_nifs),
                "bdns_completed_nifs": len(json.loads(Path("data/private/session_49/bdns/checkpoint.json").read_text(encoding="utf-8"))["completed"]),
                "bdns_canonical_concessions": baseline_bdns,
                "canonical_administrative_events": baseline_events,
                **baseline_properties,
                "administrator_office_municipalities": _territory(baseline, "administrator", "office"),
                "administrator_service_municipalities": _territory(baseline, "administrator", "declared_service"),
                "rehabilitator_office_municipalities": _territory(baseline, "contractor", "office"),
                "rehabilitator_service_municipalities": _territory(baseline, "contractor", "declared_service"),
            },
            "session50": {
                "administrators": current_admins,
                "rehabilitators": current_rehabs,
                "community_rows": current_community,
                "verified_h_nif_identities": len(verified_h_nifs),
                "bdns_completed_nifs_accumulated": len(cp["completed"]),
                "bdns_new_queries_vs_s49": bdns_metrics["new_nifs_completed"],
                "bdns_original_s49_pending_completed": bdns_metrics["original_s49_pending_nifs_completed"],
                "bdns_agent_c_new_nifs_completed": bdns_metrics["agent_c_nifs_completed"],
                "bdns_agent_c_zero_result_nifs": len(bdns_metrics["agent_c_zero_result_nifs"]),
                "bdns_all_new_response_unique_concession_ids": bdns_metrics["new_unique_grants"],
                "bdns_response_ids_already_in_s49": bdns_metrics["new_unique_grants"] - (current_bdns - baseline_bdns),
                "bdns_canonical_concessions": current_bdns,
                "bdns_net_canonical_concession_growth": current_bdns - baseline_bdns,
                "canonical_administrative_events": current_events,
                "net_canonical_event_growth": current_events - baseline_events,
                "official_cam_2021_source_award_rows": current.execute("SELECT count(*) FROM session50_source_award").fetchone()[0],
                "new_community_h_nifs_from_cam_2021": c_queue["new_nifs_vs_s49_master_count"],
                "admin_establishment_candidates_reviewed": len(admin_rows),
                "admin_establishment_candidates_still_unverified": current.execute("SELECT count(*) FROM session50_admin_candidate_assessment WHERE assessment_status LIKE 'candidate_%'").fetchone()[0],
                "rehabilitator_candidate_rows": len(rehab_rows),
                "rehabilitator_candidates_promoted": 0,
                **current_properties,
                "administrator_office_municipalities": _territory(current, "administrator", "office"),
                "administrator_service_municipalities": _territory(current, "administrator", "declared_service"),
                "rehabilitator_office_municipalities": _territory(current, "contractor", "office"),
                "rehabilitator_service_municipalities": _territory(current, "contractor", "declared_service"),
            },
            "growth": {
                "administrators": current_admins["entities"] - baseline_admins["entities"],
                "rehabilitators": current_rehabs["entities"] - baseline_rehabs["entities"],
                "verified_h_nif_identities": len(verified_h_nifs) - len(official_nifs),
                "community_table_rows": current_community - baseline_community,
                "bdns_canonical_concessions": current_bdns - baseline_bdns,
                "canonical_administrative_events": current_events - baseline_events,
                "grants_with_confirmed_parcel": current_properties["grants_with_confirmed_parcel"] - baseline_properties["grants_with_confirmed_parcel"],
            },
            "bdns_source_status": {
                "complete": bdns_metrics["status"] == "complete",
                "api_anomalies_or_duplicate_collisions": bdns_metrics["all_duplicate_id_collisions"],
                "failures": len(cp.get("failures", {})),
                "direct_location_fields_on_new_responses": bdns_metrics["new_grants_with_direct_bdns_location_fields"],
                "exact_geographic_crosswalk_candidates": bdns_metrics["exact_crosswalk_candidates"],
                "agent_c_already_queried_before_agent_c": c_queue["already_queried_before_agent_c"],
            },
            "quality": {
                "sqlite_quick_check": current.execute("PRAGMA quick_check").fetchone()[0],
                "foreign_key_violations": len(current.execute("PRAGMA foreign_key_check").fetchall()),
                "baseline_sha256": _sha(BASE_DB),
                "master_sha256": _sha(MASTER_DB),
            },
            "input_hashes": {str(path): _sha(path) for path in inputs},
            "interpretation": [
                "BDNS raw response unique IDs are reported separately from the net canonical growth; IDs already canonical in S49 do not count as new.",
                "CAM 2021 beneficiary rows are stored as source-award observations; they are not automatically represented as BDNS concessions or payments.",
                "A documented address is not a confirmed parcel. S50 created no new parcel links.",
            ],
        }
        if values["quality"]["sqlite_quick_check"] != "ok" or values["quality"]["foreign_key_violations"]:
            raise ValueError("S50 read-only audit found SQLite integrity errors")
    finally:
        baseline.close()
        current.close()
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    output.write_text(json.dumps(values, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.chmod(output, 0o600)
    return values


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    print(json.dumps(audit(args.output), ensure_ascii=False))


if __name__ == "__main__":
    main()
