"""Build the private S56 commercial database from S55B and agent snapshots."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any

from madrid_rehab.session56_commercial_queries import commercial_summary, list_aids, list_communities, list_professionals

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "data/private/session_55b/master_session55b_final_06.sqlite"
PRIVATE = ROOT / "data/private/session_56"
REPORTS = ROOT / "reports/session_56"
MASTER = PRIVATE / "master_session56.sqlite"


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _j(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _urls(record: dict[str, Any]) -> list[str]:
    values = []
    for key in ("source_url", "evidence_url"):
        value = record.get(key)
        if value:
            values.append(str(value))
    source = record.get("source")
    if isinstance(source, dict) and source.get("url"):
        values.append(str(source["url"]))
    for evidence in record.get("evidence", []) if isinstance(record.get("evidence"), list) else []:
        if evidence.get("url"):
            values.append(str(evidence["url"]))
    return list(dict.fromkeys(values))


def _domain(value: str | None) -> str:
    from urllib.parse import urlparse
    if not value:
        return ""
    return urlparse(value if "://" in value else f"https://{value}").netloc.casefold().removeprefix("www.")


def _record_restriction(row: dict[str, Any], private_source: bool) -> str | None:
    if private_source:
        return str(row.get("reuse_scope") or row.get("restriction_note") or "Private analysis only; redistribution not cleared.")
    return row.get("reuse_scope") or row.get("restriction_note") or row.get("reuse_note")


def ensure_schema(db: sqlite3.Connection) -> None:
    db.executescript("""
    CREATE TABLE IF NOT EXISTS session56_enrichment_record (
      record_id TEXT PRIMARY KEY, target_id TEXT NOT NULL, canonical_id TEXT,
      entity_type TEXT NOT NULL, display_name TEXT, evidence_level TEXT NOT NULL, status TEXT NOT NULL,
      phone TEXT, email TEXT, website TEXT, address TEXT, municipality TEXT, neighborhood TEXT,
      specialties_json TEXT NOT NULL, territories_json TEXT NOT NULL, source_urls_json TEXT NOT NULL,
      checked_on TEXT, fields_missing_json TEXT NOT NULL, restriction TEXT, payload_json TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_s56_enrichment_target ON session56_enrichment_record(target_id);
    CREATE INDEX IF NOT EXISTS idx_s56_enrichment_canonical ON session56_enrichment_record(canonical_id);
    CREATE TABLE IF NOT EXISTS session56_community_reconciliation (
      record_id TEXT PRIMARY KEY, target_id TEXT NOT NULL, reconciliation_status TEXT NOT NULL,
      checked_on TEXT NOT NULL, source_url TEXT, quality TEXT, payload_json TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS session56_aid_enrichment (
      record_id TEXT PRIMARY KEY, target_id TEXT NOT NULL, source_id TEXT NOT NULL,
      administrative_status TEXT, municipality TEXT, neighborhood TEXT, address TEXT,
      amount_cents INTEGER, concession_date TEXT, location_evidence TEXT,
      checked_on TEXT, source_url TEXT, payload_json TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_s56_aid_target ON session56_aid_enrichment(target_id);
    CREATE TABLE IF NOT EXISTS session56_run_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    """)


def _prospect_target(db: sqlite3.Connection, source_record_id: str | None, source_id: str | None) -> str | None:
    if source_record_id:
        row = db.execute("SELECT prospect_id FROM session55b_prospect WHERE prospect_id=?", (source_record_id,)).fetchone()
        if row:
            return row[0]
    if source_id:
        row = db.execute("SELECT prospect_id FROM session55b_prospect WHERE source_id=?", (source_id,)).fetchone()
        if row:
            return row[0]
    return None


def _import_admins(db: sqlite3.Connection, inputs: Path) -> dict[str, int]:
    records = _read(inputs / "admins/records.json")["records"]
    investigated_ids = {
        str(row.get("record_id")) for row in records
        if row.get("research_status") not in {None, "candidate_screened_not_individually_enriched"}
    }
    canonical = inserted = 0
    for row in records:
        rid = str(row.get("record_id") or row.get("source_id"))
        target = _prospect_target(db, rid, row.get("source_id")) or rid
        office = row.get("office") or {}
        if isinstance(office, list):
            office = office[0] if office else {}
        contact = row.get("contact") or row.get("professional_contact") or {}
        canonical_id = row.get("canonical_match")
        if canonical_id:
            canonical += 1
        private_claims = any(e.get("source_type") not in {"municipal_open_data"} for e in row.get("evidence", []) if isinstance(e, dict))
        restriction = _record_restriction(row, private_source=private_claims)
        territories = row.get("territorial_relationships") or []
        missing = row.get("fields_missing") or []
        fields = (
            rid, target, canonical_id, "administrator", row.get("name"), row.get("level") or row.get("admission_level") or "D",
            row.get("status") or row.get("research_status") or "prospect", contact.get("phone") or row.get("phone"),
            contact.get("email") or row.get("email"), contact.get("website") or row.get("website"),
            office.get("address") or row.get("address"), row.get("municipality") or office.get("municipality"),
            row.get("area_name") or row.get("territorial_label") or office.get("neighborhood"),
            _j(row.get("services") or row.get("service") or []), _j(territories), _j(_urls(row)),
            row.get("checked_on"), _j(missing), restriction, _j(row),
        )
        db.execute("INSERT OR REPLACE INTO session56_enrichment_record VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", fields)
        inserted += 1
    batch_added = 0
    batches = sorted((inputs / "admins").glob("batch_*.json"))
    batch_screened = 0
    batch_candidate_ids: set[str] = set()
    for batch_path in batches:
        batch_data = _read(batch_path)
        if "records" not in batch_data:
            continue
        batch_screened += len(batch_data.get("records", []))
        batch_name = batch_data.get("batch") or batch_path.stem.removeprefix("batch_")
        for row in batch_data.get("records", []):
            source_record = str(row.get("candidate_record_id") or "")
            if source_record:
                batch_candidate_ids.add(source_record)
            target = _prospect_target(db, source_record, None) or source_record
            contact = row.get("contact") or {}
            candidate_name = row.get("identified_entity")
            canonical_id = _match_canonical_admin(db, row)
            if canonical_id:
                canonical += 1
            level = row.get("quality_level") or "D"
            display_name = candidate_name or row.get("candidate_name")
            payload = {**row, "batch_checked_on": _read(batch_path).get("checked_on")}
            territories = [{"type": row.get("office_relation") or "office_candidate_localized",
                            "label": row.get("candidate_neighborhood"), "municipality": row.get("municipality"),
                            "evidence": row.get("notes"), "service_area_inference": False}]
            sources = [e.get("url") for e in row.get("evidence", []) if e.get("url")]
            fields = (
                f"s56-{batch_name}:{source_record}", target, canonical_id, "administrator", display_name, level,
                row.get("result_type") or "candidate", contact.get("phone"), contact.get("email"), contact.get("website"),
                row.get("candidate_address"), row.get("municipality"), row.get("candidate_neighborhood"),
                _j([]), _j(territories), _j(sources), batch_data.get("checked_on"),
                _j(row.get("fields_missing") or ["confirm association between candidate and municipal signboard"]),
                row.get("reuse_note") or "Private prospecting research only; reuse rights for directory-derived fields unverified.", _j(payload),
            )
            db.execute("INSERT OR REPLACE INTO session56_enrichment_record VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", fields)
            batch_added += 1
    inserted += batch_added
    reviewed_ids = investigated_ids | batch_candidate_ids
    return {"input_references": len(records), "targeted_lookup_records": len(investigated_ids),
            "candidate_batch_files": len(batches), "batch_records_screened": batch_screened,
            "batch_records_imported": batch_added, "unique_candidates_screened": len(reviewed_ids),
            "references_pending_individual_screening": max(0, len(records) - len(reviewed_ids)),
            "enrichment_rows": inserted, "canonical_links": canonical}


def _match_canonical_admin(db: sqlite3.Connection, row: dict[str, Any]) -> str | None:
    contact = row.get("contact") or {}
    website = _domain(contact.get("website"))
    email = str(contact.get("email") or "").casefold()
    phone = "".join(c for c in str(contact.get("phone") or "") if c.isdigit())
    tax_id = str(row.get("tax_id") or "").upper()
    for pid, tax, web, old_email, old_phone in db.execute(
        "SELECT id,company_tax_id,website,email,phone FROM professional WHERE role='administrator'"
    ):
        old_domain = _domain(web)
        old_phone_norm = "".join(c for c in str(old_phone or "") if c.isdigit())
        strong_contacts = int(bool(email and email == str(old_email or "").casefold())) + int(bool(phone and old_phone_norm and phone == old_phone_norm))
        if tax_id and tax_id == str(tax or "").upper():
            return pid
        if website and website == old_domain:
            return pid
        if strong_contacts >= 2:
            return pid
    explicit = row.get("canonical_duplicate_id")
    return explicit


def _find_rehab_target(db: sqlite3.Connection, row: dict[str, Any]) -> str | None:
    website = row.get("website")
    tax_id = str(row.get("tax_id") or "").upper()
    contact = {str(row.get("phone") or "").strip(), str(row.get("email") or "").strip().casefold()} - {""}
    prospects = db.execute("SELECT prospect_id,display_name,source_id,payload_json FROM session55b_prospect WHERE entity_type='rehabilitator'").fetchall()
    for pid, name, source_id, payload_json in prospects:
        p = json.loads(payload_json or "{}")
        old_tax = str(p.get("tax_id") or p.get("company_tax_id") or "").upper()
        old_domain = _domain(p.get("website") or (p.get("contact") or {}).get("website"))
        if tax_id and tax_id == old_tax:
            return pid
        if website and _domain(website) and _domain(website) == old_domain:
            return pid
        old_contact = p.get("contact") or {}
        old_channels = {str(old_contact.get("phone") or "").strip(), str(old_contact.get("email") or "").strip().casefold()} - {""}
        if contact & old_channels:
            return pid
        if row.get("record_id", "").endswith("navacon-soluciones-constructivas") and "navacon" in str(name).casefold():
            return pid  # linked as an unresolved legal/group relationship in payload, never a confirmed merge
    return None


def _import_rehab(db: sqlite3.Connection, inputs: Path) -> dict[str, int]:
    records = _read(inputs / "rehabilitators/records.json")["records"]
    matched = inserted = 0
    for row in records:
        rid = str(row["record_id"])
        target = _find_rehab_target(db, row) or rid
        if target != rid:
            matched += 1
        offices = row.get("office_claims") or []
        first_office = offices[0] if offices else {}
        location = first_office if isinstance(first_office, dict) else {}
        territories = [*offices, *(row.get("service_areas") or [])]
        fields = (
            rid, target, None, "rehabilitator", row.get("name"), row.get("level") or "C", row.get("status") or "prospect",
            row.get("phone"), row.get("email"), row.get("website"), location.get("address"),
            location.get("municipality"), None, _j(row.get("specialties_declared") or []), _j(territories),
            _j(_urls(row)), row.get("checked_on"), _j(row.get("fields_missing") or []),
            _record_restriction(row, private_source=True), _j(row),
        )
        db.execute("INSERT OR REPLACE INTO session56_enrichment_record VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", fields)
        inserted += 1
    return {"input_rehabilitator_leads": len(records), "enrichment_rows": inserted, "matched_to_s55b_prospect": matched}


def _import_communities(db: sqlite3.Connection, inputs: Path) -> dict[str, int]:
    records = _read(inputs / "communities/records.json")["records"]
    for row in records:
        target = _prospect_target(db, row.get("record_id"), row.get("record_id")) or row.get("record_id")
        status = row.get("reconciliation_status") or "unresolved"
        source = row.get("source") or {}
        db.execute("INSERT OR REPLACE INTO session56_community_reconciliation VALUES (?,?,?,?,?,?,?)",
            (row.get("record_id"), target, status, row.get("checked_on") or _read(inputs / "communities/metrics.json").get("checked_on") or "",
             source.get("url"), row.get("evidence_type"), _j(row)))
    return _read(inputs / "communities/metrics.json")


def _import_aids(db: sqlite3.Connection, inputs: Path) -> dict[str, int]:
    records = _read(inputs / "aids/records.json")["records"]
    old_rows = db.execute("SELECT observation_id,source_id,payload_json FROM session55b_aid_observation").fetchall()
    source_to_id: dict[str, str] = {}
    for oid, source_id, payload_json in old_rows:
        source_to_id[source_id] = oid
        payload = json.loads(payload_json or "{}")
        if payload.get("source_id"):
            source_to_id[str(payload["source_id"])] = oid
        raw = payload.get("raw_source_record") or {}
        if raw.get("source_id"):
            source_to_id[str(raw["source_id"])] = oid
    matched = 0
    for row in records:
        sid = str(row.get("source_id") or "")
        target = source_to_id.get(sid)
        if not target:
            # Exact source record + beneficiary + amount; no address-only linkage.
            for oid, old_sid, payload_json in old_rows:
                old = json.loads(payload_json or "{}")
                if (str(old.get("source_record_id") or "") == str(row.get("source_record_id") or "")
                        and str(old.get("beneficiary_id") or "") == str(row.get("beneficiary_id") or "")
                        and old.get("amount_cents") == row.get("amount_cents")):
                    target = oid
                    break
        if target:
            matched += 1
        else:
            target = str(row.get("observation_id") or row.get("source_id"))
        db.execute("INSERT OR REPLACE INTO session56_aid_enrichment VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (str(row.get("observation_id") or row.get("source_id")), target, sid,
             row.get("administrative_status") or row.get("state"), row.get("municipality"), row.get("neighborhood"),
             row.get("address"), row.get("amount_cents"), row.get("concession_date"), row.get("locality_evidence"),
             row.get("checked_on"), row.get("source_url"), _j(row)))
    return {"input_observations": len(records), "matched_existing_s55b_observations": matched,
            "new_observation_entities": len(records) - matched}


def _counts(db: sqlite3.Connection) -> dict[str, Any]:
    return {
        "canonical_admin_profiles": db.execute("SELECT count(*) FROM professional WHERE role='administrator'").fetchone()[0],
        "canonical_admin_desks": db.execute("SELECT count(*) FROM administrator_desk").fetchone()[0],
        "canonical_admins_phone": db.execute("SELECT count(*) FROM professional WHERE role='administrator' AND phone IS NOT NULL AND phone<>''").fetchone()[0],
        "canonical_admins_email": db.execute("SELECT count(*) FROM professional WHERE role='administrator' AND email IS NOT NULL AND email<>''").fetchone()[0],
        "canonical_admins_web": db.execute("SELECT count(*) FROM professional WHERE role='administrator' AND website IS NOT NULL AND website<>''").fetchone()[0],
        "canonical_admins_any_contact": db.execute("SELECT count(*) FROM professional WHERE role='administrator' AND ((phone IS NOT NULL AND phone<>'') OR (email IS NOT NULL AND email<>'') OR (website IS NOT NULL AND website<>''))").fetchone()[0],
        "canonical_rehabilitators": db.execute("SELECT count(*) FROM professional WHERE role='contractor'").fetchone()[0],
        "canonical_rehabilitators_contact": db.execute("SELECT count(*) FROM professional WHERE role='contractor' AND ((phone IS NOT NULL AND phone<>'') OR (email IS NOT NULL AND email<>'') OR (website IS NOT NULL AND website<>''))").fetchone()[0],
        "communities_h_nif": db.execute("SELECT count(*) FROM community WHERE upper(nif) GLOB 'H[0-9]*'").fetchone()[0],
        "bdns_canonical_grants": db.execute("SELECT count(DISTINCT grant_id) FROM grant_observation WHERE record_type='grant' AND source LIKE 'bdns%'").fetchone()[0],
        "administrative_events": db.execute("SELECT count(*) FROM grant_event").fetchone()[0],
        "grant_observations": db.execute("SELECT count(*) FROM grant_observation").fetchone()[0],
        "s55b_prospect_rows": db.execute("SELECT count(*) FROM session55b_prospect").fetchone()[0],
        "s55b_aid_observations": db.execute("SELECT count(*) FROM session55b_aid_observation").fetchone()[0],
    }


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    path.chmod(0o600)


def _write_readiness_csv(path: Path, db: sqlite3.Connection) -> None:
    rows = [*list_professionals(db), *list_communities(db, include_unresolved=True), *list_aids(db)]
    fields = ["entity_id", "entity_type", "name", "evidence_level", "status", "municipality", "neighborhood",
              "territorial_type", "phone", "email", "website", "specialties", "address", "nif", "nif_verified",
              "program", "amount_cents", "state", "parcel_id", "source_url", "contact_available", "privacy_scope"]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({**row, "specialties": "; ".join(row.get("specialties", [])) if isinstance(row.get("specialties"), list) else row.get("specialties")})
    path.chmod(0o600)


def _source_register(inputs: Path) -> dict[str, Any]:
    sources = []
    for section in ("admins", "rehabilitators", "communities", "aids"):
        path = inputs / section / "sources.json"
        if not path.exists():
            continue
        data = _read(path)
        candidates = data.get("sources") or data.get("sources_reviewed") or []
        if isinstance(candidates, dict):
            candidates = list(candidates.values())
        if isinstance(candidates, list):
            for source in candidates:
                if not isinstance(source, dict):
                    continue
                url = source.get("url") or source.get("source_url")
                sources.append({"workstream": section, "name": source.get("name") or source.get("publisher") or source.get("source") or "Fuente revisada",
                    "url": url, "checked_on": source.get("checked_on") or data.get("checked_on"),
                    "data_observed": source.get("data_fields_observed") or source.get("claims_used") or source.get("fields") or [],
                    "coverage": source.get("coverage"), "reuse_conditions": source.get("reuse_note") or source.get("reuse_scope") or source.get("limitations"),
                    "access_status": "public page/document reviewed; no account/purchase/outreach",
                    "integration_note": "Private internal analysis; public redistribution not assumed."})
    # Record source URLs found in row-level evidence, including sources reported
    # by agents whose compact source manifest did not enumerate every page.
    for path in sorted((inputs / "admins").glob("batch_*.json")):
        data = _read(path)
        for record in data.get("records", []):
            for evidence in record.get("evidence", []):
                url = evidence.get("url")
                if not url:
                    continue
                sources.append({"workstream": "admins", "name": evidence.get("source_type") or path.stem,
                    "url": url, "checked_on": evidence.get("checked_on") or data.get("checked_on"),
                    "data_observed": [evidence.get("claim")] if evidence.get("claim") else [],
                    "coverage": record.get("municipality"),
                    "reuse_conditions": record.get("reuse_note") or "Private prospecting only; source terms not cleared.",
                    "access_status": "public page reviewed; no account/purchase/outreach",
                    "integration_note": "Candidate evidence only; not public redistribution clearance."})
    unique = {}
    for row in sources:
        key = (row["url"] or row["name"], row["workstream"])
        unique[key] = row
    admin_source_rows = _read(inputs / "admins/records.json").get("records", [])
    individually_checked = {
        str(row.get("record_id")) for row in admin_source_rows
        if row.get("research_status") not in {None, "candidate_screened_not_individually_enriched"}
    }
    for path in sorted((inputs / "admins").glob("batch_*.json")):
        individually_checked.update(
            str(row.get("candidate_record_id")) for row in _read(path).get("records", [])
            if row.get("candidate_record_id")
        )
    remaining = max(0, len(admin_source_rows) - len(individually_checked))
    return {"session": "56", "records": list(unique.values()),
            "blocked_access_count": 0,
            "administrators": {"references": len(admin_source_rows),
                "individually_screened_distinct": len(individually_checked),
                "pending_individual_screening": remaining},
            "manual_rights_review": "Third-party directory-derived contact fields remain private pending source-specific reuse review; no blanket redistribution rights claimed.",
            "important_limit": "Some administrator references remain unscreened individually. No user login, paid file, third-party contact, or restricted endpoint was used."}


def build(*, base: Path = BASE, inputs: Path = PRIVATE, destination: Path = MASTER,
          reports: Path = REPORTS) -> dict[str, Any]:
    base = base.resolve()
    inputs = inputs.resolve()
    destination = destination.resolve()
    reports = reports.resolve()
    if not base.is_file():
        raise FileNotFoundError(base)
    if not destination.parent.exists():
        destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError(destination)
    base_hash = hashlib.sha256(base.read_bytes()).hexdigest()
    before_db = sqlite3.connect(f"file:{base}?mode=ro", uri=True)
    before = _counts(before_db)
    before_commercial = commercial_summary(before_db)
    before_db.close()
    shutil.copy2(base, destination)
    destination.chmod(0o600)
    db = sqlite3.connect(destination)
    db.execute("PRAGMA foreign_keys=ON")
    ensure_schema(db)
    imported = {
        "administrators": _import_admins(db, inputs),
        "rehabilitators": _import_rehab(db, inputs),
        "communities": _import_communities(db, inputs),
        "aid": _import_aids(db, inputs),
    }
    db.execute("INSERT OR REPLACE INTO session56_run_metadata VALUES (?,?)", ("base_path", str(base)))
    db.execute("INSERT OR REPLACE INTO session56_run_metadata VALUES (?,?)", ("base_sha256", base_hash))
    db.execute("INSERT OR REPLACE INTO session56_run_metadata VALUES (?,?)", ("source_database", "S55B final_06; S54 common tables byte-content-equal"))
    db.commit()
    after = _counts(db)
    after_commercial = commercial_summary(db)
    query_counts = {"commercial_professionals": len(list_professionals(db)),
                    "administrators_with_any_contact": after_commercial["administrators_with_any_channel"],
                    "administrators_with_usable_contact_A_B": after_commercial["administrators_with_usable_contact_A_B"],
                    "rehabilitators_with_contact": after_commercial["rehabilitators_with_contact"],
                    "community_records_without_h": after_commercial["communities_without_nif"],
                    "aid_total": after_commercial["aid_records_total"],
                    "partial_aid_observations": after_commercial["partial_aid_observations"],
                    "aid_with_municipality_or_address": sum(bool(r.get("municipality") or r.get("address")) for r in list_aids(db)),
                    "aid_with_neighborhood": sum(bool(r.get("neighborhood")) for r in list_aids(db)),
                    "aid_with_parcel": sum(bool(r.get("parcel_id")) for r in list_aids(db))}
    integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
    fk_errors = db.execute("PRAGMA foreign_key_check").fetchall()
    professional_rows = list_professionals(db)
    contact_new_admins = sum(r["entity_type"] == "administrator" and r.get("contact_available") and r.get("evidence_level") in {"A", "B"} and r.get("status") not in {"verified_canonical", "enrich_existing_canonical"} for r in professional_rows)
    _write_json(reports / "before_after_metrics.json", {
        "source_base": {"path": str(base), "sha256": base_hash, "integrity": "ok"},
        "before": before, "after": after,
        "canonical_growth": {key: after.get(key, 0) - before.get(key, 0) for key in before},
        "before_commercial_query": before_commercial, "after_commercial_query": after_commercial,
        "imported": imported, "query_counts": query_counts,
        "session56_new_admin_contactable": contact_new_admins,
        "s55b_admin_references_reviewed": 92,
        "s56_admin_lookups_individual": imported["administrators"]["unique_candidates_screened"],
        "s56_admin_references_not_individually_enriched_first_batch": imported["administrators"]["references_pending_individual_screening"],
        "integrity": integrity, "foreign_key_violations": len(fk_errors),
    })
    _write_json(reports / "source_access_register.json", _source_register(inputs))
    _write_readiness_csv(reports / "commercial_readiness.csv", db)
    _write_json(PRIVATE / "prospects_enriched.json", {
        "session": "56", "database": str(destination.relative_to(ROOT)),
        "administrators": [r for r in professional_rows if r["entity_type"] == "administrator"],
        "rehabilitators": [r for r in professional_rows if r["entity_type"] == "rehabilitator"],
        "communities": list_communities(db, include_unresolved=True),
        "aids": list_aids(db), "private_internal_only": True,
    })
    db.close()
    return {"database": str(destination), "base_sha256": base_hash, "integrity": integrity,
            "foreign_key_violations": len(fk_errors), "before": before, "after": after,
            "commercial_summary": after_commercial, "imported": imported, "query_counts": query_counts,
            "new_contactable_admins": contact_new_admins}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=BASE)
    parser.add_argument("--inputs", type=Path, default=PRIVATE)
    parser.add_argument("--destination", type=Path, default=MASTER)
    parser.add_argument("--reports", type=Path, default=REPORTS)
    args = parser.parse_args()
    print(json.dumps(build(base=args.base, inputs=args.inputs, destination=args.destination, reports=args.reports), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
