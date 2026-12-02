"""Integrate verified Session 54 professional and territorial evidence privately."""

from __future__ import annotations

import hashlib
import csv
import json
import re
import shutil
import sqlite3
import unicodedata
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / "data/private/session_54"
BASELINE = ROOT / "data/private/session_53/master_session53.sqlite"
MASTER = PRIVATE / "master_session54.sqlite"
CHECKED = date(2026, 12, 2).isoformat()
AGENT_DIRS = ("south", "southwest", "north", "east", "relationships")


def stable_id(prefix: str, *parts: str) -> str:
    value = "|".join(parts).casefold().encode("utf-8")
    return f"{prefix}:{hashlib.sha256(value).hexdigest()[:20]}"


def domain(url: str | None) -> str:
    if not url:
        return ""
    return (
        urlparse(url if "://" in url else f"https://{url}").netloc.casefold().removeprefix("www.")
    )


def ensure_tables(db: sqlite3.Connection) -> None:
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS session54_observation (
          record_id TEXT PRIMARY KEY, entity_type TEXT NOT NULL, canonical_id TEXT,
          display_name TEXT NOT NULL, area_name TEXT, status TEXT NOT NULL,
          relationship_type TEXT NOT NULL, evidence_url TEXT NOT NULL,
          evidence_date TEXT, checked_on TEXT NOT NULL, quality TEXT,
          payload_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS session54_relationship (
          relationship_id TEXT PRIMARY KEY, from_type TEXT NOT NULL, from_id TEXT NOT NULL,
          to_type TEXT NOT NULL, to_id TEXT NOT NULL, relationship_type TEXT NOT NULL,
          status TEXT NOT NULL, evidence_url TEXT NOT NULL, evidence_date TEXT,
          checked_on TEXT NOT NULL, quality TEXT, evidence_text TEXT
        );
        CREATE TABLE IF NOT EXISTS session54_candidate (
          record_id TEXT PRIMARY KEY, entity_type TEXT NOT NULL, display_name TEXT NOT NULL,
          area_name TEXT, reason TEXT NOT NULL, evidence_url TEXT NOT NULL,
          checked_on TEXT NOT NULL, payload_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS session54_metrics (
          metric_name TEXT PRIMARY KEY, metric_value TEXT NOT NULL
        );
        """
    )


def load_records(private_dir: Path = PRIVATE) -> tuple[list[dict[str, Any]], dict[str, int]]:
    records: list[dict[str, Any]] = []
    source_counts: dict[str, int] = {}
    for group in AGENT_DIRS:
        path = private_dir / group / "records.json"
        if not path.exists():
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        batch = payload.get("records", []) if isinstance(payload, dict) else payload
        source_counts[group] = len(batch)
        for raw in batch:
            row = dict(raw)
            row["_agent_group"] = group
            if (
                str(row.get("entity_type") or "").casefold() == "administrator"
                and "colegiado" in str(row.get("name") or "").casefold()
                and not row.get("legal_name")
            ):
                row["entity_form"] = "individual_professional"
            stated_area = str(row.get("area_name") or "")
            if row.get("relationship_type") == "office" and "oficina en Las Tablas" in stated_area:
                row["_source_area_label"] = stated_area
                row["area_name"] = "Las Tablas"
            row.setdefault("checked_on", CHECKED)
            row.setdefault("relationship_type", "candidate")
            row.setdefault("status", "candidate")
            row.setdefault("quality", "unreviewed")
            row.setdefault("evidence_url", "")
            records.append(row)
    deduplicated: dict[tuple[str, ...], dict[str, Any]] = {}
    for row in records:
        entity_type = str(row.get("entity_type") or "").casefold()
        evidence_url = str(row.get("evidence_url") or "")
        if entity_type in {"community", "community_award"}:
            key = (
                entity_type,
                str(row.get("community_nif") or row.get("tax_id") or "").upper(),
                str(row.get("expediente") or ""),
                evidence_url,
            )
        elif entity_type == "work":
            key = (entity_type, str(row.get("name") or "").casefold(), evidence_url)
        else:
            identity = (
                str(row.get("tax_id") or "").upper()
                or domain(row.get("website"))
                or str(row.get("name") or "").casefold()
            )
            key = (
                entity_type,
                identity,
                str(row.get("area_name") or "").casefold(),
                str(row.get("relationship_type") or ""),
                evidence_url,
            )
        previous = deduplicated.get(key)
        if previous is None:
            row["_source_record_ids"] = [str(row.get("record_id") or "")]
            deduplicated[key] = row
        else:
            previous.setdefault("_source_record_ids", []).append(str(row.get("record_id") or ""))
            if previous.get("status") in {"existing_enrichment", "candidate"} and row.get(
                "status"
            ) in {"new", "confirmed"}:
                previous["status"] = row["status"]
    return list(deduplicated.values()), source_counts


def _find_existing(db: sqlite3.Connection, row: dict[str, Any]) -> str | None:
    tax_id = (row.get("tax_id") or "").strip().upper()
    if tax_id:
        hit = db.execute(
            "SELECT id FROM professional WHERE upper(company_tax_id)=?", (tax_id,)
        ).fetchone()
        if hit:
            return hit[0]
    web_domain = domain(row.get("website"))
    if web_domain:
        for entity_id, website in db.execute(
            "SELECT id,website FROM professional WHERE coalesce(website,'')<>''"
        ):
            if domain(website) == web_domain:
                return entity_id
    return None


def _domain_name_candidate(db: sqlite3.Connection, row: dict[str, Any]) -> str | None:
    name = re.sub(r"\W+", "", str(row.get("name") or "").casefold())
    if not name:
        return None
    for entity_id, existing_name in db.execute("SELECT id,name FROM professional"):
        normalized = re.sub(r"\W+", "", str(existing_name or "").casefold())
        if name == normalized:
            return entity_id
    return None


def _weak_name_collision(db: sqlite3.Connection, row: dict[str, Any]) -> str | None:
    if row.get("tax_id"):
        return None

    def distinctive_tokens(value: str) -> set[str]:
        normalized = unicodedata.normalize("NFKD", value.casefold())
        normalized = "".join(char for char in normalized if not unicodedata.combining(char))
        stop = {
            "administracion",
            "administraciones",
            "fincas",
            "de",
            "la",
            "el",
            "sl",
            "slu",
            "sa",
            "sll",
            "grupo",
            "asociados",
            "gestion",
            "gestoria",
            "asesoria",
            "servicios",
            "comunidad",
            "comunidades",
            "abogados",
            "asesores",
            "administrador",
            "administradores",
        }
        return {token for token in re.findall(r"[a-z0-9]+", normalized) if len(token) > 4} - stop

    tokens = distinctive_tokens(str(row.get("name") or ""))
    if not tokens:
        return None
    for entity_id, name, role in db.execute("SELECT id,name,role FROM professional"):
        if role != ("administrator" if row.get("entity_type") == "administrator" else "contractor"):
            continue
        existing_tokens = distinctive_tokens(str(name or ""))
        if tokens & existing_tokens:
            return entity_id
    return None


def _integrate_professional(db: sqlite3.Connection, row: dict[str, Any]) -> tuple[str | None, str]:
    role = "administrator" if row["entity_type"] == "administrator" else "contractor"
    existing_id = _find_existing(db, row)
    if existing_id:
        current = db.execute(
            "SELECT role,phone,email,website,address FROM professional WHERE id=?", (existing_id,)
        ).fetchone()
        if current[0] != role:
            return None, "candidate_role_conflict"
        updates = {
            field: row.get(field)
            for field, current_value in zip(("phone", "email", "website", "address"), current[1:])
            if not current_value and row.get(field)
        }
        if updates:
            db.execute(
                "UPDATE professional SET "
                + ",".join(f"{field}=?" for field in updates)
                + " WHERE id=?",
                (*updates.values(), existing_id),
            )
        return existing_id, "existing_enriched"
    name_match = _domain_name_candidate(db, row)
    if name_match:
        return name_match, "candidate_name_collision_review"
    weak_name_match = _weak_name_collision(db, row)
    if weak_name_match:
        return weak_name_match, "candidate_weak_name_collision_review"

    key = (
        (row.get("tax_id") or "").strip().upper()
        or domain(row.get("website"))
        or str(row.get("name") or "")
    )
    canonical_id = stable_id(f"s54-{role}", key)
    services = row.get("specialties") or row.get("services") or []
    db.execute(
        "INSERT INTO professional VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            canonical_id,
            role,
            row["name"],
            row.get("legal_name"),
            row.get("tax_id"),
            row.get("address"),
            row.get("postal_code"),
            row.get("phone"),
            row.get("email"),
            row.get("website") or "",
            json.dumps(services, ensure_ascii=False),
        ),
    )
    if role == "administrator" and row.get("entity_form") != "individual_professional":
        db.execute(
            "INSERT OR IGNORE INTO administrator_desk VALUES (?,?,?,?,?,?,?,?)",
            (
                f"desk:{canonical_id}",
                canonical_id,
                row["name"],
                "business_entity_form_not_classified",
                row.get("legal_name"),
                row.get("tax_id"),
                row.get("website"),
                row.get("checked_on", CHECKED),
            ),
        )
    return canonical_id, "new_integrated"


def _integrate_admin_location(
    db: sqlite3.Connection, row: dict[str, Any], canonical_id: str
) -> None:
    desk_id = f"desk:{canonical_id}"
    existing_desk = db.execute(
        "SELECT desk_id FROM administrator_desk WHERE desk_id=?", (desk_id,)
    ).fetchone()
    if not existing_desk:
        existing_desk = db.execute(
            "SELECT desk_id FROM administrator_desk WHERE source_professional_id=? ORDER BY desk_id LIMIT 1",
            (canonical_id,),
        ).fetchone()
        if not existing_desk:
            return
        desk_id = existing_desk[0]
    relationship_type = str(row.get("relationship_type") or "")
    evidence_url = str(row.get("evidence_url") or "")
    if relationship_type == "office" and row.get("address"):
        address = str(row["address"]).strip()
        address_key = re.sub(r"\W+", " ", address.casefold()).strip()
        existing = db.execute(
            "SELECT office_id FROM administrator_office WHERE address_key=?", (address_key,)
        ).fetchone()
        office_id = existing[0] if existing else stable_id("office:s54", address_key)
        if not existing:
            db.execute(
                "INSERT INTO property VALUES (?,?,?,?,?)",
                (office_id, "administrator_office", address, row.get("municipality"), None),
            )
            db.execute(
                "INSERT INTO administrator_office VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    office_id,
                    address_key,
                    address,
                    row.get("postal_code"),
                    row.get("municipality_code"),
                    None,
                    None,
                    None,
                    None,
                    row.get("checked_on", CHECKED),
                    evidence_url,
                    None,
                    "published_professional_office; coordinates and parcel not inferred",
                ),
            )
        link_id = stable_id("s54-desk-office", canonical_id, office_id)
        db.execute(
            "INSERT OR IGNORE INTO administrator_desk_office VALUES (?,?,?,?,?,?)",
            (
                desk_id,
                office_id,
                link_id,
                "published_office",
                evidence_url,
                row.get("checked_on", CHECKED),
            ),
        )
    elif relationship_type == "declared_service" and row.get("area_name"):
        service_id = stable_id(
            "s54-service-area", canonical_id, str(row["area_name"]).casefold(), evidence_url
        )
        db.execute(
            "INSERT OR IGNORE INTO administrator_service_area VALUES (?,?,?,?,?,?,?,?)",
            (
                service_id,
                desk_id,
                row.get("territory_level") or "named_area",
                row["area_name"],
                row.get("territory_code"),
                row.get("quality") or "company_declared",
                evidence_url,
                row.get("checked_on", CHECKED),
            ),
        )


def integrate_records(db: sqlite3.Connection, records: list[dict[str, Any]]) -> dict[str, int]:
    ensure_tables(db)
    counts = {
        "new_professionals": 0,
        "existing_enrichments": 0,
        "candidates": 0,
        "relationships": 0,
        "communities_new": 0,
    }
    for row in records:
        entity_type = str(row.get("entity_type") or "").casefold()
        name = str(row.get("name") or "").strip()
        url = str(row.get("evidence_url") or "").strip()
        if not name or not url:
            continue
        status = str(row.get("status") or "candidate").casefold()
        relationship_type = str(row.get("relationship_type") or "candidate").casefold()
        record_id = str(
            row.get("record_id")
            or stable_id("s54-record", row.get("_agent_group", ""), entity_type, name, url)
        )
        canonical_id = row.get("canonical_id")
        final_status = status
        if (
            entity_type in {"administrator", "rehabilitator"}
            and status in {"new", "existing_enrichment"}
            and relationship_type != "candidate"
        ):
            canonical_id, final_status = _integrate_professional(db, row)
            if final_status == "new_integrated":
                counts["new_professionals"] += 1
            elif final_status == "existing_enriched":
                counts["existing_enrichments"] += 1
            else:
                counts["candidates"] += 1
                db.execute(
                    "INSERT OR REPLACE INTO session54_candidate VALUES (?,?,?,?,?,?,?,?)",
                    (
                        record_id,
                        entity_type,
                        name,
                        row.get("area_name"),
                        final_status,
                        url,
                        row.get("checked_on", CHECKED),
                        json.dumps(row, ensure_ascii=False),
                    ),
                )
            if (
                entity_type == "administrator"
                and canonical_id
                and final_status in {"new_integrated", "existing_enriched"}
            ):
                _integrate_admin_location(db, row, canonical_id)
        elif status == "candidate" or relationship_type == "candidate":
            final_status = "candidate"
            db.execute(
                "INSERT OR REPLACE INTO session54_candidate VALUES (?,?,?,?,?,?,?,?)",
                (
                    record_id,
                    entity_type,
                    name,
                    row.get("area_name"),
                    row.get("quality") or "pending review",
                    url,
                    row.get("checked_on", CHECKED),
                    json.dumps(row, ensure_ascii=False),
                ),
            )
            counts["candidates"] += 1

        if (
            entity_type == "administrator"
            and relationship_type == "administrator_community_confirmed"
            and status == "confirmed"
        ):
            canonical_id = (
                canonical_id or _find_existing(db, row) or _domain_name_candidate(db, row)
            )

        nif = str(
            row.get("community_nif")
            or (row.get("tax_id") if entity_type == "community" else "")
            or ""
        ).upper()
        if (
            entity_type in {"community", "community_award"}
            and final_status != "candidate"
            and re.fullmatch(r"H\d{8}", nif)
        ):
            if not db.execute("SELECT 1 FROM community WHERE nif=?", (nif,)).fetchone():
                db.execute("INSERT INTO community VALUES (?,?)", (nif, name))
                counts["communities_new"] += 1
            elif (
                not db.execute(
                    "SELECT 1 FROM community WHERE nif=? AND coalesce(name,'')<>''", (nif,)
                ).fetchone()
                and name
            ):
                db.execute("UPDATE community SET name=? WHERE nif=?", (name, nif))
            canonical_id = nif

        db.execute(
            "INSERT OR REPLACE INTO session54_observation VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                record_id,
                entity_type,
                canonical_id,
                name,
                row.get("area_name"),
                final_status,
                relationship_type,
                url,
                row.get("evidence_date"),
                row.get("checked_on", CHECKED),
                row.get("quality"),
                json.dumps(row, ensure_ascii=False),
            ),
        )
        if entity_type == "work" and status != "candidate":
            company_name = str(row.get("company_name") or row.get("legal_name") or "").strip()
            company_tax_id = str(row.get("company_tax_id") or "").strip().upper()
            company_site = row.get("company_website") or row.get("website")
            if not canonical_id and (company_name or company_site or company_tax_id):
                candidate = {
                    "name": company_name,
                    "tax_id": company_tax_id,
                    "website": company_site,
                }
                canonical_id = _find_existing(db, candidate)
                if not canonical_id and company_name:
                    normalized = re.sub(r"\W+", "", company_name.casefold())
                    for pid, pname in db.execute(
                        "SELECT id,name FROM professional WHERE role='contractor'"
                    ):
                        if normalized == re.sub(r"\W+", "", str(pname or "").casefold()):
                            canonical_id = pid
                            break
            project_label = str(row.get("project_address") or name)
            project_identity = "|".join(
                (
                    str(canonical_id or company_name or ""),
                    re.sub(r"\s+", " ", project_label).casefold(),
                )
            )
            project_id = stable_id("s54-project", project_identity)
            db.execute("INSERT OR IGNORE INTO project VALUES (?,?)", (project_id, project_label))
            if (
                canonical_id
                and db.execute(
                    "SELECT 1 FROM professional WHERE id=? AND role='contractor'", (canonical_id,)
                ).fetchone()
            ):
                relation_type = str(row.get("work_stage") or "documented_project")
                relation_id = stable_id("s54-relation", canonical_id, project_id, relation_type)
                db.execute(
                    "INSERT OR IGNORE INTO session54_relationship VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        relation_id,
                        "professional",
                        canonical_id,
                        "project",
                        project_id,
                        relation_type,
                        final_status,
                        url,
                        row.get("evidence_date"),
                        row.get("checked_on", CHECKED),
                        row.get("quality"),
                        row.get("evidence_text"),
                    ),
                )
                counts["relationships"] += 1
        if (
            relationship_type == "administrator_community_confirmed"
            and status == "confirmed"
            and canonical_id
            and re.fullmatch(r"H\d{8}", nif)
        ):
            if not db.execute("SELECT 1 FROM community WHERE nif=?", (nif,)).fetchone():
                db.execute(
                    "INSERT INTO community VALUES (?,?)",
                    (nif, row.get("community_name") or "Community name not supplied"),
                )
                counts["communities_new"] += 1
            rel_id = stable_id("s54-admin-community", canonical_id, nif, url)
            db.execute(
                "INSERT OR IGNORE INTO session54_relationship VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    rel_id,
                    "professional",
                    canonical_id,
                    "community",
                    nif,
                    relationship_type,
                    "confirmed",
                    url,
                    row.get("evidence_date"),
                    row.get("checked_on", CHECKED),
                    row.get("quality"),
                    row.get("evidence_text"),
                ),
            )
            counts["relationships"] += 1
        if (
            (entity_type == "community_award" or relationship_type == "community_award")
            and nif
            and status != "candidate"
        ):
            award_id = stable_id("s54-award", nif, row.get("expediente") or "", url)
            db.execute(
                "INSERT OR IGNORE INTO session54_relationship VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    award_id,
                    "community",
                    nif,
                    "award_observation",
                    record_id,
                    "community_award",
                    status,
                    url,
                    row.get("evidence_date"),
                    row.get("checked_on", CHECKED),
                    row.get("quality"),
                    row.get("evidence_text"),
                ),
            )
            counts["relationships"] += 1
    return counts


def build_master() -> dict[str, Any]:
    PRIVATE.mkdir(parents=True, exist_ok=True)
    shutil.copy2(BASELINE, MASTER)
    records, source_counts = load_records()
    db = sqlite3.connect(MASTER)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        counts = integrate_records(db, records)
        metrics = {
            "checked_on": CHECKED,
            "baseline": str(BASELINE.relative_to(ROOT)),
            "source_raw_records": source_counts,
            "source_records_after_deduplication": len(records),
            "exact_duplicate_observations_removed": sum(source_counts.values()) - len(records),
            **counts,
        }
        metrics.update(_database_metrics(db))
        for key, value in metrics.items():
            db.execute(
                "INSERT OR REPLACE INTO session54_metrics VALUES (?,?)",
                (key, json.dumps(value, ensure_ascii=False)),
            )
        db.commit()
        metrics["sqlite_quick_check"] = db.execute("PRAGMA quick_check").fetchone()[0]
        metrics["foreign_key_violations"] = len(db.execute("PRAGMA foreign_key_check").fetchall())
        _write_deliverables(db, metrics)
        return metrics
    finally:
        db.close()


def _database_metrics(db: sqlite3.Connection) -> dict[str, int]:
    base = sqlite3.connect(f"file:{BASELINE.resolve()}?mode=ro", uri=True)
    metrics: dict[str, int] = {}
    for role in ("administrator", "contractor"):
        old_count = base.execute(
            "SELECT count(*) FROM professional WHERE role=?", (role,)
        ).fetchone()[0]
        new_count = db.execute(
            "SELECT count(*) FROM professional WHERE role=?", (role,)
        ).fetchone()[0]
        metrics[f"{role}_profiles_s53"] = old_count
        metrics[f"{role}_profiles_s54"] = new_count
        metrics[f"{role}_profiles_net_change"] = new_count - old_count
    metrics["administrator_desks_s53"] = base.execute(
        "SELECT count(*) FROM administrator_desk"
    ).fetchone()[0]
    metrics["administrator_desks_s54"] = db.execute(
        "SELECT count(*) FROM administrator_desk"
    ).fetchone()[0]
    metrics["new_administrator_desk_entities_s54"] = db.execute(
        "SELECT count(*) FROM administrator_desk WHERE desk_id LIKE 'desk:s54-administrator:%'"
    ).fetchone()[0]
    metrics["new_individual_administrator_professionals_s54"] = db.execute(
        "SELECT count(DISTINCT canonical_id) FROM session54_observation WHERE entity_type='administrator' AND json_extract(payload_json,'$.entity_form')='individual_professional' AND status='new_integrated'"
    ).fetchone()[0]
    metrics["community_nifs_s53"] = base.execute("SELECT count(*) FROM community").fetchone()[0]
    metrics["community_nifs_s54"] = db.execute("SELECT count(*) FROM community").fetchone()[0]
    metrics["community_nifs_net_change"] = (
        metrics["community_nifs_s54"] - metrics["community_nifs_s53"]
    )
    metrics["administrator_community_relations_confirmed"] = db.execute(
        "SELECT count(*) FROM session54_relationship WHERE relationship_type='administrator_community_confirmed' AND status='confirmed'"
    ).fetchone()[0]
    metrics["community_award_observations"] = db.execute(
        "SELECT count(*) FROM session54_relationship WHERE relationship_type='community_award'"
    ).fetchone()[0]
    metrics["community_award_amount_eur_observed"] = db.execute(
        "SELECT coalesce(sum(CAST(json_extract(payload_json,'$.grant_amount_eur') AS REAL)),0) FROM session54_observation WHERE relationship_type='community_award'"
    ).fetchone()[0]
    metrics["candidate_records"] = db.execute(
        "SELECT count(*) FROM session54_candidate"
    ).fetchone()[0]
    candidate_names = {
        (str(entity_type), re.sub(r"\W+", "", str(name).casefold()))
        for entity_type, name in db.execute(
            "SELECT entity_type,display_name FROM session54_candidate WHERE entity_type IN ('administrator','rehabilitator')"
        )
    }
    metrics["candidate_professional_identities_pending_review"] = len(candidate_names)
    for field in ("phone", "email", "website"):
        metrics[f"new_administrator_profiles_with_{field}"] = db.execute(
            f"SELECT count(*) FROM professional WHERE role='administrator' AND id LIKE 's54-administrator:%' AND coalesce({field},'')<>''"
        ).fetchone()[0]
    base.close()
    return metrics


def _write_private_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    path.chmod(0o600)


def _write_deliverables(db: sqlite3.Connection, metrics: dict[str, Any]) -> None:
    obs = [
        dict(row)
        for row in db.execute(
            "SELECT entity_type,canonical_id,display_name,area_name,status,relationship_type,evidence_url,evidence_date,checked_on,quality,payload_json FROM session54_observation"
        )
    ]
    _write_private_json(
        PRIVATE / "professionals.json",
        {
            "checked_on": CHECKED,
            "scope": "private source-attributed register; pending candidates are separated from canonical professionals",
            "records": [r for r in obs if r["entity_type"] in {"administrator", "rehabilitator"}],
            "candidates": [dict(r) for r in db.execute("SELECT * FROM session54_candidate")],
        },
    )
    _write_private_json(
        PRIVATE / "relationships.json",
        {
            "checked_on": CHECKED,
            "relations": [dict(r) for r in db.execute("SELECT * FROM session54_relationship")],
            "territorial_observations": [
                r for r in obs if r["entity_type"] in {"work", "community", "community_award"}
            ],
            "limitation": "A concession is not proof of completed work; a published address is not a parcel match; proximity does not establish a managed community.",
        },
    )
    _write_private_json(ROOT / "reports/session_54/metrics.json", metrics)

    inherited_path = ROOT / "reports/session_53/source_access_register.json"
    inherited = (
        json.loads(inherited_path.read_text(encoding="utf-8")) if inherited_path.exists() else {}
    )
    source_audits: dict[str, Any] = {}
    for group in AGENT_DIRS:
        for filename in ("source_access.json", "source_access_register.json"):
            path = PRIVATE / group / filename
            if path.exists():
                try:
                    source_audits[f"{group}/{filename}"] = json.loads(
                        path.read_text(encoding="utf-8")
                    )
                except json.JSONDecodeError:
                    source_audits[f"{group}/{filename}"] = {"parse_error": True}
    _write_private_json(
        ROOT / "reports/session_54/source_access_register.json",
        {
            "checked_on": CHECKED,
            "inherited_session53_register": inherited,
            "session54_agent_registers": source_audits,
            "manual_action": "Review nested source terms and request/authorize access where each entry says export, license, registration, or manual verification is required.",
        },
    )

    areas = {
        str(r[0])
        for r in db.execute(
            "SELECT DISTINCT area_name FROM session54_observation WHERE area_name IS NOT NULL"
        )
    }
    areas.update(
        str(r[0])
        for r in db.execute(
            "SELECT DISTINCT a.area_name FROM session53_prospect p JOIN session53_area a ON a.area_id=p.area_id WHERE a.area_name IS NOT NULL"
        )
    )
    summary: list[dict[str, Any]] = []
    for area in sorted(areas, key=str.casefold):
        current = [r for r in obs if r["area_name"] == area]
        old = list(
            db.execute(
                "SELECT p.entity_type,p.canonical_id,p.status FROM session53_prospect p JOIN session53_area a ON a.area_id=p.area_id WHERE a.area_name=?",
                (area,),
            )
        )
        new_admins = {
            r["canonical_id"]
            for r in current
            if r["entity_type"] == "administrator"
            and str(r["canonical_id"] or "").startswith("s54-administrator:")
            and r["canonical_id"]
        }
        old_admins = {
            r[1] for r in old if r[0] == "administrator" and r[2] == "existing_enriched" and r[1]
        }
        active_admins = {
            r["canonical_id"]
            for r in current
            if r["entity_type"] == "administrator"
            and r["status"] in {"new_integrated", "existing_enriched"}
            and r["relationship_type"] in {"office", "declared_service"}
            and r["canonical_id"]
        }
        new_rehab = {
            r["canonical_id"]
            for r in current
            if r["entity_type"] == "rehabilitator"
            and str(r["canonical_id"] or "").startswith("s54-contractor:")
            and r["canonical_id"]
        }
        old_rehab = {
            r[1] for r in old if r[0] == "rehabilitator" and r[2] == "existing_enriched" and r[1]
        }
        works = [r for r in current if r["entity_type"] == "work"]
        candidate_admins = {
            r["canonical_id"] or r["display_name"]
            for r in current
            if r["entity_type"] == "administrator" and r["status"] == "candidate"
        }
        candidate_rehab = {
            r["canonical_id"] or r["display_name"]
            for r in current
            if r["entity_type"] == "rehabilitator" and r["status"] == "candidate"
        }
        area_urls = {r["evidence_url"] for r in current if r["evidence_url"]}
        confirmed_admin_links = 0
        if area_urls:
            placeholders = ",".join("?" for _ in area_urls)
            confirmed_admin_links = db.execute(
                f"SELECT count(DISTINCT relationship_id) FROM session54_relationship WHERE relationship_type='administrator_community_confirmed' AND status='confirmed' AND evidence_url IN ({placeholders})",
                tuple(area_urls),
            ).fetchone()[0]
        nifs = set()
        for r in current:
            if r["entity_type"] in {"community", "community_award"}:
                payload = json.loads(r["payload_json"])
                value = payload.get("community_nif") or payload.get("tax_id")
                if value:
                    nifs.add(value)
        summary.append(
            {
                "area_name_as_documented": area,
                "administrators_new_vs_s53": len(new_admins),
                "administrators_existing_s53_with_area_evidence": len(old_admins),
                "administrators_with_office_or_service_evidence": len(active_admins),
                "administrator_candidates_pending": len(candidate_admins),
                "rehabilitators_new_vs_s53": len(new_rehab),
                "rehabilitators_existing_s53_with_area_evidence": len(old_rehab),
                "rehabilitator_candidates_pending": len(candidate_rehab),
                "work_records": len(works),
                "candidate_work_records": sum(r["status"] == "candidate" for r in works),
                "communities_with_nif_in_award_observations": len(nifs),
                "administrator_community_relations_confirmed": confirmed_admin_links,
                "territory_note": "Labels preserved as published; district/compound areas are not assigned to a barrio automatically.",
            }
        )
    report_path = ROOT / "reports/session_54/territorial_acquisition.csv"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summary[0]) if summary else [])
        writer.writeheader()
        writer.writerows(summary)


if __name__ == "__main__":
    print(json.dumps(build_master(), ensure_ascii=False, indent=2))
