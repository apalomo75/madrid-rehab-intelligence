"""Consolidate S57 acquisitions into a new private copy of the S56 master."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from madrid_rehab.session56_commercial_queries import list_professionals

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "data/private/session_56/master_session56_final_04.sqlite"
PRIVATE = ROOT / "data/private/session_57"
ACQ = PRIVATE / "acquisition"
MASTER = PRIVATE / "master_session57.sqlite"


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _records(path: Path) -> list[dict[str, Any]]:
    value = _json(path)
    return value.get("records", value) if isinstance(value, dict) else value


def _domain(value: Any) -> str:
    if isinstance(value, list):
        value = value[0] if value else ""
    text = str(value or "").strip()
    if not text:
        return ""
    host = urlparse(text if "://" in text else f"https://{text}").netloc.casefold()
    return host.removeprefix("www.")


def _scalar(value: Any) -> str | None:
    if isinstance(value, list):
        value = "; ".join(str(x) for x in value if x)
    text = str(value).strip() if value is not None else ""
    return text or None


def _admin_fields(row: dict[str, Any]) -> dict[str, Any]:
    contact = row.get("contact") or {}
    offices = row.get("offices") or row.get("office_locations") or []
    office = offices[0] if isinstance(offices, list) and offices else {}
    office = office or row.get("office") or {}
    return {
        "name": row.get("display_name") or row.get("name_as_published") or row.get("name"),
        "legal_name": row.get("legal_name"),
        "tax_id": row.get("tax_id"),
        "phone": _scalar(contact.get("phone") or row.get("phone_professional") or row.get("phone")),
        "email": _scalar(contact.get("email") or row.get("email_professional") or row.get("email")),
        "website": contact.get("website") or row.get("website"),
        "municipality": row.get("municipality_of_office")
        or row.get("municipality")
        or office.get("municipality"),
        "address": row.get("office_address_as_published") or office.get("address"),
        "level": row.get("admission_level") or row.get("evidence_level") or "D",
        "source_id": row.get("entity_id") or row.get("record_id"),
    }


def _schema(db: sqlite3.Connection) -> None:
    db.executescript("""
    CREATE TABLE IF NOT EXISTS session57_professional_observation (
      observation_id TEXT PRIMARY KEY, entity_type TEXT NOT NULL, display_name TEXT NOT NULL,
      legal_name TEXT, tax_id TEXT, phone TEXT, email TEXT, website TEXT, office_address TEXT,
      office_municipality TEXT, evidence_level TEXT NOT NULL, admission_status TEXT NOT NULL,
      source_name TEXT NOT NULL, source_id TEXT NOT NULL, source_url TEXT, checked_on TEXT,
      territorial_json TEXT NOT NULL, specialties_json TEXT NOT NULL, payload_json TEXT NOT NULL,
      canonical_match INTEGER NOT NULL DEFAULT 0, duplicate_of TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_s57_prof_type_muni ON session57_professional_observation(entity_type,office_municipality);
    CREATE TABLE IF NOT EXISTS session57_community_award_observation (
      observation_id TEXT PRIMARY KEY, source_name TEXT NOT NULL, source_id TEXT NOT NULL,
      beneficiary_id TEXT, beneficiary_name TEXT, address_text TEXT, municipality TEXT,
      program TEXT, call_id TEXT, bdns_id TEXT, administrative_status TEXT, amount_cents INTEGER,
      decision_date TEXT, source_url TEXT, checked_on TEXT, evidence TEXT, quality TEXT,
      existing_concession_match INTEGER NOT NULL DEFAULT 0, payload_json TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_s57_award_nif ON session57_community_award_observation(beneficiary_id);
    CREATE TABLE IF NOT EXISTS session57_grant_crosswalk_candidate (
      candidate_id TEXT PRIMARY KEY, source_award_id TEXT NOT NULL, beneficiary_nif TEXT NOT NULL,
      amount_cents INTEGER NOT NULL, award_date TEXT, candidate_basis TEXT NOT NULL,
      matching_grant_ids_json TEXT NOT NULL, candidate_count INTEGER NOT NULL,
      status TEXT NOT NULL DEFAULT 'candidate_not_confirmed'
    );
    CREATE TABLE IF NOT EXISTS session57_source_acquisition (
      source_id TEXT PRIMARY KEY, entity_type TEXT NOT NULL, source_name TEXT NOT NULL,
      source_url TEXT NOT NULL, source_record_id TEXT NOT NULL, source_updated_on TEXT,
      checked_on TEXT, reuse_scope TEXT, payload_json TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS session57_territorial_indicator (
      indicator_id TEXT PRIMARY KEY, reference_year INTEGER NOT NULL, territory_type TEXT NOT NULL,
      source_territory_code TEXT, territory_name TEXT NOT NULL, indicator_name TEXT NOT NULL,
      category_type TEXT, value_numeric REAL, value_state TEXT NOT NULL, unit TEXT,
      source_url TEXT NOT NULL, license TEXT NOT NULL, payload_json TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_s57_territory_indicator ON session57_territorial_indicator(reference_year,territory_name);
    CREATE TABLE IF NOT EXISTS session57_bdns_query_result (
      nif TEXT PRIMARY KEY, completed_on TEXT NOT NULL, grant_count INTEGER NOT NULL,
      grants_json TEXT NOT NULL, issues_json TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS session57_bdns_grant_observation (
      concession_id TEXT PRIMARY KEY, nif TEXT NOT NULL, call_id TEXT NOT NULL,
      beneficiary_name TEXT NOT NULL, grant_date TEXT NOT NULL, amount_cents INTEGER NOT NULL,
      program TEXT NOT NULL, status TEXT NOT NULL, source_url TEXT NOT NULL,
      canonical_match INTEGER NOT NULL DEFAULT 0, payload_json TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS session57_run_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    """)


def consolidate(destination: Path = MASTER) -> dict[str, Any]:
    if not BASE.is_file():
        raise FileNotFoundError(BASE)
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite existing S57 database: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(BASE, destination)
    os.chmod(destination, 0o600)
    baseline_hash = hashlib.sha256(BASE.read_bytes()).hexdigest()
    db = sqlite3.connect(destination)
    db.execute("PRAGMA foreign_keys=ON")
    _schema(db)
    existing_domains = {
        _domain(r[0]) for r in db.execute("SELECT website FROM administrator_desk WHERE website")
    }
    existing_prof_domains = {
        _domain(r[0]) for r in db.execute("SELECT website FROM professional WHERE website")
    }
    contractor_domains = {
        _domain(r[0])
        for r in db.execute("SELECT website FROM professional WHERE role='contractor' AND website")
    }
    inserted_admin = inserted_rehab = 0
    existing_directory_domains: dict[str, set[str]] = {
        "administrator": set(),
        "rehabilitator": set(),
    }
    for kind in existing_directory_domains:
        for record in list_professionals(db, role=kind):
            domain = _domain(record.get("website"))
            if domain:
                existing_directory_domains[kind].add(domain)
    seen_domains: dict[tuple[str, str], str] = {
        (kind, domain): f"s56-domain:{domain}"
        for kind, domains in existing_directory_domains.items()
        for domain in domains
    }
    batches = [
        ("administrator", "admins_capital", "records.json"),
        ("administrator", "admins_metro", "records.json"),
    ]
    for kind, folder, filename in batches:
        path = ACQ / folder / filename
        for n, row in enumerate(_records(path), 1):
            fields = _admin_fields(row)
            name = str(fields["name"] or "").strip()
            if not name:
                continue
            web = fields["website"]
            dom = _domain(web)
            # Directory-only match is not a canonical entity merge; retain as an observation.
            matched = bool(dom and dom in (existing_domains | existing_prof_domains))
            key = (kind, dom) if dom else (kind, f"{folder}:{fields['source_id'] or n}")
            dup = seen_domains.get(key)
            seen_domains.setdefault(key, f"s57-{folder}-{n}")
            oid = f"s57-{folder}-{n:03d}"
            source_url = row.get("source_url") or row.get("evidence_url")
            territorial = (
                row.get("territorial_relationships")
                or row.get("territories")
                or row.get("declared_service_areas")
                or []
            )
            if isinstance(territorial, str):
                territorial = [{"relationship_type": "declared_service_area", "label": territorial}]
            specialties = row.get("services") or row.get("specialties") or []
            payload = dict(row)
            level = fields["level"]
            contact = any(fields[k] for k in ("phone", "email", "website"))
            status = (
                "duplicate_observation"
                if dup
                else ("contact_usable" if contact else "prospect_pending_enrichment")
            )
            db.execute(
                """INSERT INTO session57_professional_observation VALUES
              (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    oid,
                    kind,
                    name,
                    fields["legal_name"],
                    fields["tax_id"],
                    fields["phone"],
                    fields["email"],
                    str(web) if web else None,
                    fields["address"],
                    fields["municipality"],
                    level,
                    status,
                    folder,
                    str(fields["source_id"] or n),
                    source_url,
                    row.get("checked_on") or row.get("checked_on"),
                    json.dumps(territorial, ensure_ascii=False),
                    json.dumps(specialties, ensure_ascii=False),
                    json.dumps(payload, ensure_ascii=False, sort_keys=True),
                    int(matched),
                    dup,
                ),
            )
            if not dup:
                inserted_admin += 1
    rehab_path = ACQ / "rehabilitators/records.json"
    if rehab_path.exists():
        for n, row in enumerate(_records(rehab_path), 1):
            name = str(row.get("name") or row.get("display_name") or "").strip()
            if not name:
                continue
            web = row.get("website")
            dom = _domain(web)
            tax = str(row.get("tax_id") or "").strip().upper()
            key = ("rehabilitator", tax or dom or str(row.get("record_id") or n))
            dup = seen_domains.get(key)
            seen_domains.setdefault(key, f"s57-rehab-{n}")
            oid = f"s57-rehabilitator-{n:03d}"
            evidence = row.get("evidence") or []
            source_url = next(
                (e.get("url") for e in evidence if isinstance(e, dict) and e.get("url")), None
            )
            office = row.get("office") or {}
            territories = row.get("territories") or []
            contact = row.get("phone") or row.get("email") or web
            db.execute(
                """INSERT INTO session57_professional_observation VALUES
              (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    oid,
                    "rehabilitator",
                    name,
                    row.get("legal_name"),
                    tax or None,
                    _scalar(row.get("phone")),
                    _scalar(row.get("email")),
                    web,
                    office.get("address"),
                    office.get("municipality"),
                    row.get("evidence_level") or "D",
                    "duplicate_observation"
                    if dup
                    else (
                        "reference_pending_review"
                        if row.get("evidence_level") == "D"
                        else ("contact_usable" if contact else "prospect_pending_enrichment")
                    ),
                    "rehabilitators",
                    str(row.get("record_id") or n),
                    source_url,
                    row.get("checked_on"),
                    json.dumps(territories, ensure_ascii=False),
                    json.dumps(row.get("specialties") or [], ensure_ascii=False),
                    json.dumps(row, ensure_ascii=False, sort_keys=True),
                    int(bool(dom and dom in contractor_domains)),
                    dup,
                ),
            )
            if not dup:
                inserted_rehab += 1
    community_path = ACQ / "communities_regional/official_community_awards.json"
    community_rows = _records(community_path) if community_path.exists() else []
    baseline_nifs = {r[0] for r in db.execute("SELECT nif FROM community")}
    added_community_nifs = 0
    for n, row in enumerate(community_rows, 1):
        nif = str(row.get("identifier") or "").upper().strip()
        if (
            row.get("identifier_type") == "NIF_H"
            and nif.startswith("H")
            and nif not in baseline_nifs
        ):
            db.execute(
                "INSERT INTO community(nif,name) VALUES (?,?)",
                (nif, row.get("beneficiary_name") or "Community name unavailable"),
            )
            baseline_nifs.add(nif)
            added_community_nifs += 1
        oid = f"torrejon-award-{n:03d}"
        db.execute(
            """INSERT INTO session57_community_award_observation VALUES
          (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                oid,
                "Torrejón de Ardoz signed JGL concession certificates",
                row.get("source_id"),
                nif or None,
                row.get("beneficiary_name"),
                row.get("address_text"),
                row.get("municipality"),
                "Torrejón ayudas mejora edificios / call 743991",
                row.get("call_id"),
                row.get("bdns_id"),
                row.get("administrative_status"),
                row.get("amount_total_cents"),
                row.get("decision_date"),
                row.get("source_url"),
                row.get("checked_on"),
                row.get("evidence"),
                row.get("quality"),
                int(bool(row.get("exact_existing_concession_match_s56"))),
                json.dumps(row, ensure_ascii=False, sort_keys=True),
            ),
        )
    city_path = ACQ / "funding/madrid_city_rehabilita_validated_03/records.json"
    city_rows = _records(city_path) if city_path.exists() else []
    for n, row in enumerate(city_rows, 1):
        oid = f"madrid-rehabilita-award-{row.get('source_id') or n}"
        db.execute(
            """INSERT INTO session57_community_award_observation VALUES
          (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                oid,
                "Ayuntamiento de Madrid open grants CC BY 4.0",
                str(row.get("source_id") or n),
                row.get("community_nif"),
                row.get("community_name"),
                row.get("address_text"),
                row.get("municipality"),
                row.get("program"),
                row.get("call_id"),
                row.get("source_award_id"),
                row.get("administrative_status"),
                row.get("amount_cents"),
                row.get("award_date"),
                row.get("source_url"),
                row.get("checked_on"),
                row.get("territorial_evidence"),
                row.get("admission_level"),
                0,
                json.dumps(row, ensure_ascii=False, sort_keys=True),
            ),
        )
        nif = str(row.get("community_nif") or "").upper()
        if nif.startswith("H") and row.get("amount_cents") is not None:
            matches = [
                r[0]
                for r in db.execute(
                    "SELECT grant_id FROM grant_observation WHERE record_type='grant' AND source LIKE 'bdns%' AND nif=? AND amount_cents=? AND granted_on=?",
                    (nif, row["amount_cents"], row.get("award_date")),
                )
            ]
            if matches:
                db.execute(
                    """INSERT INTO session57_grant_crosswalk_candidate
                  VALUES (?,?,?,?,?,?,?,?,?)""",
                    (
                        f"candidate-{row.get('source_id') or n}",
                        str(row.get("source_id") or n),
                        nif,
                        row["amount_cents"],
                        row.get("award_date"),
                        "same H-NIF + amount + award date",
                        json.dumps(matches),
                        len(matches),
                        "candidate_not_confirmed",
                    ),
                )
    territorial_rows = 0
    for filename, year, indicator in (
        (
            "buildings_2001_by_construction_period.csv",
            2001,
            "residential_buildings_by_construction_period",
        ),
        (
            "housing_units_by_construction_period.csv",
            2021,
            "family_dwellings_by_construction_period",
        ),
    ):
        source_path = ACQ / "structured" / filename
        if source_path.exists():
            with source_path.open(encoding="utf-8-sig", newline="") as handle:
                for n, row in enumerate(csv.DictReader(handle, delimiter=";"), 1):
                    raw_value = row.get("value_numeric")
                    value = float(raw_value) if raw_value not in (None, "") else None
                    state = "observed" if value is not None else "suppressed_or_missing"
                    indicator_id = f"{year}:{row.get('source_territory_code')}:{n}"
                    db.execute(
                        """INSERT INTO session57_territorial_indicator VALUES
                      (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (
                            indicator_id,
                            year,
                            row.get("territory_type"),
                            row.get("source_territory_code"),
                            row.get("territory_name"),
                            row.get("construction_period"),
                            row.get("category_type"),
                            value,
                            state,
                            row.get("unit"),
                            row.get("source_url"),
                            row.get("source_license"),
                            json.dumps(row, ensure_ascii=False, sort_keys=True),
                        ),
                    )
                    territorial_rows += 1
    bdns_checkpoint = PRIVATE / "acquisition/bdns_targeted/checkpoint.json"
    bdns_grant_observations = 0
    bdns_nifs_queried = 0
    if bdns_checkpoint.exists():
        progress = _json(bdns_checkpoint)
        canonical_ids = {r[0] for r in db.execute("SELECT id FROM grant_event")}
        for nif, batch in progress.get("completed", {}).items():
            grants = batch.get("grants", [])
            db.execute(
                "INSERT INTO session57_bdns_query_result VALUES (?,?,?,?,?)",
                (
                    nif,
                    progress.get("checked_on") or "2026-12-02",
                    len(grants),
                    json.dumps(grants, ensure_ascii=False, sort_keys=True),
                    json.dumps(batch.get("issues", {}), ensure_ascii=False, sort_keys=True),
                ),
            )
            bdns_nifs_queried += 1
            for grant in grants:
                cid = str(grant.get("id_concesion") or "")
                if not cid:
                    continue
                canonical = cid in canonical_ids or f"bdns:{cid}" in canonical_ids
                db.execute(
                    """INSERT OR IGNORE INTO session57_bdns_grant_observation VALUES
                  (?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        cid,
                        nif,
                        str(grant.get("id_convocatoria") or ""),
                        str(grant.get("nombre_beneficiario") or ""),
                        str(grant.get("fecha_concesion") or ""),
                        int(grant.get("importe") or 0),
                        str(grant.get("programa") or ""),
                        str(grant.get("estado") or ""),
                        str(grant.get("fuente") or ""),
                        int(canonical),
                        json.dumps(grant, ensure_ascii=False, sort_keys=True),
                    ),
                )
                bdns_grant_observations += 1
                if not canonical:
                    source = "bdns_s57"
                    payload_json = json.dumps(grant, ensure_ascii=False, sort_keys=True)
                    db.execute("INSERT INTO grant_event(id) VALUES (?)", (f"bdns:{cid}",))
                    db.execute(
                        """INSERT INTO observation
                      (source,source_id,record_type,entity_id,url,checked_on,updated_on,reuse_scope,payload_json)
                      VALUES (?,?,?,?,?,?,?,?,?)""",
                        (
                            source,
                            cid,
                            "grant",
                            f"bdns:{cid}",
                            "https://www.infosubvenciones.es/bdnstrans/GE/es/concesiones/consulta",
                            grant.get("fecha_extraccion"),
                            None,
                            "private",
                            payload_json,
                        ),
                    )
                    db.execute(
                        """INSERT INTO grant_observation
                      (source,source_id,record_type,grant_id,call_id,nif,amount_cents,granted_on,state,amount_kind)
                      VALUES (?,?,?,?,?,?,?,?,?,?)""",
                        (
                            source,
                            cid,
                            "grant",
                            f"bdns:{cid}",
                            str(grant.get("id_convocatoria") or ""),
                            nif,
                            int(grant.get("importe") or 0),
                            grant.get("fecha_concesion"),
                            str(grant.get("estado") or "concedida_en_snpsap"),
                            "approved_grant",
                        ),
                    )
                    canonical_ids.add(f"bdns:{cid}")
    db.execute(
        "INSERT OR REPLACE INTO session57_run_metadata VALUES('baseline_s56_sha256',?)",
        (baseline_hash,),
    )
    db.execute("INSERT OR REPLACE INTO session57_run_metadata VALUES('created_on','2026-12-02')")
    db.commit()
    result = {
        "baseline_sha256": baseline_hash,
        "s56_communities_h": len(baseline_nifs) - added_community_nifs,
        "s57_new_community_h": added_community_nifs,
        "professional_observations": db.execute(
            "SELECT count(*) FROM session57_professional_observation"
        ).fetchone()[0],
        "admin_new_observations": inserted_admin,
        "rehabilitator_new_observations": inserted_rehab,
        "admin_contacts": db.execute(
            "SELECT count(*) FROM session57_professional_observation WHERE entity_type='administrator' AND (phone IS NOT NULL OR email IS NOT NULL OR website IS NOT NULL) AND duplicate_of IS NULL"
        ).fetchone()[0],
        "admin_contact_phone": db.execute(
            "SELECT count(*) FROM session57_professional_observation WHERE entity_type='administrator' AND phone IS NOT NULL AND duplicate_of IS NULL"
        ).fetchone()[0],
        "admin_contact_email": db.execute(
            "SELECT count(*) FROM session57_professional_observation WHERE entity_type='administrator' AND email IS NOT NULL AND duplicate_of IS NULL"
        ).fetchone()[0],
        "admin_contact_website": db.execute(
            "SELECT count(*) FROM session57_professional_observation WHERE entity_type='administrator' AND website IS NOT NULL AND duplicate_of IS NULL"
        ).fetchone()[0],
        "rehab_contacts": db.execute(
            "SELECT count(*) FROM session57_professional_observation WHERE entity_type='rehabilitator' AND evidence_level!='D' AND (phone IS NOT NULL OR email IS NOT NULL OR website IS NOT NULL) AND duplicate_of IS NULL"
        ).fetchone()[0],
        "rehab_possible_canonical_domain_matches": db.execute(
            "SELECT count(*) FROM session57_professional_observation WHERE entity_type='rehabilitator' AND canonical_match=1"
        ).fetchone()[0],
        "award_observations_torrejon": len(community_rows),
        "award_observations_madrid": len(city_rows),
        "city_grant_crosswalk_candidates": db.execute(
            "SELECT count(*) FROM session57_grant_crosswalk_candidate"
        ).fetchone()[0],
        "city_grant_crosswalk_ambiguous": db.execute(
            "SELECT count(*) FROM session57_grant_crosswalk_candidate WHERE candidate_count>1"
        ).fetchone()[0],
        "territorial_indicators": territorial_rows,
        "new_nifs_queried_bdns": bdns_nifs_queried,
        "bdns_grant_observations_added": bdns_grant_observations,
        "bdns_grant_ids_not_in_canonical_base": db.execute(
            "SELECT count(*) FROM session57_bdns_grant_observation WHERE canonical_match=0"
        ).fetchone()[0],
    }
    db.close()
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--destination", type=Path, default=MASTER)
    args = parser.parse_args()
    print(json.dumps(consolidate(args.destination), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
