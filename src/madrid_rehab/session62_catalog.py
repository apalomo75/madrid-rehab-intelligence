"""Consolidate private professional observations without losing provenance.

The catalog is deliberately separate from canonical project entities. It keeps
partial identities and conflicting source values, and only merges records on
strong identifiers (tax id, specific domain, or full name/address/municipality).
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import unicodedata
from collections.abc import Iterable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit


TABLES = (
    "commercial_entity",
    "commercial_entity_source",
    "commercial_entity_contact",
    "commercial_entity_office",
    "commercial_entity_service_area",
    "commercial_entity_specialty",
    "commercial_entity_project_observation",
    "commercial_entity_relationship",
    "commercial_identity_candidate",
    "commercial_reference_pending",
)


def _text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (list, tuple, set)):
        value = "; ".join(str(item).strip() for item in value if str(item).strip())
    result = str(value).strip()
    return result or None


def _norm(value: Any) -> str:
    raw = unicodedata.normalize("NFKD", str(value or ""))
    return " ".join("".join(ch for ch in raw if not unicodedata.combining(ch)).casefold().split())


def _tax(value: Any) -> str | None:
    result = re.sub(r"[^A-Z0-9]", "", str(value or "").upper())
    return result or None


def _domain(value: Any) -> str | None:
    raw = _text(value)
    if not raw:
        return None
    parsed = urlsplit(raw if "://" in raw else "https://" + raw)
    host = (parsed.hostname or "").casefold().removeprefix("www.")
    # Email/social/link aggregator hosts are not company identity keys.
    if not host or host in {
        "gmail.com",
        "outlook.com",
        "hotmail.com",
        "yahoo.com",
        "facebook.com",
        "instagram.com",
        "linkedin.com",
    }:
        return None
    return host


def _id(*parts: Any) -> str:
    payload = "\0".join(str(part or "").strip() for part in parts)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _json_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (dict, list)):
        return value
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except (ValueError, TypeError):
        return value


def ensure_schema(db: sqlite3.Connection) -> None:
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS commercial_entity (
          entity_id TEXT PRIMARY KEY,
          entity_type TEXT NOT NULL CHECK(entity_type IN ('administrator','rehabilitator','administrator_individual','auxiliary','unknown_professional')),
          display_name TEXT NOT NULL,
          legal_name TEXT,
          tax_id TEXT,
          website TEXT,
          phone TEXT,
          email TEXT,
          office_municipality TEXT,
          evidence_level TEXT NOT NULL CHECK(evidence_level IN ('A','B','C','D','X')),
          canonical INTEGER NOT NULL DEFAULT 0 CHECK(canonical IN (0,1)),
          identity_basis TEXT NOT NULL,
          first_source_table TEXT NOT NULL,
          first_source_id TEXT NOT NULL,
          fields_missing_json TEXT NOT NULL DEFAULT '[]'
        );
        CREATE INDEX IF NOT EXISTS idx_commercial_entity_type ON commercial_entity(entity_type);
        CREATE INDEX IF NOT EXISTS idx_commercial_entity_tax ON commercial_entity(tax_id);
        CREATE TABLE IF NOT EXISTS commercial_entity_source (
          source_link_id TEXT PRIMARY KEY,
          entity_id TEXT NOT NULL REFERENCES commercial_entity(entity_id),
          source_table TEXT NOT NULL,
          source_record_id TEXT NOT NULL,
          source_name TEXT,
          source_url TEXT,
          checked_on TEXT,
          evidence_level TEXT NOT NULL,
          admission_status TEXT,
          reuse_scope TEXT,
          raw_json TEXT NOT NULL,
          UNIQUE(source_table, source_record_id)
        );
        CREATE INDEX IF NOT EXISTS idx_commercial_source_entity ON commercial_entity_source(entity_id);
        CREATE TABLE IF NOT EXISTS commercial_entity_contact (
          contact_id TEXT PRIMARY KEY,
          entity_id TEXT NOT NULL REFERENCES commercial_entity(entity_id),
          contact_type TEXT NOT NULL CHECK(contact_type IN ('phone','email','website')),
          contact_value TEXT NOT NULL,
          source_link_id TEXT NOT NULL REFERENCES commercial_entity_source(source_link_id),
          evidence_level TEXT NOT NULL,
          UNIQUE(entity_id,contact_type,contact_value,source_link_id)
        );
        CREATE TABLE IF NOT EXISTS commercial_entity_office (
          office_id TEXT PRIMARY KEY,
          entity_id TEXT NOT NULL REFERENCES commercial_entity(entity_id),
          address TEXT,
          postal_code TEXT,
          municipality TEXT,
          neighborhood TEXT,
          territorial_type TEXT NOT NULL,
          source_link_id TEXT NOT NULL REFERENCES commercial_entity_source(source_link_id),
          evidence_level TEXT NOT NULL,
          UNIQUE(entity_id,address,postal_code,municipality,neighborhood,source_link_id)
        );
        CREATE TABLE IF NOT EXISTS commercial_entity_specialty (
          specialty_id TEXT PRIMARY KEY,
          entity_id TEXT NOT NULL REFERENCES commercial_entity(entity_id),
          specialty TEXT NOT NULL,
          claim_type TEXT NOT NULL,
          source_link_id TEXT NOT NULL REFERENCES commercial_entity_source(source_link_id),
          evidence_level TEXT NOT NULL,
          UNIQUE(entity_id,specialty,claim_type,source_link_id)
        );
        CREATE TABLE IF NOT EXISTS commercial_entity_service_area (
          service_area_id TEXT PRIMARY KEY,
          entity_id TEXT NOT NULL REFERENCES commercial_entity(entity_id),
          area_label TEXT NOT NULL,
          scope TEXT,
          evidence_type TEXT NOT NULL,
          source_link_id TEXT NOT NULL REFERENCES commercial_entity_source(source_link_id),
          evidence_level TEXT NOT NULL,
          UNIQUE(entity_id,area_label,scope,source_link_id)
        );
        CREATE TABLE IF NOT EXISTS commercial_entity_project_observation (
          project_observation_id TEXT PRIMARY KEY,
          entity_id TEXT NOT NULL REFERENCES commercial_entity(entity_id),
          project_label TEXT NOT NULL,
          municipality TEXT,
          address TEXT,
          specialty TEXT,
          project_stage TEXT NOT NULL,
          reported_date TEXT,
          source_link_id TEXT NOT NULL REFERENCES commercial_entity_source(source_link_id),
          evidence_level TEXT NOT NULL,
          raw_json TEXT NOT NULL,
          UNIQUE(entity_id,project_label,source_link_id)
        );
        CREATE TABLE IF NOT EXISTS commercial_entity_relationship (
          relationship_id TEXT PRIMARY KEY,
          from_entity_id TEXT NOT NULL REFERENCES commercial_entity(entity_id),
          relationship_type TEXT NOT NULL,
          to_entity_id TEXT NOT NULL REFERENCES commercial_entity(entity_id),
          source_link_id TEXT NOT NULL REFERENCES commercial_entity_source(source_link_id),
          evidence_level TEXT NOT NULL,
          UNIQUE(from_entity_id,relationship_type,to_entity_id,source_link_id)
        );
        CREATE TABLE IF NOT EXISTS commercial_identity_candidate (
          candidate_id TEXT PRIMARY KEY,
          entity_id_left TEXT NOT NULL REFERENCES commercial_entity(entity_id),
          entity_id_right TEXT NOT NULL REFERENCES commercial_entity(entity_id),
          basis TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'pending_review',
          evidence_json TEXT NOT NULL,
          UNIQUE(entity_id_left,entity_id_right,basis)
        );
        CREATE TABLE IF NOT EXISTS commercial_reference_pending (
          reference_id TEXT PRIMARY KEY,
          entity_type TEXT NOT NULL,
          display_name TEXT,
          source_table TEXT NOT NULL,
          source_record_id TEXT NOT NULL,
          evidence_level TEXT NOT NULL,
          reason TEXT NOT NULL,
          source_url TEXT,
          raw_json TEXT NOT NULL,
          UNIQUE(source_table,source_record_id)
        );
        """
    )


def _row_dict(row: sqlite3.Row | tuple[Any, ...], columns: list[str]) -> dict[str, Any]:
    return dict(row) if isinstance(row, sqlite3.Row) else dict(zip(columns, row, strict=False))


def _type(value: Any) -> str:
    raw = _norm(value)
    if "rehab" in raw or "contractor" in raw or "rehabilit" in raw:
        return "rehabilitator"
    if "individual" in raw or "person" in raw or "professional" in raw and "administrator" in raw:
        return "administrator_individual"
    if "auxiliar" in raw or "auxiliary" in raw:
        return "auxiliary"
    if "admin" in raw or "desk" in raw or "finca" in raw:
        return "administrator"
    return "unknown_professional"


def _first(record: dict[str, Any], *names: str) -> Any:
    for name in names:
        if record.get(name) not in (None, ""):
            return record[name]
    return None


def _specialties(record: dict[str, Any]) -> list[str]:
    values: list[str] = []
    for key in (
        "specialties_json",
        "specialties",
        "services_json",
        "services",
        "activity",
        "specialty",
        "activity_class",
    ):
        value = _json_value(record.get(key))
        candidates = value if isinstance(value, list) else [value]
        for item in candidates:
            if isinstance(item, dict):
                item = item.get("name") or item.get("specialty") or item.get("label")
            text = _text(item)
            if text and text not in values:
                values.append(text)
    return values


def _canonicalize(record: dict[str, Any]) -> dict[str, Any]:
    """Adapt acquisition JSON shapes into common catalog fields."""
    result = dict(record)
    payload = _json_value(record.get("payload_json"))
    if isinstance(payload, dict):
        # Prefer explicit typed columns, then fill gaps from preserved payload.
        for key, value in payload.items():
            if result.get(key) in (None, ""):
                result[key] = value
        nested = payload.get("canonical_entity")
        if isinstance(nested, dict):
            for key, value in nested.items():
                if result.get(key) in (None, ""):
                    result[key] = value
    contacts = record.get("contacts") if isinstance(record.get("contacts"), dict) else {}
    office = record.get("office") if isinstance(record.get("office"), dict) else {}
    offices = record.get("offices") if isinstance(record.get("offices"), list) else []
    first_office = offices[0] if offices and isinstance(offices[0], dict) else {}
    result["display_name"] = _first(record, "display_name", "entity_name", "name", "company_name")
    result["entity_type"] = _first(
        record, "entity_type", "activity_classification", "activity_class"
    )
    result["phone"] = _first(record, "phone", "professional_phone", "telephone") or contacts.get(
        "phone"
    )
    result["email"] = _first(
        record, "email", "professional_email", "contact_email"
    ) or contacts.get("email")
    result["website"] = _first(record, "website", "official_website", "web") or contacts.get(
        "website"
    )
    result["office_address"] = (
        _first(record, "office_address", "address")
        or office.get("address")
        or first_office.get("address")
    )
    result["office_municipality"] = (
        _first(record, "office_municipality", "municipality")
        or office.get("municipality")
        or first_office.get("municipality")
    )
    result["office_postal_code"] = (
        _first(record, "office_postal_code", "postal_code")
        or office.get("postal_code")
        or first_office.get("postal_code")
    )
    result["neighborhood"] = _first(record, "neighborhood") or first_office.get("neighborhood")
    result["specialties"] = (
        _first(record, "specialties", "specialties_json")
        or record.get("services")
        or record.get("activity_class")
    )
    result["service_areas"] = (
        _first(record, "service_areas", "declared_service_areas")
        or record.get("declared_service_area")
        or record.get("territories")
    )
    if isinstance(result["service_areas"], str) and any(
        token in result["service_areas"].casefold()
        for token in ("no service", "not documented", "unknown", "ninguna")
    ):
        result["service_areas"] = None
    if not result["service_areas"] and record.get("area_name") and record.get("relationship_type"):
        result["service_areas"] = [
            {
                "label": record["area_name"],
                "scope": "declared_or_observed",
                "evidence_type": record["relationship_type"],
            }
        ]
    evidences = record.get("evidence") or record.get("evidence_urls")
    if not result.get("source_url") and isinstance(evidences, list) and evidences:
        first = evidences[0]
        result["source_url"] = first.get("url") if isinstance(first, dict) else first
    result["reuse_scope"] = _first(record, "reuse_scope", "reuse_note", "restriction", "reuse")
    return result


class CatalogBuilder:
    """Deterministic full-rebuild of the S62 commercial read catalog."""

    def __init__(self, db: sqlite3.Connection):
        self.db = db
        self.db.row_factory = sqlite3.Row
        self.tax_index: dict[tuple[str, str], str] = {}
        self.domain_index: dict[tuple[str, str], str] = {}
        self.address_index: dict[tuple[str, str, str, str], str] = {}
        self.name_index: dict[tuple[str, str], list[str]] = {}
        self.alias_index: dict[tuple[str, str], str] = {}
        self.stats: dict[str, Any] = {
            "observations": 0,
            "merged_strong": 0,
            "entities_added": 0,
            "references_pending": 0,
            "possible_duplicate_pairs": 0,
        }

    def reset(self) -> None:
        for table in reversed(TABLES):
            self.db.execute(f'DELETE FROM "{table}"')
        self.tax_index.clear()
        self.domain_index.clear()
        self.address_index.clear()
        self.name_index.clear()
        self.alias_index.clear()
        self.stats = {
            "observations": 0,
            "merged_strong": 0,
            "entities_added": 0,
            "references_pending": 0,
            "possible_duplicate_pairs": 0,
        }

    def _identity(self, role: str, record: dict[str, Any]) -> tuple[str | None, str]:
        canonical_id = _text(_first(record, "canonical_id", "canonical_match", "professional_id"))
        if canonical_id:
            alias = (
                canonical_id.split(":", 1)[-1]
                if canonical_id.startswith(("tax_id:", "domain:"))
                else canonical_id
            )
            if (role, alias) in self.alias_index:
                return self.alias_index[(role, alias)], "explicit_canonical_reference"
        tax_id = _tax(_first(record, "tax_id", "company_tax_id", "nif", "beneficiary_id"))
        domain = _domain(_first(record, "website", "web", "url_website"))
        name = _text(
            _first(record, "display_name", "name", "company_name", "legal_name", "beneficiary_name")
        )
        address = _norm(_first(record, "office_address", "address", "signboard_address"))
        municipality = _norm(_first(record, "office_municipality", "municipality", "city"))
        if tax_id and (role, tax_id) in self.tax_index:
            return self.tax_index[(role, tax_id)], "tax_id_exact"
        if role != "administrator_individual" and domain and (role, domain) in self.domain_index:
            return self.domain_index[(role, domain)], "domain_exact"
        if name and address and municipality:
            key = (role, _norm(name), address, municipality)
            if key in self.address_index:
                return self.address_index[key], "name_address_municipality_exact"
        # Names alone are deliberately not identity evidence. Keep one or more
        # existing records as review candidates while preserving this row.
        return None, "source_observation"

    def add(
        self,
        table: str,
        record_id: str,
        record: dict[str, Any],
        *,
        forced_type: str | None = None,
        canonical: bool = False,
        level: str | None = None,
        pending_only: bool = False,
        forced_entity_id: str | None = None,
    ) -> str | None:
        record = _canonicalize(record)
        name = _text(
            _first(
                record,
                "display_name",
                "name",
                "company_name",
                "legal_name",
                "beneficiary_name",
                "signboard_name",
            )
        )
        if not name:
            return None
        role = forced_type or _type(
            _first(record, "entity_type", "role", "type", "activity_classification")
        )
        if role not in {
            "administrator",
            "administrator_individual",
            "rehabilitator",
            "auxiliary",
            "unknown_professional",
        }:
            role = "unknown_professional"
        evidence = str(
            level
            or _first(record, "evidence_level", "admission_level", "quality")
            or ("A" if canonical else "D")
        ).upper()
        if evidence not in {"A", "B", "C", "D", "X"}:
            evidence = "D"
        raw_status = _text(_first(record, "admission_status", "status", "validation_status"))
        url = _text(_first(record, "source_url", "evidence_url", "url"))
        source_name = _text(_first(record, "source_name", "source", "source_system"))
        checked = _text(_first(record, "checked_on", "source_date", "date_checked", "observed_on"))
        reuse = _text(_first(record, "reuse_scope", "restriction"))
        normalized_record = {key: value for key, value in record.items()}
        entity_id, basis = self._identity(role, normalized_record)
        if forced_entity_id:
            entity_id, basis = forced_entity_id, "explicit_source_foreign_key"
        if pending_only:
            pending_id = "ref:" + _id(table, record_id)
            self.db.execute(
                "INSERT OR IGNORE INTO commercial_reference_pending VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    pending_id,
                    role,
                    name,
                    table,
                    record_id,
                    evidence,
                    "identity_or_activity_unclear",
                    url,
                    json.dumps(record, ensure_ascii=False, default=str),
                ),
            )
            self.stats["references_pending"] += 1
            return None
        if entity_id is None and (
            not name or (role == "unknown_professional" and len(_norm(name)) < 5)
        ):
            pending_id = "ref:" + _id(table, record_id)
            self.db.execute(
                "INSERT OR IGNORE INTO commercial_reference_pending VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    pending_id,
                    role,
                    name,
                    table,
                    record_id,
                    evidence,
                    "identity_or_activity_unclear",
                    url,
                    json.dumps(record, ensure_ascii=False, default=str),
                ),
            )
            self.stats["references_pending"] += 1
            return None
        if entity_id is None:
            entity_id = "commercial:" + _id(role, table, record_id)
            basis = "canonical_source" if canonical else "source_distinct_unresolved"
            self.stats["entities_added"] += 1
        else:
            self.stats["merged_strong"] += 1
        tax_id = _text(_first(record, "tax_id", "company_tax_id"))
        website = _text(_first(record, "website", "web"))
        phone = _text(_first(record, "phone", "telephone"))
        email = _text(_first(record, "email", "contact_email"))
        if email and (
            "[email" in email.casefold()
            or "protected" in email.casefold()
            or "redacted" in email.casefold()
        ):
            email = None
        legal_name = _text(_first(record, "legal_name", "company_name_legal"))
        municipality = _text(_first(record, "office_municipality", "municipality", "city"))
        missing = [
            field
            for field, value in (
                ("tax_id", tax_id),
                ("phone", phone),
                ("email", email),
                ("website", website),
                ("office_address", _first(record, "office_address", "address")),
                ("municipality", municipality),
            )
            if not value
        ]
        if entity_id.startswith("commercial:"):
            self.db.execute(
                """INSERT OR IGNORE INTO commercial_entity
                   (entity_id,entity_type,display_name,legal_name,tax_id,website,phone,email,office_municipality,
                    evidence_level,canonical,identity_basis,first_source_table,first_source_id,fields_missing_json)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    entity_id,
                    role,
                    name,
                    legal_name,
                    tax_id,
                    website,
                    phone,
                    email,
                    municipality,
                    evidence,
                    int(canonical),
                    basis,
                    table,
                    record_id,
                    json.dumps(missing),
                ),
            )
            self._index(role, entity_id, name, tax_id, website, record)
        else:
            # Add alternative values as source evidence without overwriting the
            # canonical summary. A canonical entity may lack values found here.
            self.db.execute(
                "UPDATE commercial_entity SET canonical=max(canonical,?), evidence_level=CASE WHEN evidence_level='D' THEN ? ELSE evidence_level END WHERE entity_id=?",
                (int(canonical), evidence, entity_id),
            )
        # New source identities can enrich strong match keys for subsequent rows;
        # conflicting values remain in source/contact tables rather than replacing
        # the entity's first-observed summary fields.
        self._index(role, entity_id, name, tax_id, website, record)
        source_link_id = "source:" + _id(table, record_id)
        self.db.execute(
            """INSERT OR IGNORE INTO commercial_entity_source
            (source_link_id,entity_id,source_table,source_record_id,source_name,source_url,checked_on,evidence_level,
             admission_status,reuse_scope,raw_json) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (
                source_link_id,
                entity_id,
                table,
                record_id,
                source_name,
                url,
                checked,
                evidence,
                raw_status,
                reuse,
                json.dumps(record, ensure_ascii=False, default=str),
            ),
        )
        self.stats["observations"] += 1
        for kind, value in (("phone", phone), ("email", email), ("website", website)):
            if value:
                values = value if isinstance(value, list) else re.split(r"\s*;\s*", str(value))
                for item in values:
                    item = _text(item)
                    if item:
                        self.db.execute(
                            "INSERT OR IGNORE INTO commercial_entity_contact VALUES(?,?,?,?,?,?)",
                            (
                                "contact:" + _id(entity_id, kind, item, source_link_id),
                                entity_id,
                                kind,
                                item,
                                source_link_id,
                                evidence,
                            ),
                        )
        address = _text(_first(record, "office_address", "address", "signboard_address"))
        if any(
            (
                address,
                municipality,
                _first(record, "office_postal_code", "postal_code"),
                _first(record, "neighborhood", "office_neighborhood"),
            )
        ):
            territorial_type = _text(
                _first(record, "territorial_type", "territorial_link_type", "relationship_type")
            ) or ("office" if address else "municipality_observed")
            self.db.execute(
                "INSERT OR IGNORE INTO commercial_entity_office VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    "office:"
                    + _id(
                        entity_id,
                        address,
                        municipality,
                        record.get("office_postal_code"),
                        source_link_id,
                    ),
                    entity_id,
                    address,
                    _text(_first(record, "office_postal_code", "postal_code")),
                    municipality,
                    _text(_first(record, "neighborhood", "office_neighborhood")),
                    territorial_type,
                    source_link_id,
                    evidence,
                ),
            )
        for specialty in _specialties(record):
            self.db.execute(
                "INSERT OR IGNORE INTO commercial_entity_specialty VALUES(?,?,?,?,?,?)",
                (
                    "specialty:" + _id(entity_id, specialty, source_link_id),
                    entity_id,
                    specialty,
                    "declared" if not canonical else "source_classification",
                    source_link_id,
                    evidence,
                ),
            )
        service_value = _json_value(
            _first(record, "service_areas", "declared_service_json", "territories_json")
        )
        if isinstance(service_value, dict):
            service_items = service_value.get("declared") or service_value.get("areas") or []
            scope = _text(service_value.get("scope"))
        elif isinstance(service_value, list):
            service_items, scope = service_value, None
        elif isinstance(service_value, str):
            service_items, scope = [service_value], None
        else:
            service_items, scope = [], None
        for item in service_items:
            if isinstance(item, dict):
                area_label = _text(item.get("label") or item.get("name") or item.get("area"))
                area_scope = _text(item.get("scope")) or scope
                evidence_type = _text(item.get("evidence_type")) or "declared"
            else:
                area_label, area_scope, evidence_type = _text(item), scope, "declared"
            if area_label:
                self.db.execute(
                    "INSERT OR IGNORE INTO commercial_entity_service_area VALUES(?,?,?,?,?,?,?)",
                    (
                        "area:" + _id(entity_id, area_label, area_scope, source_link_id),
                        entity_id,
                        area_label,
                        area_scope,
                        evidence_type,
                        source_link_id,
                        evidence,
                    ),
                )
        works = _json_value(_first(record, "works", "projects"))
        if isinstance(works, list):
            for work in works:
                if isinstance(work, str):
                    work = {"project": work, "status": "stage_unspecified"}
                if not isinstance(work, dict):
                    continue
                project = _text(_first(work, "project", "name", "title", "description"))
                if not project:
                    continue
                stage = _text(_first(work, "status", "stage", "work_stage")) or "stage_unspecified"
                work_url = _text(_first(work, "source_url", "url")) or url
                project_raw = dict(work)
                project_raw["source_url"] = work_url
                self.db.execute(
                    "INSERT OR IGNORE INTO commercial_entity_project_observation VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        "project:" + _id(entity_id, project, source_link_id),
                        entity_id,
                        project,
                        _text(_first(work, "municipality", "city")),
                        _text(_first(work, "address", "location")),
                        _text(_first(work, "specialty", "scope")),
                        stage,
                        _text(_first(work, "reported_date", "date", "year")),
                        source_link_id,
                        evidence,
                        json.dumps(project_raw, ensure_ascii=False, default=str),
                    ),
                )
        self._name_candidates(role, name, entity_id, table)
        return entity_id

    def _index(
        self,
        role: str,
        entity_id: str,
        name: str,
        tax_id: str | None,
        website: str | None,
        record: dict[str, Any],
    ) -> None:
        norm_tax = _tax(tax_id)
        domain = _domain(website)
        if norm_tax:
            self.tax_index.setdefault((role, norm_tax), entity_id)
        if role and entity_id:
            for alias_field in ("id", "canonical_id", "desk_id", "source_professional_id"):
                alias = _text(record.get(alias_field))
                if alias:
                    self.alias_index.setdefault((role, alias), entity_id)
        if domain:
            self.domain_index.setdefault((role, domain), entity_id)
        address = _norm(_first(record, "office_address", "address"))
        municipality = _norm(_first(record, "office_municipality", "municipality", "city"))
        if address and municipality:
            self.address_index.setdefault((role, _norm(name), address, municipality), entity_id)

    def _name_candidates(self, role: str, name: str, entity_id: str, source_table: str) -> None:
        key = (role, _norm(name))
        prior = self.name_index.setdefault(key, [])
        for other in prior:
            if other == entity_id:
                continue
            left, right = sorted((entity_id, other))
            candidate_id = "match:" + _id(left, right, "name_exact_only")
            self.db.execute(
                "INSERT OR IGNORE INTO commercial_identity_candidate VALUES(?,?,?,?,?,?)",
                (
                    candidate_id,
                    left,
                    right,
                    "exact_name_only_not_merged",
                    "pending_review",
                    json.dumps(
                        {"matching_name": name, "source_table": source_table}, ensure_ascii=False
                    ),
                ),
            )
            self.stats["possible_duplicate_pairs"] += 1
        if entity_id not in prior:
            prior.append(entity_id)

    def _source_rows(self, table: str) -> Iterable[dict[str, Any]]:
        columns = [row[1] for row in self.db.execute(f'PRAGMA table_info("{table}")')]
        if not columns:
            return []
        return (_row_dict(row, columns) for row in self.db.execute(f'SELECT * FROM "{table}"'))

    def _add_table(
        self,
        table: str,
        *,
        id_fields: tuple[str, ...],
        type_field: str | None = None,
        fixed_type: str | None = None,
        skip_statuses: tuple[str, ...] = (),
        canonical: bool = False,
    ) -> None:
        if not self.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone():
            return
        for row in self._source_rows(table):
            record_id = _text(_first(row, *id_fields))
            if not record_id:
                continue
            if type_field and row.get(type_field):
                role = _type(row[type_field])
            else:
                role = fixed_type or "unknown_professional"
            if role in {"unknown_professional"} and table in {
                "session53_prospect",
                "session54_candidate",
                "session54_observation",
            }:
                # Non-professional records remain in their source table, not cataloged as companies.
                continue
            if role == "unknown_professional":
                # Grant/project/context observations remain in their own source
                # lanes; they are not professional identity references.
                continue
            status = _text(_first(row, "admission_status", "status", "validation_status"))
            evidence = str(_first(row, "evidence_level", "admission_level") or "").upper()
            pending = status in skip_statuses or role == "unknown_professional"
            pending = pending or (
                evidence == "D"
                and status
                in {
                    "prior_candidate_retained",
                    "candidate_pending",
                    "reference_pending_review",
                    "reference_activity_conflict",
                    "prospect_contact_freshness_review",
                }
            )
            pending = pending or (
                table == "session55b_prospect"
                and str(row.get("admission_level", "")).upper() == "D"
            )
            pending = pending or (table == "session49_admin_candidate")
            self.add(
                table,
                record_id,
                row,
                forced_type=role,
                canonical=canonical,
                level="A" if canonical else None,
                pending_only=pending,
            )

    def add_acquisition_file(self, path: str | Path, source_key: str, forced_type: str) -> int:
        source_path = Path(path)
        if not source_path.exists():
            return 0
        payload = json.loads(source_path.read_text(encoding="utf-8"))
        records = payload if isinstance(payload, list) else payload.get("records", [])
        count = 0
        for record in records:
            if not isinstance(record, dict):
                continue
            record_id = _text(_first(record, "record_id", "source_record_id", "id"))
            if not record_id:
                continue
            normalized = _canonicalize(record)
            normalized["source_name"] = source_key
            normalized.setdefault(
                "checked_on", payload.get("checked_on") if isinstance(payload, dict) else None
            )
            record_type = _type(normalized.get("entity_type"))
            selected_type = (
                record_type if record_type == "administrator_individual" else forced_type
            )
            declared_existing = _norm(_first(record, "disposition", "admission_status")) in {
                "existing entity enrichment",
                "existing_entity_enrichment",
                "existing_entity_enriched_not_new",
            }
            self.add(
                source_key,
                record_id,
                normalized,
                forced_type=selected_type,
                level=_text(_first(record, "evidence_level", "admission_level")) or "C",
                pending_only=declared_existing,
            )
            count += 1
        return count

    def build(self) -> dict[str, Any]:
        ensure_schema(self.db)
        self.reset()
        # Canonical professional identities form the baseline. Desk rows attach
        # to their exact linked professional profile; people remain separate.
        professional_ids: dict[str, str] = {}
        for row in self._source_rows("professional"):
            role = "rehabilitator" if row.get("role") == "contractor" else "administrator"
            entity_id = self.add(
                "professional", str(row["id"]), row, forced_type=role, canonical=True, level="A"
            )
            professional_ids[str(row["id"])] = entity_id or ""
        for row in self._source_rows("administrator_desk"):
            profile_id = _text(row.get("source_professional_id"))
            forced = professional_ids.get(profile_id or "")
            if forced:
                # Put the desk as another source on its profile entity.
                prior = self._identity(
                    "administrator",
                    {
                        "tax_id": row.get("tax_id"),
                        "website": row.get("website"),
                        "display_name": row.get("display_name"),
                    },
                )[0]
                if prior is None:
                    self._index(
                        "administrator",
                        forced,
                        row.get("display_name") or "",
                        row.get("tax_id"),
                        row.get("website"),
                        row,
                    )
                self.add(
                    "administrator_desk",
                    str(row["desk_id"]),
                    row,
                    forced_type="administrator",
                    canonical=True,
                    level="A",
                    forced_entity_id=forced,
                )
        # Office and professional-person rows are separate entities/links; they
        # must not inflate the firm count. Attach offices through the explicit
        # desk-office relation only.
        for office in self._source_rows("administrator_office"):
            links = self.db.execute(
                "SELECT desk_id,quality,source_url,checked_on FROM administrator_desk_office WHERE office_id=?",
                (office.get("office_id"),),
            ).fetchall()
            for link in links:
                entity_id = self.db.execute(
                    "SELECT entity_id FROM commercial_entity_source WHERE source_table='administrator_desk' AND source_record_id=?",
                    (link[0],),
                ).fetchone()
                if not entity_id:
                    continue
                entity_id = entity_id[0]
                source_id = str(office.get("office_id")) + ":" + str(link[0])
                source_link_id = "source:" + _id("administrator_office", source_id)
                raw = {**office, "link_quality": link[1], "link_url": link[2]}
                self.db.execute(
                    """INSERT OR IGNORE INTO commercial_entity_source
                    (source_link_id,entity_id,source_table,source_record_id,source_name,source_url,checked_on,
                     evidence_level,admission_status,reuse_scope,raw_json) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        source_link_id,
                        entity_id,
                        "administrator_office",
                        source_id,
                        "S61 canonical office",
                        link[2] or office.get("source_url"),
                        link[3] or office.get("checked_on"),
                        "A",
                        "office_documented",
                        None,
                        json.dumps(raw, ensure_ascii=False, default=str),
                    ),
                )
        # Canonical professional-person records are not firm entities. Store
        # the individual and their desk relation separately.
        for person in self._source_rows("administrator_person"):
            record_id = str(person.get("person_id"))
            person_record = {
                **person,
                "display_name": person.get("name"),
                "source_url": person.get("source_url"),
                "checked_on": person.get("checked_on"),
                "evidence_level": "C",
            }
            person_entity = self.add(
                "administrator_person",
                record_id,
                person_record,
                forced_type="administrator_individual",
                level="C",
            )
            if not person_entity:
                continue
            for link in self.db.execute(
                "SELECT desk_id,source_url FROM administrator_desk_person WHERE person_id=?",
                (record_id,),
            ):
                desk_row = self.db.execute(
                    "SELECT entity_id FROM commercial_entity_source WHERE source_table='administrator_desk' AND source_record_id=?",
                    (link[0],),
                ).fetchone()
                if not desk_row:
                    continue
                firm_entity = desk_row[0]
                source_link_id = "source:" + _id(
                    "administrator_desk_person", record_id + ":" + link[0]
                )
                self.db.execute(
                    """INSERT OR IGNORE INTO commercial_entity_source
                    (source_link_id,entity_id,source_table,source_record_id,source_name,source_url,checked_on,
                     evidence_level,admission_status,reuse_scope,raw_json) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        source_link_id,
                        firm_entity,
                        "administrator_desk_person",
                        record_id + ":" + link[0],
                        "Canonical desk-person link",
                        link[1] or person.get("source_url"),
                        person.get("checked_on"),
                        "C",
                        "person_linked_to_desk",
                        None,
                        json.dumps(
                            {"person_id": record_id, "desk_id": link[0]}, ensure_ascii=False
                        ),
                    ),
                )
                self.db.execute(
                    "INSERT OR IGNORE INTO commercial_entity_relationship VALUES(?,?,?,?,?,?)",
                    (
                        "relationship:"
                        + _id(
                            person_entity, "associated_professional_at", firm_entity, source_link_id
                        ),
                        person_entity,
                        "associated_professional_at",
                        firm_entity,
                        source_link_id,
                        "C",
                    ),
                )
                office_id = "office:" + _id(entity_id, office.get("office_id"), source_link_id)
                self.db.execute(
                    "INSERT OR IGNORE INTO commercial_entity_office VALUES(?,?,?,?,?,?,?,?,?)",
                    (
                        office_id,
                        entity_id,
                        office.get("address"),
                        office.get("postal_code"),
                        self._municipality_name(office.get("municipality_code")),
                        self._neighborhood_name(office.get("neighborhood_code")),
                        "office_documented",
                        source_link_id,
                        "A",
                    ),
                )
        # Preserve the many-to-one relationship between a professional
        # observation and its offices/service-area claims from earlier sessions.
        linked_tables = (
            ("session60_office_observation", "office"),
            ("session60_service_area_observation", "service"),
        )
        for table, kind in linked_tables:
            for item in self._source_rows(table):
                parent = _text(_first(item, "professional_observation_id"))
                if not parent:
                    continue
                parent_link = self.db.execute(
                    "SELECT entity_id FROM commercial_entity_source WHERE source_table='session60_professional_observation' AND source_record_id=?",
                    (parent,),
                ).fetchone()
                if not parent_link:
                    continue
                entity_id = parent_link[0]
                source_id = _text(
                    _first(item, "office_observation_id", "service_observation_id")
                ) or _id(item)
                source_link_id = "source:" + _id(table, source_id)
                raw = json.dumps(item, ensure_ascii=False, default=str)
                self.db.execute(
                    """INSERT OR IGNORE INTO commercial_entity_source
                    (source_link_id,entity_id,source_table,source_record_id,source_name,source_url,checked_on,
                     evidence_level,admission_status,reuse_scope,raw_json) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        source_link_id,
                        entity_id,
                        table,
                        source_id,
                        "S60 linked territorial observation",
                        item.get("source_url"),
                        item.get("checked_on"),
                        _text(item.get("evidence_type"))
                        if item.get("evidence_type") in {"A", "B", "C", "D", "X"}
                        else "C",
                        kind,
                        None,
                        raw,
                    ),
                )
                if kind == "office":
                    self.db.execute(
                        "INSERT OR IGNORE INTO commercial_entity_office VALUES(?,?,?,?,?,?,?,?,?)",
                        (
                            "office:" + _id(entity_id, source_id),
                            entity_id,
                            _text(_first(item, "address", "office_address")),
                            _text(_first(item, "postal_code", "office_postal_code")),
                            _text(_first(item, "municipality", "office_municipality")),
                            _text(_first(item, "neighborhood", "office_neighborhood")),
                            "office_observation",
                            source_link_id,
                            "C",
                        ),
                    )
                else:
                    area = _text(_first(item, "area_label", "territory", "name"))
                    if area:
                        self.db.execute(
                            "INSERT OR IGNORE INTO commercial_entity_service_area VALUES(?,?,?,?,?,?,?)",
                            (
                                "area:" + _id(entity_id, source_id),
                                entity_id,
                                area,
                                _text(_first(item, "scope", "area_scope")),
                                _text(_first(item, "evidence_type")) or "observed",
                                source_link_id,
                                "C",
                            ),
                        )
        # Preserve every source observation, even if it is only a prospect.
        adapters = (
            ("session49_admin_candidate", ("candidate_id",), "administrator", "administrator"),
            ("session50_rehabilitator_candidate", ("candidate_id",), "rehabilitator", None),
            ("session53_prospect", ("prospect_id",), None, "entity_type"),
            ("session54_candidate", ("record_id",), None, "entity_type"),
            ("session54_observation", ("record_id",), None, "entity_type"),
            ("session55b_prospect", ("prospect_id",), None, "entity_type"),
            ("session56_enrichment_record", ("record_id",), None, "entity_type"),
            ("session57_professional_observation", ("observation_id",), None, "entity_type"),
            ("session58_acquisition_observation", ("observation_id",), None, "entity_type"),
            ("session59_entity_observation", ("observation_id",), None, "entity_type"),
            ("session60_professional_observation", ("observation_id",), None, "entity_type"),
            ("session61_professional_observation", ("observation_id",), None, "entity_type"),
        )
        for table, ids, fixed, type_field in adapters:
            self._add_table(
                table,
                id_fields=ids,
                type_field=type_field,
                fixed_type=fixed,
                skip_statuses=("reference_only", "review_reference"),
            )
        # Refs without enough identity are still accessible in a review lane.
        for table, id_fields, type_field in (
            ("session55b_prospect", ("prospect_id",), "entity_type"),
            ("session53_prospect", ("prospect_id",), "entity_type"),
            ("session54_candidate", ("record_id",), "entity_type"),
        ):
            if not self.db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
            ).fetchone():
                continue
            for row in self._source_rows(table):
                if _type(row.get(type_field)) not in {
                    "administrator",
                    "rehabilitator",
                    "administrator_individual",
                }:
                    continue
                status = _norm(_first(row, "admission_level", "quality", "status"))
                if status in {"d", "reference", "pending", "pending review"}:
                    rid = str(_first(row, *id_fields))
                    self.add(
                        table, rid, row, forced_type=_type(row.get(type_field)), pending_only=True
                    )
        # One primary data source can have many exact domains; create candidate
        # links after all entries and validate reproducibility by stable IDs.
        self.db.commit()
        return {
            **self.stats,
            "entity_counts": dict(
                self.db.execute(
                    "SELECT entity_type,count(*) FROM commercial_entity GROUP BY entity_type"
                ).fetchall()
            ),
            "source_observation_rows": self.db.execute(
                "SELECT count(*) FROM commercial_entity_source"
            ).fetchone()[0],
            "pending_reference_rows": self.db.execute(
                "SELECT count(*) FROM commercial_reference_pending"
            ).fetchone()[0],
            "possible_duplicate_pairs": self.db.execute(
                "SELECT count(*) FROM commercial_identity_candidate"
            ).fetchone()[0],
        }

    def _municipality_name(self, code: Any) -> str | None:
        if code is None:
            return None
        for table in (
            "s59_municipality_index",
            "municipality",
            "municipalities",
            "municipality_catalog",
        ):
            if self.db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
            ).fetchone():
                columns = {row[1] for row in self.db.execute(f'PRAGMA table_info("{table}")')}
                code_col = next(
                    (
                        name
                        for name in ("code", "municipality_code", "ine_code", "id")
                        if name in columns
                    ),
                    None,
                )
                name_col = next(
                    (
                        name
                        for name in ("municipality_name", "name", "display_name")
                        if name in columns
                    ),
                    None,
                )
                if code_col and name_col:
                    result = self.db.execute(
                        f'SELECT "{name_col}" FROM "{table}" WHERE "{code_col}"=? LIMIT 1', (code,)
                    ).fetchone()
                    if result:
                        return _text(result[0])
        return _text(code)

    def _neighborhood_name(self, code: Any) -> str | None:
        if code is None:
            return None
        for table in ("neighborhood", "neighborhoods", "madrid_neighborhood"):
            if self.db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
            ).fetchone():
                columns = {row[1] for row in self.db.execute(f'PRAGMA table_info("{table}")')}
                code_col = next(
                    (name for name in ("code", "neighborhood_code", "id") if name in columns), None
                )
                name_col = next(
                    (
                        name
                        for name in ("name", "neighborhood_name", "display_name")
                        if name in columns
                    ),
                    None,
                )
                if code_col and name_col:
                    result = self.db.execute(
                        f'SELECT "{name_col}" FROM "{table}" WHERE "{code_col}"=? LIMIT 1', (code,)
                    ).fetchone()
                    if result:
                        return _text(result[0])
        return _text(code)


def build_catalog(path: str, acquisition_dir: str | Path | None = None) -> dict[str, Any]:
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys=ON")
    builder = CatalogBuilder(db)
    result = builder.build()
    if acquisition_dir:
        root = Path(acquisition_dir)
        result["acquisition_observations"] = {
            "administrators": builder.add_acquisition_file(
                root / "admins" / "records.json", "s62_admins", "administrator"
            ),
            "administrators_capital": builder.add_acquisition_file(
                root / "admins_capital" / "records.json", "s62_admins_capital", "administrator"
            ),
            "rehabilitators": builder.add_acquisition_file(
                root / "rehabilitators" / "records.json", "s62_rehabilitators", "rehabilitator"
            ),
            "rehabilitators_additional": builder.add_acquisition_file(
                root / "rehabilitators_additional" / "additional_records.json",
                "s62_rehabilitators_additional",
                "rehabilitator",
            ),
        }
        db.commit()
        result["entity_counts"] = dict(
            db.execute(
                "SELECT entity_type,count(*) FROM commercial_entity GROUP BY entity_type"
            ).fetchall()
        )
        result["source_observation_rows"] = db.execute(
            "SELECT count(*) FROM commercial_entity_source"
        ).fetchone()[0]
        result["pending_reference_rows"] = db.execute(
            "SELECT count(*) FROM commercial_reference_pending"
        ).fetchone()[0]
        result["possible_duplicate_pairs"] = db.execute(
            "SELECT count(*) FROM commercial_identity_candidate"
        ).fetchone()[0]
    db.close()
    return result
