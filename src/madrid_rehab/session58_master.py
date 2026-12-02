"""Consolidate S58 acquisitions into a private, queryable copy of S57.

This module preserves incomplete but traceable prospects as observations. It
does not promote a prospect to S57's verified canonical tables and does not
infer service territories from office locations.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "data/private/session_57/master_session57.sqlite"
PRIVATE = ROOT / "data/private/session_58"
ACQUISITION = PRIVATE / "acquisition"
MASTER = PRIVATE / "master_session58.sqlite"


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _records(path: Path) -> list[dict[str, Any]]:
    value = _read_json(path)
    if isinstance(value, dict):
        value = value.get("records", [])
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


def _text(value: Any) -> str | None:
    if isinstance(value, list):
        value = "; ".join(str(x) for x in value if x)
    result = str(value).strip() if value is not None else ""
    return result or None


def _domain(value: Any) -> str | None:
    value = _text(value)
    if not value:
        return None
    host = urlparse(value if "://" in value else f"https://{value}").netloc.casefold()
    host = host.removeprefix("www.").split(":", 1)[0].strip(".")
    return host or None


def _schema(db: sqlite3.Connection) -> None:
    db.executescript("""
    CREATE TABLE IF NOT EXISTS session58_acquisition_observation (
      observation_id TEXT PRIMARY KEY,
      entity_type TEXT NOT NULL,
      display_name TEXT NOT NULL,
      legal_name TEXT,
      tax_id TEXT,
      phone TEXT,
      email TEXT,
      website TEXT,
      address TEXT,
      municipality TEXT,
      neighborhood TEXT,
      evidence_level TEXT NOT NULL,
      admission_status TEXT NOT NULL,
      source_name TEXT NOT NULL,
      source_record_id TEXT NOT NULL,
      source_url TEXT,
      checked_on TEXT,
      territorial_json TEXT NOT NULL,
      specialties_json TEXT NOT NULL,
      reuse_scope TEXT,
      payload_json TEXT NOT NULL,
      canonical_match TEXT,
      duplicate_of TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_s58_obs_type_muni
      ON session58_acquisition_observation(entity_type, municipality);
    CREATE INDEX IF NOT EXISTS idx_s58_obs_tax ON session58_acquisition_observation(tax_id);
    CREATE INDEX IF NOT EXISTS idx_s58_obs_website ON session58_acquisition_observation(website);
    CREATE TABLE IF NOT EXISTS session58_source_run (
      source_name TEXT PRIMARY KEY,
      source_url TEXT,
      checked_on TEXT,
      records_observed INTEGER NOT NULL,
      records_imported INTEGER NOT NULL,
      unique_entities INTEGER NOT NULL,
      duplicate_observations INTEGER NOT NULL,
      payload_json TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS session58_relation_observation (
      relation_id TEXT PRIMARY KEY,
      from_type TEXT NOT NULL,
      from_id TEXT NOT NULL,
      relation_type TEXT NOT NULL,
      to_type TEXT NOT NULL,
      to_id TEXT NOT NULL,
      evidence_level TEXT NOT NULL,
      source_name TEXT NOT NULL,
      source_url TEXT,
      checked_on TEXT,
      payload_json TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS session58_acquisition_checkpoint (
      source_name TEXT PRIMARY KEY,
      checkpoint_json TEXT NOT NULL
    );
    """)


def _canonical_keys(db: sqlite3.Connection, entity_type: str) -> tuple[set[str], set[str]]:
    tax_ids: set[str] = set()
    domains: set[str] = set()
    if entity_type == "administrator":
        for tax, web in db.execute("SELECT tax_id,website FROM administrator_desk"):
            if tax:
                tax_ids.add(str(tax).strip().upper())
            if _domain(web):
                domains.add(_domain(web) or "")
        for tax, web in db.execute(
            "SELECT company_tax_id,website FROM professional WHERE role='administrator'"
        ):
            if tax:
                tax_ids.add(str(tax).strip().upper())
            if _domain(web):
                domains.add(_domain(web) or "")
    elif entity_type == "rehabilitator":
        for tax, web in db.execute(
            "SELECT company_tax_id,website FROM professional WHERE role='contractor'"
        ):
            if tax:
                tax_ids.add(str(tax).strip().upper())
            if _domain(web):
                domains.add(_domain(web) or "")
    return tax_ids, domains


def _infer_type(path: Path, row: dict[str, Any]) -> str | None:
    text = " ".join((str(path.parent.name), str(path.stem), str(row.get("entity_type") or ""))).casefold()
    if row.get("entity_type") == "grant_reference" and row.get("residential_private_community_aid") is False:
        return "public_action_reference"
    if any(x in text for x in ("admin", "administrator", "rain")):
        return "administrator"
    if any(x in text for x in ("rehab", "contractor", "constructora", "empresa")):
        return "rehabilitator"
    if "communit" in text or "comunidad" in text:
        return "community_reference"
    if "grant" in text or "award" in text or "subv" in text or "aid" in text:
        return "grant_reference"
    return _text(row.get("entity_type"))


def _normalise(path: Path, row: dict[str, Any], index: int) -> dict[str, Any] | None:
    kind = _infer_type(path, row)
    if not kind:
        return None
    office = row.get("office") or row.get("office_location") or {}
    contact = row.get("contact") or {}
    name = _text(row.get("display_name") or row.get("name") or row.get("beneficiary_name") or row.get("title"))
    if not name:
        return None
    territories = row.get("territories") or row.get("territorial_relationships") or row.get("service_areas") or []
    if isinstance(territories, (str, dict)):
        territories = [territories]
    evidence = row.get("evidence") or []
    if isinstance(evidence, dict):
        evidence = [evidence]
    url = _text(row.get("source_url") or row.get("url") or row.get("evidence_url"))
    if not url and evidence:
        url = next((_text(item.get("url")) for item in evidence if isinstance(item, dict) and item.get("url")), None)
    status = _text(row.get("admission_status") or row.get("status"))
    if not status:
        if kind == "public_action_reference":
            status = "contextual_public_asset_action"
        elif kind == "community_reference":
            status = "community_reference_identity_not_reconciled"
        elif kind == "grant_reference":
            status = "official_aid_observation"
        else:
            status = "contact_usable" if any((row.get("phone"), row.get("email"), row.get("website"), contact.get("phone"), contact.get("email"), contact.get("website"))) else "prospect_pending_enrichment"
    return {
        "entity_type": kind,
        "display_name": name,
        "legal_name": _text(row.get("legal_name") or row.get("company_name")),
        "tax_id": (_text(row.get("tax_id") or row.get("nif") or row.get("identifier")) or "").upper() or None,
        "phone": _text(contact.get("phone") or row.get("phone") or row.get("phone_professional")),
        "email": _text(contact.get("email") or row.get("email") or row.get("email_professional")),
        "website": _text(contact.get("website") or row.get("website") or row.get("web")),
        "address": _text(row.get("office_address") or row.get("address") or office.get("address")),
        "municipality": _text(row.get("municipality_of_office") or row.get("municipality") or office.get("municipality")),
        "neighborhood": _text(row.get("neighborhood") or row.get("barrio") or office.get("neighborhood")),
        "evidence_level": _text(row.get("evidence_level") or row.get("admission_level") or "D"),
        "admission_status": status,
        "source_record_id": _text(row.get("source_record_id") or row.get("source_id") or row.get("record_id") or row.get("entity_id")) or str(index),
        "source_url": url,
        "checked_on": _text(row.get("checked_on") or row.get("date_checked")),
        "territorial_json": json.dumps(territories, ensure_ascii=False, sort_keys=True),
        "specialties_json": json.dumps(row.get("specialties") or row.get("services") or [], ensure_ascii=False, sort_keys=True),
        "reuse_scope": _text(row.get("reuse_scope") or row.get("restriction") or row.get("license")),
        "payload_json": json.dumps(row, ensure_ascii=False, sort_keys=True),
    }


def _source_name(path: Path) -> str:
    try:
        return str(path.parent.relative_to(ACQUISITION)) + "/" + path.name
    except ValueError:
        return path.name


def import_observations(db: sqlite3.Connection, paths: Iterable[Path]) -> dict[str, int]:
    counts = {"records_observed": 0, "records_imported": 0, "unique_entities": 0, "duplicate_observations": 0}
    seen: dict[tuple[str, str], str] = {}
    sources: dict[str, list[dict[str, Any]]] = {}
    for path in sorted({Path(x) for x in paths}):
        if not path.is_file() or path.suffix.casefold() != ".json":
            continue
        if path.name.lower() in {"metrics.json", "source_access.json", "source_access_register.json", "checkpoint.json"}:
            continue
        try:
            rows = _records(path)
        except (json.JSONDecodeError, OSError):
            continue
        source = _source_name(path)
        for index, row in enumerate(rows, 1):
            counts["records_observed"] += 1
            record = _normalise(path, row, index)
            if not record:
                continue
            kind = record["entity_type"]
            tax = record["tax_id"]
            domain = _domain(record["website"])
            canonical_tax, canonical_domains = _canonical_keys(db, kind)
            match = None
            if tax and tax in canonical_tax:
                match = "canonical_tax_id_match"
            elif domain and domain in canonical_domains:
                match = "canonical_domain_match"
            key = (kind, f"tax:{tax}" if tax else f"domain:{domain}" if domain else f"source:{source}:{record['source_record_id']}")
            duplicate = seen.get(key)
            if not duplicate and match:
                duplicate = match
            stable = hashlib.sha256(f"{source}\0{record['source_record_id']}\0{kind}".encode()).hexdigest()[:24]
            oid = f"s58:{stable}"
            status = "duplicate_observation" if duplicate else record["admission_status"]
            db.execute(
                """INSERT OR IGNORE INTO session58_acquisition_observation
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (oid, kind, record["display_name"], record["legal_name"], record["tax_id"], record["phone"],
                 record["email"], record["website"], record["address"], record["municipality"], record["neighborhood"],
                 record["evidence_level"], status, source, record["source_record_id"], record["source_url"],
                 record["checked_on"], record["territorial_json"], record["specialties_json"], record["reuse_scope"],
                 record["payload_json"], match, duplicate),
            )
            project_rows = row.get("projects") or row.get("works") or []
            if isinstance(project_rows, dict):
                project_rows = [project_rows]
            if kind == "rehabilitator" and isinstance(project_rows, list):
                for project in project_rows:
                    if not isinstance(project, dict):
                        continue
                    project_id = _text(project.get("contract_ref") or project.get("project_id") or project.get("source_id"))
                    if not project_id:
                        continue
                    relation_id = "s58:work:" + hashlib.sha256(f"{oid}\0{project_id}".encode()).hexdigest()[:24]
                    db.execute(
                        "INSERT OR IGNORE INTO session58_relation_observation "
                        "(relation_id,from_type,from_id,relation_type,to_type,to_id,evidence_level,source_name,source_url,checked_on,payload_json) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (relation_id, "rehabilitator_observation", oid, "contract_award_attributed",
                         "public_housing_contract", project_id, "C_award_not_execution", source,
                         _text(project.get("source_url")) or record["source_url"], record["checked_on"],
                         json.dumps(project, ensure_ascii=False, sort_keys=True)),
                    )
            seen.setdefault(key, oid)
            counts["records_imported"] += 1
            if duplicate:
                counts["duplicate_observations"] += 1
            else:
                counts["unique_entities"] += 1
            sources.setdefault(source, []).append(row)
    for source, rows in sources.items():
        urls = [_text(r.get("source_url") or r.get("url")) for r in rows]
        total, duplicates = db.execute(
            "SELECT count(*),sum(CASE WHEN duplicate_of IS NOT NULL THEN 1 ELSE 0 END) "
            "FROM session58_acquisition_observation WHERE source_name=?", (source,)
        ).fetchone()
        db.execute(
            "INSERT OR REPLACE INTO session58_source_run VALUES (?,?,?,?,?,?,?,?)",
            (source, next((u for u in urls if u), None), None, len(rows), total,
             total - (duplicates or 0), duplicates or 0,
             json.dumps({"path": source}, ensure_ascii=False)),
        )
    return counts


def _promote_verified_admins(db: sqlite3.Connection) -> int:
    """Promote only A-level administrator evidence with a published tax ID.

    Lower evidence levels stay in the flexible observation lane. Office
    municipality is stored as text from the source and is never used to infer
    service areas or a municipality code.
    """
    promoted = 0
    rows = db.execute(
        "SELECT observation_id,display_name,legal_name,tax_id,phone,email,website,address,municipality,"
        "evidence_level,source_name,source_record_id,source_url,checked_on,specialties_json,payload_json "
        "FROM session58_acquisition_observation WHERE entity_type='administrator' "
        "AND evidence_level IN ('A','A_verified','verified') AND tax_id IS NOT NULL "
        "AND website IS NOT NULL ORDER BY observation_id"
    ).fetchall()
    for (oid, name, legal, tax_id, phone, email, website, address, municipality, level,
         source_name, source_id, source_url, checked_on, services_json, payload_json) in rows:
        payload = json.loads(payload_json)
        evidence = payload.get("evidence") or []
        first_party = any(
            isinstance(item, dict)
            and "first_party" in str(item.get("type", "")).casefold()
            and ("administrator" in " ".join(str(v) for v in item.get("fields", [])).casefold()
                 or "administration" in " ".join(str(v) for v in item.get("fields", [])).casefold()
                 or "administration" in str(item.get("source", "")).casefold())
            for item in evidence
        )
        if not first_party:
            continue
        tax_id = str(tax_id).strip().upper()
        if db.execute(
            "SELECT 1 FROM administrator_desk WHERE upper(tax_id)=? UNION ALL "
            "SELECT 1 FROM professional WHERE role='administrator' AND upper(company_tax_id)=? LIMIT 1",
            (tax_id, tax_id),
        ).fetchone():
            continue
        pid = "s58:admin:" + tax_id
        desk_id = "s58:desk:" + tax_id
        db.execute(
            "INSERT INTO professional(id,role,name,legal_name,company_tax_id,address,postal_code,phone,email,website,services_json) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (pid, "administrator", name, legal, tax_id, address,
             (payload.get("office") or {}).get("postal_code"), phone, email, website,
             services_json if services_json not in ("", "null") else "[]"),
        )
        db.execute(
            "INSERT INTO administrator_desk(desk_id,source_professional_id,display_name,entity_form,legal_name,tax_id,website,checked_on) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (desk_id, pid, name, "company", legal, tax_id, website, checked_on or "2026-12-02"),
        )
        if address:
            office_id = "s58:office:" + hashlib.sha256(f"{tax_id}\0{address}".encode()).hexdigest()[:20]
            address_key = hashlib.sha256(f"{municipality or ''}\0{address.casefold()}".encode()).hexdigest()
            office_url = source_url or website
            db.execute(
                "INSERT OR IGNORE INTO property(id,kind,label,municipality,cadastral_reference) VALUES (?,?,?,?,?)",
                (office_id, "administrator_office", address, None, None),
            )
            db.execute(
                "INSERT OR IGNORE INTO administrator_office(office_id,address_key,address,postal_code,municipality_code,district_code,neighborhood_code,latitude,longitude,checked_on,source_url,census_local_id,location_quality) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (office_id, address_key, address,
                 (payload.get("office") or {}).get("postal_code"), None, None, None, None, None,
                 checked_on or "2026-12-02", office_url, None, "first_party_address_municipality_text_only"),
            )
            db.execute(
                "INSERT OR IGNORE INTO administrator_desk_office(desk_id,office_id,source_id,quality,source_url,checked_on) "
                "VALUES (?,?,?,?,?,?)",
                (desk_id, office_id, source_id, "first_party_published", office_url, checked_on or "2026-12-02"),
            )
        db.execute(
            "INSERT OR IGNORE INTO observation(source,source_id,record_type,entity_id,url,checked_on,updated_on,reuse_scope,payload_json) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            ("session58_admin", source_id, "professional", pid, source_url or website,
             checked_on, None, payload.get("reuse_scope", "private_internal"), payload_json),
        )
        db.execute(
            "UPDATE session58_acquisition_observation SET canonical_match=?,admission_status='verified_canonical_integrated' WHERE observation_id=?",
            (pid, oid),
        )
        promoted += 1
    return promoted


def consolidate(destination: Path = MASTER, base: Path = BASE, acquisition: Path = ACQUISITION) -> dict[str, Any]:
    destination, base, acquisition = Path(destination), Path(base), Path(acquisition)
    if not base.is_file():
        raise FileNotFoundError(base)
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite S58 database: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    shutil.copy2(base, destination)
    os.chmod(destination, 0o600)
    db = sqlite3.connect(destination)
    db.execute("PRAGMA foreign_keys=ON")
    _schema(db)
    files = list(acquisition.rglob("*.json")) if acquisition.exists() else []
    imported = import_observations(db, files)
    imported["new_verified_administrators_canonical"] = _promote_verified_admins(db)
    db.commit()
    result = {
        "base": str(base), "destination": str(destination), **imported,
        "integrity_check": db.execute("PRAGMA integrity_check").fetchone()[0],
        "foreign_key_errors": len(db.execute("PRAGMA foreign_key_check").fetchall()),
        "s57_admin_canonical": db.execute("SELECT count(*) FROM professional WHERE role='administrator'").fetchone()[0],
        "s57_rehabilitator_canonical": db.execute("SELECT count(*) FROM professional WHERE role='contractor'").fetchone()[0],
        "s57_communities_h": db.execute("SELECT count(*) FROM community WHERE nif LIKE 'H%'").fetchone()[0],
        "s57_bdns_grants": db.execute("SELECT count(DISTINCT grant_id) FROM grant_observation WHERE record_type='grant' AND source LIKE 'bdns%'").fetchone()[0],
    }
    db.close()
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=BASE)
    parser.add_argument("--destination", type=Path, default=MASTER)
    parser.add_argument("--acquisition-dir", type=Path, default=ACQUISITION)
    args = parser.parse_args()
    print(json.dumps(consolidate(args.destination, args.base, args.acquisition_dir), indent=2))


if __name__ == "__main__":
    main()
