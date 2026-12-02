"""Consolidate S60 acquisitions as traceable observation lanes.

Earlier canonical tables remain intact. S60 candidates are never promoted to
canonical merely by import; strong-key matches are linked as enrichments.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from madrid_rehab.bdns import normalize_nif


def _domain(value: Any) -> str | None:
    text = str(value or "").strip()
    if not text:
        return None
    host = urlparse(text if "://" in text else "https://" + text).hostname
    return host.casefold().removeprefix("www.") if host else None


def _text(value: Any) -> str | None:
    if isinstance(value, list):
        value = "; ".join(str(v).strip() for v in value if str(v).strip())
    result = str(value or "").strip()
    return result or None


def _stable(*parts: Any) -> str:
    return hashlib.sha256("\0".join(str(p or "").strip() for p in parts).encode()).hexdigest()


def init_master(base_path: str | Path, destination: str | Path) -> Path:
    """Copy the S59 SQLite snapshot once; never overwrite an existing S60."""
    base, dest = Path(base_path), Path(destination)
    dest.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if dest.exists():
        raise FileExistsError(f"Refusing to overwrite existing S60 database: {dest}")
    source = sqlite3.connect(f"file:{base}?mode=ro", uri=True)
    target = sqlite3.connect(dest)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()
    dest.chmod(0o600)
    return dest


def _schema(db: sqlite3.Connection) -> None:
    db.executescript("""
    CREATE TABLE IF NOT EXISTS session60_professional_observation (
      observation_id TEXT PRIMARY KEY, source_name TEXT NOT NULL, source_record_id TEXT NOT NULL,
      entity_type TEXT NOT NULL, display_name TEXT NOT NULL, legal_name TEXT, tax_id TEXT,
      phone TEXT, email TEXT, website TEXT, website_domain TEXT, office_address TEXT,
      office_municipality TEXT, office_postal_code TEXT, service_areas_json TEXT NOT NULL,
      evidence_level TEXT NOT NULL CHECK(evidence_level IN ('A','B','C','D','X')),
      admission_status TEXT NOT NULL, source_urls_json TEXT NOT NULL, checked_on TEXT,
      reuse_scope TEXT, fields_missing_json TEXT NOT NULL, payload_json TEXT NOT NULL,
      duplicate_status TEXT NOT NULL, duplicate_of TEXT,
      UNIQUE(source_name,source_record_id)
    );
    CREATE INDEX IF NOT EXISTS idx_s60_prof_domain ON session60_professional_observation(website_domain);
    CREATE INDEX IF NOT EXISTS idx_s60_prof_type ON session60_professional_observation(entity_type,evidence_level);
    CREATE TABLE IF NOT EXISTS session60_office_observation (
      office_observation_id TEXT PRIMARY KEY, professional_observation_id TEXT NOT NULL
        REFERENCES session60_professional_observation(observation_id), office_ordinal INTEGER NOT NULL,
      address TEXT, postal_code TEXT, municipality TEXT, municipality_code TEXT,
      district TEXT, neighborhood TEXT, evidence_type TEXT NOT NULL, payload_json TEXT NOT NULL,
      UNIQUE(professional_observation_id,office_ordinal)
    );
    CREATE TABLE IF NOT EXISTS session60_service_area_observation (
      service_observation_id TEXT PRIMARY KEY, professional_observation_id TEXT NOT NULL
        REFERENCES session60_professional_observation(observation_id), service_ordinal INTEGER NOT NULL,
      area_label TEXT NOT NULL, scope TEXT NOT NULL, evidence_type TEXT NOT NULL,
      payload_json TEXT NOT NULL, UNIQUE(professional_observation_id,service_ordinal)
    );
    CREATE TABLE IF NOT EXISTS session60_community_reference (
      reference_id TEXT PRIMARY KEY, source_name TEXT NOT NULL, source_record_id TEXT NOT NULL,
      nif TEXT, name TEXT, address TEXT, municipality TEXT, program TEXT, evidence_level TEXT NOT NULL,
      source_url TEXT NOT NULL, checked_on TEXT, disposition TEXT NOT NULL, payload_json TEXT NOT NULL,
      UNIQUE(source_name,source_record_id)
    );
    CREATE TABLE IF NOT EXISTS session60_run_metadata (
      key TEXT PRIMARY KEY, value_json TEXT NOT NULL
    );
    """)


def _canonical_keys(db: sqlite3.Connection) -> tuple[set[str], set[str], dict[str, str]]:
    domains: set[str] = set()
    tax_ids: set[str] = set()
    domain_owner: dict[str, str] = {}
    for pid, tax, website in db.execute(
        "SELECT id,company_tax_id,website FROM professional WHERE role='administrator'"
    ):
        domain = _domain(website)
        if domain:
            domains.add(domain)
            domain_owner[domain] = str(pid)
        if tax:
            tax_ids.add(re.sub(r"[\s.-]", "", str(tax)).upper())
    for did, tax, website in db.execute("SELECT desk_id,tax_id,website FROM administrator_desk"):
        domain = _domain(website)
        if domain:
            domains.add(domain)
            domain_owner.setdefault(domain, str(did))
        if tax:
            tax_ids.add(re.sub(r"[\s.-]", "", str(tax)).upper())
    # S59 business-search observations were deliberately not canonical, but are
    # part of the baseline prospect universe and must be deduplicated.
    for row in db.execute(
        "SELECT observation_id,tax_id,website,entity_type FROM session59_entity_observation"
    ):
        oid, tax, website, typ = row
        if "admin" not in str(typ).casefold():
            continue
        domain = _domain(website)
        if domain:
            domains.add(domain)
            domain_owner.setdefault(domain, str(oid))
        if tax:
            tax_ids.add(re.sub(r"[\s.-]", "", str(tax)).upper())
    return domains, tax_ids, domain_owner


def _load_records(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data.get("records", []) if isinstance(data, dict) else data
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def integrate_professional_dirs(
    master_path: str | Path, directories: list[str | Path], checked_on: str = "2026-12-02"
) -> dict[str, int]:
    db = sqlite3.connect(master_path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    _schema(db)
    known_domains, known_tax, domain_owner = _canonical_keys(db)
    # Include strong keys already seen in this run to prevent cross-agent double counts.
    seen_domains: dict[str, str] = {}
    seen_tax: dict[str, str] = {}
    stats = {
        "raw_records": 0,
        "new_unique": 0,
        "enriched": 0,
        "strong_duplicates": 0,
        "contactable": 0,
        "A": 0,
        "B": 0,
        "C": 0,
        "D": 0,
        "X": 0,
        "administrator_desks": 0,
        "administrator_individuals": 0,
        "administrator_references": 0,
        "rehabilitator_candidates": 0,
    }
    try:
        for directory in directories:
            directory = Path(directory)
            file = directory / "records.json"
            if not file.exists():
                continue
            source = directory.name
            for row in _load_records(file):
                stats["raw_records"] += 1
                name = str(
                    row.get("display_name") or row.get("name") or row.get("company_name") or ""
                ).strip()
                if not name:
                    continue
                role = " ".join(
                    str(row.get(key) or "")
                    for key in ("entity_type", "role", "entity_class", "activity_classification")
                ).casefold()
                kind = (
                    "rehabilitator_candidate"
                    if "rehab" in role or "contractor" in role
                    else "administrator_reference"
                    if "reference" in role
                    else (
                        "administrator_individual"
                        if "individual" in role or "professional_individual" in role
                        else "administrator_desk"
                    )
                )
                tax = _text(row.get("tax_id") or row.get("company_tax_id"))
                normalized_tax = re.sub(r"[\s.-]", "", tax).upper() if tax else None
                contact = row.get("contact") if isinstance(row.get("contact"), dict) else {}
                website = _text(row.get("website") or row.get("web") or contact.get("website"))
                domain = _domain(website)
                office = row.get("office") if isinstance(row.get("office"), dict) else {}
                offices = row.get("offices") if isinstance(row.get("offices"), list) else []
                first_office = offices[0] if offices and isinstance(offices[0], dict) else {}
                address = _text(
                    row.get("office_address")
                    or office.get("address")
                    or first_office.get("address")
                )
                municipality = _text(
                    row.get("office_municipality")
                    or office.get("municipality")
                    or first_office.get("municipality")
                )
                postal = _text(row.get("office_postal_code") or office.get("postal_code"))
                phone = _text(row.get("phone") or contact.get("phone"))
                email = _text(row.get("email") or contact.get("email"))
                evidence = str(row.get("evidence_level") or row.get("evidence") or "D").upper()
                if evidence not in {"A", "B", "C", "D", "X"}:
                    evidence = "D"
                urls = (
                    row.get("source_urls")
                    or row.get("sources")
                    or row.get("evidence")
                    or row.get("source_observations")
                    or row.get("source_url")
                    or row.get("source")
                    or []
                )
                if isinstance(urls, str):
                    urls = [urls]
                if isinstance(urls, list):
                    urls = [u.get("url") if isinstance(u, dict) else str(u) for u in urls]
                else:
                    urls = []
                urls = [u for u in urls if u]
                record_id = str(
                    row.get("record_id") or row.get("entity_id") or _stable(name, website, address)
                )
                obs_id = "s60-prof:" + _stable(source, record_id)
                duplicate_status, duplicate_of = "new_observation", None
                if normalized_tax and normalized_tax in known_tax:
                    duplicate_status, duplicate_of = "strong_match_existing", "tax_id"
                    stats["enriched"] += 1
                    stats["strong_duplicates"] += 1
                elif domain and domain in known_domains:
                    duplicate_status, duplicate_of = (
                        "strong_match_existing",
                        domain_owner.get(domain) or "domain",
                    )
                    stats["enriched"] += 1
                    stats["strong_duplicates"] += 1
                elif normalized_tax and normalized_tax in seen_tax:
                    duplicate_status, duplicate_of = "strong_match_s60", seen_tax[normalized_tax]
                    stats["strong_duplicates"] += 1
                elif domain and domain in seen_domains:
                    duplicate_status, duplicate_of = "strong_match_s60", seen_domains[domain]
                    stats["strong_duplicates"] += 1
                else:
                    if kind == "administrator_reference":
                        stats["administrator_references"] += 1
                    else:
                        stats["new_unique"] += 1
                    if normalized_tax:
                        seen_tax[normalized_tax] = obs_id
                    if domain:
                        seen_domains[domain] = obs_id
                if duplicate_status == "new_observation":
                    if kind == "administrator_desk":
                        stats["administrator_desks"] += 1
                    elif kind == "administrator_individual":
                        stats["administrator_individuals"] += 1
                    elif kind == "administrator_reference":
                        pass
                    elif kind == "rehabilitator_candidate":
                        stats["rehabilitator_candidates"] += 1
                if phone or email or website:
                    stats["contactable"] += 1
                stats[evidence] += 1
                services = (
                    row.get("declared_service_areas")
                    or row.get("declared_service_municipalities")
                    or row.get("service_areas")
                    or row.get("area_claims")
                    or []
                )
                missing = row.get("missing_fields") or row.get("fields_missing") or []
                admission = (
                    row.get("admission_status")
                    or row.get("record_status")
                    or row.get("status")
                    or (
                        "contact_usable"
                        if phone or email or website
                        else "prospect_pending_enrichment"
                    )
                )
                payload = dict(row)
                db.execute(
                    """INSERT OR IGNORE INTO session60_professional_observation VALUES(
                  ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        obs_id,
                        source,
                        record_id,
                        kind,
                        name,
                        _text(row.get("legal_name")),
                        tax,
                        phone,
                        email,
                        website,
                        domain,
                        address,
                        municipality,
                        postal,
                        json.dumps(services, ensure_ascii=False),
                        evidence,
                        str(admission),
                        json.dumps(urls, ensure_ascii=False),
                        row.get("checked_on") or checked_on,
                        _text(row.get("reuse_scope")),
                        json.dumps(missing, ensure_ascii=False),
                        json.dumps(payload, ensure_ascii=False, sort_keys=True),
                        duplicate_status,
                        duplicate_of,
                    ),
                )
                office_rows = row.get("offices") if isinstance(row.get("offices"), list) else []
                if not office_rows and isinstance(row.get("office"), dict):
                    office_rows = [row["office"]]
                for ordinal, office_row in enumerate(office_rows, 1):
                    if not isinstance(office_row, dict):
                        continue
                    office_id = "s60-office:" + _stable(obs_id, ordinal)
                    db.execute(
                        """INSERT OR IGNORE INTO session60_office_observation VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                        (
                            office_id,
                            obs_id,
                            ordinal,
                            _text(office_row.get("address")),
                            _text(office_row.get("postal_code")),
                            _text(office_row.get("municipality")),
                            _text(office_row.get("municipality_code")),
                            _text(office_row.get("district")),
                            _text(office_row.get("neighborhood")),
                            _text(
                                office_row.get("relationship")
                                or office_row.get("evidence")
                                or "published_office"
                            ),
                            json.dumps(office_row, ensure_ascii=False, sort_keys=True),
                        ),
                    )
                explicit_municipality_scope = bool(row.get("declared_service_municipalities"))
                service_rows = (
                    row.get("declared_service_municipalities")
                    or row.get("declared_service_areas")
                    or row.get("service_areas")
                    or row.get("area_claims")
                    or []
                )
                if isinstance(service_rows, str):
                    service_rows = [service_rows]
                if isinstance(service_rows, list):
                    for ordinal, service in enumerate(service_rows, 1):
                        if isinstance(service, dict):
                            label = _text(
                                service.get("name")
                                or service.get("municipality")
                                or service.get("area")
                                or service.get("label")
                            )
                            scope = _text(service.get("scope")) or (
                                "municipality"
                                if explicit_municipality_scope or service.get("municipality")
                                else "declared_area"
                            )
                            payload_service = service
                        else:
                            label = _text(service)
                            scope = (
                                "municipality" if explicit_municipality_scope else "declared_area"
                            )
                            payload_service = {"label": service}
                        if not label:
                            continue
                        service_id = "s60-service:" + _stable(obs_id, ordinal)
                        db.execute(
                            """INSERT OR IGNORE INTO session60_service_area_observation VALUES(?,?,?,?,?,?,?)""",
                            (
                                service_id,
                                obs_id,
                                ordinal,
                                label,
                                scope,
                                "company_declared",
                                json.dumps(payload_service, ensure_ascii=False, sort_keys=True),
                            ),
                        )
        db.commit()
    finally:
        db.close()
    return stats


def integrate_community_references(
    master_path: str | Path, records_path: str | Path
) -> dict[str, int]:
    """Append official community references, promoting only controlled H NIFs."""
    data = json.loads(Path(records_path).read_text(encoding="utf-8"))
    rows = data.get("records", []) if isinstance(data, dict) else []
    db = sqlite3.connect(master_path)
    db.execute("PRAGMA foreign_keys=ON")
    _schema(db)
    stats = {
        "references": 0,
        "new_community_h": 0,
        "existing_community_h": 0,
        "awarded_h_community_grants": 0,
        "provisional_h_awards": 0,
        "non_h_award_references": 0,
        "non_award_applications": 0,
        "already_integrated": 0,
    }
    try:
        db.execute("BEGIN IMMEDIATE")
        for row in rows:
            if not isinstance(row, dict):
                continue
            source_record_id = str(
                row.get("record_id") or row.get("source_record_id") or ""
            ).strip()
            if not source_record_id:
                continue
            record_prefix = source_record_id.split(":", 1)[0].casefold()
            source_label = str(row.get("source") or "")
            if (
                record_prefix.startswith("torrejon_lift_2026")
                or "torrejon" in source_label.casefold()
            ):
                source = "torrejon_lift_2026"
            elif record_prefix.startswith("fuenlabrada_accessibility_"):
                source = record_prefix
            elif "alcorcon" in source_label.casefold():
                source = "alcorcon_arrur_2023"
            else:
                source = re.sub(
                    r"[^a-z0-9]+", "_", (source_label or record_prefix).casefold()
                ).strip("_")
            nif = str(row.get("nif") or "").strip().upper() or None
            nif_type = str(row.get("nif_type") or (nif[0] if nif else "")).upper()
            nif_valid = row.get("nif_control_valid") is True or (
                bool(nif) and normalize_nif(nif) == nif
            )
            name = _text(row.get("denomination") or row.get("name"))
            address = _text(row.get("address_text") or row.get("address"))
            municipality = _text(row.get("municipality"))
            program = _text(row.get("grant_program") or row.get("program"))
            status = (
                _text(
                    row.get("administrative_status")
                    or row.get("administrative_state")
                    or row.get("status")
                )
                or "unknown"
            )
            amount = row.get("approved_amount_cents")
            if amount is None:
                amount = row.get("grant_amount_cents")
            if amount is None:
                amount = row.get("amount_cents")
            is_provisional = "provisional" in status.casefold()
            state_text = status.casefold()
            is_approved = (
                state_text in {"approved", "grant_awarded", "awarded", "concedida"}
                or "final_concession" in state_text
                or "grant_awarded" in state_text
            )
            url = _text(row.get("source_url")) or ""
            checked = _text(row.get("checked_on"))
            reference_id = "s60-community:" + _stable(source, source_record_id)
            existed = db.execute(
                "SELECT 1 FROM session60_community_reference WHERE source_name=? AND source_record_id=?",
                (source, source_record_id),
            ).fetchone()
            if existed:
                stats["already_integrated"] += 1
                continue
            db.execute(
                "INSERT INTO session60_community_reference VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    reference_id,
                    source,
                    source_record_id,
                    nif,
                    name,
                    address,
                    municipality,
                    program,
                    str(row.get("evidence_level") or "A"),
                    url,
                    checked,
                    (
                        "provisional_award_reference"
                        if is_provisional
                        else "approved_award_reference"
                        if is_approved and amount is not None
                        else status
                    ),
                    json.dumps(row, ensure_ascii=False, sort_keys=True),
                ),
            )
            stats["references"] += 1
            if nif_type == "H" and nif_valid and nif:
                if db.execute("SELECT 1 FROM community WHERE nif=?", (nif,)).fetchone():
                    stats["existing_community_h"] += 1
                else:
                    db.execute(
                        "INSERT INTO community(nif,name) VALUES(?,?)",
                        (nif, name or "Comunidad de propietarios"),
                    )
                    stats["new_community_h"] += 1
                obs_source = source + "_community"
                if not db.execute(
                    "SELECT 1 FROM observation WHERE source=? AND source_id=? AND record_type='community'",
                    (obs_source, source_record_id),
                ).fetchone():
                    db.execute(
                        "INSERT INTO observation VALUES(?,?,?,?,?,?,?,?,?)",
                        (
                            obs_source,
                            source_record_id,
                            "community",
                            nif,
                            url,
                            checked,
                            None,
                            "Official municipal act; private analysis; source attribution retained",
                            json.dumps(row, ensure_ascii=False, sort_keys=True),
                        ),
                    )
                if amount is not None:
                    grant_source = source + "_award"
                    grant_id = grant_source + ":" + source_record_id
                    db.execute("INSERT OR IGNORE INTO grant_event(id) VALUES(?)", (grant_id,))
                    db.execute(
                        "INSERT OR IGNORE INTO observation VALUES(?,?,?,?,?,?,?,?,?)",
                        (
                            grant_source,
                            source_record_id,
                            "grant",
                            grant_id,
                            url,
                            checked,
                            None,
                            "Official municipal act; approved award, private analysis",
                            json.dumps(row, ensure_ascii=False, sort_keys=True),
                        ),
                    )
                    db.execute(
                        "INSERT OR IGNORE INTO grant_observation VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (
                            grant_source,
                            source_record_id,
                            "grant",
                            grant_id,
                            program,
                            nif,
                            int(amount),
                            row.get("award_date")
                            or row.get("decision_date")
                            or row.get("resolution_date")
                            or row.get("publication_date")
                            or ("2026-10-13" if source == "torrejon_lift_2026" else None),
                            "provisional_favorable" if is_provisional else "granted",
                            "provisional_grant_proposal" if is_provisional else "grant_award",
                        ),
                    )
                    if is_provisional:
                        stats["provisional_h_awards"] += 1
                    elif is_approved:
                        stats["awarded_h_community_grants"] += 1
                else:
                    stats["non_award_applications"] += 1
            else:
                if row.get("approved_amount_cents") is not None:
                    stats["non_h_award_references"] += 1
                else:
                    stats["non_award_applications"] += 1
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    return stats
