"""Consolidate validated S50 source batches into a new private S49-derived master."""

import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from . import bdns
from . import session47_master as s47_master
from . import session48_admins as s48_admins
from .session49_expansion import _name_match_candidate

ROOT = Path("data/private/session_50")
BASE_DB = Path("data/private/session_49/master_08.sqlite")
S49_BDNS = Path("data/private/session_49/bdns/checkpoint.json")
S50_BDNS = ROOT / "bdns" / "checkpoint.json"
ADMINS = ROOT / "admins" / "agent_a_admins.json"
ADMIN_METRICS = ROOT / "admins" / "agent_a_admins_metrics.json"
REHABILITATORS = ROOT / "rehabilitators" / "agent_b_rehabilitators.json"
REHABILITATOR_METRICS = ROOT / "rehabilitators" / "agent_b_metrics.json"
COMMUNITIES = ROOT / "communities" / "agent_c_communities.json"
OUTPUT_DB = ROOT / "master_01.sqlite"
REPORT = Path("reports/session_50/quality_01.json")
CHECKED_ON = "2026-12-01"
BDNS_URL = s47_master.BDNS_URL


def _sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as handle:
        temp = Path(handle.name)
        try:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def _https(url: object) -> bool:
    return isinstance(url, str) and urlsplit(url).scheme == "https" and bool(
        urlsplit(url).netloc
    )


def _duplicate_domains(db: sqlite3.Connection, role: str) -> int:
    hosts = [
        urlsplit(url).hostname.casefold().removeprefix("www.")
        for (url,) in db.execute("SELECT website FROM professional WHERE role=?", (role,))
        if url and urlsplit(url).hostname
    ]
    return len(hosts) - len(set(hosts))


def _validate_community_rows(rows: list[dict], existing_nifs: set[str]) -> dict:
    nifs: list[str] = []
    source_ids: list[str] = []
    problems: list[dict] = []
    for index, row in enumerate(rows):
        nif = row.get("nif")
        source_id = row.get("source_row_id")
        if not isinstance(nif, str) or bdns.normalize_nif(nif) != nif or not nif.startswith("H"):
            problems.append({"row": index, "reason": "invalid_or_non_H_nif"})
        else:
            nifs.append(nif)
        if not isinstance(source_id, str) or not source_id.strip():
            problems.append({"row": index, "reason": "missing_source_row_id"})
        else:
            source_ids.append(source_id)
        if not row.get("expediente_id") or not row.get("application_id"):
            problems.append({"row": index, "reason": "missing_expediente_or_application"})
        if not isinstance(row.get("amount_cents"), int) or row["amount_cents"] < 0:
            problems.append({"row": index, "reason": "invalid_amount_cents"})
        if not row.get("address") or not row.get("municipality"):
            problems.append({"row": index, "reason": "missing_official_location_text"})
        if not _https(row.get("source_url")):
            problems.append({"row": index, "reason": "invalid_source_url"})
        if row.get("document_complete_date") and row.get("grant_date"):
            problems.append({"row": index, "reason": "grant_date_not_separated_from_document_date"})
    if len(set(nifs)) != len(nifs):
        problems.append({"reason": "duplicate_nif_rows"})
    if len(set(source_ids)) != len(source_ids):
        problems.append({"reason": "duplicate_source_row_ids"})
    if problems:
        raise ValueError(f"Community-source validation failed: {problems[:5]}")
    unique = set(nifs)
    return {
        "rows": len(rows),
        "unique_h_nifs": len(unique),
        "existing_community_nifs": len(unique & existing_nifs),
        "new_community_nifs": len(unique - existing_nifs),
        "unique_source_expedientes": len(set(source_ids)),
        "amount_cents_source_rows": sum(row["amount_cents"] for row in rows),
        "grant_date_published_rows": sum(bool(row.get("grant_date")) for row in rows),
        "official_address_rows": sum(bool(row.get("address")) for row in rows),
    }


def _validate_admin_payload(payload: dict, baseline_candidate_ids: set[str]) -> dict:
    rows = payload.get("records")
    if payload.get("schema_version") != "1.0" or not isinstance(rows, list):
        raise ValueError("Unsupported administrator source schema")
    ids = [row.get("candidate_id") for row in rows]
    if len(ids) != len(set(ids)) or not all(isinstance(value, str) for value in ids):
        raise ValueError("Administrator candidate IDs must be unique strings")
    source_ids = {row.get("source_local_id") for row in rows}
    if not source_ids <= baseline_candidate_ids:
        raise ValueError("Agent A included local IDs not present in the S49 candidate base")
    verified = [row for row in rows if row.get("status") == "verified_entity"]
    return {
        "reviewed_candidate_rows": len(rows),
        "unique_candidate_local_ids": len(source_ids),
        "verified_entity_rows": len(verified),
        "candidate_rows_pending": len(rows) - len(verified),
        "verified_rows": verified,
    }


def _validate_rehabilitator_payload(payload: dict, existing_ids: set[str]) -> dict:
    rows = payload.get("companies")
    if payload.get("schema_version") != "1.0" or not isinstance(rows, list):
        raise ValueError("Unsupported rehabilitator candidate schema")
    ids = [row.get("source_id") for row in rows]
    if len(ids) != len(set(ids)) or not all(isinstance(value, str) for value in ids):
        raise ValueError("Rehabilitator source IDs must be unique strings")
    if set(ids) & existing_ids:
        raise ValueError("Rehabilitator candidates contain an existing master ID")
    for row in rows:
        if not _https(row.get("official_site")):
            raise ValueError(f"Rehabilitator candidate lacks an HTTPS official site: {row.get('source_id')}")
        if not row.get("evidence"):
            raise ValueError(f"Rehabilitator candidate has no evidence: {row.get('source_id')}")
    return {"candidate_rows": len(rows), "confirmed_new_entities": 0, "rows": rows}


def _add_observation(master, source, source_id, kind, entity_id, url, checked, payload, updated=None):
    return master.observe(source, str(source_id), kind, entity_id, url, checked, payload, updated)


def _integrate_admin(db: sqlite3.Connection, master, row: dict, offices: list[dict]) -> dict:
    if len(offices) != 1:
        raise ValueError("S50 only promotes a desk after one primary office is unambiguous")
    office = offices[0]
    contacts = row.get("professional_contacts") or {}
    evidence = row.get("evidence") or []
    service_evidence = next(
        (item for item in evidence if item.get("field") == "company_identity_and_administration_service"),
        None,
    )
    office_evidence = next(
        (item for item in evidence if item.get("field") == "office_address_and_business_contact"),
        None,
    )
    if not service_evidence or not office_evidence:
        raise ValueError("Administrator promotion requires first-party service and office evidence")
    if not _https(service_evidence.get("url")) or not _https(office_evidence.get("url")):
        raise ValueError("Administrator evidence URLs must use HTTPS")
    if office.get("location_status") != "first_party_confirmed":
        raise ValueError("Administrator office is not confirmed by first-party evidence")
    if not _https(contacts.get("website")):
        raise ValueError("Verified administrator must have an official HTTPS page")
    if not (contacts.get("phone") or contacts.get("email")):
        raise ValueError("Verified administrator must have a published professional contact")

    existing = db.execute(
        "SELECT id, name, website FROM professional WHERE role='administrator'"
    ).fetchall()
    host = urlsplit(contacts["website"]).hostname.casefold().removeprefix("www.")
    for existing_id, name, website in existing:
        existing_host = (
            urlsplit(website).hostname.casefold().removeprefix("www.") if website else ""
        )
        if host == existing_host or _name_match_candidate(
            s48_admins._norm(row["name"]), s48_admins._norm(name)
        ):
            return {"duplicate_candidate_of": existing_id}

    professional_id = f"admin-s50-{row['source_local_id']}"
    if db.execute("SELECT 1 FROM professional WHERE id=?", (professional_id,)).fetchone():
        raise ValueError("Stable administrator ID already exists")
    services = ["Administración de comunidades de propietarios"]
    db.execute(
        "INSERT INTO professional VALUES (?, 'administrator', ?, NULL, NULL, ?, ?, ?, ?, ?, ?)",
        (
            professional_id,
            row["name"],
            office.get("address"),
            office.get("postal_code"),
            contacts.get("phone"),
            contacts.get("email"),
            contacts["website"],
            json.dumps(services, ensure_ascii=False),
        ),
    )
    source_url = service_evidence["url"]
    checked = service_evidence.get("checked_on") or CHECKED_ON
    origin = _add_observation(
        master,
        "s50_first_party_administrator",
        row["source_local_id"],
        "professional",
        professional_id,
        source_url,
        checked,
        row,
    )
    office_url = office_evidence["url"]
    office_checked = office_evidence.get("checked_on") or CHECKED_ON
    office_id = f"office:s50:{row['source_local_id']}"
    db.execute(
        """CREATE TABLE IF NOT EXISTS session50_office(
          office_id TEXT PRIMARY KEY,
          professional_id TEXT NOT NULL REFERENCES professional(id),
          address TEXT NOT NULL,
          postal_code TEXT,
          municipality_code TEXT,
          district_label TEXT,
          neighborhood_label TEXT,
          source_local_id TEXT NOT NULL,
          source_url TEXT NOT NULL,
          checked_on TEXT NOT NULL,
          evidence_json TEXT NOT NULL
        )"""
    )
    db.execute(
        "INSERT INTO session50_office VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            office_id,
            professional_id,
            office["address"],
            office.get("postal_code"),
            office.get("municipality_code"),
            office.get("district"),
            office.get("neighborhood"),
            row["source_local_id"],
            office_url,
            office_checked,
            json.dumps(office, ensure_ascii=False),
        ),
    )
    link_origin = _add_observation(
        master,
        "s50_first_party_administrator",
        f"{row['source_local_id']}:office",
        "professional_link",
        professional_id,
        office_url,
        office_checked,
        office,
    )
    if office.get("municipality_code") == "28079":
        master.link(
            "professional_territory:office",
            professional_id,
            "municipality:28079",
            "first_party_address",
            link_origin,
            office_url,
            office_checked,
        )
    candidate_id = row["candidate_id"]
    master.link(
        "candidate_confirmed_as_professional",
        candidate_id,
        professional_id,
        "same_official_local_id_and_first_party_confirmation",
        origin,
        source_url,
        checked,
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS session50_admin_candidate_assessment(
          candidate_id TEXT PRIMARY KEY,
          source_local_id TEXT NOT NULL UNIQUE,
          assessment_status TEXT NOT NULL,
          duplicate_assessment TEXT NOT NULL,
          evidence_json TEXT NOT NULL
        )"""
    )
    return {"professional_id": professional_id, "office_id": office_id}


def _integrate_admin_reviews(db: sqlite3.Connection, master, payload: dict) -> dict:
    s49_ids = {
        row[0] for row in db.execute("SELECT source_local_id FROM session49_admin_candidate")
    }
    validation = _validate_admin_payload(payload, s49_ids)
    db.execute(
        """CREATE TABLE IF NOT EXISTS session50_admin_candidate_assessment(
          candidate_id TEXT PRIMARY KEY,
          source_local_id TEXT NOT NULL UNIQUE,
          assessment_status TEXT NOT NULL,
          duplicate_assessment TEXT NOT NULL,
          evidence_json TEXT NOT NULL
        )"""
    )
    promoted = []
    for row in payload["records"]:
        status = row["status"]
        official_status = (
            "verified_added_as_administrator"
            if status == "verified_entity"
            else "candidate_pending_first_party_verification"
        )
        db.execute(
            "INSERT INTO session50_admin_candidate_assessment VALUES (?, ?, ?, ?, ?)",
            (
                row["candidate_id"],
                row["source_local_id"],
                official_status,
                (row.get("duplicate_assessment") or {}).get("status", "unknown"),
                json.dumps(row, ensure_ascii=False),
            ),
        )
        source_evidence = next((item for item in row.get("evidence", []) if _https(item.get("url"))), None)
        if source_evidence:
            _add_observation(
                master,
                "s50_madrid_local_candidate_review",
                row["candidate_id"],
                "administrator_candidate_review",
                row["candidate_id"],
                source_evidence["url"],
                source_evidence.get("checked_on") or CHECKED_ON,
                row,
            )
        if status == "verified_entity":
            result = _integrate_admin(db, master, row, row.get("offices", []))
            if result.get("duplicate_candidate_of"):
                db.execute(
                    "UPDATE session50_admin_candidate_assessment SET assessment_status=? WHERE candidate_id=?",
                    ("candidate_possible_duplicate_pending_review", row["candidate_id"]),
                )
            else:
                promoted.append(result)
    return {
        "source_rows_reviewed": len(payload["records"]),
        "candidate_local_ids": validation["unique_candidate_local_ids"],
        "verified_entities_added": len(promoted),
        "candidates_remaining": len(payload["records"]) - len(promoted),
        "promoted_ids": [row["professional_id"] for row in promoted],
        "source_metrics_file_count_discrepancy": _read(ADMIN_METRICS).get("candidate_records")
        != len(payload["records"]),
    }


def _integrate_rehab_candidates(db: sqlite3.Connection, master, payload: dict) -> dict:
    existing_ids = {
        row[0] for row in db.execute("SELECT id FROM professional WHERE role='contractor'")
    }
    validation = _validate_rehabilitator_payload(payload, existing_ids)
    db.execute(
        """CREATE TABLE IF NOT EXISTS session50_rehabilitator_candidate(
          candidate_id TEXT PRIMARY KEY,
          name TEXT NOT NULL,
          legal_name TEXT,
          tax_id TEXT,
          website TEXT NOT NULL,
          phone TEXT,
          email TEXT,
          specialties_json TEXT NOT NULL,
          offices_json TEXT NOT NULL,
          service_areas_json TEXT NOT NULL,
          projects_json TEXT NOT NULL,
          validation_status TEXT NOT NULL,
          source_access_json TEXT NOT NULL,
          evidence_json TEXT NOT NULL
        )"""
    )
    domains = {
        urlsplit(row[0]).hostname.casefold().removeprefix("www.")
        for row in db.execute("SELECT website FROM professional WHERE role='contractor'")
        if row[0]
    }
    possible_existing = 0
    for row in validation["rows"]:
        host = urlsplit(row["official_site"]).hostname.casefold().removeprefix("www.")
        duplicate_domain = host in domains
        status = "duplicate_domain_review" if duplicate_domain else "candidate_pending_legal_entity_review"
        if duplicate_domain:
            possible_existing += 1
        db.execute(
            "INSERT INTO session50_rehabilitator_candidate VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                row["source_id"],
                row["name"],
                row.get("legal_name"),
                row.get("tax_id"),
                row["official_site"],
                row.get("phone"),
                row.get("email"),
                json.dumps(row.get("specialties", []), ensure_ascii=False),
                json.dumps(row.get("offices", []), ensure_ascii=False),
                json.dumps(row.get("declared_service_areas", []), ensure_ascii=False),
                json.dumps(row.get("projects", []), ensure_ascii=False),
                status,
                json.dumps(row.get("source_access", {}), ensure_ascii=False),
                json.dumps(row, ensure_ascii=False),
            ),
        )
        first_party = next(
            (item for item in row["evidence"] if item.get("quality", "").startswith("first_party")),
            row["evidence"][0],
        )
        _add_observation(
            master,
            "s50_rehabilitator_candidate_review",
            row["source_id"],
            "contractor_candidate",
            row["source_id"],
            first_party["url"],
            CHECKED_ON,
            row,
        )
    return {
        "candidates_reviewed": len(validation["rows"]),
        "new_canonical_rehabilitators": 0,
        "candidate_websites": len(validation["rows"]),
        "candidate_phones": sum(bool(row.get("phone")) for row in validation["rows"]),
        "candidate_emails": sum(bool(row.get("email")) for row in validation["rows"]),
        "candidate_offices": sum(bool(row.get("offices")) for row in validation["rows"]),
        "candidate_projects": sum(len(row.get("projects", [])) for row in validation["rows"]),
        "candidate_domains_matching_s49": possible_existing,
        "agent_metrics": _read(REHABILITATOR_METRICS),
    }


def _integrate_community_awards(db: sqlite3.Connection, master, payload: dict) -> dict:
    rows = payload.get("records")
    if not isinstance(rows, list) or not _https(payload.get("source", {}).get("url")):
        raise ValueError("Unsupported official community award list")
    existing_nifs = {row[0] for row in db.execute("SELECT nif FROM community")}
    validation = _validate_community_rows(rows, existing_nifs)
    db.execute(
        """CREATE TABLE IF NOT EXISTS session50_source_award(
          source_award_id TEXT PRIMARY KEY,
          source_row_id TEXT NOT NULL UNIQUE,
          application_id TEXT NOT NULL UNIQUE,
          expediente_id TEXT NOT NULL UNIQUE,
          community_nif TEXT NOT NULL REFERENCES community(nif),
          address TEXT NOT NULL,
          municipality_label TEXT NOT NULL,
          building_year INTEGER,
          amount_cents INTEGER NOT NULL CHECK(amount_cents >= 0),
          document_complete_date TEXT,
          grant_date TEXT,
          grant_date_status TEXT NOT NULL,
          status TEXT NOT NULL,
          source_url TEXT NOT NULL,
          call_url TEXT NOT NULL,
          checked_on TEXT NOT NULL,
          evidence_json TEXT NOT NULL
        )"""
    )
    new_nifs = set(row["nif"] for row in rows) - existing_nifs
    added_community_nifs = 0
    for nif in sorted(new_nifs):
        db.execute(
            "INSERT INTO community VALUES (?, ?)",
            (nif, "Comunidad de propietarios"),
        )
        added_community_nifs += 1
        identity = {
            "nif": nif,
            "denomination": None,
            "denomination_status": "not_published_in_source",
            "source_list": payload["source"].get("publication_identity"),
        }
        master.observe(
            "s50_cam_rehabilitation_access_2021",
            nif,
            "community_identity",
            nif,
            payload["source"]["url"],
            payload["checked_on"],
            identity,
        )
    for row in rows:
        event_id = f"cam_access_rehabilitation_2021:{row['expediente_id']}"
        source_payload = {
            **row,
            "denomination": None,
            "denomination_status": "not_published_in_source",
            "canonical_bdns_crosswalk": "not_confirmed",
            "parcel_link": "not_made",
        }
        evidence = master.observe(
            "s50_cam_rehabilitation_access_2021",
            row["source_row_id"],
            "source_award_candidate",
            event_id,
            row["source_url"],
            row["checked_on"],
            source_payload,
        )
        db.execute(
            "INSERT INTO session50_source_award VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                event_id,
                row["source_row_id"],
                row["application_id"],
                row["expediente_id"],
                row["nif"],
                row["address"],
                row["municipality"],
                row.get("building_year"),
                row["amount_cents"],
                row.get("document_complete_date"),
                row.get("grant_date"),
                row.get("grant_date_status", "not_published"),
                "official_beneficiary_list;payment_not_proven;bdns_crosswalk_pending",
                row["source_url"],
                row["call_url"],
                row["checked_on"],
                json.dumps(source_payload, ensure_ascii=False),
            ),
        )
        master.link(
            "community_award_observation",
            row["nif"],
            event_id,
            "direct_official_h_nif_beneficiary_row",
            evidence,
            row["source_url"],
            row["checked_on"],
        )
    return {
        **validation,
        "new_community_entities_added": added_community_nifs,
        "source_award_rows_stored_separately_from_canonical_grants": len(rows),
        "canonical_bdns_crosswalks_confirmed": 0,
        "parcel_links_created": 0,
        "denominations_published": 0,
        "denomination_missing_rows": len(rows),
        "document_complete_dates_not_treated_as_award_dates": True,
    }


def _integrate_bdns(db: sqlite3.Connection, master, progress: dict, s49_progress: dict) -> dict:
    old_nifs = set(s49_progress["completed"])
    new_nifs = set(progress["completed"]) - old_nifs
    raw = [
        row
        for nif in sorted(new_nifs)
        for row in progress["completed"][nif]["grants"]
    ]
    id_to_row: dict[str, dict] = {}
    # Community names and NIFs in the S49 master are not sufficient proof by themselves;
    # admit only the audited S49 union plus the directly observed S50 official list.
    from .session49_expansion import _source_nifs

    _, ascensores_nifs, other_official_nifs = _source_nifs()
    verified_nifs = ascensores_nifs | other_official_nifs
    official_2021_nifs = {
        row["nif"] for row in _read(COMMUNITIES)["records"]
    }
    verified_nifs.update(official_2021_nifs)
    for row in raw:
        sid = str(row["id_concesion"])
        if bdns.normalize_nif(row["nif_beneficiario"]) != row["nif_beneficiario"]:
            raise ValueError("S50 BDNS response contains a non-normalized beneficiary NIF")
        if row["nif_beneficiario"] not in verified_nifs:
            raise ValueError("S50 BDNS beneficiary NIF is outside the verified source union")
        if sid in id_to_row and id_to_row[sid] != row:
            raise ValueError(f"Conflicting S50 concession ID: {sid}")
        id_to_row[sid] = row
    previous_ids = {
        row[0].removeprefix("bdns:")
        for row in db.execute("SELECT id FROM grant_event WHERE id LIKE 'bdns:%'")
    }
    geography = s47_master._geography()
    master_bdns = s47_master.Master(db, geography)
    for row in id_to_row.values():
        s47_master._store_bdns(master_bdns, row, "bdns_s50")
    return {
        "nifs_newly_completed": len(new_nifs),
        "new_nifs_with_awards": sum(bool(progress["completed"][nif]["grants"]) for nif in new_nifs),
        "new_nifs_without_awards": sum(not progress["completed"][nif]["grants"] for nif in new_nifs),
        "grant_rows_from_new_nifs": len(raw),
        "unique_concession_ids_in_new_nifs": len(id_to_row),
        "concession_ids_already_in_s49_master": len(set(id_to_row) & previous_ids),
        "new_unique_concession_ids_vs_s49": len(set(id_to_row) - previous_ids),
        "s50_query_attempts_total": len(progress["attempted_nifs"]),
        "s50_query_failures_total": len(progress["failures"]),
        "s50_stop": progress.get("session50_stop", progress.get("session49_stop")),
        "duplicate_ids": 0,
    }


def build(output: Path = OUTPUT_DB, report: Path = REPORT) -> dict:
    if output.exists() or report.exists():
        raise FileExistsError("S50 output paths are immutable; choose fresh paths")
    for path in (BASE_DB, S49_BDNS, ADMINS, REHABILITATORS, COMMUNITIES):
        if not path.is_file():
            raise FileNotFoundError(path)
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    report.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    base = sqlite3.connect(f"file:{BASE_DB.resolve()}?mode=ro", uri=True)
    temp = tempfile.NamedTemporaryFile(dir=output.parent, suffix=".sqlite", delete=False)
    temp_path = Path(temp.name)
    temp.close()
    dest = sqlite3.connect(temp_path)
    try:
        base.backup(dest)
        base.close()
        dest.execute("PRAGMA foreign_keys=ON")
        initial = {
            "administrators": dest.execute(
                "SELECT count(*) FROM professional WHERE role='administrator'"
            ).fetchone()[0],
            "rehabilitators": dest.execute(
                "SELECT count(*) FROM professional WHERE role='contractor'"
            ).fetchone()[0],
            "communities": dest.execute("SELECT count(*) FROM community").fetchone()[0],
            "canonical_events": dest.execute("SELECT count(*) FROM grant_event").fetchone()[0],
            "bdns_ids": dest.execute(
                "SELECT count(*) FROM grant_event WHERE id LIKE 'bdns:%'"
            ).fetchone()[0],
            "admin_candidates": dest.execute(
                "SELECT count(*) FROM session49_admin_candidate"
            ).fetchone()[0],
        }
        s49_progress = _read(S49_BDNS)
        admin_payload = _read(ADMINS)
        rehab_payload = _read(REHABILITATORS)
        community_payload = _read(COMMUNITIES)
        master = s47_master.Master(dest, s47_master._geography())
        admin_metrics = _integrate_admin_reviews(dest, master, admin_payload)
        rehab_metrics = _integrate_rehab_candidates(dest, master, rehab_payload)
        community_metrics = _integrate_community_awards(dest, master, community_payload)
        bdns_metrics = (
            _integrate_bdns(dest, master, _read(S50_BDNS), s49_progress)
            if S50_BDNS.exists()
            else {
                "nifs_newly_completed": 0,
                "grant_rows_from_new_nifs": 0,
                "new_unique_concession_ids_vs_s49": 0,
                "s50_query_attempts_total": 0,
                "s50_query_failures_total": 0,
                "s50_stop": None,
            }
        )
        for name, path in (
            ("session49_master", BASE_DB),
            ("session49_bdns_checkpoint", S49_BDNS),
            ("session50_admins", ADMINS),
            ("session50_admin_metrics", ADMIN_METRICS),
            ("session50_rehabilitators", REHABILITATORS),
            ("session50_rehabilitator_metrics", REHABILITATOR_METRICS),
            ("session50_communities", COMMUNITIES),
        ):
            dest.execute("INSERT OR REPLACE INTO input_file VALUES (?, ?)", (str(path), _sha256(path)))
        if S50_BDNS.exists():
            dest.execute(
                "INSERT OR REPLACE INTO input_file VALUES (?, ?)",
                (str(S50_BDNS), _sha256(S50_BDNS)),
            )
        final = {
            "administrators": dest.execute(
                "SELECT count(*) FROM professional WHERE role='administrator'"
            ).fetchone()[0],
            "rehabilitators": dest.execute(
                "SELECT count(*) FROM professional WHERE role='contractor'"
            ).fetchone()[0],
            "communities": dest.execute("SELECT count(*) FROM community").fetchone()[0],
            "canonical_events": dest.execute("SELECT count(*) FROM grant_event").fetchone()[0],
            "bdns_ids": dest.execute(
                "SELECT count(*) FROM grant_event WHERE id LIKE 'bdns:%'"
            ).fetchone()[0],
            "admin_candidates_in_s49": initial["admin_candidates"],
            "admin_candidates_remaining": dest.execute(
                "SELECT count(*) FROM session50_admin_candidate_assessment WHERE assessment_status LIKE 'candidate_%'"
            ).fetchone()[0],
            "rehabilitator_candidates": dest.execute(
                "SELECT count(*) FROM session50_rehabilitator_candidate"
            ).fetchone()[0],
            "source_award_rows": dest.execute(
                "SELECT count(*) FROM session50_source_award"
            ).fetchone()[0],
            "new_community_identities_by_s50_list": community_metrics[
                "new_community_entities_added"
            ],
            "community_award_observation_relations": dest.execute(
                "SELECT count(*) FROM relation WHERE type='community_award_observation' AND source='s50_cam_rehabilitation_access_2021'"
            ).fetchone()[0],
            "confirmed_admin_community_relations_s50": 0,
            "confirmed_parcel_links_s50_official_list": 0,
        }
        geography_counts = {
            "official_municipality_catalogue": 179,
            "administrator_office_municipalities": dest.execute(
                "SELECT count(DISTINCT to_id) FROM relation WHERE type='professional_territory:office' AND from_id IN (SELECT id FROM professional WHERE role='administrator') AND to_id LIKE 'municipality:%'"
            ).fetchone()[0],
            "administrator_service_municipalities": dest.execute(
                "SELECT count(DISTINCT to_id) FROM relation WHERE type='professional_territory:declared_service' AND from_id IN (SELECT id FROM professional WHERE role='administrator') AND to_id LIKE 'municipality:%'"
            ).fetchone()[0],
            "rehabilitator_office_municipalities": dest.execute(
                "SELECT count(DISTINCT to_id) FROM relation WHERE type='professional_territory:office' AND from_id IN (SELECT id FROM professional WHERE role='contractor') AND to_id LIKE 'municipality:%'"
            ).fetchone()[0],
            "rehabilitator_service_municipalities": dest.execute(
                "SELECT count(DISTINCT to_id) FROM relation WHERE type='professional_territory:declared_service' AND from_id IN (SELECT id FROM professional WHERE role='contractor') AND to_id LIKE 'municipality:%'"
            ).fetchone()[0],
        }
        quality = {
            "quick_check": dest.execute("PRAGMA quick_check").fetchone()[0],
            "foreign_key_violations": len(dest.execute("PRAGMA foreign_key_check").fetchall()),
            "canonical_professional_duplicate_ids": dest.execute(
                "SELECT count(*) FROM (SELECT id FROM professional GROUP BY id HAVING count(*)>1)"
            ).fetchone()[0],
            "canonical_community_duplicate_nifs": dest.execute(
                "SELECT count(*) FROM (SELECT nif FROM community GROUP BY nif HAVING count(*)>1)"
            ).fetchone()[0],
            "canonical_administrator_domain_duplicates": _duplicate_domains(
                dest, "administrator"
            ),
            "canonical_rehabilitator_domain_duplicates": _duplicate_domains(
                dest, "contractor"
            ),
            "new_bdns_duplicate_or_conflicting_ids": bdns_metrics.get("duplicate_ids", 0),
            "administrator_source_metrics_file_count_discrepancy": admin_metrics[
                "source_metrics_file_count_discrepancy"
            ],
            "private_mode": "0600",
        }
        if quality["quick_check"] != "ok" or quality["foreign_key_violations"]:
            raise ValueError("S50 master integrity validation failed")
        if quality["canonical_professional_duplicate_ids"] or quality["canonical_community_duplicate_nifs"]:
            raise ValueError("S50 canonical entity uniqueness failed")
        if quality["canonical_administrator_domain_duplicates"] or quality[
            "canonical_rehabilitator_domain_duplicates"
        ]:
            raise ValueError("S50 professional domain uniqueness failed")
        metrics = {
            "schema_version": 1,
            "session": 50,
            "checked_on": CHECKED_ON,
            "source_master": {"path": str(BASE_DB), "sha256": _sha256(BASE_DB), **initial},
            "after": final,
            "administrators": admin_metrics,
            "rehabilitators": rehab_metrics,
            "communities": community_metrics,
            "bdns": bdns_metrics,
            "territorial_coverage": geography_counts,
            "quality": quality,
            "sources": {
                "community_2021_list_license": community_payload["source"].get("terms"),
                "rehabilitator_candidate_reuse_scope": rehab_payload.get("acquisition_notes", {}).get("reuse_scope"),
                "madrid_local_candidate_source": "CC BY 4.0; source rows remain candidates unless first-party evidence confirms an administrator.",
            },
        }
        dest.commit()
        dest.close()
        os.chmod(temp_path, 0o600)
        os.link(temp_path, output)
        temp_path.unlink(missing_ok=True)
        try:
            _write_json(report, metrics)
        except Exception:
            output.unlink(missing_ok=True)
            raise
        os.chmod(output, 0o600)
        return metrics
    finally:
        try:
            dest.close()
        except Exception:
            pass
        try:
            base.close()
        except Exception:
            pass
        temp_path.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT_DB)
    parser.add_argument("--report", type=Path, default=REPORT)
    args = parser.parse_args()
    if os.environ.get("MADRID_REHAB_PUBLIC") == "1":
        parser.error("S50 master consolidation requires private mode")
    print(json.dumps(build(args.output, args.report), ensure_ascii=False))


if __name__ == "__main__":
    main()
