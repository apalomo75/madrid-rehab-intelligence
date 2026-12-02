"""Build a private S59 copy and append traceable acquisition observations.

New records remain in a separate observation lane; the historical canonical
entities in S58 are preserved unchanged. Exact identifiers/domains only trigger
automatic duplicate labels.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from .session59_acquisition import _schema as _tracker_schema

BASE = Path(__file__).resolve().parents[2] / "data/private/session_58/master_session58.sqlite"
DEST = Path(__file__).resolve().parents[2] / "data/private/session_59/master_session59.sqlite"
ACQUISITION = Path(__file__).resolve().parents[2] / "data/private/session_59/acquisition"
TRACKER = (
    Path(__file__).resolve().parents[2]
    / "data/private/session_59/acquisition_tracker_session59_v2.sqlite"
)


def _domain(value: Any) -> str | None:
    value = str(value or "").strip()
    if not value:
        return None
    host = urlparse(value if "://" in value else f"https://{value}").netloc.casefold()
    return host.removeprefix("www.").split(":", 1)[0].strip(".") or None


def _text(value: Any) -> str | None:
    if isinstance(value, list):
        value = "; ".join(str(x) for x in value if x)
    result = str(value or "").strip()
    return result or None


def _records(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, dict):
        value = value.get("records") or value.get("new_records") or value.get("observations") or []
    return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def _source_for(path: Path, acquisition: Path) -> str:
    try:
        return str(path.resolve().relative_to(acquisition.resolve()))
    except ValueError:
        return path.name


def _entity_type(row: dict[str, Any], source: str) -> str:
    if row.get("program") and (
        "grant_amount_cents" in row
        or "amount_cents" in row
        or row.get("administrative_state")
        or row.get("administrative_status")
    ):
        return "grant_observation"
    raw = " ".join((str(row.get("entity_type") or ""), source)).casefold()
    if "admin" in raw or "administrator" in raw:
        return "administrator"
    if "rehab" in raw or "contractor" in raw:
        return "rehabilitator_candidate"
    if "communit" in raw or "community" in raw:
        return "community_reference"
    if "grant" in raw or "aid" in raw or "subv" in raw:
        return "grant_observation"
    return str(row.get("entity_type") or "reference")


def _schema(db: sqlite3.Connection) -> None:
    db.executescript("""
    CREATE TABLE IF NOT EXISTS session59_entity_observation (
      observation_id TEXT PRIMARY KEY,
      entity_type TEXT NOT NULL,
      display_name TEXT,
      legal_name TEXT,
      tax_id TEXT,
      phone TEXT,
      email TEXT,
      website TEXT,
      office_address TEXT,
      office_municipality TEXT,
      office_postal_code TEXT,
      declared_service_json TEXT NOT NULL,
      territorial_evidence_json TEXT NOT NULL,
      evidence_level TEXT NOT NULL CHECK(evidence_level IN ('A','B','C','D','X')),
      admission_status TEXT NOT NULL,
      source_name TEXT NOT NULL,
      source_record_id TEXT NOT NULL,
      source_url TEXT,
      checked_on TEXT,
      reuse_scope TEXT,
      fields_missing_json TEXT NOT NULL,
      payload_json TEXT NOT NULL,
      duplicate_type TEXT,
      duplicate_of TEXT,
      UNIQUE(source_name,source_record_id)
    );
    CREATE INDEX IF NOT EXISTS idx_s59_entity_type ON session59_entity_observation(entity_type,evidence_level);
    CREATE INDEX IF NOT EXISTS idx_s59_entity_tax ON session59_entity_observation(tax_id);
    CREATE INDEX IF NOT EXISTS idx_s59_entity_domain ON session59_entity_observation(website);
    CREATE TABLE IF NOT EXISTS session59_acquisition_source (
      source_name TEXT PRIMARY KEY,
      source_url TEXT,
      raw_records INTEGER NOT NULL,
      valid_records INTEGER NOT NULL,
      new_unique_entities INTEGER NOT NULL,
      duplicate_records INTEGER NOT NULL,
      contactable_records INTEGER NOT NULL,
      checked_on TEXT,
      restrictions TEXT,
      artifact_path TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS session59_grant_observation (
      grant_observation_id TEXT PRIMARY KEY, source_name TEXT NOT NULL, source_record_id TEXT NOT NULL,
      beneficiary_tax_id TEXT, beneficiary_name TEXT, address TEXT, municipality TEXT, program TEXT,
      amount_cents INTEGER, administrative_state TEXT NOT NULL, evidence_level TEXT NOT NULL,
      source_url TEXT NOT NULL, checked_on TEXT, reuse_scope TEXT, payload_json TEXT NOT NULL,
      UNIQUE(source_name,source_record_id)
    );
    CREATE TABLE IF NOT EXISTS session59_contract_observation (
      contract_observation_id TEXT PRIMARY KEY, source_name TEXT NOT NULL, source_record_id TEXT NOT NULL,
      company_tax_id TEXT, company_name TEXT NOT NULL, contract_reference TEXT, case_number TEXT,
      year_snapshot INTEGER, description TEXT, scope_classification TEXT, contract_status TEXT NOT NULL,
      source_url TEXT NOT NULL, checked_on TEXT, reuse_scope TEXT, payload_json TEXT NOT NULL,
      UNIQUE(source_name,source_record_id)
    );
    CREATE TABLE IF NOT EXISTS session59_community_candidate (
      community_candidate_id TEXT PRIMARY KEY, source_name TEXT NOT NULL, source_record_id TEXT NOT NULL,
      tax_id TEXT NOT NULL, address TEXT, municipality TEXT, identity_status TEXT NOT NULL,
      source_url TEXT NOT NULL, checked_on TEXT, evidence_level TEXT NOT NULL, reuse_scope TEXT,
      payload_json TEXT NOT NULL, UNIQUE(source_name,source_record_id)
    );
    """)


def _canonical_identity(db: sqlite3.Connection, entity_type: str) -> tuple[set[str], set[str]]:
    taxes: set[str] = set()
    domains: set[str] = set()
    if entity_type == "administrator":
        rows = db.execute("SELECT tax_id,website FROM administrator_desk").fetchall()
        rows += db.execute(
            "SELECT company_tax_id,website FROM professional WHERE role='administrator'"
        ).fetchall()
    elif entity_type == "rehabilitator_candidate":
        rows = db.execute(
            "SELECT company_tax_id,website FROM professional WHERE role='contractor'"
        ).fetchall()
    else:
        rows = []
    for tax, web in rows:
        if tax:
            taxes.add(str(tax).strip().upper())
        domain = _domain(web)
        if domain:
            domains.add(domain)
    # S58 flexible prospect lane is also part of the strong-dedupe baseline.
    for tax, web in db.execute(
        "SELECT tax_id,website FROM session58_acquisition_observation WHERE entity_type IN (?,?)",
        (entity_type, "administrator" if entity_type == "administrator" else entity_type),
    ):
        if tax:
            taxes.add(str(tax).strip().upper())
        domain = _domain(web)
        if domain:
            domains.add(domain)
    return taxes, domains


def _normalize(row: dict[str, Any], entity_type: str, source: str, index: int) -> dict[str, Any]:
    office = row.get("office") if isinstance(row.get("office"), dict) else {}
    terr = row.get("territorial_evidence") or row.get("territorial_relationships") or {}
    if not terr:
        terr = (
            row.get("territories") or row.get("declared_service_areas") or row.get("services") or []
        )
    contacts = row.get("contact") if isinstance(row.get("contact"), dict) else {}
    name = _text(
        row.get("display_name")
        or row.get("name")
        or row.get("contractor_name")
        or row.get("beneficiary_name")
        or row.get("legal_name")
        or row.get("title")
        or row.get("program")
        or row.get("source_record_id")
    )
    tax = _text(row.get("tax_id") or row.get("nif") or row.get("company_tax_id"))
    phone = row.get("phone") or contacts.get("phone")
    email = row.get("email") or contacts.get("email")
    website = row.get("website") or row.get("web") or contacts.get("website")
    if isinstance(phone, list):
        phone = phone[0] if phone else None
    source_url = row.get("url") or row.get("source_url") or row.get("evidence_url")
    sources = row.get("sources") or row.get("evidence") or []
    if isinstance(sources, dict):
        sources = [sources]
    if not source_url and sources:
        source_url = next(
            (x.get("url") for x in sources if isinstance(x, dict) and x.get("url")), None
        )
    level = str(row.get("admission_level") or row.get("evidence_level") or "D")
    if level not in {"A", "B", "C", "D", "X"}:
        level = "D"
    status = (
        row.get("status")
        or row.get("admission_status")
        or ("contact_usable" if phone or email or website else "prospect_pending_enrichment")
    )
    return {
        "entity_type": entity_type,
        "display_name": name,
        "legal_name": _text(row.get("legal_name") or row.get("company_name")),
        "tax_id": tax.upper() if tax else None,
        "phone": _text(phone),
        "email": _text(email),
        "website": _text(website),
        "office_address": _text(
            row.get("address") or row.get("office_address") or office.get("address")
        ),
        "office_municipality": _text(
            row.get("municipality_office") or row.get("municipality") or office.get("municipality")
        ),
        "office_postal_code": _text(row.get("postal_code") or office.get("postal_code")),
        "declared_service_json": json.dumps(
            row.get("declared_service_areas")
            or row.get("service_areas")
            or row.get("services")
            or [],
            ensure_ascii=False,
            sort_keys=True,
        ),
        "territorial_evidence_json": json.dumps(terr, ensure_ascii=False, sort_keys=True),
        "evidence_level": level,
        "admission_status": str(status),
        "source_record_id": str(
            row.get("record_id") or row.get("entity_id") or row.get("source_record_id") or index
        ),
        "source_url": _text(source_url),
        "checked_on": _text(row.get("checked_on") or row.get("date_checked")),
        "reuse_scope": _text(
            row.get("reuse_scope") or row.get("restriction") or row.get("license")
        ),
        "fields_missing_json": json.dumps(
            row.get("missing_fields") or row.get("fields_missing") or [], ensure_ascii=False
        ),
        "payload_json": json.dumps(row, ensure_ascii=False, sort_keys=True),
    }


def consolidate(
    base: Path = BASE,
    destination: Path = DEST,
    acquisition: Path = ACQUISITION,
    tracker: Path = TRACKER,
) -> dict[str, Any]:
    base, destination, acquisition = Path(base), Path(destination), Path(acquisition)
    if not base.is_file():
        raise FileNotFoundError(base)
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite existing S59 database: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    source_db = sqlite3.connect(base)
    output = sqlite3.connect(destination)
    source_db.backup(output)
    source_db.close()
    os.chmod(destination, 0o600)
    output.execute("PRAGMA foreign_keys=ON")
    _schema(output)
    if Path(tracker).is_file():
        _tracker_schema(output)
        output.execute("ATTACH DATABASE ? AS acquisition_tracker", (str(tracker),))
        for table in (
            "s59_source",
            "s59_search_batch",
            "s59_source_observation",
            "s59_municipality_index",
        ):
            exists = output.execute(
                "SELECT 1 FROM acquisition_tracker.sqlite_master WHERE type='table' AND name=?",
                (table,),
            ).fetchone()
            if exists:
                output.execute(
                    f"INSERT OR IGNORE INTO {table} SELECT * FROM acquisition_tracker.{table}"
                )
        output.commit()
        output.execute("DETACH DATABASE acquisition_tracker")
    total = {
        "raw_records": 0,
        "valid_records": 0,
        "new_unique_entities": 0,
        "duplicates": 0,
        "contactable": 0,
    }
    source_stats: dict[str, dict[str, Any]] = {}
    seen: dict[tuple[str, str], str] = {}
    files = (
        sorted(p for p in acquisition.rglob("records.json") if p.is_file())
        if acquisition.exists()
        else []
    )
    for path in files:
        source = _source_for(path, acquisition)
        try:
            rows = _records(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
        stats = {
            "raw": len(rows),
            "valid": 0,
            "new": 0,
            "duplicates": 0,
            "contactable": 0,
            "url": None,
        }
        for index, row in enumerate(rows, 1):
            typ = _entity_type(row, source)
            item = _normalize(row, typ, source, index)
            if not item["display_name"]:
                continue
            stats["valid"] += 1
            taxes, domains = _canonical_identity(output, typ)
            match = None
            tax = item["tax_id"]
            domain = _domain(item["website"])
            if tax and tax in taxes:
                match = "baseline_exact_tax_id"
            elif domain and domain in domains:
                match = "baseline_exact_domain"
            if typ == "grant_observation":
                # One community can receive multiple awards; deduplicate award
                # rows by their source case ID, never by beneficiary NIF.
                identity = (typ, f"source-award:{source}:{item['source_record_id']}")
            else:
                identity = (
                    typ,
                    f"tax:{tax}"
                    if tax
                    else f"domain:{domain}"
                    if domain
                    else f"source:{source}:{item['source_record_id']}",
                )
            match = match or seen.get(identity)
            observation_id = (
                "s59:"
                + hashlib.sha256(
                    f"{source}\0{item['source_record_id']}\0{typ}".encode()
                ).hexdigest()[:28]
            )
            output.execute(
                """INSERT OR IGNORE INTO session59_entity_observation VALUES
                (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    observation_id,
                    item["entity_type"],
                    item["display_name"],
                    item["legal_name"],
                    item["tax_id"],
                    item["phone"],
                    item["email"],
                    item["website"],
                    item["office_address"],
                    item["office_municipality"],
                    item["office_postal_code"],
                    item["declared_service_json"],
                    item["territorial_evidence_json"],
                    item["evidence_level"],
                    item["admission_status"],
                    source,
                    item["source_record_id"],
                    item["source_url"],
                    item["checked_on"],
                    item["reuse_scope"],
                    item["fields_missing_json"],
                    item["payload_json"],
                    match,
                    None,
                ),
            )
            if typ == "grant_observation" and item["source_url"]:
                output.execute(
                    """INSERT OR IGNORE INTO session59_grant_observation VALUES
                    (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        observation_id,
                        source,
                        item["source_record_id"],
                        item["tax_id"],
                        _text(row.get("name") or row.get("beneficiary_name")),
                        item["office_address"],
                        item["office_municipality"],
                        _text(row.get("program")),
                        row.get("grant_amount_cents", row.get("amount_cents")),
                        str(
                            row.get("administrative_state")
                            or row.get("administrative_status")
                            or row.get("status")
                            or "official_observation"
                        ),
                        item["evidence_level"],
                        item["source_url"],
                        item["checked_on"],
                        item["reuse_scope"],
                        item["payload_json"],
                    ),
                )
                if row.get("community_identity_status") and item["tax_id"]:
                    output.execute(
                        """INSERT OR IGNORE INTO session59_community_candidate VALUES
                        (?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (
                            observation_id,
                            source,
                            item["source_record_id"],
                            item["tax_id"],
                            item["office_address"],
                            item["office_municipality"],
                            str(row["community_identity_status"]),
                            item["source_url"],
                            item["checked_on"],
                            item["evidence_level"],
                            item["reuse_scope"],
                            item["payload_json"],
                        ),
                    )
            elif (
                typ == "rehabilitator_candidate"
                and row.get("contract_status")
                and item["source_url"]
            ):
                output.execute(
                    """INSERT OR IGNORE INTO session59_contract_observation VALUES
                    (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        observation_id,
                        source,
                        item["source_record_id"],
                        item["tax_id"],
                        str(item["display_name"]),
                        _text(row.get("contract_id") or row.get("contract_register_id")),
                        _text(row.get("case_number")),
                        row.get("year_snapshot"),
                        _text(row.get("description") or row.get("framework_description")),
                        _text(row.get("scope_classification")),
                        str(row["contract_status"]),
                        item["source_url"],
                        item["checked_on"],
                        item["reuse_scope"],
                        item["payload_json"],
                    ),
                )
            if match:
                stats["duplicates"] += 1
            else:
                stats["new"] += 1
                seen[identity] = observation_id
            if item["phone"] or item["email"] or item["website"]:
                stats["contactable"] += 1
            stats["url"] = stats["url"] or item["source_url"]
        source_stats[source] = stats
    for source, st in source_stats.items():
        output.execute(
            "INSERT OR REPLACE INTO session59_acquisition_source VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                source,
                st["url"],
                st["raw"],
                st["valid"],
                st["new"],
                st["duplicates"],
                st["contactable"],
                "2026-12-02",
                None,
                str(acquisition / source),
            ),
        )
        total["raw_records"] += st["raw"]
        total["valid_records"] += st["valid"]
        total["new_unique_entities"] += st["new"]
        total["duplicates"] += st["duplicates"]
        total["contactable"] += st["contactable"]
    output.commit()
    result = {
        **total,
        "sources": source_stats,
        "integrity_check": output.execute("PRAGMA integrity_check").fetchone()[0],
        "foreign_key_errors": len(output.execute("PRAGMA foreign_key_check").fetchall()),
        "baseline_administrators": output.execute(
            "SELECT count(*) FROM professional WHERE role='administrator'"
        ).fetchone()[0],
        "baseline_rehabilitators": output.execute(
            "SELECT count(*) FROM professional WHERE role='contractor'"
        ).fetchone()[0],
        "baseline_communities_H": output.execute(
            "SELECT count(*) FROM community WHERE nif LIKE 'H%' "
        ).fetchone()[0],
        "acquisition_batches": output.execute("SELECT count(*) FROM s59_search_batch").fetchone()[
            0
        ],
        "municipalities_indexed": output.execute(
            "SELECT count(*) FROM s59_municipality_index"
        ).fetchone()[0],
    }
    output.close()
    return result
