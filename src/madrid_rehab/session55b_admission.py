"""Flexible, private intake lane for incomplete but traceable session 55B records.

This module deliberately keeps prospect admission separate from canonical,
verified entities and from public products.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


def _stable(prefix: str, *parts: str) -> str:
    raw = "|".join(str(part or "").strip().casefold() for part in parts)
    return f"{prefix}:{hashlib.sha256(raw.encode()).hexdigest()[:24]}"


def _domain(url: str | None) -> str:
    if not url:
        return ""
    value = str(url).strip()
    return urlparse(value if "://" in value else f"https://{value}").netloc.casefold().removeprefix("www.")


def classify_record(row: dict[str, Any]) -> tuple[str, str]:
    """Return admission level and reason without conflating intake with verification."""
    kind = str(row.get("entity_type") or "").casefold()
    name = str(row.get("name") or row.get("display_name") or row.get("beneficiary") or "").strip()
    source = str(row.get("source_url") or row.get("evidence_url") or "").strip()
    if row.get("reuse_allowed") is False or row.get("reusable") is False:
        return "X", "source_reuse_prohibited"
    requested_level = str(row.get("admission_level") or "").upper()
    if requested_level in {"A", "B", "C", "D", "X"}:
        return requested_level, str(row.get("classification_reason") or "reviewed_level_preserved")
    if not source:
        return "X", "missing_traceable_source"
    if kind in {"administrator", "rehabilitator", "constructor", "agent_rehabilitator", "auxiliary_professional", "professional"}:
        if not name or len(name) < 3 or row.get("identity_indistinguishable"):
            return "D", "identity_needs_review"
        if row.get("duplicate_exact"):
            return "X", "exact_duplicate"
        if row.get("official_verified") or row.get("first_party_verified"):
            return "A", "first_party_or_official_evidence"
        if any(row.get(key) for key in ("phone", "email", "website", "web", "contact")):
            return "B", "identified_entity_with_professional_contact"
        if any(row.get(key) for key in ("office", "address", "municipality", "service_area", "area_name", "work", "project", "specialty", "specialties")):
            return "C", "identified_entity_with_relevant_activity_or_location"
        return "C", "identified_traceable_prospect_contact_pending"
    if kind in {"community", "community_prospect"}:
        if row.get("duplicate_exact"):
            return "X", "exact_duplicate"
        if row.get("nif_verified") and row.get("nif"):
            return "A", "community_identifier_documented"
        if name and (row.get("address") or row.get("expediente") or row.get("project")):
            return "C", "community_evidence_without_nif"
        if row.get("address") and (row.get("expediente") or row.get("official_verified")):
            return "C", "community_address_with_documentary_evidence"
        return "D", "community_reference_needs_identity_review"
    if kind in {"grant", "aid", "funding", "grant_observation", "aid_observation"}:
        if row.get("duplicate_exact"):
            return "X", "exact_duplicate"
        if row.get("state") in {"paid", "payment_verified"}:
            return "A", "payment_state_documented"
        if row.get("state") in {"awarded", "concession", "grant_awarded"}:
            return "A", "award_state_documented"
        if row.get("official_verified") or source:
            return "A" if row.get("official_verified") else "C", "official_program_or_aid_observation"
        return "D", "aid_reference_needs_source_review"
    return "D", "unsupported_entity_type_or_needs_review"


def ensure_schema(db: sqlite3.Connection) -> None:
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS session55b_prospect (
          prospect_id TEXT PRIMARY KEY, entity_type TEXT NOT NULL, display_name TEXT NOT NULL,
          admission_level TEXT NOT NULL CHECK(admission_level IN ('A','B','C','D','X')),
          status TEXT NOT NULL, canonical_id TEXT, source_id TEXT NOT NULL,
          source_url TEXT NOT NULL, checked_on TEXT, territorial_type TEXT,
          territorial_label TEXT, evidence_type TEXT, fields_missing_json TEXT NOT NULL,
          restriction TEXT, payload_json TEXT NOT NULL,
          UNIQUE(entity_type, source_id)
        );
        CREATE TABLE IF NOT EXISTS session55b_aid_observation (
          observation_id TEXT PRIMARY KEY, source_id TEXT NOT NULL, program TEXT,
          state TEXT NOT NULL, beneficiary TEXT, beneficiary_id TEXT, amount_cents INTEGER,
          event_date TEXT, municipality TEXT, address TEXT, parcel_id TEXT,
          source_url TEXT NOT NULL, checked_on TEXT, duplicate_of TEXT,
          payload_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS session55b_admission_audit (
          audit_id TEXT PRIMARY KEY, session_origin TEXT, entity_type TEXT NOT NULL,
          source_id TEXT NOT NULL, source_url TEXT NOT NULL, previous_reason TEXT,
          information_available TEXT, admission_level TEXT NOT NULL,
          action TEXT NOT NULL, fields_missing_json TEXT NOT NULL,
          possible_duplicate TEXT, evidence TEXT, payload_json TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_s55b_prospect_type_level ON session55b_prospect(entity_type,admission_level);
        CREATE INDEX IF NOT EXISTS idx_s55b_aid_beneficiary ON session55b_aid_observation(beneficiary_id);
        """
    )


def _canonical_match(db: sqlite3.Connection, row: dict[str, Any], kind: str) -> str | None:
    if kind in {"administrator", "rehabilitator", "constructor", "agent_rehabilitator", "professional"}:
        tax_id = str(row.get("tax_id") or row.get("company_tax_id") or "").strip().upper()
        if tax_id:
            match = db.execute("SELECT id FROM professional WHERE upper(company_tax_id)=?", (tax_id,)).fetchone()
            if match:
                return match[0]
        site = _domain(row.get("website") or row.get("web"))
        if site:
            for entity_id, website in db.execute("SELECT id,website FROM professional WHERE website IS NOT NULL"):
                if _domain(website) == site:
                    return entity_id
    if kind in {"community", "community_prospect"}:
        nif = str(row.get("nif") or row.get("community_nif") or "").strip().upper()
        if nif:
            match = db.execute("SELECT nif FROM community WHERE upper(nif)=?", (nif,)).fetchone()
            if match:
                return match[0]
    return None


def intake(db: sqlite3.Connection, row: dict[str, Any], *, origin: str = "unknown") -> dict[str, str]:
    """Retain an attributed record in the private prospect or aid-observation lane."""
    ensure_schema(db)
    kind = str(row.get("entity_type") or "reference").casefold()
    source_url = str(row.get("source_url") or row.get("evidence_url") or "").strip()
    source_id = str(row.get("source_id") or row.get("record_id") or row.get("candidate_id") or "")
    if not source_id:
        source_id = _stable("source", kind, source_url, str(row.get("name") or row.get("display_name") or ""))
    level, reason = classify_record(row)
    missing = list(row.get("fields_missing") or row.get("fields_pending") or [])
    missing.extend(field for field in row.get("expected_fields", []) if not row.get(field))
    missing = list(dict.fromkeys(str(field) for field in missing))
    match = _canonical_match(db, row, kind)
    if match:
        action = "linked_existing_entity_enriched_as_observation"
        level = "X" if row.get("duplicate_exact") else level
    else:
        action = "retained_in_private_intake" if level != "X" else "excluded_with_audit"
    record_id = _stable("s55b", kind, source_id)
    payload = json.dumps(row, ensure_ascii=False, sort_keys=True)
    if kind in {"grant", "aid", "funding", "grant_observation", "aid_observation"} and level != "X":
        state = str(row.get("state") or row.get("award_status") or "unclassified").casefold()
        event_id = str(row.get("grant_id") or row.get("expediente") or row.get("event_id") or source_id)
        old = db.execute(
            "SELECT observation_id FROM session55b_aid_observation WHERE source_id=? OR observation_id=?",
            (event_id, _stable("aid", event_id)),
        ).fetchone()
        observation_id = _stable("aid", event_id)
        duplicate_of = old[0] if old else None
        if not old:
            db.execute(
                "INSERT INTO session55b_aid_observation VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (observation_id, event_id, row.get("program"), state, row.get("beneficiary"),
                 row.get("beneficiary_id") or row.get("nif"), row.get("amount_cents"),
                 row.get("date") or row.get("event_date"), row.get("municipality"),
                 row.get("address"), row.get("parcel_id"), source_url, row.get("checked_on"),
                 duplicate_of, payload),
            )
        action = "retained_aid_observation" if not old else "duplicate_aid_observation_linked"
    elif level != "X":
        db.execute(
            "INSERT OR IGNORE INTO session55b_prospect VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (record_id, kind, str(row.get("name") or row.get("display_name") or row.get("beneficiary") or "(referencia)"),
             level, str(row.get("status") or "prospect"), match, source_id, source_url,
             row.get("checked_on"), row.get("territorial_type") or row.get("relationship_type"),
             row.get("territorial_label") or row.get("area_name") or row.get("municipality"),
             row.get("evidence_type") or row.get("evidence_quality"), json.dumps(missing),
             row.get("reuse_scope") or row.get("restriction"), payload),
        )
        if db.execute("SELECT changes()").fetchone()[0] == 0:
            action = "duplicate_source_record_not_counted"
    audit_id = _stable("audit55b", origin, kind, source_id)
    db.execute(
        "INSERT OR IGNORE INTO session55b_admission_audit VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (audit_id, origin, kind, source_id, source_url, row.get("previous_rejection_reason"),
         json.dumps(sorted(k for k, v in row.items() if v not in (None, "", []))), level,
         action, json.dumps(missing), match or str(row.get("possible_duplicate_review") or row.get("possible_duplicate") or ""),
         json.dumps(row.get("evidence") or row.get("evidence_text"), ensure_ascii=False), payload),
    )
    return {"record_id": record_id, "level": level, "reason": reason, "action": action, "canonical_match": match or ""}


def create_master(source: Path, destination: Path) -> sqlite3.Connection:
    """Create a new private master copy, never modifying the source database."""
    if not source.is_file():
        raise FileNotFoundError(source)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError(destination)
    shutil.copy2(source, destination)
    db = sqlite3.connect(destination)
    db.execute("PRAGMA foreign_keys=ON")
    ensure_schema(db)
    return db
