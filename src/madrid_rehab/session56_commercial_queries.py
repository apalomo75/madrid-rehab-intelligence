"""Private commercial directory queries over the S56 SQLite schema.

Incomplete, source-attributed prospects are queryable alongside canonical
records. The returned rows remain private and never infer service areas from
office proximity.
"""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any
from urllib.parse import urlparse


def _json(value: str | None) -> dict[str, Any]:
    if not value:
        return {}
    try:
        result = json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return {}
    return result if isinstance(result, dict) else {}


def _json_value(value: str | None) -> Any:
    if not value:
        return []
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return []


def _domain(value: str | None) -> str:
    if not value:
        return ""
    text = str(value).strip()
    return urlparse(text if "://" in text else f"https://{text}").netloc.casefold().removeprefix("www.")


def _norm(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").casefold()).strip()


def _restricted(row: dict[str, Any]) -> bool:
    restriction = _norm(row.get("restriction"))
    payload = row.get("payload") or {}
    scope = _norm(payload.get("reuse_scope") or payload.get("reuse_note") or payload.get("restriction_note"))
    terms = f"{restriction} {scope}"
    return any(token in terms for token in ("prohibid", "not permitted", "no reuse", "no reutiliz", "redistribution prohibited"))


def _public_licensed(row: dict[str, Any]) -> bool:
    payload = row.get("payload") or {}
    scope = _norm(row.get("restriction") or payload.get("reuse_scope") or payload.get("reuse_note"))
    return any(token in scope for token in ("cc by", "cc0", "open data", "redistribution allowed"))


def _has_table(db: sqlite3.Connection, name: str) -> bool:
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def _s56_enrichments(db: sqlite3.Connection) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    if not _has_table(db, "session56_enrichment_record"):
        return grouped
    for r in db.execute(
        "SELECT target_id,canonical_id,entity_type,display_name,evidence_level,status,phone,email,website,address,municipality,neighborhood,specialties_json,territories_json,source_urls_json,checked_on,fields_missing_json,restriction,payload_json FROM session56_enrichment_record ORDER BY checked_on,record_id"
    ):
        target, canonical, kind, display_name, level, status, phone, email, website, address, municipality, neighborhood, specialties, territories, urls, checked, missing, restriction, payload = r
        grouped.setdefault(target, []).append({
            "target_id": target, "canonical_id": canonical, "entity_type": kind, "display_name": display_name,
            "evidence_level": level, "status": status, "phone": phone, "email": email,
            "website": website, "address": address, "municipality": municipality,
            "neighborhood": neighborhood, "specialties": _json_value(specialties),
            "territories": _json_value(territories), "source_urls": _json_value(urls),
            "checked_on": checked, "fields_missing": _json_value(missing),
            "restriction": restriction, "payload": _json(payload),
        })
    return grouped


def _contact_available(row: dict[str, Any]) -> bool:
    return any(str(row.get(field) or "").strip() for field in ("phone", "email", "website"))


def _make_record(
    *, entity_id: str, kind: str, name: str, level: str, status: str, phone: str | None = None,
    email: str | None = None, website: str | None = None, address: str | None = None,
    municipality: str | None = None, neighborhood: str | None = None,
    specialties: Any = None, territorial_type: str | None = None,
    territories: list[dict[str, Any]] | None = None, source_url: str | None = None,
    checked_on: str | None = None, source_id: str | None = None, missing: list[str] | None = None,
    restriction: str | None = None, payload: dict[str, Any] | None = None,
    canonical_id: str | None = None,
) -> dict[str, Any]:
    return {
        "entity_id": entity_id, "entity_type": kind, "name": name, "evidence_level": level,
        "status": status, "canonical_id": canonical_id, "phone": phone, "email": email,
        "website": website, "address": address, "municipality": municipality,
        "neighborhood": neighborhood, "specialties": specialties or [],
        "territorial_type": territorial_type, "territories": territories or [],
        "source_url": source_url, "checked_on": checked_on, "source_id": source_id,
        "fields_missing": missing or [], "restriction": restriction, "payload": payload or {},
        "contact_available": _contact_available({"phone": phone, "email": email, "website": website}),
        "privacy_scope": "private_internal",
    }


def _canonical_professionals(db: sqlite3.Connection) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    linked_professional_ids: set[str] = set()
    desks = db.execute(
        "SELECT d.desk_id,d.display_name,d.legal_name,d.tax_id,d.website,d.source_professional_id,p.phone,p.email,p.services_json "
        "FROM administrator_desk d LEFT JOIN professional p ON p.id=d.source_professional_id ORDER BY d.desk_id"
    ).fetchall()
    for r in desks:
        desk_id, name, legal, tax_id, web, source_pid, phone, email, services = r
        offices, territories = [], []
        for office in db.execute(
            "SELECT o.address,o.municipality_code,o.district_code,o.neighborhood_code,o.postal_code,o.location_quality,o.source_url "
            "FROM administrator_desk_office l JOIN administrator_office o ON o.office_id=l.office_id WHERE l.desk_id=?",
            (desk_id,),
        ):
            address, municipality, district, neighborhood, postal, quality, url = office
            office_row = {"type": "office", "address": address, "municipality_code": municipality,
                          "district_code": district, "neighborhood_code": neighborhood,
                          "postal_code": postal, "evidence": quality, "source_url": url}
            offices.append(office_row)
            territories.append(office_row)
        for area in db.execute(
            "SELECT scope,area_label,territory_code,quality,source_url FROM administrator_service_area WHERE desk_id=?",
            (desk_id,),
        ):
            scope, label, code, quality, url = area
            territories.append({"type": "service_area_" + str(scope), "label": label,
                                "territory_code": code, "evidence": quality, "source_url": url})
        person = db.execute("SELECT address,postal_code FROM professional WHERE id=?", (source_pid,)).fetchone() if source_pid else None
        address = (offices[0].get("address") if offices else None) or (person[0] if person else None)
        municipality_code = next((x.get("municipality_code") for x in offices if x.get("municipality_code")), None)
        records.append(_make_record(
            entity_id=desk_id, kind="administrator", name=name or legal or desk_id,
            level="A", status="verified_canonical", phone=phone, email=email,
            website=web or ("" if not source_pid else db.execute("SELECT website FROM professional WHERE id=?", (source_pid,)).fetchone()[0]),
            address=address, municipality=municipality_code, specialties=_json_value(services),
            territories=territories, territorial_type="office_or_declared_service", source_id=source_pid,
            source_url=next((x.get("source_url") for x in territories if x.get("source_url")), None),
            payload={"legal_name": legal, "tax_id": tax_id, "entity_form": db.execute("SELECT entity_form FROM administrator_desk WHERE desk_id=?", (desk_id,)).fetchone()[0]}
        ))
        if source_pid:
            linked_professional_ids.add(source_pid)
    # Preserve canonical administrator profiles that were not normalized into
    # an administrator_desk in earlier sessions.
    for r in db.execute(
        "SELECT id,name,legal_name,company_tax_id,address,postal_code,phone,email,website,services_json FROM professional WHERE role='administrator' ORDER BY id"
    ):
        pid, name, legal, tax_id, address, postal, phone, email, website, services = r
        if pid in linked_professional_ids:
            continue
        territories = []
        for rel_type, to_id, quality, url, checked in db.execute(
            "SELECT type,to_id,quality,url,checked_on FROM relation WHERE from_id=? AND type LIKE 'professional_territory:%'",
            (pid,),
        ):
            prop = db.execute("SELECT label,municipality FROM property WHERE id=?", (to_id,)).fetchone()
            territories.append({"type": rel_type.removeprefix("professional_territory:"),
                                "label": prop[0] if prop else to_id,
                                "municipality": prop[1] if prop else None,
                                "evidence": quality, "source_url": url, "checked_on": checked})
        records.append(_make_record(
            entity_id=pid, kind="administrator", name=name or legal or pid,
            level="A", status="verified_canonical", phone=phone, email=email, website=website,
            address=address, specialties=_json_value(services), territorial_type="office_or_service_documented",
            territories=territories, source_id=pid,
            payload={"legal_name": legal, "tax_id": tax_id, "postal_code": postal},
        ))
    for r in db.execute(
        "SELECT id,name,legal_name,company_tax_id,address,postal_code,phone,email,website,services_json FROM professional WHERE role='contractor' ORDER BY id"
    ):
        entity_id, name, legal, tax_id, address, postal, phone, email, website, services = r
        records.append(_make_record(
            entity_id=entity_id, kind="rehabilitator", name=name or legal or entity_id,
            level="A", status="verified_canonical", phone=phone, email=email, website=website,
            address=address, municipality=None, specialties=_json_value(services),
            territorial_type="office_address" if address else None,
            territories=([{"type": "office_address", "address": address, "postal_code": postal,
                           "evidence": "canonical professional record"}] if address else []),
            source_id=entity_id, payload={"legal_name": legal, "tax_id": tax_id}
        ))
    enrichments = _s56_enrichments(db)
    for record in records:
        additions = enrichments.get(record["entity_id"], [])
        if not additions:
            continue
        record["source_evidence"] = []
        record["contact_alternatives"] = []
        for update in additions:
            for url in update.get("source_urls", []):
                record["source_evidence"].append({"url": url, "checked_on": update.get("checked_on"),
                                                   "quality": update.get("payload", {}).get("evidence", [])})
            for field in ("phone", "email", "website"):
                value = update.get(field)
                if value and value != record.get(field):
                    record["contact_alternatives"].append({"field": field, "value": value,
                        "source_urls": update.get("source_urls", []), "checked_on": update.get("checked_on")})
                    if not record.get(field):
                        record[field] = value
                        record["contact_available"] = True
            if update.get("address") and not record.get("address"):
                record["address"] = update["address"]
            for territory in update.get("territories", []):
                record["territories"].append(territory)
    return records


def _add_territory(db: sqlite3.Connection, record: dict[str, Any], typ: str, label: str | None,
                   source_url: str | None, checked_on: str | None, evidence: str | None) -> None:
    if not label and not source_url:
        return
    record["territories"].append({"type": typ, "label": label, "source_url": source_url,
                                  "checked_on": checked_on, "evidence": evidence})


def _prospect_records(db: sqlite3.Connection) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    enrichments = _s56_enrichments(db)
    for r in db.execute("SELECT * FROM session55b_prospect ORDER BY entity_type,prospect_id"):
        (prospect_id, kind, name, level, status, canonical_id, source_id, source_url, checked_on,
         territorial_type, territorial_label, evidence_type, missing_json, restriction, payload_json) = r
        payload = _json(payload_json)
        contact = payload.get("contact") or payload.get("professional_contact") or {}
        location = payload.get("location") or payload.get("office") or {}
        if isinstance(location, list):
            location = location[0] if location else {}
        website = payload.get("website") or payload.get("web") or contact.get("website") or contact.get("web")
        phone = payload.get("phone") or contact.get("phone")
        email = payload.get("email") or contact.get("email")
        address = payload.get("address") or location.get("address") or location.get("office_claim") or location.get("address_observed")
        municipality = payload.get("municipality") or location.get("municipality") or location.get("municipality_observed")
        specialties = payload.get("specialties") or payload.get("services_claimed") or payload.get("services") or []
        if isinstance(specialties, str):
            specialties = [specialties]
        updates = enrichments.get(prospect_id, [])
        latest = updates[-1] if updates else {}
        for field in ("phone", "email", "website", "address", "municipality", "neighborhood"):
            if latest.get(field):
                if field in {"phone", "email", "website"} and payload.get("contact"):
                    contact[field] = latest[field]
                elif field in {"phone", "email", "website"}:
                    payload[field] = latest[field]
                elif field == "address":
                    address = latest[field]
                elif field == "municipality":
                    municipality = latest[field]
                else:
                    payload["neighborhood"] = latest[field]
        if latest.get("specialties"):
            specialties = latest["specialties"]
        row = _make_record(entity_id=prospect_id, kind=kind, name=name, level=latest.get("evidence_level") or level,
                           status=latest.get("status") or status,
                           phone=latest.get("phone") or phone, email=latest.get("email") or email,
                           website=latest.get("website") or website, address=address,
                           municipality=municipality, neighborhood=payload.get("neighborhood") or location.get("neighborhood"),
                           specialties=specialties, territorial_type=territorial_type,
                           source_url=source_url, checked_on=checked_on, source_id=source_id,
                           missing=latest.get("fields_missing") or json.loads(missing_json or "[]"),
                           restriction=latest.get("restriction") or restriction,
                           payload=payload, canonical_id=latest.get("canonical_id") or canonical_id)
        row["name"] = latest.get("display_name") or name
        row["original_name"] = name
        row["contact_alternatives"] = []
        _add_territory(db, row, territorial_type or "unspecified", territorial_label,
                       source_url, checked_on, evidence_type)
        if updates:
            row["source_evidence"] = [{"url": url, "checked_on": update.get("checked_on"),
                                      "evidence": update.get("payload", {}).get("evidence", [])}
                                     for update in updates for url in update.get("source_urls", [])]
        records.append(row)
        for update in updates:
            for territory in update.get("territories", []):
                row["territories"].append(territory)
            row["source_evidence"] = row.get("source_evidence", []) + [
                {"url": url, "checked_on": update.get("checked_on"), "evidence": update.get("payload", {}).get("evidence", [])}
                for url in update.get("source_urls", [])]

    # Keep prior uncanonical S53/S54 leads visible, without duplicating entities
    # already represented as canonical professionals or S55B prospects.
    known_ids = {row["entity_id"] for row in records}
    for r in db.execute("SELECT prospect_id,entity_type,canonical_id,display_name,area_id,status,relationship_type,quality,source_url,checked_on,payload_json FROM session53_prospect WHERE canonical_id IS NULL ORDER BY prospect_id"):
        pid, kind, cid, name, area_id, status, rel_type, quality, url, checked, payload_json = r
        if pid in known_ids:
            continue
        payload = _json(payload_json)
        converted = "administrator" if kind == "administrator" else "rehabilitator" if kind == "rehabilitator" else kind
        entity = payload.get("canonical_entity") or payload
        row = _make_record(entity_id=pid, kind=converted, name=name,
                           level="B" if any(entity.get(k) for k in ("phone", "email", "website")) else "C",
                           status=status or "prospect", phone=entity.get("phone"), email=entity.get("email"),
                           website=entity.get("website"), address=entity.get("address"),
                           municipality=entity.get("municipality"), specialties=entity.get("services") or [],
                           territorial_type=rel_type, territories=[], source_url=url, checked_on=checked,
                           source_id=pid, payload=payload, canonical_id=cid)
        _add_territory(db, row, rel_type or "candidate", payload.get("area_name") or area_id,
                       url, checked, quality)
        records.append(row)
    for r in db.execute("SELECT record_id,entity_type,display_name,area_name,reason,evidence_url,checked_on,payload_json FROM session54_candidate ORDER BY record_id"):
        rid, kind, name, area, reason, url, checked, payload_json = r
        if rid in known_ids:
            continue
        payload = _json(payload_json)
        if kind not in {"administrator", "rehabilitator", "constructor", "agent_rehabilitator"}:
            continue
        row = _make_record(entity_id=rid, kind=kind, name=name, level="D", status="prospect_pending_review",
                           phone=payload.get("phone"), email=payload.get("email"), website=payload.get("website"),
                           address=payload.get("address"), municipality=payload.get("municipality"),
                           specialties=payload.get("specialties") or payload.get("services") or [],
                           territorial_type=payload.get("relationship_type") or "candidate",
                           territories=[], source_url=url, checked_on=checked, source_id=rid,
                           missing=["activity or territorial scope confirmation"], payload=payload)
        _add_territory(db, row, row["territorial_type"], area, url, checked, reason)
        records.append(row)
    return records


def list_professionals(
    db: sqlite3.Connection, *, role: str | None = None, municipality: str | None = None,
    neighborhood: str | None = None, level: str | None = None,
    contact_available: bool | None = None, specialty: str | None = None,
    territory_type: str | None = None, include_unresolved: bool = True,
    public_safe: bool = False,
) -> list[dict[str, Any]]:
    """List canonical firms and incomplete prospects, deduping only strong IDs/domains.

    Territorial filters match explicit office/service/work labels and never infer
    service from distance. Unknown-location records remain visible when filters
    are not supplied.
    """
    canonical = _canonical_professionals(db)
    candidates = _prospect_records(db)
    all_rows = canonical + candidates
    by_id = {row["entity_id"]: row for row in canonical}
    by_domain = {_domain(row.get("website")): row for row in canonical if _domain(row.get("website"))}
    output: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in all_rows:
        if row.get("evidence_level") == "X" or _restricted(row):
            continue
        if public_safe and not _public_licensed(row):
            continue
        if row["entity_type"] not in {"administrator", "rehabilitator", "constructor", "agent_rehabilitator", "auxiliary_professional"}:
            continue
        linked = by_id.get(row.get("canonical_id")) if row.get("canonical_id") else None
        domain_match = by_domain.get(_domain(row.get("website"))) if _domain(row.get("website")) else None
        canonical_match = linked or domain_match
        if canonical_match:
            if canonical_match is row:
                merged = row
            else:
                merged = dict(canonical_match)
                merged["territories"] = [*canonical_match["territories"], *row["territories"]]
                merged["source_evidence"] = [row.get("source_url")] if row.get("source_url") else []
                for field in ("phone", "email", "website", "address", "municipality"):
                    if row.get(field) and merged.get(field) and row[field] != merged[field] and field in {"phone", "email", "website"}:
                        merged.setdefault("contact_alternatives", []).append({"field": field, "value": row[field],
                            "source_urls": [x.get("url") for x in row.get("source_evidence", []) if x.get("url")],
                            "checked_on": row.get("checked_on")})
                    elif not merged.get(field) and row.get(field):
                        merged[field] = row[field]
        else:
            merged = row
        key = merged.get("canonical_id") or merged["entity_id"]
        if not merged.get("canonical_id") and _domain(merged.get("website")):
            key = f"{merged['entity_type']}:{_domain(merged['website'])}"
        if key in seen:
            previous = next((x for x in output if x.get("query_key") == key), None)
            if previous:
                previous["territories"].extend(merged.get("territories", []))
            continue
        seen.add(key)
        merged["query_key"] = key
        if not include_unresolved and merged["evidence_level"] in {"C", "D"}:
            continue
        if role and merged["entity_type"] != role:
            continue
        if level and merged["evidence_level"] != level:
            continue
        if contact_available is not None and bool(merged["contact_available"]) != contact_available:
            continue
        if specialty and not any(_norm(specialty) in _norm(item) for item in merged.get("specialties", [])):
            continue
        if territory_type and not any(territory_type == area.get("type") for area in merged.get("territories", [])):
            continue
        territory_values = [
            merged.get("municipality"), merged.get("neighborhood"),
            *[area.get("label") for area in merged.get("territories", [])],
            *[area.get("municipality_code") for area in merged.get("territories", [])],
            *[area.get("district_code") for area in merged.get("territories", [])],
            *[area.get("neighborhood_code") for area in merged.get("territories", [])],
        ]
        if municipality and not any(_norm(municipality) == _norm(value) for value in territory_values if value):
            continue
        if neighborhood and not any(_norm(neighborhood) == _norm(value) for value in territory_values if value):
            continue
        output.append(merged)
    return output


def list_communities(db: sqlite3.Connection, *, municipality: str | None = None,
                     neighborhood: str | None = None, include_unresolved: bool = False,
                     public_safe: bool = False) -> list[dict[str, Any]]:
    """List H-NIF communities plus separately identified no-NIF community prospects."""
    result = []
    for nif, name in db.execute("SELECT nif,name FROM community ORDER BY nif"):
        row = {"community_id": nif, "entity_type": "community", "name": name, "nif": nif, "nif_verified": True,
                       "evidence_level": "A", "status": "verified_h_nif", "address": None,
                       "municipality": None, "source_url": None, "fields_missing": ["address", "municipality"],
                       "privacy_scope": "private_internal", "payload": {}}
        if not public_safe:
            result.append(row)
    for r in db.execute("SELECT * FROM session55b_prospect WHERE entity_type IN ('community','beneficiary_reference') ORDER BY prospect_id"):
        (pid, kind, name, level, status, canonical_id, source_id, source_url, checked_on,
         terr_type, terr_label, evidence_type, missing_json, restriction, payload_json) = r
        if kind == "beneficiary_reference" and not include_unresolved:
            continue
        if _restricted({"restriction": restriction, "payload": _json(payload_json)}):
            continue
        payload = _json(payload_json)
        if _has_table(db, "session56_community_reconciliation"):
            reconciliation = db.execute(
                "SELECT reconciliation_status,payload_json FROM session56_community_reconciliation WHERE target_id=? ORDER BY checked_on DESC LIMIT 1",
                (pid,),
            ).fetchone()
            if reconciliation:
                payload["session56_reconciliation"] = _json(reconciliation[1])
                payload["reconciliation_status"] = reconciliation[0]
        row_public = {"restriction": restriction, "payload": payload}
        if public_safe and not _public_licensed(row_public):
            continue
        address = payload.get("address") or payload.get("address_observed")
        municipality_value = payload.get("municipality") or payload.get("municipality_observed")
        row = {"community_id": pid, "name": name, "nif": payload.get("nif") or payload.get("official_identifier_observed"),
               "nif_verified": False, "evidence_level": level, "status": status, "address": address,
               "municipality": municipality_value, "neighborhood": payload.get("neighborhood"),
               "source_url": source_url, "checked_on": checked_on,
               "fields_missing": json.loads(missing_json or "[]"), "privacy_scope": "private_internal",
               "territorial_type": terr_type, "territorial_label": terr_label, "entity_type": kind, "payload": payload}
        if municipality and _norm(row.get("municipality")) != _norm(municipality):
            continue
        if neighborhood and _norm(row.get("neighborhood") or row.get("territorial_label")) != _norm(neighborhood):
            continue
        result.append(row)
    return result


def list_aids(db: sqlite3.Connection, *, municipality: str | None = None,
              neighborhood: str | None = None, state: str | None = None,
              include_unresolved: bool = True, public_safe: bool = False) -> list[dict[str, Any]]:
    """Return canonical BDNS concessions and partial aid observations without parcel requirements."""
    result: list[dict[str, Any]] = []
    grouped: dict[str, dict[str, Any]] = {}
    for source, source_id, record_type, grant_id, call_id, nif, amount, date, grant_state, amount_kind in db.execute(
        "SELECT source,source_id,record_type,grant_id,call_id,nif,amount_cents,granted_on,state,amount_kind FROM grant_observation WHERE record_type='grant' AND source LIKE 'bdns%' ORDER BY grant_id,source"
    ):
        if not grant_id:
            continue
        item = grouped.setdefault(grant_id, {"aid_id": grant_id, "entity_type": "bdns_concession",
            "program": None, "municipality": None, "neighborhood": None, "address": None,
            "parcel_id": None, "state": grant_state, "amount_cents": amount,
            "date": date, "beneficiary_id": nif, "call_id": call_id, "source_url": None,
            "source_observations": [], "evidence_level": "A", "privacy_scope": "private_internal"})
        item["source_observations"].append({"source": source, "source_id": source_id, "amount_kind": amount_kind})
        if item.get("amount_cents") is None and amount is not None:
            item["amount_cents"] = amount
        if not item.get("date") and date:
            item["date"] = date
        if not item.get("beneficiary_id") and nif:
            item["beneficiary_id"] = nif
    for grant_id, item in grouped.items():
        for relation in db.execute(
            "SELECT r.to_id,r.quality,r.url,p.kind,p.label,p.municipality,p.cadastral_reference "
            "FROM relation r LEFT JOIN property p ON p.id=r.to_id WHERE r.type='grant_property' AND r.from_id=?",
            (grant_id,),
        ):
            target, quality, url, prop_kind, label, muni, cadastral_ref = relation
            if quality == "confirmed_parcel" and target.startswith("parcel:"):
                item["parcel_id"] = target.removeprefix("parcel:")
            if quality == "documented_address" and label:
                item["address"] = label
                item["location_evidence"] = "documented_address"
                item["source_url"] = item.get("source_url") or url
                item["municipality"] = muni
            item["territorial_relations"] = item.get("territorial_relations", []) + [{
                "target": target, "quality": quality, "source_url": url, "property_kind": prop_kind,
                "address": label if quality == "documented_address" else None,
                "municipality": muni, "parcel_id": cadastral_ref if quality == "confirmed_parcel" else None,
            }]
    if public_safe:
        grouped = {k: v for k, v in grouped.items() if _public_licensed(v)}
    canonical_rows = list(grouped.values())
    if municipality:
        canonical_rows = [row for row in canonical_rows if
                          _norm(row.get("municipality")) == _norm(municipality) or any(
                              _norm(rel.get("municipality")) == _norm(municipality)
                              for rel in row.get("territorial_relations", []) if rel.get("municipality"))]
    if neighborhood:
        canonical_rows = [row for row in canonical_rows if
                          _norm(row.get("neighborhood")) == _norm(neighborhood) or any(
                              _norm(rel.get("neighborhood")) == _norm(neighborhood)
                              for rel in row.get("territorial_relations", []) if rel.get("neighborhood"))]
    if not include_unresolved:
        canonical_rows = [row for row in canonical_rows if any(row.get(k) for k in ("municipality", "neighborhood", "address", "parcel_id"))]
    result.extend(canonical_rows)
    for r in db.execute("SELECT * FROM session55b_aid_observation ORDER BY observation_id"):
        (oid, source_id, program, aid_state, beneficiary, beneficiary_id, amount, date, muni, address,
         parcel, source_url, checked, duplicate_of, payload_json) = r
        if not include_unresolved and not (muni or address or parcel):
            continue
        payload = _json(payload_json)
        source_restriction = payload.get("reuse_scope") or payload.get("reuse_note") or payload.get("restriction_note")
        if _restricted({"restriction": source_restriction, "payload": payload}):
            continue
        if public_safe and not _public_licensed({"restriction": source_restriction, "payload": payload}):
            continue
        enrichment = None
        if _has_table(db, "session56_aid_enrichment"):
            enrichment = db.execute("SELECT payload_json FROM session56_aid_enrichment WHERE target_id=? ORDER BY checked_on DESC LIMIT 1", (oid,)).fetchone()
        if enrichment:
            enriched = _json(enrichment[0])
            municipality_value = enriched.get("municipality") if enriched.get("municipality") is not None else muni
            neighborhood_value = enriched.get("neighborhood") if enriched.get("neighborhood") is not None else None
            address_value = enriched.get("address") if enriched.get("address") is not None else address
            amount_value = enriched.get("amount_cents") if enriched.get("amount_cents") is not None else amount
            date_value = enriched.get("concession_date") if enriched.get("concession_date") is not None else date
            aid_state_value = enriched.get("administrative_status") or aid_state
            payload.update(enriched)
        else:
            municipality_value, neighborhood_value, address_value, amount_value, date_value, aid_state_value = muni, None, address, amount, date, aid_state
        row = {"aid_id": oid, "entity_type": "aid_observation", "program": program, "municipality": municipality_value,
               "neighborhood": neighborhood_value, "address": address_value, "parcel_id": parcel, "state": aid_state_value,
               "amount_cents": amount_value, "date": date_value, "beneficiary": beneficiary,
               "beneficiary_id": beneficiary_id, "source_url": source_url, "checked_on": checked,
               "evidence_level": "C", "status": "observation_not_payment_or_completion",
               "privacy_scope": "private_internal", "payload": payload}
        if municipality and _norm(municipality_value) != _norm(municipality):
            continue
        if neighborhood and _norm(row["neighborhood"]) != _norm(neighborhood):
            continue
        if state and _norm(aid_state_value) != _norm(state):
            continue
        result.append(row)
    if state:
        result = [row for row in result if _norm(row.get("state")) == _norm(state)]
    return result


def commercial_summary(db: sqlite3.Connection) -> dict[str, Any]:
    professionals = list_professionals(db)
    admins = [r for r in professionals if r["entity_type"] == "administrator"]
    rehabs = [r for r in professionals if r["entity_type"] == "rehabilitator"]
    communities = list_communities(db, include_unresolved=True)
    aids = list_aids(db)
    documented_offices = db.execute("SELECT count(*) FROM relation WHERE type='professional_territory:office'").fetchone()[0]
    declared_service_areas = db.execute("SELECT count(*) FROM relation WHERE type='professional_territory:declared_service'").fetchone()[0]
    candidate_offices = db.execute("SELECT count(*) FROM relation WHERE type IN ('professional_territory:office_candidate','candidate_office_municipality')").fetchone()[0]
    return {
        "administrator_directory_rows": len(admins),
        "canonical_administrator_profiles": db.execute("SELECT count(*) FROM professional WHERE role='administrator'").fetchone()[0],
        "canonical_administrator_desks": db.execute("SELECT count(*) FROM administrator_desk").fetchone()[0],
        "administrators_verified": sum(r["evidence_level"] == "A" for r in admins),
        "administrators_with_phone": sum(bool(r.get("phone")) for r in admins),
        "administrators_with_email": sum(bool(r.get("email")) for r in admins),
        "administrators_with_website": sum(bool(r.get("website")) for r in admins),
        "administrators_with_any_channel": sum(r["contact_available"] for r in admins),
        "administrators_with_usable_contact_A_B": sum(r["contact_available"] and r["evidence_level"] in {"A", "B"} for r in admins),
        "administrators_verified_with_phone": sum(r["evidence_level"] == "A" and bool(r.get("phone")) for r in admins),
        "administrators_verified_with_email": sum(r["evidence_level"] == "A" and bool(r.get("email")) for r in admins),
        "administrators_verified_with_website": sum(r["evidence_level"] == "A" and bool(r.get("website")) for r in admins),
        "administrators_by_level": {level: sum(r["evidence_level"] == level for r in admins) for level in ("A", "B", "C", "D")},
        "rehabilitator_directory_rows": len(rehabs),
        "rehabilitators_verified": sum(r["evidence_level"] == "A" for r in rehabs),
        "rehabilitators_with_contact": sum(r["contact_available"] for r in rehabs),
        "rehabilitators_with_usable_contact_A_B": sum(r["contact_available"] and r["evidence_level"] in {"A", "B"} for r in rehabs),
        "rehabilitators_by_level": {level: sum(r["evidence_level"] == level for r in rehabs) for level in ("A", "B", "C", "D")},
        "professional_prospects_pending": sum(r["evidence_level"] in {"C", "D"} for r in professionals),
        "communities_with_nif_h": sum(r["nif_verified"] for r in communities),
        "communities_without_nif": sum(not r["nif_verified"] and r.get("entity_type") == "community" for r in communities),
        "aid_records_total": len(aids),
        "partial_aid_observations": sum(r["entity_type"] == "aid_observation" for r in aids),
        "aid_without_parcel": sum(not r.get("parcel_id") for r in aids),
        "aids_with_municipality": sum(bool(r.get("municipality")) for r in aids),
        "aids_with_address": sum(bool(r.get("address")) for r in aids),
        "aids_with_neighborhood": sum(bool(r.get("neighborhood")) for r in aids),
        "documented_professional_office_relations": documented_offices,
        "declared_professional_service_relations": declared_service_areas,
        "candidate_office_relationships": candidate_offices,
        "professionals_without_exact_location": sum(not r.get("address") and not r.get("municipality") and not r.get("neighborhood") for r in professionals),
        "private_internal_only": True,
    }
