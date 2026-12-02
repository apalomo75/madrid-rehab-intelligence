"""Consolidation helpers for the private Session 61 acquisition snapshot.

This module preserves incomplete, source-backed prospect observations without
promoting them to verified canonical entities.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from pathlib import Path
from typing import Any


def _stable(*parts: Any) -> str:
    raw = "\0".join(str(part or "").strip() for part in parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _rows(path: Path) -> list[dict[str, Any]]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(value, dict):
        value = value.get("records", [])
    return value if isinstance(value, list) else []


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        value = "; ".join(str(item).strip() for item in value if str(item).strip())
    result = str(value).strip()
    return result or None


def _domain(url: str | None) -> str | None:
    if not url:
        return None
    host = re.sub(r"^https?://", "", url.strip().lower()).split("/", 1)[0]
    return host.removeprefix("www.") or None


def ensure_session61_schema(db: sqlite3.Connection) -> None:
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS session61_professional_observation (
          observation_id TEXT PRIMARY KEY,
          source_name TEXT NOT NULL,
          source_record_id TEXT NOT NULL,
          entity_type TEXT NOT NULL,
          display_name TEXT NOT NULL,
          legal_name TEXT,
          tax_id TEXT,
          phone TEXT,
          email TEXT,
          website TEXT,
          office_address TEXT,
          office_municipality TEXT,
          office_postal_code TEXT,
          specialties_json TEXT NOT NULL,
          service_areas_json TEXT NOT NULL,
          evidence_level TEXT NOT NULL CHECK(evidence_level IN ('A','B','C','D','X')),
          admission_status TEXT NOT NULL,
          source_urls_json TEXT NOT NULL,
          checked_on TEXT,
          reuse_scope TEXT,
          fields_missing_json TEXT NOT NULL,
          canonical_match TEXT,
          payload_json TEXT NOT NULL,
          UNIQUE(source_name, source_record_id)
        );
        CREATE INDEX IF NOT EXISTS idx_s61_prof_type_level
          ON session61_professional_observation(entity_type,evidence_level);
        CREATE TABLE IF NOT EXISTS session61_community_reference (
          reference_id TEXT PRIMARY KEY,
          source_name TEXT NOT NULL,
          source_record_id TEXT NOT NULL,
          nif TEXT,
          name TEXT,
          address TEXT,
          municipality TEXT,
          program TEXT,
          administrative_state TEXT,
          evidence_level TEXT NOT NULL,
          source_url TEXT NOT NULL,
          checked_on TEXT,
          reuse_scope TEXT,
          payload_json TEXT NOT NULL,
          UNIQUE(source_name,source_record_id)
        );
        CREATE TABLE IF NOT EXISTS session61_award_observation (
          observation_id TEXT PRIMARY KEY,
          source_name TEXT NOT NULL,
          source_record_id TEXT NOT NULL,
          beneficiary_nif TEXT,
          beneficiary_name TEXT,
          program TEXT NOT NULL,
          municipality TEXT,
          address TEXT,
          amount_cents INTEGER,
          awarded_on TEXT,
          administrative_state TEXT NOT NULL,
          payment_status TEXT,
          works_status TEXT,
          source_url TEXT NOT NULL,
          checked_on TEXT,
          reuse_scope TEXT,
          payload_json TEXT NOT NULL,
          UNIQUE(source_name,source_record_id)
        );
        CREATE TABLE IF NOT EXISTS session61_source_audit (
          audit_id TEXT PRIMARY KEY,
          session_origin TEXT NOT NULL,
          entity_type TEXT NOT NULL,
          source_id TEXT NOT NULL,
          disposition TEXT NOT NULL,
          admission_level TEXT,
          reason TEXT,
          payload_json TEXT NOT NULL,
          UNIQUE(session_origin,entity_type,source_id)
        );
        """
    )


def integrate_professional_records(
    master_path: str | Path, directories: list[str | Path], checked_on: str
) -> dict[str, int]:
    """Store source-backed observations; strong matches enrich by reference only."""
    db = sqlite3.connect(master_path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    ensure_session61_schema(db)
    tax_owner: dict[tuple[str, str], str] = {}
    domain_owner: dict[tuple[str, str], str] = {}
    name_owner: dict[tuple[str, str], str] = {}
    for row in db.execute("SELECT id,role,company_tax_id,website,name FROM professional"):
        entity_role = "rehabilitator" if row[1] == "contractor" else "administrator"
        name_owner.setdefault((entity_role, str(row[4]).strip().casefold()), str(row[0]))
        if row[1]:
            if row[2]:
                tax_owner.setdefault((entity_role, re.sub(r"[\s.-]", "", row[2]).upper()), str(row[0]))
        domain = _domain(row[3])
        if domain:
            domain_owner.setdefault((entity_role, domain), str(row[0]))
    for row in db.execute("SELECT desk_id,tax_id,website,display_name FROM administrator_desk"):
        if row[0]:
            if row[1]:
                tax_owner.setdefault(("administrator", re.sub(r"[\s.-]", "", row[1]).upper()), str(row[0]))
        domain = _domain(row[2])
        if domain:
            domain_owner.setdefault(("administrator", domain), str(row[0]))
        name_owner.setdefault(("administrator", str(row[3]).strip().casefold()), str(row[0]))
    # Prior-session observation lanes are part of the reconciliation baseline.
    for table, id_col, type_col, name_col, tax_col, web_col in (
        ("session57_professional_observation", "observation_id", "entity_type", "display_name", "tax_id", "website"),
        ("session59_entity_observation", "observation_id", "entity_type", "display_name", "tax_id", "website"),
        ("session60_professional_observation", "observation_id", "entity_type", "display_name", "tax_id", "website"),
    ):
        try:
            for row in db.execute(f"SELECT {id_col},{type_col},{name_col},{tax_col},{web_col} FROM {table}"):
                entity_role = "rehabilitator" if "rehab" in str(row[1]).casefold() or "contractor" in str(row[1]).casefold() else "administrator"
                if row[2]:
                    name_owner.setdefault((entity_role, str(row[2]).strip().casefold()), str(row[0]))
                if row[3]:
                    tax_owner.setdefault((entity_role, re.sub(r"[\s.-]", "", row[3]).upper()), str(row[0]))
                prior_domain = _domain(row[4])
                if prior_domain:
                    domain_owner.setdefault((entity_role, prior_domain), str(row[0]))
        except sqlite3.OperationalError:
            pass

    stats = {"raw": 0, "stored": 0, "strong_match": 0, "name_candidate": 0,
             "contactable": 0, "without_contact": 0}
    for directory_value in directories:
        directory = Path(directory_value)
        path = directory / "records.json"
        if not path.exists():
            continue
        for row in _rows(path):
            if not isinstance(row, dict):
                continue
            name = _clean(row.get("display_name") or row.get("name") or row.get("company_name"))
            if not name:
                continue
            stats["raw"] += 1
            typ = str(row.get("entity_type") or row.get("role") or row.get("entity_class") or row.get("activity_classification") or "").casefold()
            entity_type = (
                "rehabilitator" if any(word in typ for word in ("rehab", "contractor"))
                else "administrator_individual" if "individual" in typ
                else "administrator"
            )
            website = _clean(row.get("website") or row.get("web"))
            tax = _clean(row.get("tax_id") or row.get("company_tax_id"))
            norm_tax = re.sub(r"[\s.-]", "", tax).upper() if tax else None
            domain = _domain(website)
            canonical_match = None
            role_key = "rehabilitator" if entity_type == "rehabilitator" else "administrator"
            if norm_tax and (role_key, norm_tax) in tax_owner:
                canonical_match = "tax_id:" + tax_owner[(role_key, norm_tax)]
            elif domain and (role_key, domain) in domain_owner:
                canonical_match = "domain:" + domain_owner[(role_key, domain)]
            elif (role_key, name.casefold()) in name_owner:
                canonical_match = "name_candidate:" + name_owner[(role_key, name.casefold())]
                stats["name_candidate"] += 1
            if canonical_match and canonical_match.startswith(("tax_id:", "domain:")):
                stats["strong_match"] += 1
            phone = _clean(row.get("phone"))
            email = _clean(row.get("email"))
            address = _clean(row.get("office_address") or row.get("address"))
            municipality = _clean(row.get("office_municipality") or row.get("municipality"))
            office = row.get("office") if isinstance(row.get("office"), dict) else {}
            offices = row.get("offices") if isinstance(row.get("offices"), list) else []
            first_office = offices[0] if offices and isinstance(offices[0], dict) else {}
            address = address or _clean(office.get("address")) or _clean(first_office.get("address"))
            municipality = municipality or _clean(office.get("municipality")) or _clean(first_office.get("municipality"))
            phone = phone or _clean((row.get("contact") or {}).get("phone") if isinstance(row.get("contact"), dict) else None)
            phone = phone or _clean(row.get("phones"))
            email = email or _clean((row.get("contact") or {}).get("email") if isinstance(row.get("contact"), dict) else None)
            email = email or _clean(row.get("emails"))
            website = website or _clean((row.get("contact") or {}).get("website") if isinstance(row.get("contact"), dict) else None)
            level = str(row.get("evidence_level") or row.get("admission_level") or "D").upper()
            if level not in {"A", "B", "C", "D", "X"}:
                level = "D"
            source_id = str(row.get("record_id") or row.get("source_record_id") or _stable(name, website, address))
            source_name = directory.name
            sources = row.get("source_urls") or row.get("source_url") or row.get("sources") or row.get("evidence") or []
            if isinstance(sources, str):
                sources = [sources]
            sources = [x.get("url") if isinstance(x, dict) else str(x) for x in sources] if isinstance(sources, list) else []
            sources = [x for x in sources if x]
            missing = [field for field, value in (("phone", phone), ("email", email), ("website", website), ("office_address", address), ("municipality", municipality), ("tax_id", tax)) if not value]
            payload = dict(row)
            observation_id = "s61-prof:" + _stable(source_name, source_id)
            disposition = str(row.get("record_disposition") or row.get("acquisition_disposition") or "")
            if disposition in {"reference_not_new_entity", "review_reference"}:
                final_status = "reference_only"
            elif disposition == "prior_session_reobserved_or_enriched":
                final_status = "prior_observation_retained"
            elif disposition == "prior_session_unpromoted_candidate_retained":
                final_status = "prior_candidate_retained"
            elif canonical_match and canonical_match.startswith(("tax_id:", "domain:")):
                final_status = "enrichment_existing"
            elif level == "D" and any((phone, email, website)):
                final_status = "contact_unverified"
            else:
                final_status = "contact_usable" if any((phone, email, website)) else "identified_without_contact"
            db.execute(
                """INSERT OR IGNORE INTO session61_professional_observation
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (observation_id, source_name, source_id, entity_type, name,
                 _clean(row.get("legal_name")), tax, phone, email, website, address,
                 municipality, _clean(row.get("office_postal_code") or office.get("postal_code")),
                json.dumps(row.get("specialties") or row.get("specialties_declared") or row.get("services") or [], ensure_ascii=False),
                 json.dumps(row.get("service_areas") or row.get("declared_service_areas") or row.get("territories") or [], ensure_ascii=False),
                 level, final_status,
                 json.dumps(sources, ensure_ascii=False), _clean(row.get("checked_on") or checked_on),
                 _clean(row.get("reuse_scope")), json.dumps(missing, ensure_ascii=False),
                 canonical_match, json.dumps(payload, ensure_ascii=False)))
            if db.execute("SELECT changes()").fetchone()[0]:
                stats["stored"] += 1
                if canonical_match is None:
                    if norm_tax:
                        tax_owner.setdefault((role_key, norm_tax), observation_id)
                    if domain:
                        domain_owner.setdefault((role_key, domain), observation_id)
                    name_owner.setdefault((role_key, name.casefold()), observation_id)
                if phone or email or website:
                    stats["contactable"] += 1
                else:
                    stats["without_contact"] += 1
    db.commit()
    db.close()
    return stats


def integrate_community_and_awards(master_path: str | Path, records_path: str | Path) -> dict[str, int]:
    """Keep community references and approved awards separate from payments/works."""
    from .bdns import normalize_nif

    records = _rows(Path(records_path))
    db = sqlite3.connect(master_path)
    db.execute("PRAGMA foreign_keys=ON")
    ensure_session61_schema(db)
    known_h = {row[0] for row in db.execute("SELECT nif FROM community")}
    result = {"references": 0, "new_nif_h": 0, "awards_approved": 0, "excluded": 0, "amount_cents": 0}
    for row in records:
        record_id = str(row["record_id"])
        nif = _clean(row.get("nif"))
        is_h = bool(nif and re.fullmatch(r"H\d{8}", nif) and normalize_nif(nif) == nif)
        source_id = record_id
        payload = json.dumps(row, ensure_ascii=False)
        db.execute(
            """INSERT OR IGNORE INTO session61_community_reference
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            ("s61-community:" + _stable("covibar2", source_id), "cm_rivas_covibar2", source_id,
             nif if is_h else None, _clean(row.get("community_name")), _clean(row.get("address")),
             _clean(row.get("municipality")), _clean(row.get("program")),
             _clean(row.get("administrative_state")), "A" if is_h else "D",
             row["source_url"], row.get("checked_on"), row.get("reuse_scope"), payload))
        if db.execute("SELECT changes()").fetchone()[0]:
            result["references"] += 1
            if is_h and nif not in known_h:
                result["new_nif_h"] += 1
                known_h.add(nif)
        state = str(row.get("administrative_state") or "")
        if state == "beneficiary_list_approved":
            cents = round(float(row.get("approved_subsidy_eur") or 0) * 100)
            db.execute(
                """INSERT OR IGNORE INTO session61_award_observation
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                ("s61-award:" + _stable("cm_rivas_covibar2", source_id), "cm_rivas_covibar2", source_id,
                 nif, _clean(row.get("community_name")), _clean(row.get("program")),
                 _clean(row.get("municipality")), _clean(row.get("address")), cents,
                 _clean(row.get("publication_date")), "approved_beneficiary_list_not_payment",
                 _clean(row.get("payment_status")), _clean(row.get("works_status")), row["source_url"],
                 row.get("checked_on"), row.get("reuse_scope"), payload))
            if db.execute("SELECT changes()").fetchone()[0]:
                result["awards_approved"] += 1
                result["amount_cents"] += cents
        else:
            result["excluded"] += 1
    db.commit()
    db.close()
    return result


def integrate_madrid_2016_community_row(
    master_path: str | Path, source_row: dict[str, Any], source_url: str,
    checked_on: str = "2026-12-02",
) -> dict[str, int]:
    """Store the one identifiable community row found in Madrid's 2016 CSV.

    It is an official historical grant-list entry (ITE 2012 call), not proof of
    payment or completed works and not a BDNS canonical concession.
    """
    from .bdns import normalize_nif

    nif = _clean(source_row.get("N_Identificación_fiscal"))
    if not nif or not nif.startswith("H") or normalize_nif(nif) != nif:
        raise ValueError("The source row does not contain a valid published H NIF")
    amount_text = str(source_row.get("Importe_Concedido") or "").replace(".", "").replace(",", ".")
    amount_cents = round(float(amount_text) * 100)
    record_id = _clean(source_row.get("source_record_id")) or "2016-row-477"
    payload = dict(source_row)
    payload.update({
        "checked_on": checked_on,
        "administrative_state": "historical_municipal_award_list_entry",
        "payment_status": "not_confirmed",
        "works_status": "not_confirmed",
        "source_url": source_url,
        "reuse_scope": "CC BY 4.0 dataset; retain attribution; private analysis",
    })
    name = _clean(source_row.get("Beneficiario"))
    program = _clean(source_row.get("Titulo_convocatoria")) or "Municipal ITE 2012 call"
    db = sqlite3.connect(master_path)
    db.execute("PRAGMA foreign_keys=ON")
    ensure_session61_schema(db)
    existing = db.execute("SELECT 1 FROM community WHERE nif=?", (nif,)).fetchone()
    ref_id = "s61-community:" + _stable("madrid_2016", record_id)
    db.execute(
        """INSERT OR IGNORE INTO session61_community_reference
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (ref_id, "madrid_open_grants_2016", record_id, nif, name, None, "Madrid",
         program, "historical_municipal_award_list_entry", "A", source_url,
         checked_on, "CC BY 4.0; retain attribution", json.dumps(payload, ensure_ascii=False)))
    inserted_ref = db.execute("SELECT changes()").fetchone()[0]
    db.execute(
        """INSERT OR IGNORE INTO session61_award_observation
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        ("s61-award:" + _stable("madrid_2016", record_id), "madrid_open_grants_2016",
         record_id, nif, name, program, "Madrid", None, amount_cents,
         _clean(source_row.get("Fecha_Concesión")),
         "historical_municipal_award_list_entry_not_payment", "not_confirmed",
         "not_confirmed", source_url, checked_on, "CC BY 4.0; retain attribution",
         json.dumps(payload, ensure_ascii=False)))
    inserted_award = db.execute("SELECT changes()").fetchone()[0]
    db.commit()
    db.close()
    return {"reference_added": inserted_ref, "award_observation_added": inserted_award,
            "new_nif_h": int(not existing), "amount_cents": amount_cents,
            "canonical_bdns_concession_added": 0}


def retain_prior_community_prospects(master_path: str | Path) -> dict[str, int]:
    """Expose S55B/S56 community rows in the S61 flexible reference lane."""
    db = sqlite3.connect(master_path)
    db.row_factory = sqlite3.Row
    ensure_session61_schema(db)
    count = 0
    non_h = 0
    no_nif = 0
    rows = db.execute(
        "SELECT * FROM session55b_prospect WHERE entity_type='community' ORDER BY prospect_id"
    ).fetchall()
    for row in rows:
        payload = json.loads(row["payload_json"])
        nif = _clean(payload.get("nif") or payload.get("official_identifier_observed"))
        if not nif:
            no_nif += 1
        elif not nif.startswith("H"):
            non_h += 1
        source_id = str(row["source_id"])
        rid = "s61-prior-community:" + _stable("session55b", source_id)
        enriched_payload = dict(payload)
        enriched_payload["retention_note"] = "Prior official source-backed community reference; not included in H-NIF canonical count."
        db.execute(
            """INSERT OR IGNORE INTO session61_community_reference
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (rid, "session55b_community_reference", source_id, nif,
             _clean(payload.get("name") or row["display_name"]),
             _clean(payload.get("address") or payload.get("address_observed")),
             _clean(payload.get("municipality") or payload.get("municipality_observed")),
             _clean(payload.get("program")), _clean(payload.get("administrative_status") or payload.get("aid_observation", {}).get("status")),
             str(row["admission_level"]), str(row["source_url"]), row["checked_on"],
             row["restriction"], json.dumps(enriched_payload, ensure_ascii=False)))
        count += db.execute("SELECT changes()").fetchone()[0]
    db.commit()
    db.close()
    return {"references_added": count, "published_non_h_identifiers": non_h,
            "without_identifier": no_nif, "rows_reviewed": len(rows)}

