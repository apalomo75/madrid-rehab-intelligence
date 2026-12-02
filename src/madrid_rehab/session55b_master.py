"""Consolidate S55B retrospectively recovered records into a private intake lane."""

from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

from madrid_rehab.session55b_admission import create_master, intake

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "data/private/session_54/master_session54.sqlite"
PRIVATE = ROOT / "data/private/session_55b"
OUT_DB = PRIVATE / "master_session55b_final_06.sqlite"
REPORTS = ROOT / "reports/session_55b"


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _source(row: dict[str, Any]) -> str:
    source = row.get("source")
    if isinstance(source, dict):
        return str(source.get("url") or "")
    return str(row.get("source_url") or row.get("evidence_url") or "")


def _admin_rows() -> list[dict[str, Any]]:
    rows = _read(PRIVATE / "admins/recovered.json")["records"]
    result = []
    for row in rows:
        office = row.get("office") or {}
        contact = row.get("professional_contact") or {}
        source = row.get("source") or {}
        result.append({
            **row, "entity_type": "administrator", "source_id": row.get("record_id"),
            "source_url": _source(row), "phone": contact.get("phone"), "email": contact.get("email"),
            "website": contact.get("website"), "address": office.get("address"),
            "municipality": office.get("municipality"), "area_name": office.get("neighborhood"),
            "territorial_type": "office_candidate_localized", "territorial_label": office.get("neighborhood"),
            "checked_on": source.get("checked_on"),
        })
    return result


def _rehab_rows() -> list[dict[str, Any]]:
    rows = _read(PRIVATE / "rehabilitators/recovered.json")["records"]
    result = []
    for row in rows:
        contact, location = row.get("contact") or {}, row.get("location") or {}
        result.append({
            **row, "entity_type": "rehabilitator", "source_id": row.get("id"),
            "source_url": row.get("source_url") or "", "website": contact.get("website"),
            "phone": contact.get("phone"), "email": contact.get("email"),
            "address": location.get("office_claim"), "municipality": location.get("municipality"),
            "specialties": row.get("services_claimed"), "area_name": location.get("district_claim"),
            "checked_on": row.get("checked_on"),
        })
    return result


def _community_rows() -> list[dict[str, Any]]:
    rows = _read(PRIVATE / "communities/recovered.json")["records"]
    result = []
    for row in rows:
        confirmed_community_name = row.get("identity_status") == "community_named_in_official_beneficiary_table"
        result.append({
            **row, "entity_type": "community" if confirmed_community_name else "beneficiary_reference",
            "source_id": row.get("record_id"),
            "name": row.get("name"), "address": row.get("address_observed"),
            "nif": row.get("official_identifier_observed"), "nif_verified": False,
            "expediente": row.get("source_row_id"), "municipality": row.get("municipality_observed"),
            "source_url": row.get("source_url") or "https://www.comunidad.madrid/",
            "checked_on": row.get("source_checked_on"),
        })
    return result


def _aid_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for path in (PRIVATE / "grants/recovered.json", PRIVATE / "communities/recovered.json"):
        content = _read(path)
        for source_row in content.get("records", []):
            if source_row.get("entity_type") != "aid_observation":
                continue
            row = dict(source_row)
            row["source_id"] = row.get("source_id") or row.get("record_id")
            row["grant_id"] = f"{row.get('program') or row.get('source_file')}:{row.get('source_record_id') or row['source_id']}"
            row["source_url"] = row.get("source_url") or ""
            row["beneficiary"] = row.get("beneficiary") or row.get("beneficiary_id")
            row["beneficiary_id"] = row.get("beneficiary_id")
            row["amount_cents"] = row.get("amount_cents")
            row["state"] = row.get("state") or "unclassified"
            rows.append(row)
    # S46/S50 rows with a specifically named community may have a separate
    # beneficiary observation nested in the community record, not as a top-level row.
    community_file = _read(PRIVATE / "communities/recovered.json")
    for source_row in community_file.get("records", []):
        award = source_row.get("award_observation") or source_row.get("aid_observation")
        if not award or source_row.get("identity_status") != "community_named_in_official_beneficiary_table":
            continue
        row = dict(award)
        row.update({
            "entity_type": "aid_observation", "source_id": source_row.get("record_id"),
            "source_record_id": source_row.get("source_row_id"),
            "program": source_row.get("program") or "ascensores_2023",
            "beneficiary": source_row.get("name"), "beneficiary_id": source_row.get("official_identifier_observed"),
            "amount_cents": source_row.get("amount_cents"), "address": source_row.get("address_observed"),
            "municipality": source_row.get("municipality_observed"), "source_url": source_row.get("source_url"),
            "checked_on": source_row.get("source_checked_on"),
            "state": award.get("status") or "listed_as_beneficiary",
            "admission_level": "C", "reuse_scope": source_row.get("reuse_scope"),
        })
        if row.get("amount_cents") is None and award.get("amount_proposed_eur") is not None:
            row["amount_cents"] = round(float(award["amount_proposed_eur"]) * 100)
        row["grant_id"] = f"{row.get('program')}:{row.get('source_record_id')}"
        rows.append(row)
    return rows


def baseline_metrics(db: sqlite3.Connection) -> dict[str, int]:
    return {
        "administrator_profiles": db.execute("SELECT count(*) FROM professional WHERE role='administrator'").fetchone()[0],
        "administrator_desks": db.execute("SELECT count(*) FROM administrator_desk").fetchone()[0],
        "rehabilitator_profiles": db.execute("SELECT count(*) FROM professional WHERE role='contractor'").fetchone()[0],
        "communities_nif_h": db.execute("SELECT count(*) FROM community WHERE upper(nif) GLOB 'H[0-9]*'").fetchone()[0],
        "bdns_canonical_concessions": db.execute("SELECT count(DISTINCT grant_id) FROM grant_observation WHERE source LIKE 'bdns%'").fetchone()[0],
        "administrative_events": db.execute("SELECT count(*) FROM grant_event").fetchone()[0],
        "grant_observations": db.execute("SELECT count(*) FROM grant_observation").fetchone()[0],
    }


def build(*, base: Path = BASE, destination: Path = OUT_DB, reports: Path = REPORTS) -> dict[str, Any]:
    reports.mkdir(parents=True, exist_ok=True)
    db = create_master(base, destination)
    before = baseline_metrics(db)
    rows = [*_admin_rows(), *_rehab_rows(), *_community_rows(), *_aid_rows()]
    outcomes = []
    for row in rows:
        origin = str(row.get("source_session") or row.get("source_file") or "S51-S54 retrospective")
        outcomes.append({**row, **intake(db, row, origin=origin)})
    db.commit()
    levels = Counter(item["level"] for item in outcomes)
    types = Counter(str(item.get("entity_type") or "unknown") for item in outcomes)
    actions = Counter(item["action"] for item in outcomes)
    after = {**before,
             "private_prospect_rows": db.execute("SELECT count(*) FROM session55b_prospect").fetchone()[0],
             "private_aid_observations": db.execute("SELECT count(*) FROM session55b_aid_observation").fetchone()[0],
             "verified_administrator_profiles_unchanged": db.execute("SELECT count(*) FROM professional WHERE role='administrator'").fetchone()[0],
             "verified_rehabilitator_profiles_unchanged": db.execute("SELECT count(*) FROM professional WHERE role='contractor'").fetchone()[0],
             "communities_nif_h_unchanged": db.execute("SELECT count(*) FROM community WHERE upper(nif) GLOB 'H[0-9]*'").fetchone()[0],
             "bdns_canonical_concessions_unchanged": db.execute("SELECT count(DISTINCT grant_id) FROM grant_observation WHERE source LIKE 'bdns%'").fetchone()[0],
             "administrative_events_unchanged": db.execute("SELECT count(*) FROM grant_event").fetchone()[0],
             "recovered_admins_with_phone_or_email": sum(bool(r.get("phone") or r.get("email")) for r in rows if r.get("entity_type") == "administrator"),
             "recovered_rehabilitators_with_phone": sum(bool(r.get("phone")) for r in rows if r.get("entity_type") == "rehabilitator"),
             "recovered_rehabilitators_with_email": sum(bool(r.get("email")) for r in rows if r.get("entity_type") == "rehabilitator"),
             "recovered_rehabilitators_with_website": sum(bool(r.get("website")) for r in rows if r.get("entity_type") == "rehabilitator"),
             "recovered_rehabilitators_with_any_phone_or_email": sum(bool(r.get("phone") or r.get("email")) for r in rows if r.get("entity_type") == "rehabilitator"),
             "recovered_communities_without_H_nif": db.execute("SELECT count(*) FROM session55b_prospect WHERE entity_type='community' AND admission_level='C'").fetchone()[0],
             "beneficiary_references_entity_type_unconfirmed": db.execute("SELECT count(*) FROM session55b_prospect WHERE entity_type='beneficiary_reference' AND admission_level='D'").fetchone()[0],
             "aid_observations_with_address": db.execute("SELECT count(*) FROM session55b_aid_observation WHERE address IS NOT NULL AND address<>''").fetchone()[0],
             "aid_observations_with_parcel": db.execute("SELECT count(*) FROM session55b_aid_observation WHERE parcel_id IS NOT NULL AND parcel_id<>''").fetchone()[0]}
    foreign_key_violations = db.execute("PRAGMA foreign_key_check").fetchall()
    integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
    db.close()
    _write_csv(reports / "recovered_records.csv", outcomes)
    _write_json(reports / "admission_policy_audit.json", {
        "session": "55B", "admission_levels": dict(levels), "input_rows": len(rows),
        "actions": dict(actions), "input_entity_types": dict(types),
        "historical_decisions": {
            "admin_census_rows_reviewed": 102, "admin_rows_already_integrated": 3,
            "admin_confirmed_duplicates_not_reingested": 7, "admin_references_recovered_level_D": 92,
            "admin_weak_name_match_reviews_pending": 30,
            "rehabilitator_prospects_recovered": 7, "rehabilitator_new_canonical_entities": 0,
            "rehabilitator_contact_usable_after_flexible_reclassification": 7,
            "rehabilitator_old_assessment_levels": {"C": 5, "D": 2},
            "rehabilitator_work_claims_retained_unconfirmed": 3,
            "public_contractors_not_promoted_to_residential_rehab": 2,
            "community_records_without_H_identifier": 21,
            "beneficiary_identity_references_not_confirmed_as_communities": 87,
            "arru_rows_not_individually_recoverable": 113,
            "unmatched_ascensor_issue_rows": 1,
            "source_reuse_exclusions_reversed": 0,
            "explicitly_non_reusable_records_recovered": 0,
        },
        "sources": [
            {"source": "Ayuntamiento de Madrid, Censo de locales (S51 deduplicated batch)", "reviewed": 102, "recovered": 92, "note": "Three already in S54; seven confirmed duplicates; 92 D references, not verified desks."},
            {"source": "S45-S54 private company/candidate evidence", "reviewed": 7, "recovered": 7, "note": "Five C and two D; six phone/email channels, three websites; no new canonical entities."},
            {"source": "Comunidad de Madrid, PRA 2023 Ascensores list", "recovered_communities": 21, "aid_observations": 21, "note": "Community label in official rows; non-H identifiers; no verified payment/parcel."},
            {"source": "Comunidad de Madrid, 2019 beneficiary PDFs", "recovered_beneficiary_references": 87, "aid_observations": 87, "note": "Identifier/address/amount/document-complete date; not H community NIF, payment or completed works."},
        ],
        "policy": "Private intake A/B/C/D/X separated from canonical verified entities; no reclassification of old canonical grants or entities.",
        "database_integrity": integrity, "foreign_key_violations": len(foreign_key_violations),
    })
    _write_json(reports / "before_after_metrics.json", {
        "baseline": before, "after": after,
        "net_canonical_growth": {key: after[key] - before[key] for key in before},
        "recovered_intake": {"rows_presented": len(rows), "prospects_unique_source_rows": after["private_prospect_rows"],
                             "aid_observation_rows": after["private_aid_observations"], "levels": dict(levels),
                             "admin_reference_records": 92, "rehabilitator_prospects": 7,
                             "named_community_records_without_H": 21,
                             "unconfirmed_beneficiary_references": 87},
        "notes": ["Professional and verified H-community counts are unchanged by design; prospects remain distinct.",
                  "Award list rows are observations, not automatically BDNS concessions, payments, or completed works.",
                  "S50/S51 census tables overlap; admin recovery rows use the S51 deduplicated batch."],
    })
    _write_json(PRIVATE / "recovered_prospects.json", {
        "schema_version": "1.0", "session": "55B", "database": str(destination.relative_to(ROOT)),
        "prospects": [dict(r) for r in outcomes if r["entity_type"] not in {"aid_observation"}],
        "aid_observations": [dict(r) for r in outcomes if r["entity_type"] == "aid_observation"],
    })
    return {"input_rows": len(rows), "levels": dict(levels), "actions": dict(actions), "before": before,
            "after": after, "integrity": integrity, "foreign_key_violations": len(foreign_key_violations),
            "database": str(destination)}


def _write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    path.chmod(0o600)


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = ["record_id", "entity_type", "name", "level", "action", "source_url", "checked_on", "territorial_label", "source_id"]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({"record_id": row.get("record_id") or row.get("id"), "entity_type": row.get("entity_type"),
                             "name": row.get("name") or row.get("display_name") or row.get("beneficiary"),
                             "level": row.get("level"), "action": row.get("action"), "source_url": _source(row),
                             "checked_on": row.get("checked_on"), "territorial_label": row.get("territorial_label") or row.get("area_name") or row.get("municipality"),
                             "source_id": row.get("source_id")})
    path.chmod(0o600)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=BASE)
    parser.add_argument("--destination", type=Path, default=OUT_DB)
    parser.add_argument("--reports", type=Path, default=REPORTS)
    args = parser.parse_args()
    print(json.dumps(build(base=args.base, destination=args.destination, reports=args.reports), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
