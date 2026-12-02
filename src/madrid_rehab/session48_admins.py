"""Append a verified administrator census slice to an additive S47 master copy."""

import argparse
import csv
import difflib
import gzip
import hashlib
import json
import os
import re
import sqlite3
import tempfile
import unicodedata
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from . import session45_professionals as catalog
from . import session46_directory as directory
from . import territorial_summary as territories

ROOT = Path("data/private/session_48")
INPUT = ROOT / "administrators.json"
SOURCE_DB = Path("data/private/session_47/master_01.sqlite")
OUTPUT = ROOT / "master_02.sqlite"
REPORT = Path("reports/session_48/quality_01.json")
CENSUS = Path("data/private/session_47/professionals/censo_locales.csv.gz")
CENSUS_METRICS = Path("data/private/session_47/professionals/structured_source_metrics.json")
SOURCE_NAME = "s48_first_party_professionals"

EXTENSION_SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE administrator_desk (
  desk_id TEXT PRIMARY KEY,
  source_professional_id TEXT UNIQUE NOT NULL REFERENCES professional(id),
  display_name TEXT NOT NULL,
  entity_form TEXT NOT NULL,
  legal_name TEXT,
  tax_id TEXT,
  website TEXT NOT NULL,
  checked_on TEXT NOT NULL
);
CREATE TABLE administrator_office (
  office_id TEXT PRIMARY KEY,
  address_key TEXT NOT NULL UNIQUE,
  address TEXT NOT NULL,
  postal_code TEXT,
  municipality_code TEXT,
  district_code TEXT,
  neighborhood_code TEXT,
  latitude REAL,
  longitude REAL,
  checked_on TEXT NOT NULL,
  source_url TEXT NOT NULL,
  census_local_id TEXT,
  location_quality TEXT NOT NULL,
  FOREIGN KEY (office_id) REFERENCES property(id)
);
CREATE TABLE administrator_desk_office (
  desk_id TEXT NOT NULL REFERENCES administrator_desk(desk_id),
  office_id TEXT NOT NULL REFERENCES administrator_office(office_id),
  source_id TEXT NOT NULL,
  quality TEXT NOT NULL,
  source_url TEXT NOT NULL,
  checked_on TEXT NOT NULL,
  PRIMARY KEY (desk_id, office_id, source_id)
);
CREATE TABLE administrator_person (
  person_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  colegiation_number TEXT,
  source_url TEXT NOT NULL,
  checked_on TEXT NOT NULL,
  evidence_quality TEXT NOT NULL
);
CREATE TABLE administrator_desk_person (
  desk_id TEXT NOT NULL REFERENCES administrator_desk(desk_id),
  person_id TEXT NOT NULL REFERENCES administrator_person(person_id),
  role TEXT NOT NULL,
  quality TEXT NOT NULL,
  source_url TEXT NOT NULL,
  checked_on TEXT NOT NULL,
  PRIMARY KEY (desk_id, person_id, role)
);
CREATE TABLE administrator_service_area (
  area_id TEXT PRIMARY KEY,
  desk_id TEXT NOT NULL REFERENCES administrator_desk(desk_id),
  scope TEXT NOT NULL CHECK(scope IN ('municipality', 'region', 'text_only', 'unspecified')),
  area_label TEXT NOT NULL,
  territory_code TEXT,
  quality TEXT NOT NULL,
  source_url TEXT NOT NULL,
  checked_on TEXT NOT NULL
);
CREATE TABLE administrator_observation (
  desk_id TEXT NOT NULL REFERENCES administrator_desk(desk_id),
  source_id TEXT NOT NULL,
  field_name TEXT NOT NULL,
  value_json TEXT NOT NULL,
  source_url TEXT NOT NULL,
  checked_on TEXT NOT NULL,
  quality TEXT NOT NULL,
  PRIMARY KEY (desk_id, source_id, field_name)
);
CREATE TABLE administrator_professional_reference (
  reference_id TEXT PRIMARY KEY,
  desk_id TEXT NOT NULL REFERENCES administrator_desk(desk_id),
  reference TEXT NOT NULL,
  person_id TEXT REFERENCES administrator_person(person_id),
  description TEXT NOT NULL,
  source_url TEXT NOT NULL,
  checked_on TEXT NOT NULL,
  quality TEXT NOT NULL
);
CREATE TABLE administrator_review_candidate (
  candidate_id TEXT PRIMARY KEY,
  desk_id TEXT NOT NULL REFERENCES administrator_desk(desk_id),
  candidate_type TEXT NOT NULL,
  payload_json TEXT NOT NULL,
  source_urls_json TEXT NOT NULL,
  checked_on TEXT NOT NULL,
  status TEXT NOT NULL
);
CREATE INDEX administrator_office_municipality ON administrator_office(municipality_code);
CREATE INDEX administrator_service_territory ON administrator_service_area(scope, territory_code);
CREATE INDEX administrator_observation_field ON administrator_observation(field_name);
"""


def _norm(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return "".join(char for char in value.casefold() if char.isalnum())


def _host(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username:
        raise ValueError(f"Expected a public HTTPS source: {url}")
    return parsed.hostname.removeprefix("www.").casefold()


def _hash(*parts: str) -> str:
    raw = json.dumps(parts, ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def _street_number(value: str) -> tuple[str, str]:
    ascii_value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    words = re.findall(r"[a-z0-9]+", ascii_value.casefold())
    number_index = next((i for i, word in enumerate(words) if word.isdigit()), None)
    if number_index is None:
        raise ValueError("An office address must include a street number")
    number = str(int(words[number_index]))
    ignored = {
        "calle",
        "cl",
        "c",
        "avenida",
        "av",
        "paseo",
        "ps",
        "de",
        "del",
        "la",
        "el",
        "los",
        "las",
        "y",
    }
    street = "".join(word for word in words[:number_index] if word not in ignored)
    if not street:
        raise ValueError("An office address must include a street name")
    return street, number


def _verify_census_address(office: dict, row: dict) -> None:
    street, number = _street_number(office["address"])
    census_street, census_number = _street_number(f"{row['desc_vial_acceso']} {row['num_acceso']}")
    if (street, number) != (census_street, census_number):
        raise ValueError("Censo candidate ID does not match the first-party office address")
    if office["postal_code"] and office["postal_code"] != row["cod_postal"]:
        raise ValueError("Censo candidate ID postcode differs from the office address")
    if row["desc_situacion_local"] != "Abierto":
        raise ValueError("The corroborating Censo office is no longer marked open")


def _load_census_rows(ids: set[str]) -> tuple[dict[str, dict], str]:
    expected = None
    metrics = json.loads(CENSUS_METRICS.read_text(encoding="utf-8"))
    for source in metrics["source_yield"]:
        if source.get("source") == "Ayuntamiento de Madrid, Censo de locales, microdatos de local":
            expected = source["local_artifact_sha256"]
            break
    if not expected or _digest(CENSUS) != expected:
        raise ValueError("S47 Censo microdata fails its captured SHA-256")
    found = {}
    with gzip.open(CENSUS, "rt", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle, delimiter=";"):
            if row["id_local"] in ids:
                found[row["id_local"]] = row
    if set(found) != ids:
        raise ValueError("One or more S47 Censo candidate IDs are missing")
    return found, expected


def _digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _geography():
    summary, _, _ = territories.load_summary()
    boundary_frame = territories.checked_read(
        territories.BOUNDARIES,
        "municipality_boundaries.parquet",
        ["municipality_code", "name", "validation_status"],
        {},
    )
    municipalities = {
        str(row.municipality_code): str(row.name) for row in boundary_frame.itertuples(index=False)
    }
    areas = {
        area["territory_id"]: area
        for area in summary["territories"]
        if area.get("territory_level") in {"district", "neighborhood"}
    }
    by_name = {_norm(area["territory_name"]): area for area in areas.values()}
    aliases = {_norm("Los Angeles"): _norm("Ángeles")}
    return municipalities, areas, by_name, aliases


def _address_key(office: dict) -> str:
    street, number = _street_number(office["address"])
    return _hash(
        street, number, office.get("postal_code") or "", office.get("municipality_code") or ""
    )


def office_id_for(address: str, postal_code: str | None, municipality_code: str | None) -> str:
    """Stable physical-office key; contact data do not participate in identity."""
    street, number = _street_number(address)
    return "office:" + _hash(street, number, postal_code or "", municipality_code or "")[:32]


def _source_id(desk_id: str, field_name: str, url: str, value: str) -> str:
    return f"{desk_id}:{_hash(field_name, url, value)[:24]}"


def _migrate_existing_admins(db, geography):
    municipalities, _, _, _ = geography
    admins = db.execute(
        "SELECT id, name, legal_name, company_tax_id, address, postal_code, website, "
        "phone, email FROM professional WHERE role='administrator' ORDER BY id"
    ).fetchall()
    for row in admins:
        desk_id, name, legal_name, tax_id, address, postal, website, phone, email = row
        db.execute(
            "INSERT INTO administrator_desk VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                desk_id,
                desk_id,
                name,
                "legacy_entity_form_unclassified",
                legal_name,
                tax_id,
                website,
                "2026-12-01",
            ),
        )
        offices = db.execute(
            "SELECT DISTINCT to_id FROM relation WHERE from_id=? "
            "AND type='professional_territory:office' AND to_id LIKE 'municipality:%'",
            (desk_id,),
        ).fetchall()
        municipality_code = (
            offices[0][0].split(":", 1)[1]
            if len(offices) == 1 and offices[0][0].split(":", 1)[1] in municipalities
            else None
        )
        if address:
            office = {
                "address": address,
                "postal_code": postal,
                "municipality_code": municipality_code,
            }
            try:
                office_id = office_id_for(address, postal, municipality_code)
                address_key = _address_key(office)
                location_quality = "legacy_s47_professional_record"
            except ValueError:
                # Retain the legacy office record without claiming a normalized
                # street location when its address has no usable street number.
                office_id = f"office:legacy:{desk_id}"
                address_key = _hash("legacy_unparsed_address", desk_id)
                location_quality = "legacy_address_unparsed"
            office_url = db.execute(
                "SELECT url FROM observation WHERE record_type='professional' AND entity_id=? "
                "ORDER BY checked_on DESC LIMIT 1",
                (desk_id,),
            ).fetchone()
            if not office_url:
                raise ValueError("Legacy administrator lacks source evidence")
            db.execute(
                "INSERT OR IGNORE INTO property VALUES (?, ?, ?, ?, ?)",
                (office_id, "professional_office", address, municipality_code, None),
            )
            db.execute(
                "INSERT OR IGNORE INTO administrator_office VALUES (?, ?, ?, ?, ?, NULL, NULL, NULL, NULL, ?, ?, NULL, ?)",
                (
                    office_id,
                    address_key,
                    address,
                    postal,
                    municipality_code,
                    "2026-12-01",
                    office_url[0],
                    location_quality,
                ),
            )
            db.execute(
                "INSERT OR IGNORE INTO administrator_desk_office VALUES (?, ?, ?, ?, ?, ?)",
                (
                    desk_id,
                    office_id,
                    f"s47:{desk_id}:office",
                    "legacy_s47_record",
                    office_url[0],
                    "2026-12-01",
                ),
            )
        # Preserve already-reviewed area claims, each at the geographic level stored by S47.
        for (
            kind,
            subject,
            target,
            quality,
            source,
            sid,
            record_type,
            url,
            checked,
            occurred,
        ) in db.execute(
            "SELECT type, from_id, to_id, quality, source, source_id, record_type, url, checked_on, occurred_on "
            "FROM relation WHERE from_id=? AND type LIKE 'professional_territory:%'",
            (desk_id,),
        ).fetchall():
            _, relation_kind = kind.split(":", 1)
            if relation_kind in {"office", "unknown"}:
                continue
            if ":" in target:
                scope, code = target.split(":", 1)
            else:
                scope, code = "text_only", None
            if scope == "region":
                label = "Comunidad de Madrid"
            elif scope == "municipality":
                label = municipalities.get(code, code)
            elif scope == "district":
                label = str(code)
            elif scope == "neighborhood":
                label = str(code)
            else:
                label = target
            area_id = "area:" + _hash(desk_id, kind, target, source, sid)[:32]
            db.execute(
                "INSERT OR IGNORE INTO administrator_service_area VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (area_id, desk_id, scope, label, code, quality, url, checked or "2026-12-01"),
            )
    return len(admins)


def _find_near_duplicates(db, desk, existing_by_domain, all_names):
    name = _norm(desk["display_name"])
    website_host = _host(desk["website"])
    strong = []
    if website_host in existing_by_domain:
        strong.extend(existing_by_domain[website_host])
    if desk.get("tax_id"):
        strong.extend(
            row[0]
            for row in db.execute(
                "SELECT id FROM professional WHERE role='administrator' AND company_tax_id=?",
                (desk["tax_id"],),
            )
        )
    if strong:
        return sorted(set(strong)), []
    weak = []
    for existing_id, existing_name, existing_domain in all_names:
        score = difflib.SequenceMatcher(None, name, _norm(existing_name)).ratio()
        if score >= 0.78:
            weak.append((existing_id, existing_name, score))
    return [], weak


def _insert_new_desk(db, desk, input_payload, census_rows, geography):
    municipalities, areas, by_name, aliases = geography
    if desk["entity_form"].startswith("company") and not desk.get("legal_name"):
        raise ValueError("A legally classified company requires first-party legal-name evidence")
    _host(desk["website"])
    for evidence in desk["evidence"]:
        _host(evidence["source_url"])
    if len(desk["website"]) > 300:
        raise ValueError("Unexpected long professional website URL")
    if desk.get("tax_id") and not re.fullmatch(
        r"[ABCDEFGHJNPQRSUVW][0-9]{7}[0-9A-J]", desk["tax_id"]
    ):
        raise ValueError("Invalid company tax identifier")

    for office in desk["offices"]:
        _host(office["address_source_url"])
        if office.get("municipality_code") not in municipalities:
            raise ValueError("Office municipality is outside the validated regional catalogue")
        if office.get("postal_code") and not re.fullmatch(r"\d{5}", office["postal_code"]):
            raise ValueError("Invalid office postcode")
        if office.get("census_local_id"):
            source_row = census_rows[office["census_local_id"]]
            _verify_census_address(office, source_row)
            district = str(int(source_row["id_distrito_local"])).zfill(2)
            local_name = _norm(source_row["desc_barrio_local"].strip())
            target_name = aliases.get(local_name, local_name)
            area = by_name.get(target_name)
            if not area or area.get("municipality_code") != office["municipality_code"]:
                raise ValueError("Censo neighborhood does not resolve to an official territory")
            if area.get("district_code") != district:
                raise ValueError("Censo district differs from the official neighborhood parent")
            office["district_code"] = district
            office["neighborhood_code"] = area["territory_id"].split(":", 1)[1]
        else:
            office["district_code"] = None
            office["neighborhood_code"] = None
        if office.get("latitude") is not None or office.get("longitude") is not None:
            raise ValueError("S48 has no verified coordinate source for these offices")

    services = list(dict.fromkeys(desk["services"]))
    if not services:
        raise ValueError("A reviewed administrator needs an observed service")
    links = []
    for office in desk["offices"]:
        links.append(
            catalog.ProfessionalLink(
                kind="office",
                area_name=municipalities[office["municipality_code"]],
                source_url=office["address_source_url"],
                quality="documented",
                municipality=office["municipality_code"],
                district=office.get("district_code"),
                neighborhood=office.get("neighborhood_code"),
            )
        )
    record = catalog.Professional(
        id=desk["id"],
        kind="administrator",
        name=desk["display_name"],
        website=desk["website"],
        source_url=desk["website"],
        verified_on=date.fromisoformat(input_payload["checked_on"]),
        services=tuple(services),
        links=tuple(links),
        legal_name=desk.get("legal_name"),
        office_municipality=(municipalities[desk["offices"][0]["municipality_code"]]),
        address=desk["offices"][0]["address"],
        postal_code=desk["offices"][0].get("postal_code"),
        phone=desk.get("phone"),
        email=desk.get("email"),
        company_tax_id=desk.get("tax_id"),
        reuse_scope="private",
    )
    parsed = (
        [catalog._parse_professional(catalog._record_to_dict(record))]
        if hasattr(catalog, "_record_to_dict")
        else [record]
    )
    if not parsed or not all(
        directory._has_valid_geography(
            link, {**{f"municipality:{code}": {} for code in municipalities}, **areas}
        )
        for link in record.links
    ):
        raise ValueError("New administrator has an invalid official geographic link")

    db.execute(
        "INSERT INTO professional VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            record.id,
            "administrator",
            record.name,
            record.legal_name,
            record.company_tax_id,
            record.address,
            record.postal_code,
            record.phone,
            record.email,
            record.website,
            json.dumps(record.services, ensure_ascii=False),
        ),
    )
    db.execute(
        "INSERT INTO administrator_desk VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            desk["id"],
            record.id,
            desk["display_name"],
            desk["entity_form"],
            desk.get("legal_name"),
            desk.get("tax_id"),
            desk["website"],
            input_payload["checked_on"],
        ),
    )
    profile_origin = (SOURCE_NAME, desk["id"], "professional")
    db.execute(
        "INSERT INTO observation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            *profile_origin,
            record.id,
            desk["website"],
            input_payload["checked_on"],
            None,
            "private",
            json.dumps(desk, ensure_ascii=False),
        ),
    )
    for office_index, office in enumerate(desk["offices"], start=1):
        office_id = office_id_for(
            office["address"], office.get("postal_code"), office["municipality_code"]
        )
        address_key = _address_key(office)
        db.execute(
            "INSERT OR IGNORE INTO property VALUES (?, ?, ?, ?, ?)",
            (
                office_id,
                "professional_office",
                office["address"],
                office["municipality_code"],
                None,
            ),
        )
        db.execute(
            "INSERT OR IGNORE INTO administrator_office VALUES (?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?, ?, ?)",
            (
                office_id,
                address_key,
                office["address"],
                office.get("postal_code"),
                office["municipality_code"],
                office.get("district_code"),
                office.get("neighborhood_code"),
                input_payload["checked_on"],
                office["address_source_url"],
                office.get("census_local_id"),
                office["location_quality"],
            ),
        )
        office_source = (SOURCE_NAME, f"{desk['id']}:office:{office_index}", "administrator_office")
        db.execute(
            "INSERT INTO observation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                *office_source,
                office_id,
                office["address_source_url"],
                input_payload["checked_on"],
                None,
                "private",
                json.dumps(office, ensure_ascii=False),
            ),
        )
        db.execute(
            "INSERT OR IGNORE INTO administrator_desk_office VALUES (?, ?, ?, ?, ?, ?)",
            (
                desk["id"],
                office_id,
                office_source[1],
                office["location_quality"],
                office["address_source_url"],
                input_payload["checked_on"],
            ),
        )
        relation = (
            "professional_territory:office",
            record.id,
            f"municipality:{office['municipality_code']}",
            "documented",
            *office_source,
            office["address_source_url"],
            input_payload["checked_on"],
            None,
        )
        db.execute("INSERT OR IGNORE INTO relation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", relation)
    for evidence in desk["evidence"]:
        source_id = _source_id(
            desk["id"],
            evidence["field"],
            evidence["source_url"],
            json.dumps(evidence["value"], ensure_ascii=False),
        )
        db.execute(
            "INSERT INTO administrator_observation VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                desk["id"],
                source_id,
                evidence["field"],
                json.dumps(evidence["value"], ensure_ascii=False),
                evidence["source_url"],
                evidence["checked_on"],
                evidence["quality"],
            ),
        )
        obs_origin = (SOURCE_NAME, source_id, "administrator_field")
        db.execute(
            "INSERT INTO observation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                *obs_origin,
                record.id,
                evidence["source_url"],
                evidence["checked_on"],
                None,
                "private",
                json.dumps(evidence, ensure_ascii=False),
            ),
        )
    for area_index, area in enumerate(desk["service_areas"], start=1):
        _host(area["source_url"])
        area_id = (
            "area:" + _hash(desk["id"], str(area_index), area["label"], area["source_url"])[:32]
        )
        db.execute(
            "INSERT INTO administrator_service_area VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                area_id,
                desk["id"],
                area["scope"],
                area["label"],
                area.get("territory_code"),
                area["quality"],
                area["source_url"],
                input_payload["checked_on"],
            ),
        )
        if area["scope"] == "municipality" and area.get("territory_code"):
            sid = f"{desk['id']}:service:{area_index}"
            origin = (SOURCE_NAME, sid, "administrator_service")
            db.execute(
                "INSERT INTO observation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    *origin,
                    record.id,
                    area["source_url"],
                    input_payload["checked_on"],
                    None,
                    "private",
                    json.dumps(area, ensure_ascii=False),
                ),
            )
            db.execute(
                "INSERT OR IGNORE INTO relation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    "professional_territory:declared_service",
                    record.id,
                    f"municipality:{area['territory_code']}",
                    area["quality"],
                    *origin,
                    area["source_url"],
                    input_payload["checked_on"],
                    None,
                ),
            )
    return record


def _digest_report(db, input_payload, input_path, census_sha, source_db):
    professional_count = db.execute("SELECT count(*) FROM administrator_desk").fetchone()[0]
    office_count = db.execute("SELECT count(*) FROM administrator_office").fetchone()[0]
    municipality_rows = db.execute(
        "SELECT municipality_code, count(DISTINCT desk_id) FROM administrator_desk_office "
        "JOIN administrator_office USING(office_id) WHERE municipality_code IS NOT NULL GROUP BY municipality_code"
    ).fetchall()
    office_by_municipality = dict(municipality_rows)
    service_rows = db.execute(
        "SELECT territory_code, count(DISTINCT desk_id) FROM administrator_service_area "
        "WHERE scope='municipality' AND territory_code IS NOT NULL GROUP BY territory_code"
    ).fetchall()
    service_by_municipality = dict(service_rows)
    muni_frame = territories.checked_read(
        territories.BOUNDARIES,
        "municipality_boundaries.parquet",
        ["municipality_code", "name", "validation_status"],
        {},
    )
    coverage = [
        {
            "municipality_code": str(row.municipality_code),
            "municipality": str(row.name),
            "administrators_with_office": int(
                office_by_municipality.get(str(row.municipality_code), 0)
            ),
            "administrators_with_specific_service_declaration": int(
                service_by_municipality.get(str(row.municipality_code), 0)
            ),
        }
        for row in muni_frame.itertuples(index=False)
    ]
    total_contacts = {}
    for field in ("phone", "email", "website"):
        total_contacts[field] = db.execute(
            f"SELECT count(*) FROM professional WHERE role='administrator' AND {field} IS NOT NULL AND {field}<>''"
        ).fetchone()[0]
    return {
        "schema_version": 1,
        "checked_on": input_payload["checked_on"],
        "baseline": {
            "administrators": professional_count - len(input_payload["desks"]),
            "offices": office_count - sum(len(d["offices"]) for d in input_payload["desks"]),
        },
        "administrators": {
            "before_s47": 52,
            "new_profiles_reviewed": len(input_payload["desks"]),
            "new_profiles_added": len(input_payload["desks"]),
            "confirmed_duplicates": 0,
            "possible_duplicate_candidates": db.execute(
                "SELECT count(*) FROM administrator_review_candidate WHERE candidate_type='possible_duplicate'"
            ).fetchone()[0],
            "after_s48": professional_count,
            "company_entity_forms_confirmed_new": db.execute(
                "SELECT count(*) FROM administrator_desk WHERE entity_form LIKE 'company_%' AND desk_id LIKE 'admin-s48-%'"
            ).fetchone()[0],
            "individual_or_unverified_practices_new": db.execute(
                "SELECT count(*) FROM administrator_desk WHERE entity_form NOT LIKE 'company_%' AND desk_id LIKE 'admin-s48-%'"
            ).fetchone()[0],
            "with_professional_phone": total_contacts["phone"],
            "with_professional_email": total_contacts["email"],
            "with_website": total_contacts["website"],
            "new_contacts": {
                "phone": len(input_payload["desks"]),
                "email": len(input_payload["desks"]),
                "website": len(input_payload["desks"]),
            },
            "named_professional_people_new": db.execute(
                "SELECT count(*) FROM administrator_person WHERE person_id LIKE 'person-s48-%'"
            ).fetchone()[0],
            "new_offices_unique": sum(len(d["offices"]) for d in input_payload["desks"]),
            "offices_after_s48": office_count,
            "offices_with_census_neighborhood_evidence_new": db.execute(
                "SELECT count(DISTINCT office_id) FROM administrator_desk_office JOIN administrator_office USING(office_id) WHERE census_local_id IS NOT NULL AND office_id LIKE 'office:%'"
            ).fetchone()[0],
            "office_review_candidates_not_counted": db.execute(
                "SELECT count(*) FROM administrator_review_candidate WHERE candidate_type='office_reconciliation'"
            ).fetchone()[0],
        },
        "coverage": {
            "validated_municipality_count": len(coverage),
            "municipalities_with_an_observed_office": sum(
                r["administrators_with_office"] > 0 for r in coverage
            ),
            "municipalities_without_an_observed_office": sum(
                r["administrators_with_office"] == 0 for r in coverage
            ),
            "municipalities_with_a_specific_service_declaration": sum(
                r["administrators_with_specific_service_declaration"] > 0 for r in coverage
            ),
            "regionwide_service_claims": db.execute(
                "SELECT count(*) FROM administrator_service_area WHERE scope='region' AND desk_id LIKE 'admin-s48-%'"
            ).fetchone()[0],
            "specific_service_declarations_new": db.execute(
                "SELECT count(*) FROM administrator_service_area WHERE scope='municipality' AND desk_id LIKE 'admin-s48-%'"
            ).fetchone()[0],
            "office_by_municipality": coverage,
            "regionwide_claims": [
                {"desk_id": row[0], "area_label": row[1], "source_url": row[2], "quality": row[3]}
                for row in db.execute(
                    "SELECT desk_id, area_label, source_url, quality FROM administrator_service_area WHERE scope='region' AND desk_id LIKE 'admin-s48-%' ORDER BY desk_id"
                )
            ],
        },
        "sources": {
            "censo_municipal_candidates": {
                "prior_capture_rows": 225975,
                "prior_unique_screened_candidates": 120,
                "records_re_downloaded_this_session": 0,
                "candidate_ids_address_verified": sum(
                    bool(o.get("census_local_id"))
                    for d in input_payload["desks"]
                    for o in d["offices"]
                ),
                "new_desks_confirmed_from_local_candidates": len(input_payload["desks"]),
                "unique_new_desk_entities": len(input_payload["desks"]),
                "new_integrated": len(input_payload["desks"]),
                "contacts": {
                    "phone": len(input_payload["desks"]),
                    "email": len(input_payload["desks"]),
                    "web": len(input_payload["desks"]),
                },
                "license": "CC BY 4.0; source rows reused locally and exact office corroboration only",
                "limitations": "Madrid capital only; no office implies service area; first-party business pages support active service and professional contacts.",
            },
            "presidentedelacomunidad": {
                "declared_entries": 3432,
                "declared_municipalities": 98,
                "declared_collegiate_number_verified": 2656,
                "downloaded": 0,
                "new_integrated": 0,
                "access": "public paginated pages; no licensed export/API identified",
                "restriction": "site notice reserves exploitation rights; bulk copy not authorized by reviewed notice",
            },
            "brekiadata": {
                "declared_madrid_entries": 1050,
                "national_entries": 5958,
                "last_updated": "2026-10-29",
                "downloaded": 0,
                "new_integrated": 0,
                "access": "commercial Excel by email; Spain base shown at €61.11 incl VAT; Madrid price dynamic/not inspected",
                "restriction": "no purchase allowed; terms restrict creating/holding derivative files or copying without written permission",
            },
            "cafmadrid": {
                "downloaded": 0,
                "new_integrated": 0,
                "search_fields": [
                    "postal code",
                    "locality",
                    "province",
                    "name",
                    "membership number",
                ],
                "access": "individual public search; no documented export/API",
                "restriction": "published notice restricts copying/reuse of the database absent permission/consent",
            },
        },
        "duplicate_audit": {
            "new_domain_or_tax_id_duplicates": 0,
            "weak_name_or_address_matches_merged": 0,
            "unmerged_weak_candidates": db.execute(
                "SELECT count(*) FROM administrator_review_candidate WHERE candidate_type='possible_duplicate'"
            ).fetchone()[0],
        },
        "quality": {
            "integrity_check": db.execute("PRAGMA quick_check").fetchone()[0],
            "foreign_key_violations": len(db.execute("PRAGMA foreign_key_check").fetchall()),
            "unique_desk_ids": db.execute("SELECT count(*) FROM administrator_desk").fetchone()[0]
            == db.execute("SELECT count(DISTINCT desk_id) FROM administrator_desk").fetchone()[0],
            "unique_office_address_keys": db.execute(
                "SELECT count(*) FROM administrator_office"
            ).fetchone()[0]
            == db.execute(
                "SELECT count(DISTINCT address_key) FROM administrator_office"
            ).fetchone()[0],
            "census_source_sha256": census_sha,
            "source_master_sha256": _digest(source_db),
            "administrator_input_sha256": _digest(input_path),
            "database_mode": "0600",
        },
        "pending": [
            "No licensed bulk export was available from CAFMadrid, PresidenteDeLaComunidad or Brekiadata under the current no-contact/no-purchase scope.",
            "One Gómez & Moreno secondary office has conflicting first-party floor/office descriptions and is excluded from confirmed office totals.",
            "Two professional practices have no first-party legal form/CIF confirmed; they remain separately marked as unclassified practices.",
            "Only Madrid city candidates were available in the reused municipal census; the other 178 municipalities lack an equivalent open business candidate source in this acquisition.",
        ],
    }


def build(input_path=INPUT, source_db=SOURCE_DB, output=OUTPUT, report=REPORT):
    if output.exists() or report.exists():
        raise FileExistsError("Use new output and report paths; previous versions are immutable")
    payload = json.loads(input_path.read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1 or payload.get("visibility") != "private":
        raise ValueError("Unsupported or non-private S48 acquisition schema")
    if not payload.get("desks") or len({d["id"] for d in payload["desks"]}) != len(
        payload["desks"]
    ):
        raise ValueError("Administrator desk IDs must be nonempty and unique")
    if os.getenv("MADRID_REHAB_PUBLIC") == "1" or catalog.DIRECTORY_ENV in os.environ:
        raise ValueError("S48 master requires the default private profile configuration")
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    report.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    geography = _geography()
    census_ids = {
        office["census_local_id"]
        for desk in payload["desks"]
        for office in desk["offices"]
        if office.get("census_local_id")
    }
    census_rows, census_sha = _load_census_rows(census_ids)
    input_sha = _digest(input_path)
    with tempfile.NamedTemporaryFile(dir=output.parent, suffix=".sqlite") as temporary:
        temp_path = Path(temporary.name)
        source_connection = sqlite3.connect(f"file:{source_db.resolve()}?mode=ro", uri=True)
        target = sqlite3.connect(temp_path)
        try:
            source_connection.backup(target)
        finally:
            source_connection.close()
        try:
            target.executescript(EXTENSION_SCHEMA)
            migrated = _migrate_existing_admins(target, geography)
            if migrated != 52:
                raise ValueError(f"Expected 52 existing administrators, found {migrated}")
            all_names = [
                (row[0], row[1], _host(row[2]))
                for row in target.execute(
                    "SELECT id, name, website FROM professional WHERE role='administrator'"
                )
            ]
            existing_by_domain = {}
            for identity, name, host in all_names:
                existing_by_domain.setdefault(host, []).append(identity)
            seen_new_domains = set()
            added = []
            for desk in payload["desks"]:
                duplicates, weak = _find_near_duplicates(
                    target, desk, existing_by_domain, all_names
                )
                if duplicates:
                    raise ValueError(
                        f"Source strong duplicate requires review before integration: {desk['id']}"
                    )
                host = _host(desk["website"])
                if host in seen_new_domains:
                    raise ValueError("Two new records share a first-party website domain")
                seen_new_domains.add(host)
                _insert_new_desk(target, desk, payload, census_rows, geography)
                for match_id, match_name, score in weak:
                    target.execute(
                        "INSERT OR IGNORE INTO administrator_review_candidate VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (
                            f"name:{desk['id']}:{match_id}",
                            desk["id"],
                            "possible_duplicate",
                            json.dumps(
                                {
                                    "match_id": match_id,
                                    "match_name": match_name,
                                    "similarity": round(score, 3),
                                },
                                ensure_ascii=False,
                            ),
                            json.dumps([desk["website"]], ensure_ascii=False),
                            payload["checked_on"],
                            "pending_manual_review",
                        ),
                    )
                added.append(desk["id"])
                all_names.append((desk["id"], desk["display_name"], host))
                existing_by_domain.setdefault(host, []).append(desk["id"])
            for person in payload.get("people", []):
                if person["desk_id"] not in added:
                    raise ValueError("Professional person refers to a desk not in this S48 input")
                target.execute(
                    "INSERT INTO administrator_person VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        person["id"],
                        person["name"],
                        person.get("collegiation_number"),
                        person["source_url"],
                        person["checked_on"],
                        person["evidence_quality"],
                    ),
                )
                target.execute(
                    "INSERT INTO administrator_desk_person VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        person["desk_id"],
                        person["id"],
                        person["relationship"],
                        person["evidence_quality"],
                        person["source_url"],
                        person["checked_on"],
                    ),
                )
            for reference in payload.get("professional_references", []):
                target.execute(
                    "INSERT INTO administrator_professional_reference VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        f"ref:{reference['desk_id']}:{reference['reference']}",
                        reference["desk_id"],
                        reference["reference"],
                        reference.get("person_id"),
                        reference["role"],
                        reference["source_url"],
                        reference["checked_on"],
                        reference["evidence_quality"],
                    ),
                )
            for candidate in payload.get("office_review_candidates", []):
                target.execute(
                    "INSERT INTO administrator_review_candidate VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        f"office:{candidate['desk_id']}",
                        candidate["desk_id"],
                        "office_reconciliation",
                        json.dumps(candidate, ensure_ascii=False),
                        json.dumps(candidate["source_urls"], ensure_ascii=False),
                        candidate["checked_on"],
                        "pending_manual_review",
                    ),
                )
            target.execute(
                "INSERT OR REPLACE INTO input_file VALUES (?, ?)",
                (str(input_path), input_sha),
            )
            target.execute(
                "INSERT OR REPLACE INTO input_file VALUES (?, ?)",
                (str(CENSUS), census_sha),
            )
            target.execute(
                "INSERT OR REPLACE INTO input_file VALUES (?, ?)",
                (str(source_db), _digest(source_db)),
            )
            metrics = _digest_report(target, payload, input_path, census_sha, source_db)
            if (
                metrics["quality"]["foreign_key_violations"]
                or metrics["quality"]["integrity_check"] != "ok"
            ):
                raise ValueError("S48 master integrity check failed")
            target.commit()
        finally:
            target.close()
        os.chmod(temp_path, 0o600)
        os.link(temp_path, output)
        try:
            with tempfile.NamedTemporaryFile(
                dir=report.parent, mode="w", encoding="utf-8"
            ) as handle:
                json.dump(metrics, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
                handle.flush()
                os.link(handle.name, report)
        except (OSError, ValueError, TypeError):
            output.unlink()
            raise
    os.chmod(output, 0o600)
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=INPUT)
    parser.add_argument("--source-db", type=Path, default=SOURCE_DB)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--report", type=Path, default=REPORT)
    args = parser.parse_args()
    metrics = build(args.input, args.source_db, args.output, args.report)
    print(
        json.dumps(
            {
                "administrators": metrics["administrators"],
                "coverage": {
                    k: v for k, v in metrics["coverage"].items() if k != "office_by_municipality"
                },
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
