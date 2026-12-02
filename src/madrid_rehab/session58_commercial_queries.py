"""Read-only queries across S57 canonical entities and S58 acquisition lanes."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from madrid_rehab.session56_commercial_queries import list_professionals as _s56_professionals


def _json(value: str | None) -> Any:
    try:
        return json.loads(value) if value else []
    except (TypeError, json.JSONDecodeError):
        return []


def _matches_territory(record: dict[str, Any], query: str | None) -> bool:
    if not query:
        return True
    target = query.casefold().strip()
    values = [record.get("municipality"), record.get("neighborhood"), record.get("district")]
    for collection in (record.get("territories") or [], record.get("projects") or []):
        if isinstance(collection, dict):
            collection = [collection]
        if isinstance(collection, list):
            for item in collection:
                if isinstance(item, dict):
                    values.extend((item.get("municipality"), item.get("neighborhood"), item.get("district"), item.get("label")))
                elif isinstance(item, str):
                    values.append(item)
    return any(target == str(value).casefold().strip() for value in values if value)


def _contact(record: dict[str, Any]) -> bool:
    return any(str(record.get(field) or "").strip() for field in ("phone", "email", "website"))


def list_professionals(
    db: sqlite3.Connection,
    *,
    role: str,
    municipality: str | None = None,
    contact_only: bool = False,
    evidence_levels: set[str] | None = None,
    include_canonical: bool = True,
    include_candidates: bool = True,
) -> list[dict[str, Any]]:
    """List professionals without upgrading evidence or inventing geography.

    ``role`` is ``administrator`` or ``rehabilitator``. Municipality matching
    uses exact labels/codes present in source observations and canonical fields.
    Service territory remains an explicit evidence item.
    """
    if role not in {"administrator", "rehabilitator"}:
        raise ValueError("role must be administrator or rehabilitator")
    rows: list[dict[str, Any]] = []
    if include_canonical:
        rows.extend(_s56_professionals(db, role=role, include_unresolved=True, public_safe=False))
        canonical_rows = [r for r in rows if r.get("status") == "verified_canonical"]
        by_tax = {str(r.get("tax_id") or "").upper(): r for r in canonical_rows if r.get("tax_id")}
        by_domain: dict[str, dict[str, Any]] = {}
        for r in canonical_rows:
            website = str(r.get("website") or "").casefold().removeprefix("https://").removeprefix("http://").removeprefix("www.").split("/", 1)[0]
            if website:
                by_domain[website] = r
        if _has_table(db, "session58_acquisition_observation"):
            for item in db.execute(
                "SELECT tax_id,phone,email,website,address,municipality,neighborhood,evidence_level,"
                "source_name,source_url,checked_on FROM session58_acquisition_observation "
                "WHERE entity_type=? AND canonical_match IS NOT NULL", (role,)
            ):
                tax, phone, email, web, address, muni, neighborhood, level, source, url, checked = item
                target = by_tax.get(str(tax or "").upper()) if tax else None
                if target is None and web:
                    domain = str(web).casefold().removeprefix("https://").removeprefix("http://").removeprefix("www.").split("/", 1)[0]
                    target = by_domain.get(domain)
                if target is None:
                    continue
                for field, value in (("phone", phone), ("email", email), ("website", web), ("address", address), ("municipality", muni)):
                    if value and not target.get(field):
                        target[field] = value
                if muni or neighborhood or address:
                    target.setdefault("territories", []).append({
                        "type": "office", "municipality": muni, "neighborhood": neighborhood,
                        "address": address, "evidence": level, "source_url": url,
                        "checked_on": checked, "source": source,
                    })
    if include_candidates:
        common_columns = ["observation_id", "entity_type", "display_name", "legal_name", "tax_id", "phone", "email",
                          "website", "address", "municipality", "neighborhood", "evidence_level", "admission_status",
                          "source_name", "source_record_id", "source_url", "checked_on", "territorial_json",
                          "specialties_json", "reuse_scope", "payload_json", "canonical_match", "duplicate_of"]
        table_rows = db.execute(
            "SELECT observation_id,entity_type,display_name,legal_name,tax_id,phone,email,website,office_address AS address,"
            "office_municipality AS municipality,NULL AS neighborhood,evidence_level,admission_status,source_name,"
            "source_id AS source_record_id,source_url,checked_on,territorial_json,specialties_json,NULL AS reuse_scope,"
            "payload_json,canonical_match,duplicate_of "
            "FROM session57_professional_observation WHERE entity_type=? AND duplicate_of IS NULL AND canonical_match=0",
            (role,),
        ).fetchall()
        for r in table_rows:
            x = dict(zip(common_columns, r, strict=True))
            rows.append({"entity_id": f"s57:{x['observation_id']}", "entity_type": role,
                         "name": x["display_name"], "legal_name": x["legal_name"], "tax_id": x["tax_id"],
                         "phone": x["phone"], "email": x["email"], "website": x["website"],
                         "address": x["address"], "municipality": x["municipality"],
                         "neighborhood": None, "territories": _json(x["territorial_json"]),
                         "specialties": _json(x["specialties_json"]), "evidence_level": x["evidence_level"],
                         "status": x["admission_status"], "source": x["source_name"],
                         "source_id": x["source_record_id"], "source_url": x["source_url"],
                         "checked_on": x["checked_on"], "privacy_scope": "private_internal"})
        if _has_table(db, "session58_acquisition_observation"):
            for r in db.execute(
                "SELECT observation_id,entity_type,display_name,legal_name,tax_id,phone,email,website,address,municipality,"
                "neighborhood,evidence_level,admission_status,source_name,source_record_id,source_url,checked_on,"
                "territorial_json,specialties_json,reuse_scope,payload_json,canonical_match,duplicate_of "
                "FROM session58_acquisition_observation WHERE entity_type=? AND duplicate_of IS NULL "
                "AND canonical_match IS NULL", (role,)
            ):
                x = dict(zip(common_columns, r, strict=True))
                rows.append({"entity_id": f"s58:{x['observation_id']}", "entity_type": role,
                             "name": x["display_name"], "legal_name": x["legal_name"], "tax_id": x["tax_id"],
                             "phone": x["phone"], "email": x["email"], "website": x["website"],
                             "address": x["address"], "municipality": x["municipality"],
                             "neighborhood": x["neighborhood"], "territories": _json(x["territorial_json"]),
                             "specialties": _json(x["specialties_json"]), "evidence_level": x["evidence_level"],
                             "status": x["admission_status"], "source": x["source_name"],
                             "source_id": x["source_record_id"], "source_url": x["source_url"],
                             "checked_on": x["checked_on"], "privacy_scope": x["reuse_scope"] or "private_internal"})
    selected = []
    for row in rows:
        if evidence_levels and row.get("evidence_level") not in evidence_levels:
            continue
        if contact_only and not _contact(row):
            continue
        if municipality and not _matches_territory(row, municipality):
            continue
        selected.append({**row, "contact_available": _contact(row)})
    return selected


def list_community_references(db: sqlite3.Connection, *, municipality: str | None = None) -> list[dict[str, Any]]:
    """Return verified-H communities and distinct S57/S58 documentary references."""
    rows = [{"community_id": nif, "name": name, "nif": nif, "evidence_level": "A", "status": "verified_nif_h"}
            for nif, name in db.execute("SELECT nif,name FROM community WHERE nif LIKE 'H%' ORDER BY name")]
    if _has_table(db, "session57_community_award_observation"):
        for r in db.execute(
            "SELECT observation_id,beneficiary_id,beneficiary_name,address_text,municipality,program,source_url,evidence,quality "
            "FROM session57_community_award_observation ORDER BY observation_id"
        ):
            oid, nif, name, address, muni, program, url, evidence, quality = r
            if nif and db.execute("SELECT 1 FROM community WHERE nif=?", (nif,)).fetchone():
                continue
            rows.append({"community_id": f"s57:{oid}", "name": name, "nif": nif, "address": address,
                         "municipality": muni, "program": program, "source_url": url,
                         "evidence": evidence, "evidence_level": quality or "D", "status": "beneficiary_reference"})
    if _has_table(db, "session58_acquisition_observation"):
        for r in db.execute(
            "SELECT observation_id,display_name,tax_id,address,municipality,source_url,evidence_level,admission_status "
            "FROM session58_acquisition_observation WHERE entity_type='community_reference'"
        ):
            oid, name, nif, address, muni, url, level, status = r
            rows.append({"community_id": f"s58:{oid}", "name": name, "nif": nif, "address": address,
                         "municipality": muni, "source_url": url, "evidence_level": level, "status": status})
    return [r for r in rows if not municipality or str(r.get("municipality") or "").casefold() == municipality.casefold()]


def list_confirmed_property_links(
    db: sqlite3.Connection, *, municipality: str | None = None, relation_type: str | None = None
) -> list[dict[str, Any]]:
    """List documentary community/grant→parcel links without fuzzy joins."""
    sql = (
        "SELECT r.type,r.from_id,r.to_id,p.label,p.municipality,p.cadastral_reference,r.quality,"
        "r.source,r.source_id,r.record_type,r.url,r.checked_on,r.occurred_on "
        "FROM relation r JOIN property p ON p.id=r.to_id "
        "WHERE r.type IN ('community_property','grant_property') AND r.quality='confirmed_parcel'"
    )
    args: list[str] = []
    if relation_type:
        sql += " AND r.type=?"
        args.append(relation_type)
    if municipality:
        sql += " AND p.municipality=?"
        args.append(municipality)
    sql += " ORDER BY p.municipality,r.type,r.from_id,r.to_id,r.source"
    columns = ["relation_type", "entity_id", "property_id", "property_label", "municipality",
               "cadastral_reference", "evidence_level", "source", "source_record_id",
               "record_type", "source_url", "checked_on", "occurred_on"]
    return [dict(zip(columns, row, strict=True)) for row in db.execute(sql, args)]


def list_residential_aid_observations(
    db: sqlite3.Connection, *, municipality: str | None = None
) -> list[dict[str, Any]]:
    """Return S57 residential-program source rows, not all BDNS concessions."""
    if not _has_table(db, "session57_community_award_observation"):
        return []
    rows = []
    query = (
        "SELECT observation_id,source_name,beneficiary_id,beneficiary_name,address_text,municipality,program,"
        "call_id,bdns_id,administrative_status,amount_cents,decision_date,source_url,quality,payload_json "
        "FROM session57_community_award_observation WHERE source_name LIKE 'Ayuntamiento de Madrid%' "
        "OR source_name LIKE 'Torrej%' ORDER BY source_name,observation_id"
    )
    columns = ["observation_id", "source_name", "beneficiary_id", "beneficiary_name", "address",
               "municipality", "program", "call_id", "bdns_id", "administrative_status",
               "amount_cents", "decision_date", "source_url", "evidence_quality", "payload_json"]
    for row in db.execute(query):
        record = dict(zip(columns, row, strict=True))
        if municipality and str(record.get("municipality") or "").casefold() != municipality.casefold():
            continue
        record["payload"] = _json(record.pop("payload_json"))
        rows.append(record)
    return rows


def _has_table(db: sqlite3.Connection, table: str) -> bool:
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None
