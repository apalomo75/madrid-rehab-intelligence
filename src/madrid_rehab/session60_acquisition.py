"""S60 territorial acquisition planner and resumable search ledger.

This module tracks effort separately from evidence: a zero-result query never
means that a territory has no professionals. Raw prospect data stays private.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import sqlite3
import unicodedata
from pathlib import Path
from typing import Any

STATUSES = {
    "not_started",
    "in_progress",
    "partial",
    "multi_source_reviewed",
    "blocked",
    "no_results_observed",
    "covered_with_records",
}


def _id(*parts: Any) -> str:
    return hashlib.sha256("\0".join(str(p or "").strip() for p in parts).encode()).hexdigest()


def connect(path: str | Path) -> sqlite3.Connection:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(target)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS s60_territory (
      territory_id TEXT PRIMARY KEY, level TEXT NOT NULL,
      code TEXT NOT NULL, name TEXT NOT NULL, parent_code TEXT,
      baseline_status TEXT NOT NULL DEFAULT 'not_started'
        CHECK(baseline_status IN ('not_started','in_progress','partial','multi_source_reviewed','blocked','no_results_observed','covered_with_records')),
      baseline_source TEXT NOT NULL, UNIQUE(level,code)
    );
    CREATE TABLE IF NOT EXISTS s60_source (
      source_id TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL,
      url TEXT NOT NULL, access_status TEXT NOT NULL, reuse_terms TEXT,
      checked_on TEXT, next_action TEXT, metadata_json TEXT NOT NULL DEFAULT '{}'
    );
    CREATE TABLE IF NOT EXISTS s60_batch (
      batch_id TEXT PRIMARY KEY, source_id TEXT REFERENCES s60_source(source_id),
      territory_id TEXT REFERENCES s60_territory(territory_id), category TEXT NOT NULL,
      query_text TEXT NOT NULL, query_hash TEXT NOT NULL, searched_on TEXT NOT NULL,
      status TEXT NOT NULL CHECK(status IN ('planned','running','completed','blocked','failed')),
      raw_records INTEGER, relevant_records INTEGER, new_unique INTEGER, enriched INTEGER,
      duplicates INTEGER, contactable INTEGER, artifact_path TEXT, next_action TEXT,
      checkpoint_json TEXT NOT NULL DEFAULT '{}', UNIQUE(source_id,territory_id,category,query_hash)
    );
    CREATE TABLE IF NOT EXISTS s60_observation (
      observation_id TEXT PRIMARY KEY, batch_id TEXT REFERENCES s60_batch(batch_id),
      entity_type TEXT NOT NULL, source_record_id TEXT NOT NULL, display_name TEXT,
      evidence_level TEXT NOT NULL CHECK(evidence_level IN ('A','B','C','D','X')),
      disposition TEXT NOT NULL, source_url TEXT, payload_json TEXT NOT NULL,
      UNIQUE(batch_id,source_record_id)
    );
    CREATE INDEX IF NOT EXISTS idx_s60_territory ON s60_territory(level,parent_code);
    CREATE INDEX IF NOT EXISTS idx_s60_batch_status ON s60_batch(status,territory_id);
    CREATE INDEX IF NOT EXISTS idx_s60_obs_type ON s60_observation(entity_type,evidence_level,disposition);
    """)
    db.commit()
    return db


def seed_territories(
    db: sqlite3.Connection,
    municipality_csv: str | Path,
    neighborhoods_parquet: str | Path,
) -> dict[str, int]:
    """Seed 179 municipality, 21 district and 131 official neighborhood rows."""
    municipalities = 0
    with Path(municipality_csv).open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            code, name = (
                row.get("municipality_code", "").strip(),
                row.get("municipality", "").strip(),
            )
            if not code or not name:
                continue
            old = row.get("s59_search_status", "")
            status = "partial" if old not in {"", "not_searched_in_S59"} else "not_started"
            db.execute(
                """INSERT INTO s60_territory(territory_id,level,code,name,parent_code,baseline_status,baseline_source)
                VALUES(?,?,?,?,?,?,?) ON CONFLICT(level,code) DO UPDATE SET name=excluded.name,
                baseline_status=excluded.baseline_status""",
                (
                    "municipality:" + code,
                    "municipality",
                    code,
                    name,
                    None,
                    status,
                    "S59 179-municipality index",
                ),
            )
            municipalities += 1
    try:
        import pandas as pd

        frame = pd.read_parquet(neighborhoods_parquet)
        neighborhoods = 0
        districts: dict[str, str] = {}
        for row in frame.to_dict("records"):
            code = str(row["neighborhood_code"])
            district = str(row["district_code"])
            districts[district] = str(row["district_name"])
            db.execute(
                """INSERT INTO s60_territory(territory_id,level,code,name,parent_code,baseline_status,baseline_source)
                VALUES(?,?,?,?,?,?,?) ON CONFLICT(level,code) DO UPDATE SET name=excluded.name""",
                (
                    "neighborhood:" + code,
                    "neighborhood",
                    code,
                    str(row["neighborhood_name"]),
                    "district:" + district,
                    "not_started",
                    "Official S35 131-neighborhood geometry",
                ),
            )
            neighborhoods += 1
        for code, name in districts.items():
            db.execute(
                """INSERT INTO s60_territory(territory_id,level,code,name,parent_code,baseline_status,baseline_source)
                VALUES(?,?,?,?,?,?,?) ON CONFLICT(level,code) DO UPDATE SET name=excluded.name""",
                (
                    "district:" + code,
                    "district",
                    code,
                    name,
                    "municipality:28079",
                    "not_started",
                    "Official S35 21-district geometry",
                ),
            )
    except Exception as exc:
        raise RuntimeError(f"Could not read the official neighborhood file: {exc}") from exc
    db.commit()
    return {
        "municipalities": municipalities,
        "districts": len(districts),
        "neighborhoods": neighborhoods,
    }


def register_source(
    db: sqlite3.Connection,
    *,
    source_id: str,
    name: str,
    category: str,
    url: str,
    access_status: str,
    checked_on: str | None = None,
    reuse_terms: str | None = None,
    next_action: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    db.execute(
        """INSERT INTO s60_source VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(source_id) DO UPDATE SET
      name=excluded.name,category=excluded.category,url=excluded.url,access_status=excluded.access_status,
      reuse_terms=excluded.reuse_terms,checked_on=excluded.checked_on,next_action=excluded.next_action,
      metadata_json=excluded.metadata_json""",
        (
            source_id,
            name,
            category,
            url,
            access_status,
            reuse_terms,
            checked_on,
            next_action,
            json.dumps(metadata or {}, ensure_ascii=False, sort_keys=True),
        ),
    )
    db.commit()


def batch_id(source_id: str, territory_id: str, category: str, query_text: str) -> tuple[str, str]:
    qhash = _id(" ".join(query_text.casefold().split()))
    return _id(source_id, territory_id, category, qhash), qhash


def plan_batch(
    db: sqlite3.Connection,
    *,
    source_id: str,
    territory_id: str,
    category: str,
    query_text: str,
    searched_on: str,
) -> str:
    bid, qhash = batch_id(source_id, territory_id, category, query_text)
    db.execute(
        """INSERT OR IGNORE INTO s60_batch(batch_id,source_id,territory_id,category,query_text,
      query_hash,searched_on,status) VALUES(?,?,?,?,?,?,?,'planned')""",
        (bid, source_id, territory_id, category, query_text, qhash, searched_on),
    )
    db.commit()
    return bid


def record_batch(
    db: sqlite3.Connection,
    batch: str,
    *,
    status: str,
    raw_records: int | None = None,
    relevant_records: int | None = None,
    new_unique: int | None = None,
    enriched: int | None = None,
    duplicates: int | None = None,
    contactable: int | None = None,
    artifact_path: str | None = None,
    next_action: str | None = None,
    checkpoint: dict[str, Any] | None = None,
) -> None:
    if status not in {"planned", "running", "completed", "blocked", "failed"}:
        raise ValueError(f"invalid batch status: {status}")
    cursor = db.execute(
        """UPDATE s60_batch SET status=?,raw_records=?,relevant_records=?,new_unique=?,enriched=?,
      duplicates=?,contactable=?,artifact_path=?,next_action=?,checkpoint_json=? WHERE batch_id=?""",
        (
            status,
            raw_records,
            relevant_records,
            new_unique,
            enriched,
            duplicates,
            contactable,
            artifact_path,
            next_action,
            json.dumps(checkpoint or {}, ensure_ascii=False, sort_keys=True),
            batch,
        ),
    )
    if cursor.rowcount == 0:
        raise KeyError(batch)
    db.commit()


def add_observation(
    db: sqlite3.Connection,
    *,
    batch: str,
    entity_type: str,
    source_record_id: str,
    display_name: str | None,
    evidence_level: str,
    disposition: str,
    source_url: str | None,
    payload: dict[str, Any],
) -> str:
    if evidence_level not in {"A", "B", "C", "D", "X"}:
        raise ValueError("invalid evidence level")
    oid = _id(batch, source_record_id)
    db.execute(
        """INSERT OR IGNORE INTO s60_observation VALUES(?,?,?,?,?,?,?,?,?)""",
        (
            oid,
            batch,
            entity_type,
            source_record_id,
            display_name,
            evidence_level,
            disposition,
            source_url,
            json.dumps(payload, ensure_ascii=False, sort_keys=True),
        ),
    )
    db.commit()
    return oid


def _norm_territory(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()


def import_search_logs(
    tracker_path: str | Path, acquisition_dir: str | Path, checked_on: str = "2026-12-02"
) -> dict[str, int]:
    """Import agent CSV logs as resumable batches without inventing result counts.

    Logs can describe partial searches, blocked sources, or unknown search volume.
    Such uncertainty is preserved in checkpoint_json; non-numeric counts stay NULL.
    """
    acquisition = Path(acquisition_dir)
    db = connect(tracker_path)
    territories = db.execute("SELECT territory_id,level,code,name FROM s60_territory").fetchall()
    by_name = {(row[1], _norm_territory(row[3])): row[0] for row in territories}
    if not any(row[1] == "region" for row in territories):
        db.execute(
            "INSERT INTO s60_territory VALUES(?,?,?,?,?,?,?)",
            (
                "region:13",
                "region",
                "13",
                "Comunidad de Madrid",
                None,
                "partial",
                "S60 acquisition coverage",
            ),
        )
        by_name[("region", _norm_territory("Comunidad de Madrid"))] = "region:13"
    result = {"logs_imported": 0, "batches_created_or_updated": 0, "unmatched_territory_logs": 0}

    def numeric(row: dict[str, Any], keys: tuple[str, ...]) -> int | None:
        for key in keys:
            value = row.get(key)
            if value is not None and str(value).strip().isdigit():
                return int(value)
        return None

    try:
        for log_path in sorted(acquisition.glob("*/search_log.csv")):
            folder = log_path.parent.name
            access_path = log_path.parent / "source_access.json"
            access_data: Any = {}
            if access_path.is_file():
                try:
                    access_data = json.loads(access_path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    access_data = {}
            access_sources = access_data.get("sources", []) if isinstance(access_data, dict) else []
            first_access = (
                access_sources[0] if access_sources and isinstance(access_sources[0], dict) else {}
            )
            source_id = "s60:" + folder
            register_source(
                db,
                source_id=source_id,
                name=str(first_access.get("name") or folder.replace("_", " ")),
                category=folder.split("_", 1)[0],
                url=str(first_access.get("url") or "https://www.google.com/search"),
                access_status=str(
                    first_access.get("status")
                    or first_access.get("access_status")
                    or "public_or_documented"
                ),
                checked_on=checked_on,
                reuse_terms=str(
                    first_access.get("reuse_terms")
                    or first_access.get("license_terms")
                    or "See per-record source evidence; no public redistribution inferred."
                ),
                next_action="Continue only with distinct sources/territories; current logged batches are exploratory, not exhaustive.",
                metadata={"folder": folder, "access_observations": access_sources},
            )
            with log_path.open(encoding="utf-8-sig", newline="") as handle:
                logs = list(csv.DictReader(handle))
            for ordinal, row in enumerate(logs, 1):
                territory_id = None
                for level, fields in (
                    ("municipality", ("municipality", "municipality_name", "city", "territory")),
                    ("district", ("district", "territory")),
                    ("region", ("territory",)),
                ):
                    for field in fields:
                        label = row.get(field)
                        territory_id = (
                            by_name.get((level, _norm_territory(label))) if label else None
                        )
                        if territory_id:
                            break
                    if territory_id:
                        break
                if not territory_id:
                    # Preserve a query covering several named municipalities as a
                    # research scope; never duplicate it into multiple municipal counts.
                    for field in ("municipality", "municipality_name", "territory", "district"):
                        label = row.get(field)
                        norm = _norm_territory(label)
                        if norm in {"madrid capital", "madrid citywide follow up"}:
                            territory_id = by_name.get(("municipality", _norm_territory("Madrid")))
                            break
                        if label and any(
                            token in norm for token in (" and ", " and", "/", " cross check")
                        ):
                            scope_code = _id("research_scope", norm)[:20]
                            territory_id = "research_scope:" + scope_code
                            db.execute(
                                "INSERT OR IGNORE INTO s60_territory VALUES(?,?,?,?,?,?,?)",
                                (
                                    territory_id,
                                    "research_scope",
                                    scope_code,
                                    str(label).strip(),
                                    None,
                                    "partial",
                                    "Non-administrative scope preserved from search log",
                                ),
                            )
                            by_name[("research_scope", norm)] = territory_id
                            break
                if not territory_id:
                    result["unmatched_territory_logs"] += 1
                    continue
                query = next(
                    (
                        str(row[k]).strip()
                        for k in (
                            "query_text",
                            "query_texts",
                            "query_strategy",
                            "search_queries",
                            "query",
                            "query_or_source",
                            "source",
                        )
                        if row.get(k)
                    ),
                    f"{folder} acquisition log row {ordinal}",
                )
                searched_on = next(
                    (
                        str(row[k]).strip()
                        for k in ("searched_on", "checked_on", "date")
                        if row.get(k)
                    ),
                    checked_on,
                )
                raw_status = " ".join(
                    str(row.get(k) or "") for k in ("status", "search_status", "coverage_status")
                ).casefold()
                status = (
                    "blocked"
                    if "blocked" in raw_status
                    else "failed"
                    if "failed" in raw_status
                    else "completed"
                )
                category = (
                    "administrator"
                    if folder.startswith("admin_")
                    else "rehabilitator"
                    if "rehabilit" in folder
                    else "community"
                    if "communit" in folder
                    else "grant"
                    if "grant" in folder
                    else "professional"
                )
                batch = plan_batch(
                    db,
                    source_id=source_id,
                    territory_id=territory_id,
                    category=category,
                    query_text=query,
                    searched_on=searched_on,
                )
                checkpoint = {
                    "source_folder": folder,
                    "source_row_ordinal": ordinal,
                    "original_log": row,
                }
                record_batch(
                    db,
                    batch,
                    status=status,
                    raw_records=numeric(
                        row, ("raw_rows", "raw_relevant_rows", "raw_profile_records", "records")
                    ),
                    relevant_records=numeric(
                        row, ("relevant_records", "unique_community_records", "community_rows_kept")
                    ),
                    new_unique=numeric(row, ("new_entities_verified", "new_unique")),
                    enriched=numeric(row, ("enriched",)),
                    duplicates=numeric(row, ("duplicates",)),
                    contactable=numeric(
                        row,
                        (
                            "contactable_candidates",
                            "contactable_new_entities",
                            "records_with_any_contact_channel",
                        ),
                    ),
                    artifact_path=str(log_path),
                    next_action="Partial search: examine complementary queries/sources; no-results is not absence."
                    if "partial" in raw_status
                    else "Review complementary territory/source coverage.",
                    checkpoint=checkpoint,
                )
                result["logs_imported"] += 1
                result["batches_created_or_updated"] += 1
        db.commit()
    finally:
        db.close()
    return result
