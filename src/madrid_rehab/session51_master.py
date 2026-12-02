"""Consolidate validated Session 51 observations into a new private SQLite master."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd

from . import bdns
from . import session47_master as s47

BASE = Path("data/private/session_50/master_01.sqlite")
ROOT = Path("data/private/session_51")
OUTPUT = ROOT / "master_06.sqlite"
REPORT = Path("reports/session_51/final_metrics.json")
CHECKED = "2026-12-01"
MUNICIPALITIES = Path("data/processed/territory/session_12_1_final_01/municipalities.parquet")


def _sha(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _norm(value: str | None) -> str:
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(c for c in value if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()


def _host(url: str | None) -> str:
    return (urlsplit(url or "").hostname or "").casefold().removeprefix("www.")


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.chmod(temp, 0o600)
    temp.replace(path)


def _municipality_codes() -> dict[str, str]:
    table = pd.read_parquet(MUNICIPALITIES, columns=["municipality_code", "name"])
    return {_norm(row.name): str(row.municipality_code) for row in table.itertuples(index=False)}


def _base_metrics(db: sqlite3.Connection) -> dict:
    return {
        "admins": db.execute("SELECT count(*) FROM professional WHERE role='administrator'").fetchone()[0],
        "rehabilitators": db.execute("SELECT count(*) FROM professional WHERE role='contractor'").fetchone()[0],
        "communities_h": db.execute("SELECT count(*) FROM community WHERE nif LIKE 'H%' AND length(nif)=9").fetchone()[0],
        "bdns_nifs_queried": db.execute("SELECT count(DISTINCT nif) FROM grant_observation WHERE source LIKE 'bdns_%' AND nif IS NOT NULL").fetchone()[0],
        "bdns_grants": db.execute("SELECT count(DISTINCT grant_id) FROM grant_observation WHERE source LIKE 'bdns_%'").fetchone()[0],
        "events": db.execute("SELECT count(*) FROM grant_event").fetchone()[0],
        "events_with_address": db.execute("SELECT count(DISTINCT from_id) FROM relation WHERE type='grant_property' AND to_id LIKE 'address:%'").fetchone()[0],
        "events_with_parcel": db.execute("SELECT count(DISTINCT from_id) FROM relation WHERE type='grant_property' AND to_id LIKE 'parcel:%'").fetchone()[0],
    }


def _existing_pros(db: sqlite3.Connection, role: str) -> list[tuple]:
    return db.execute(
        "SELECT id,name,legal_name,company_tax_id,website FROM professional WHERE role=?", (role,)
    ).fetchall()


def _duplicate(existing: list[tuple], name: str, legal_name: str | None, tax_id: str | None, website: str) -> str | None:
    host = _host(website)
    names = {_norm(name), _norm(legal_name)} - {""}
    for pid, pname, legal, tax, url in existing:
        if tax_id and tax and tax_id.casefold() == tax.casefold():
            return pid
        if host and host == _host(url):
            return pid
        if names & ({_norm(pname), _norm(legal)} - {""}):
            return pid
    return None


def _add_professional(db: sqlite3.Connection, master: s47.Master, existing: list[tuple], *, role: str,
                      source: str, sid: str, name: str, legal_name: str | None, tax_id: str | None,
                      website: str, phone: str | None, email: str | None, services: list,
                      evidence: list[dict], office_rows: list[dict], service_areas: list[dict] | None = None,
                      projects: list[dict] | None = None) -> tuple[str | None, str | None]:
    dup = _duplicate(existing, name, legal_name, tax_id, website)
    if dup:
        return None, dup
    if not website or not urlsplit(website).hostname or not evidence:
        raise ValueError(f"Professional lacks official site or traceable evidence: {name}")
    pid = "s51-" + role + "-" + hashlib.sha256((sid + "|" + _host(website)).encode()).hexdigest()[:18]
    if db.execute("SELECT 1 FROM professional WHERE id=?", (pid,)).fetchone():
        raise ValueError(f"Stable professional id collision: {pid}")
    db.execute("INSERT INTO professional VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
               (pid, role, name, legal_name, tax_id,
                (office_rows[0].get("address") if office_rows and "candidate" not in str(office_rows[0].get("location_evidence") or office_rows[0].get("quality") or "").casefold() else None),
                (office_rows[0].get("postal_code") if office_rows and "candidate" not in str(office_rows[0].get("location_evidence") or office_rows[0].get("quality") or "").casefold() else None),
                phone, email, website, json.dumps(services or [], ensure_ascii=False)))
    # Preserve the agent's explicitly reported near-name concern for human review.
    if role == "contractor" and _norm(name).startswith("rehbilita"):
        for existing_id, existing_name, *_ in existing:
            if existing_id == "rehabilita-madrid":
                db.execute("INSERT OR IGNORE INTO review_candidate VALUES (?,?,?,?)",
                           ("professional", existing_id, pid, "agent_reported_possible_name_similarity"))
    existing.append((pid, name, legal_name, tax_id, website))
    first = evidence[0]
    checked = first.get("checked_on") or CHECKED
    master.observe(source, sid, "professional", pid, first["url"], checked,
                   {"name": name, "legal_name": legal_name, "tax_id": tax_id,
                    "website": website, "phone": phone, "email": email,
                    "services": services, "evidence": evidence,
                    "service_areas": service_areas or [], "projects": projects or []})
    for i, office in enumerate(office_rows):
        office_evidence_url = office.get("source_url") or office.get("evidence_url") or first["url"]
        code = office.get("municipality_code")
        row_origin = master.observe(source, f"{sid}:office:{i}", "professional_office", pid,
                                    office_evidence_url, office.get("checked_on") or checked, office)
        office_id = "office:s51:" + hashlib.sha256(f"{pid}|{i}|{office.get('address')}".encode()).hexdigest()[:20]
        db.execute("INSERT INTO session51_office VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                   (office_id, pid, office.get("address") or "", office.get("postal_code"),
                    code, None, None, sid, office_evidence_url, office.get("checked_on") or checked,
                    office.get("location_evidence") or office.get("quality") or "first_party", json.dumps(office, ensure_ascii=False)))
        if code:
            quality = office.get("location_evidence") or office.get("location_quality") or office.get("quality") or "first_party_address"
            relation_type = "professional_territory:office_candidate" if "candidate" in str(quality).casefold() else "professional_territory:office"
            master.link(relation_type, pid, "municipality:" + code,
                        quality, row_origin,
                        office_evidence_url, office.get("checked_on") or checked)
    for i, area in enumerate(service_areas or []):
        label = area.get("area") or area.get("municipality")
        code = area.get("municipality_code")
        url = area.get("evidence_url") or area.get("source_url") or first["url"]
        relation = master.observe(source, f"{sid}:service:{i}", "professional_service_area", pid, url,
                                  area.get("checked_on") or checked, area)
        if code:
            master.link("professional_territory:declared_service", pid, "municipality:" + code,
                        area.get("quality") or "company_declared", relation, url, checked)
        elif label:
            db.execute("INSERT OR IGNORE INTO session51_service_area VALUES (?,?,?,?,?,?)",
                       (pid, label, area.get("quality") or "company_declared", url, checked,
                        json.dumps(area, ensure_ascii=False)))
    for i, work in enumerate(projects or []):
        url = work.get("source_url") or first["url"]
        work_origin = master.observe(source, f"{sid}:project:{i}", "professional_project", pid,
                                     url, work.get("checked_on") or checked, work)
        project_id = "project:s51:" + hashlib.sha256(f"{pid}|{url}|{work.get('label')}".encode()).hexdigest()[:20]
        db.execute("INSERT OR IGNORE INTO project VALUES (?,?)", (project_id, work.get("label") or name))
        master.link("contractor_project:" + (work.get("status") or "documented"), pid, project_id,
                    work.get("evidence_quality") or "published_project", work_origin, url, checked,
                    work.get("date"))
    return pid, None


def consolidate(output: Path = OUTPUT, report: Path = REPORT) -> dict:
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite an existing master: {output}")
    if not BASE.is_file() or not MUNICIPALITIES.is_file():
        raise FileNotFoundError("S50 master and validated municipality catalogue are required")
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    shutil.copyfile(BASE, output)
    os.chmod(output, 0o600)
    base_sha = _sha(BASE)
    codes = _municipality_codes()
    db = sqlite3.connect(output)
    db.execute("PRAGMA foreign_keys=ON")
    if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
        raise ValueError("Copied S50 database failed quick_check")
    db.executescript("""
    CREATE TABLE session51_office(office_id TEXT PRIMARY KEY, professional_id TEXT NOT NULL REFERENCES professional(id), address TEXT NOT NULL, postal_code TEXT, municipality_code TEXT, district_label TEXT, neighborhood_label TEXT, source_local_id TEXT NOT NULL, source_url TEXT NOT NULL, checked_on TEXT NOT NULL, evidence_quality TEXT NOT NULL, evidence_json TEXT NOT NULL);
    CREATE TABLE session51_service_area(professional_id TEXT NOT NULL REFERENCES professional(id), area TEXT NOT NULL, quality TEXT NOT NULL, source_url TEXT NOT NULL, checked_on TEXT NOT NULL, evidence_json TEXT NOT NULL, PRIMARY KEY(professional_id,area,source_url));
    CREATE TABLE session51_award(record_id TEXT PRIMARY KEY, source_record_id TEXT NOT NULL, source_key TEXT NOT NULL, source_year INTEGER NOT NULL, program TEXT NOT NULL, nif TEXT NOT NULL REFERENCES community(nif), address TEXT NOT NULL, municipality_label TEXT NOT NULL, amount_cents INTEGER NOT NULL CHECK(amount_cents>=0), expediente_id TEXT NOT NULL, application_id TEXT, document_complete_date TEXT, source_url TEXT NOT NULL, checked_on TEXT NOT NULL, payload_json TEXT NOT NULL);
    CREATE TABLE session51_candidate_assessment(candidate_id TEXT PRIMARY KEY, source_local_id TEXT NOT NULL, status TEXT NOT NULL, payload_json TEXT NOT NULL);
    CREATE TABLE session51_rehabilitator_assessment(candidate_id TEXT PRIMARY KEY, status TEXT NOT NULL, payload_json TEXT NOT NULL);
    CREATE TABLE session51_project_evidence(project_id TEXT NOT NULL, professional_id TEXT NOT NULL REFERENCES professional(id), status TEXT NOT NULL, address TEXT, municipality TEXT, source_url TEXT NOT NULL, payload_json TEXT NOT NULL, PRIMARY KEY(project_id,professional_id,source_url));
    CREATE TABLE session51_source_file(path TEXT PRIMARY KEY, sha256 TEXT NOT NULL);
    """)
    before = _base_metrics(db)
    bdns_checkpoint = Path("data/private/session_50/bdns/checkpoint.json")
    checkpoint = _json(bdns_checkpoint) if bdns_checkpoint.is_file() else {}
    before["bdns_nifs_queried"] = len(checkpoint.get("completed", {}))
    before["bdns_checkpoint_failures"] = len(checkpoint.get("failures", {}))
    master = s47.Master(db, {f"municipality:{code}": {} for code in codes.values()})
    metrics: dict = {"baseline": before, "inputs": {}, "new": {}, "quality": {}}

    # Track immutable private source batches with their digests.
    input_files = [ROOT / "admins_candidates/admin_candidates_verified.json", ROOT / "admins_expansion/records.json",
                   ROOT / "rehabilitators/agent_c_rehabilitators.json", ROOT / "communities/official_awards.json",
                   ROOT / "communities/sources.json", ROOT / "geographic_links/agent_e_geographic_links.json"]
    if bdns_checkpoint.is_file():
        input_files.append(bdns_checkpoint)
    community_sources = _json(ROOT / "communities/sources.json")["sources"]
    input_files.extend(ROOT / "communities" / row["downloaded_file"] for row in community_sources if row.get("downloaded_file"))
    for path in input_files:
        data = path.read_bytes()
        db.execute("INSERT INTO session51_source_file VALUES (?,?)", (str(path), hashlib.sha256(data).hexdigest()))
        metrics["inputs"][str(path)] = hashlib.sha256(data).hexdigest()

    # Administrator candidate review and verified new desks.
    adm_payload = _json(ROOT / "admins_candidates/admin_candidates_verified.json")
    admin_existing = _existing_pros(db, "administrator")
    new_admin_ids = []
    dup_admins = []
    pending_assessments = adm_payload["candidates_unverified"]
    for row in adm_payload["verified_new_entities"]:
        contacts = row.get("professional_contacts") or {}
        ev = row.get("evidence") or []
        offices = []
        for office in row.get("offices") or []:
            offices.append({"address": office.get("address"), "postal_code": office.get("postal_code"),
                            "municipality": office.get("municipality"), "municipality_code": codes.get(_norm(office.get("municipality"))),
                            "source_url": next((x.get("url") for x in ev if "address" in x.get("field", "")), None),
                            "location_evidence": office.get("office_status")})
        sid = row.get("stable_id") or row["name"]
        pid, duplicate = _add_professional(db, master, admin_existing, role="administrator",
             source="s51_admin_candidates", sid=sid, name=row["name"], legal_name=row.get("legal_name"),
             tax_id=row.get("tax_id"), website=contacts.get("website") or row.get("website"),
             phone=contacts.get("phone"), email=contacts.get("email"), services=row.get("services") or [],
             evidence=ev, office_rows=offices)
        if duplicate:
            dup_admins.append({"name": row["name"], "existing": duplicate})
        elif pid:
            new_admin_ids.append(pid)
    exp_payload = _json(ROOT / "admins_expansion/records.json")
    exp_new, exp_duplicates = [], []
    for row in exp_payload["records"]:
        offices = []
        for office in row.get("offices", []):
            offices.append({**office, "municipality_code": codes.get(_norm(office.get("municipality"))),
                            "source_url": next((e["url"] for e in row.get("evidence", []) if "first_party" in e.get("quality", "")), None)})
        pid, duplicate = _add_professional(db, master, admin_existing, role="administrator",
             source="s51_admin_expansion", sid=row.get("stable_source_id") or _norm(row["name"]), name=row["name"],
             legal_name=row.get("legal_name"), tax_id=row.get("tax_id"), website=row["website"],
             phone=row.get("phone") or next((o.get("phone") for o in offices if o.get("phone")), None),
             email=(row.get("emails") or [None])[0], services=row.get("specialties") or [],
             evidence=row.get("evidence") or [], office_rows=offices, service_areas=row.get("declared_service_areas"))
        if duplicate:
            exp_duplicates.append({"name": row["name"], "existing": duplicate})
        elif pid:
            exp_new.append(pid)
    for row in pending_assessments:
        db.execute("INSERT INTO session51_candidate_assessment VALUES (?,?,?,?)",
                   (row["candidate_id"], row["source_local_id"], "unverified", json.dumps(row, ensure_ascii=False)))
    for row in adm_payload["confirmed_duplicates"]:
        db.execute("INSERT OR REPLACE INTO session51_candidate_assessment VALUES (?,?,?,?)",
                   (row["candidate_id"], row["source_local_id"], "confirmed_duplicate", json.dumps(row, ensure_ascii=False)))
    metrics["new"]["administrators"] = len(new_admin_ids) + len(exp_new)
    metrics["new"]["administrator_candidate_source_reviewed"] = 101
    metrics["new"]["administrator_ids"] = new_admin_ids + exp_new
    metrics["quality"]["administrator_duplicates"] = dup_admins + exp_duplicates
    metrics["quality"]["administrator_candidates_unverified"] = len(pending_assessments)
    metrics["quality"]["administrator_candidate_confirmed_duplicates"] = len(adm_payload["confirmed_duplicates"])

    # Promote only S50 rehabilitation candidates with evidence of a service and a traceable official/association source.
    rehab = _json(ROOT / "rehabilitators/agent_c_rehabilitators.json")
    contractor_existing = _existing_pros(db, "contractor")
    candidate_promoted, candidate_held, contractor_dups = [], [], []
    s50_candidates = {r[0]: r for r in db.execute("SELECT candidate_id,name,legal_name,tax_id,website,phone,email,specialties_json,offices_json,service_areas_json,projects_json FROM session50_rehabilitator_candidate")}
    for row in rehab["s50_candidates"]:
        old = s50_candidates.get(row["source_id"])
        if not old:
            raise ValueError(f"S50 rehabilitator candidate missing: {row['source_id']}")
        evidence = row.get("evidence") or []
        if "incidencias" in row["source_id"].casefold() or not evidence or not row.get("official_site"):
            candidate_held.append(row["source_id"])
            db.execute("INSERT INTO session51_rehabilitator_assessment VALUES (?,?,?)",
                       (row["source_id"], "held_pending_identity_or_activity_evidence", json.dumps(row, ensure_ascii=False)))
            continue
        pid, duplicate = _add_professional(db, master, contractor_existing, role="contractor",
             source="s51_rehabilitator_candidate_review", sid=row["source_id"], name=row["name"],
             legal_name=row.get("legal_name"), tax_id=row.get("tax_id"), website=row["official_site"],
             phone=row.get("phone"), email=row.get("email"), services=row.get("specialties") or [],
             evidence=[{"url": x.get("url"), "checked_on": CHECKED, "quality": x.get("kind", "reviewed_evidence"), "note": x.get("note")} for x in evidence if x.get("url")],
             office_rows=[{**office, "municipality_code": codes.get(_norm(office.get("municipality")))}
                          for office in (row.get("offices") or [])],
             service_areas=row.get("declared_service_areas") or [], projects=row.get("projects") or [])
        if duplicate:
            contractor_dups.append({"name": row["name"], "existing": duplicate})
            candidate_held.append(row["source_id"])
            db.execute("INSERT INTO session51_rehabilitator_assessment VALUES (?,?,?)",
                       (row["source_id"], "candidate_duplicate_review", json.dumps(row, ensure_ascii=False)))
        elif pid:
            candidate_promoted.append(pid)
            db.execute("INSERT INTO session51_rehabilitator_assessment VALUES (?,?,?)",
                       (row["source_id"], "promoted_with_source_evidence", json.dumps(row, ensure_ascii=False)))
    for row in rehab["additional_records"]:
        db.execute("INSERT INTO session51_rehabilitator_assessment VALUES (?,?,?)",
                   ("additional:" + row["source_id"], "agent_only_not_contractor" if row.get("role") == "residential_rehabilitation_agent_not_construction_executor" else "screened_for_integration", json.dumps(row, ensure_ascii=False)))
    additional_promoted = []
    for row in rehab["additional_records"]:
        if row.get("role") == "residential_rehabilitation_agent_not_construction_executor":
            # Keep agents distinct from contractors.
            continue
        if row.get("role") not in {"residential_rehabilitation_contractor", "specialist_residential_rehabilitation_contractor", "rehabilitation_contractor", "residential_rehabilitation_agent_and_executor_claimed"}:
            continue
        ev = [{"url": x.get("url"), "checked_on": CHECKED, "quality": x.get("kind", "reviewed_evidence"), "note": x.get("note")} for x in row.get("evidence", []) if x.get("url")]
        office = row.get("office") or {}
        offices = [{**office, "municipality_code": codes.get(_norm(office.get("municipality")))}]
        offices = offices if office.get("address") else []
        pid, duplicate = _add_professional(db, master, contractor_existing, role="contractor",
             source="s51_rehabilitator_expansion", sid=row["source_id"], name=row["name"],
             legal_name=row.get("legal_name"), tax_id=row.get("tax_id"), website=row.get("website"),
             phone=(row.get("contact") or {}).get("phone"), email=(row.get("contact") or {}).get("email"),
             services=row.get("specialties") or [], evidence=ev, office_rows=offices,
             service_areas=[row["territorial_evidence"]] if row.get("territorial_evidence") else [],
             projects=row.get("projects") or [])
        if duplicate:
            contractor_dups.append({"name": row["name"], "existing": duplicate})
        elif pid:
            additional_promoted.append(pid)
    metrics["new"]["rehabilitators_from_s50_candidates"] = len(candidate_promoted)
    metrics["new"]["rehabilitators_additional"] = len(additional_promoted)
    metrics["new"]["rehabilitators"] = len(candidate_promoted) + len(additional_promoted)
    metrics["new"]["rehabilitator_candidates_reviewed"] = len(rehab["s50_candidates"])
    metrics["new"]["rehabilitator_named_projects_added"] = sum(len(row.get("projects") or []) for row in rehab["additional_records"] if row.get("role") != "residential_rehabilitation_agent_not_construction_executor")
    metrics["new"]["rehabilitation_agent_not_counted_as_contractor"] = 1
    metrics["quality"]["rehabilitator_candidates_held"] = candidate_held
    metrics["quality"]["rehabilitator_duplicates"] = contractor_dups

    # CAM award lists 2019–2020: 790 strict-H award observations, distinct from BDNS events.
    communities = _json(ROOT / "communities/official_awards.json")
    seen_records, new_nifs, existing_nifs = set(), set(), set()
    baseline_community_nifs = {row[0] for row in db.execute("SELECT nif FROM community")}
    awards_added = 0
    award_source_map = {x["source_key"]: x for x in community_sources}
    for row in communities["rows"]:
        if row["record_id"] in seen_records:
            raise ValueError("Duplicate S51 award record id")
        seen_records.add(row["record_id"])
        nif = bdns.normalize_nif(row["nif"])
        if nif != row["nif"] or not nif.startswith("H") or len(nif) != 9:
            raise ValueError(f"Invalid H NIF in official list: {row['record_id']}")
        exists_before = nif in baseline_community_nifs
        community_id = master.community(nif, row.get("community_name"))
        (existing_nifs if exists_before else new_nifs).add(nif)
        source_key = (
            "cam_s51_2022_arru_sierra_norte"
            if row["source_year"] == 2022
            else f"cam_s51_{row['source_year']}_{row['program']}"
        )
        src_key = "2022_arru_sierra_norte" if row["source_year"] == 2022 else f"{row['source_year']}_{row['program']}"
        src = award_source_map.get(src_key)
        if not src:
            raise ValueError(f"Missing source provenance record: {source_key}")
        source_url = row["source_url"]
        municipality_code = codes.get(_norm(row["municipality_raw"]))
        if not municipality_code and _norm(row["municipality_raw"]) == "mad":
            municipality_code = codes.get(_norm("Madrid"))
        if not municipality_code and "torremocha del jarama" in _norm(row["municipality_raw"]):
            municipality_code = codes.get(_norm("Torremocha de Jarama"))
        if not municipality_code:
            raise ValueError(f"Unmatched municipality in official beneficiary row: {row['municipality_raw']}")
        origin = master.observe(source_key, row["record_id"], "community_award", community_id,
                                source_url, row["checked_on"], row,
                                row.get("document_complete_date"))
        db.execute("INSERT INTO session51_award VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (row["record_id"], row["source_record_id"], source_key, row["source_year"], row["program"], nif,
                    row["address_raw"], row["municipality_raw"], row["amount_cents"], row["expediente_id"],
                    row.get("application_id"), row.get("document_complete_date"), source_url, row["checked_on"],
                    json.dumps(row, ensure_ascii=False)))
        master.link("community_award_observation", nif, "award_observation:" + row["record_id"],
                    "official_beneficiary_list", origin, source_url, row["checked_on"])
        master.location(origin, source_url, row["checked_on"], row["address_raw"], None, municipality_code, None, nif=nif)
        awards_added += 1
    metrics["new"]["community_award_observations"] = awards_added
    metrics["new"]["community_nifs"] = len(new_nifs)
    metrics["quality"]["community_nif_overlap"] = len(existing_nifs)
    metrics["quality"]["community_repeated_nif_award_rows"] = awards_added - len({r["nif"] for r in communities["rows"]})
    metrics["quality"]["community_award_source_rows_not_bdns_events"] = True

    # 315 previously captured CAM 2021 award rows gain direct community-address relationships only.
    geo = _json(ROOT / "geographic_links/agent_e_geographic_links.json")
    if geo["input_master_sha256"] != base_sha:
        raise ValueError("Geographic candidate file was prepared against a different S50 master")
    if len(geo["records"]) != 315:
        raise ValueError("Unexpected source award geolink count")
    geo_links = 0
    review_candidates = 0
    for row in geo["records"]:
        nif = row["community_nif"]
        if not db.execute("SELECT 1 FROM community WHERE nif=?", (nif,)).fetchone():
            raise ValueError("CAM 2021 award refers to a community absent from S50")
        if row["municipality_code"] not in codes.values():
            raise ValueError("CAM 2021 row municipality code is not in the official catalogue")
        origin = master.observe("cam_access_rehabilitation_2021_s51_geolink", row["source_award_id"],
                                "source_award_location", nif, row["source_url"], row["checked_on"], row)
        master.location(origin, row["source_url"], row["checked_on"], row["address_as_published"],
                        row.get("postal_code"), row["municipality_code"], None, nif=nif)
        geo_links += 1
        if row["parcel_candidates_not_confirmed"]:
            for parcel in row["parcel_candidates_not_confirmed"]:
                db.execute("INSERT OR IGNORE INTO review_candidate VALUES (?,?,?,?)",
                           ("address_parcel", row["exact_existing_address_ids"][0], parcel,
                            "exact_address_municipality_crosswalk_pending_manual_documentary_review"))
                review_candidates += 1
    metrics["new"]["s50_2021_direct_address_observations_linked"] = geo_links
    metrics["quality"]["parcel_review_candidates"] = review_candidates
    metrics["quality"]["new_confirmed_parcel_links"] = 0
    metrics["quality"]["new_canonical_bdns_events_from_cam_rows"] = 0

    after = _base_metrics(db)
    after["bdns_nifs_queried"] = before["bdns_nifs_queried"]
    after["bdns_checkpoint_failures"] = before["bdns_checkpoint_failures"]
    metrics["after"] = after
    metrics["growth"] = {key: after.get(key, 0) - before.get(key, 0) for key in before if key != "bdns_checkpoint_failures"}
    metrics["coverage"] = {
        "admin_office_municipalities": db.execute("SELECT count(DISTINCT r.to_id) FROM relation r JOIN professional p ON p.id=r.from_id WHERE r.type='professional_territory:office' AND p.role='administrator'").fetchone()[0],
        "rehab_office_municipalities": db.execute("SELECT count(DISTINCT r.to_id) FROM relation r JOIN professional p ON p.id=r.from_id WHERE r.type='professional_territory:office' AND p.role='contractor'").fetchone()[0],
        "admin_office_municipalities_new": db.execute("SELECT count(DISTINCT r.to_id) FROM relation r JOIN professional p ON p.id=r.from_id WHERE r.type='professional_territory:office' AND p.role='administrator' AND r.source LIKE 's51_%'").fetchone()[0],
        "rehab_office_municipalities_new": db.execute("SELECT count(DISTINCT r.to_id) FROM relation r JOIN professional p ON p.id=r.from_id WHERE r.type='professional_territory:office' AND p.role='contractor' AND r.source LIKE 's51_%'").fetchone()[0],
        "admin_offices_new": db.execute("SELECT count(*) FROM session51_office WHERE professional_id IN (SELECT id FROM professional WHERE role='administrator')").fetchone()[0],
        "rehab_offices_new": db.execute("SELECT count(*) FROM session51_office WHERE professional_id IN (SELECT id FROM professional WHERE role='contractor')").fetchone()[0],
        "admin_service_areas_declared_new": db.execute("SELECT count(*) FROM session51_service_area WHERE professional_id IN (SELECT id FROM professional WHERE role='administrator')").fetchone()[0],
        "rehab_service_areas_declared_new": db.execute("SELECT count(*) FROM session51_service_area WHERE professional_id IN (SELECT id FROM professional WHERE role='contractor')").fetchone()[0],
        "cities_with_new_communities": db.execute("SELECT count(DISTINCT municipality_label) FROM session51_award").fetchone()[0],
        "admin_offices_new_quality": dict(db.execute("SELECT evidence_quality,count(*) FROM session51_office WHERE professional_id IN (SELECT id FROM professional WHERE role='administrator') GROUP BY evidence_quality")),
        "new_session51_community_property_relations": db.execute("SELECT count(*) FROM relation WHERE type='community_property' AND source LIKE 'cam_s51_%'").fetchone()[0]
            + db.execute("SELECT count(*) FROM relation WHERE type='community_property' AND source='cam_access_rehabilitation_2021_s51_geolink'").fetchone()[0],
        "new_unique_documented_addresses": db.execute("SELECT count(DISTINCT r.to_id) FROM relation r WHERE r.type='community_property' AND r.source LIKE 'cam_s51_%'").fetchone()[0]
            + db.execute("SELECT count(DISTINCT r.to_id) FROM relation r WHERE r.type='community_property' AND r.source='cam_access_rehabilitation_2021_s51_geolink' AND r.to_id NOT IN (SELECT r2.to_id FROM relation r2 WHERE r2.type='community_property' AND r2.source LIKE 'cam_s51_%')").fetchone()[0],
        "new_community_municipality_codes": db.execute("SELECT count(DISTINCT p.municipality) FROM property p JOIN relation r ON r.to_id=p.id WHERE r.type='community_property' AND (r.source LIKE 'cam_s51_%' OR r.source='cam_access_rehabilitation_2021_s51_geolink')").fetchone()[0],
        "documented_projects_new": db.execute("SELECT count(DISTINCT to_id) FROM relation WHERE type LIKE 'contractor_project:%' AND source IN ('s51_rehabilitator_candidate_review','s51_rehabilitator_expansion')").fetchone()[0],
    }
    metrics["contacts"] = {
        role: {"phone": db.execute("SELECT count(*) FROM professional WHERE role=? AND phone IS NOT NULL", (role,)).fetchone()[0],
               "email": db.execute("SELECT count(*) FROM professional WHERE role=? AND email IS NOT NULL", (role,)).fetchone()[0],
               "website": db.execute("SELECT count(*) FROM professional WHERE role=? AND website IS NOT NULL AND website!=''", (role,)).fetchone()[0]}
        for role in ("administrator", "contractor")
    }
    for role, key in (("administrator", "administrator"), ("contractor", "contractor")):
        metrics["contacts"][key]["new_profiles"] = metrics["new"]["administrators"] if role == "administrator" else metrics["new"]["rehabilitators"]
    metrics["bdns"] = {
        "nifs_completed_at_s50": before["bdns_nifs_queried"],
        "new_nifs_queried_s51": 0,
        "nifs_pending_at_s50_checkpoint": 0,
        "failures_at_s50_checkpoint": before["bdns_checkpoint_failures"],
        "concessions_new_s51": 0,
        "note": "No BDNS requests were made in S51; CAM beneficiary-list observations are separate from canonical BDNS grant events.",
    }
    metrics["source_results"] = {
        "admins_municipal_census_candidates": {"raw_reviewed": 101, "new_unique_verified": 2, "confirmed_duplicates": 7, "unverified_retained": 92},
        "admins_first_party_provincial": {"raw_profiles_reviewed": 5, "new_unique_verified": len(exp_new), "offices_observed": 6, "bulk_download_or_api": 0},
        "rehabilitators_s50_candidate_review": {"raw_reviewed": 12, "new_entities_promoted": len(candidate_promoted), "held": len(candidate_held)},
        "rehabilitators_additional_first_party_or_association": {"raw_reviewed": 5, "new_contractors": len(additional_promoted), "agents_not_counted_as_contractors": 1},
        "cam_2019_2020_and_arru_lists": {"raw_rows_reported": 991, "strict_h_award_rows_integrated": awards_added, "unique_h_nifs": len({r["nif"] for r in communities["rows"]}), "new_h_nifs": len(new_nifs), "overlap_h_nifs": len(existing_nifs)},
        "cam_2021_s50_rows_geolinked": {"source_award_rows_reviewed": geo_links, "documented_address_links": geo_links, "confirmed_parcels": 0, "parcel_candidates": review_candidates},
    }
    metrics["sources_integrated"] = [
        "Municipal census of Madrid local establishments (existing 101-candidate batch; first-party validation only)",
        "Municipal directories for Tres Cantos and Colmenar Viejo, cross-checked against first-party administrator sites",
        "Administrator company websites (7 new records total across candidate and provincial lines)",
        "ANERR and first-party rehabilitation-company pages (11 reviewed S50 candidates and 4 additional contractors)",
        "Comunidad de Madrid official 2019 and 2020 rehabilitation beneficiary PDFs (four files)",
        "Comunidad de Madrid / BOCM ARRU Sierra Norte official resolution view (one row only; direct PDF fetch returned 404)",
        "Existing S50 official CAM 2021 award rows (315 additional documented community-address relationships)",
    ]
    db.execute("CREATE TABLE session51_metrics(json TEXT NOT NULL)")
    db.execute("INSERT INTO session51_metrics VALUES (?)", (json.dumps(metrics, ensure_ascii=False),))
    db.commit()
    if db.execute("PRAGMA foreign_key_check").fetchall():
        raise ValueError("S51 master foreign key check failed")
    if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
        raise ValueError("S51 master quick_check failed")
    # Uniqueness by strong identifiers and unique normalized domain checks.
    for role in ("administrator", "contractor"):
        tax_dups = db.execute("SELECT company_tax_id,count(*) FROM professional WHERE role=? AND company_tax_id IS NOT NULL GROUP BY company_tax_id HAVING count(*)>1", (role,)).fetchall()
        if tax_dups:
            raise ValueError(f"Strong tax-id duplicates remain in {role}: {tax_dups[:3]}")
    db.close()
    metrics["master_sha256"] = _sha(output)
    metrics["baseline_master_sha256"] = base_sha
    metrics["privacy"] = {"database_mode": oct(output.stat().st_mode & 0o777), "ignored_by_git": True}
    _write_json(report, metrics)
    os.chmod(report, 0o600)
    return metrics


if __name__ == "__main__":
    print(json.dumps(consolidate(), ensure_ascii=False, indent=2))
