"""Reproducible, resumable source and territorial acquisition tracker.

The tracker records search coverage and provenance, including zero-result
queries, without treating a search result as a verified entity. Searches are
idempotent by default; reruns need an explicit refresh reason.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import csv
import unicodedata
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlparse

STATUSES = {
    "productive",
    "pending",
    "partially_exploited",
    "exhausted_current_strategy",
    "blocked_access",
    "authorization_required",
    "not_relevant",
    "future_review",
}
BATCH_STATES = {"planned", "running", "completed", "blocked", "failed", "cancelled"}


class BatchAlreadyRecorded(RuntimeError):
    """Raised when attempting to repeat a completed or blocked search."""


def _stable(*parts: Any, prefix: str = "") -> str:
    payload = "\0".join(str(x or "").strip() for x in parts).encode("utf-8")
    return prefix + hashlib.sha256(payload).hexdigest()


def _normal_domain(value: str | None) -> str | None:
    text = str(value or "").strip()
    if not text:
        return None
    host = urlparse(text if "://" in text else f"https://{text}").netloc.casefold()
    return host.removeprefix("www.").split(":", 1)[0].strip(".") or None


def _normal_tax_id(value: str | None) -> str | None:
    text = re.sub(r"[\s.-]+", "", str(value or "").upper())
    return text or None


def connect(path: str | Path) -> sqlite3.Connection:
    """Open/initialize a private tracker database with foreign keys on."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(target)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    _schema(db)
    return db


def _schema(db: sqlite3.Connection) -> None:
    db.executescript("""
    CREATE TABLE IF NOT EXISTS s59_source (
      source_id TEXT PRIMARY KEY,
      name TEXT NOT NULL,
      category TEXT NOT NULL,
      owner TEXT,
      source_url TEXT NOT NULL,
      geographic_coverage TEXT,
      format TEXT,
      access_mode TEXT,
      license_terms TEXT,
      reuse_restrictions TEXT,
      status TEXT NOT NULL CHECK(status IN ('productive','pending','partially_exploited',
        'exhausted_current_strategy','blocked_access','authorization_required','not_relevant','future_review')),
      next_action TEXT,
      checked_on TEXT NOT NULL,
      metadata_json TEXT NOT NULL DEFAULT '{}'
    );
    CREATE TABLE IF NOT EXISTS s59_search_batch (
      batch_id TEXT PRIMARY KEY,
      batch_key TEXT NOT NULL,
      attempt INTEGER NOT NULL,
      source_id TEXT NOT NULL REFERENCES s59_source(source_id),
      entity_category TEXT NOT NULL,
      municipality_code TEXT,
      municipality_name TEXT,
      territory_unit TEXT,
      query_type TEXT NOT NULL,
      query_text TEXT NOT NULL,
      query_hash TEXT NOT NULL,
      searched_on TEXT NOT NULL,
      state TEXT NOT NULL CHECK(state IN ('planned','running','completed','blocked','failed','cancelled')),
      raw_records INTEGER,
      relevant_records INTEGER,
      new_unique_entities INTEGER,
      enriched_entities INTEGER,
      duplicates INTEGER,
      contactable INTEGER,
      zero_results INTEGER,
      checkpoint_json TEXT NOT NULL DEFAULT '{}',
      artifact_path TEXT,
      reuse_restrictions TEXT,
      next_action TEXT,
      refresh_reason TEXT,
      error_text TEXT,
      UNIQUE(batch_key,attempt)
    );
    CREATE INDEX IF NOT EXISTS idx_s59_batch_municipality ON s59_search_batch(municipality_code,state);
    CREATE INDEX IF NOT EXISTS idx_s59_batch_source ON s59_search_batch(source_id,searched_on);
    CREATE TABLE IF NOT EXISTS s59_source_observation (
      observation_id TEXT PRIMARY KEY,
      source_id TEXT NOT NULL REFERENCES s59_source(source_id),
      entity_category TEXT NOT NULL,
      origin_record_id TEXT NOT NULL,
      entity_name TEXT,
      tax_id TEXT,
      domain TEXT,
      phone TEXT,
      email TEXT,
      website TEXT,
      municipality_code TEXT,
      municipality_name TEXT,
      evidence_level TEXT NOT NULL CHECK(evidence_level IN ('A','B','C','D','X')),
      observed_on TEXT NOT NULL,
      source_url TEXT NOT NULL,
      restriction TEXT,
      payload_json TEXT NOT NULL,
      duplicate_of TEXT,
      UNIQUE(source_id,entity_category,origin_record_id)
    );
    CREATE INDEX IF NOT EXISTS idx_s59_obs_tax_domain ON s59_source_observation(entity_category,tax_id,domain);
    CREATE INDEX IF NOT EXISTS idx_s59_obs_territory ON s59_source_observation(entity_category,municipality_code);
    CREATE TABLE IF NOT EXISTS s59_municipality_index (
      municipality_code TEXT PRIMARY KEY,
      municipality_name TEXT NOT NULL,
      baseline_source TEXT NOT NULL,
      searched INTEGER NOT NULL DEFAULT 0 CHECK(searched IN (0,1))
    );
    """)
    db.commit()


@contextmanager
def _transaction(db: sqlite3.Connection) -> Iterator[None]:
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
    except Exception:
        db.rollback()
        raise
    else:
        db.commit()


def register_source(
    db: sqlite3.Connection,
    *,
    source_id: str,
    name: str,
    category: str,
    source_url: str,
    checked_on: str,
    status: str = "pending",
    owner: str | None = None,
    geographic_coverage: str | None = None,
    format: str | None = None,
    access_mode: str | None = None,
    license_terms: str | None = None,
    reuse_restrictions: str | None = None,
    next_action: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    if status not in STATUSES:
        raise ValueError(f"unsupported source status: {status}")
    db.execute(
        """INSERT INTO s59_source VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(source_id) DO UPDATE SET name=excluded.name,category=excluded.category,
          owner=excluded.owner,source_url=excluded.source_url,geographic_coverage=excluded.geographic_coverage,
          format=excluded.format,access_mode=excluded.access_mode,license_terms=excluded.license_terms,
          reuse_restrictions=excluded.reuse_restrictions,status=excluded.status,next_action=excluded.next_action,
          checked_on=excluded.checked_on,metadata_json=excluded.metadata_json""",
        (
            source_id,
            name,
            category,
            owner,
            source_url,
            geographic_coverage,
            format,
            access_mode,
            license_terms,
            reuse_restrictions,
            status,
            next_action,
            checked_on,
            json.dumps(metadata or {}, ensure_ascii=False, sort_keys=True),
        ),
    )
    db.commit()


def plan_batch(
    db: sqlite3.Connection,
    *,
    source_id: str,
    entity_category: str,
    municipality_code: str | None,
    municipality_name: str | None,
    territory_unit: str | None,
    query_type: str,
    query_text: str,
    searched_on: str,
    refresh_reason: str | None = None,
) -> tuple[str, bool]:
    """Create a search batch or return its resumable id; bool means created.

    Completed/blocked/failed searches are not silently repeated. A refresh
    creates the next attempt and must state why the previous query is stale.
    """
    if not db.execute("SELECT 1 FROM s59_source WHERE source_id=?", (source_id,)).fetchone():
        raise KeyError(f"unknown source: {source_id}")
    query_hash = _stable(query_type.casefold(), " ".join(query_text.casefold().split()))
    batch_key = _stable(
        source_id, entity_category, municipality_code or "", territory_unit or "", query_hash
    )
    existing = db.execute(
        "SELECT batch_id,attempt,state FROM s59_search_batch WHERE batch_key=? ORDER BY attempt DESC LIMIT 1",
        (batch_key,),
    ).fetchone()
    if existing:
        if existing["state"] in {"planned", "running"}:
            return str(existing["batch_id"]), False
        if not refresh_reason:
            raise BatchAlreadyRecorded(
                f"search exists in state {existing['state']}; provide a refresh_reason to create another attempt"
            )
        attempt = int(existing["attempt"]) + 1
    else:
        if refresh_reason:
            raise ValueError("refresh_reason cannot be used before an initial search")
        attempt = 1
    batch_id = "s59b:" + _stable(batch_key, attempt, prefix="")[:32]
    db.execute(
        """INSERT INTO s59_search_batch
        (batch_id,batch_key,attempt,source_id,entity_category,municipality_code,municipality_name,territory_unit,
         query_type,query_text,query_hash,searched_on,state,refresh_reason)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            batch_id,
            batch_key,
            attempt,
            source_id,
            entity_category,
            municipality_code,
            municipality_name,
            territory_unit,
            query_type,
            query_text,
            query_hash,
            searched_on,
            "planned",
            refresh_reason,
        ),
    )
    db.commit()
    return batch_id, True


def checkpoint_batch(db: sqlite3.Connection, batch_id: str, checkpoint: dict[str, Any]) -> None:
    row = db.execute("SELECT state FROM s59_search_batch WHERE batch_id=?", (batch_id,)).fetchone()
    if not row:
        raise KeyError(batch_id)
    if row["state"] not in {"planned", "running"}:
        raise ValueError(f"cannot checkpoint a {row['state']} batch")
    db.execute(
        "UPDATE s59_search_batch SET state='running',checkpoint_json=? WHERE batch_id=?",
        (json.dumps(checkpoint, ensure_ascii=False, sort_keys=True), batch_id),
    )
    db.commit()


def finish_batch(
    db: sqlite3.Connection,
    batch_id: str,
    *,
    state: str,
    raw_records: int | None,
    relevant_records: int | None,
    new_unique_entities: int | None,
    enriched_entities: int | None = 0,
    duplicates: int | None = 0,
    contactable: int | None = 0,
    artifact_path: str | None = None,
    reuse_restrictions: str | None = None,
    next_action: str | None = None,
    error_text: str | None = None,
) -> None:
    if state not in {"completed", "blocked", "failed", "cancelled"}:
        raise ValueError("finish state must be terminal")
    counts = (
        raw_records,
        relevant_records,
        new_unique_entities,
        enriched_entities,
        duplicates,
        contactable,
    )
    if any(n is not None and n < 0 for n in counts):
        raise ValueError("batch metrics cannot be negative")
    if raw_records is not None and relevant_records is not None and relevant_records > raw_records:
        raise ValueError("inconsistent acquisition counts")
    if (
        relevant_records is not None
        and new_unique_entities is not None
        and new_unique_entities > relevant_records
    ):
        raise ValueError("inconsistent acquisition counts")
    if relevant_records is not None and duplicates is not None and duplicates > relevant_records:
        raise ValueError("inconsistent acquisition counts")
    cursor = db.execute(
        """UPDATE s59_search_batch SET state=?,raw_records=?,relevant_records=?,new_unique_entities=?,
        enriched_entities=?,duplicates=?,contactable=?,zero_results=?,artifact_path=?,reuse_restrictions=?,
        next_action=?,error_text=? WHERE batch_id=? AND state IN ('planned','running')""",
        (
            state,
            raw_records,
            relevant_records,
            new_unique_entities,
            enriched_entities,
            duplicates,
            contactable,
            int(raw_records == 0) if raw_records is not None else None,
            artifact_path,
            reuse_restrictions,
            next_action,
            error_text,
            batch_id,
        ),
    )
    if cursor.rowcount == 0:
        raise ValueError(f"batch {batch_id} does not exist or is terminal")
    db.commit()


def save_observation(
    db: sqlite3.Connection,
    *,
    source_id: str,
    entity_category: str,
    origin_record_id: str,
    observed_on: str,
    source_url: str,
    evidence_level: str,
    payload: dict[str, Any],
    entity_name: str | None = None,
    tax_id: str | None = None,
    domain: str | None = None,
    phone: str | None = None,
    email: str | None = None,
    website: str | None = None,
    municipality_code: str | None = None,
    municipality_name: str | None = None,
    restriction: str | None = None,
) -> str:
    if evidence_level not in {"A", "B", "C", "D", "X"}:
        raise ValueError("evidence_level must be A/B/C/D/X")
    if not str(origin_record_id).strip():
        raise ValueError("origin_record_id is required for a traceable observation")
    norm_tax = _normal_tax_id(tax_id)
    norm_domain = _normal_domain(domain or website)
    duplicate = None
    if norm_tax or norm_domain:
        identity_clause = "tax_id" if norm_tax else "domain"
        identity_value = norm_tax or norm_domain
        match = db.execute(
            "SELECT observation_id FROM s59_source_observation WHERE entity_category=? AND duplicate_of IS NULL AND "
            + identity_clause
            + "=? LIMIT 1",
            (entity_category, identity_value),
        ).fetchone()
        if match:
            duplicate = str(match["observation_id"])
    observation_id = "s59o:" + _stable(source_id, entity_category, origin_record_id)[:32]
    db.execute(
        """INSERT OR IGNORE INTO s59_source_observation
        (observation_id,source_id,entity_category,origin_record_id,entity_name,tax_id,domain,phone,email,website,
         municipality_code,municipality_name,evidence_level,observed_on,source_url,restriction,payload_json,duplicate_of)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            observation_id,
            source_id,
            entity_category,
            origin_record_id,
            entity_name,
            norm_tax,
            norm_domain,
            phone,
            email,
            website,
            municipality_code,
            municipality_name,
            evidence_level,
            observed_on,
            source_url,
            restriction,
            json.dumps(payload, ensure_ascii=False, sort_keys=True),
            duplicate,
        ),
    )
    db.commit()
    return observation_id


def batch_metrics(db: sqlite3.Connection) -> dict[str, Any]:
    rows = db.execute(
        "SELECT state,count(*) batches,sum(raw_records) raw_records,sum(relevant_records) relevant_records,"
        "sum(new_unique_entities) new_unique_entities,sum(enriched_entities) enriched_entities,"
        "sum(duplicates) duplicates,sum(contactable) contactable,sum(zero_results) zero_result_searches "
        "FROM s59_search_batch GROUP BY state ORDER BY state"
    ).fetchall()
    return {str(row["state"]): {k: row[k] for k in row.keys() if k != "state"} for row in rows}


def seed_session_tracker(
    path: str | Path, municipality_csv: str | Path, checked_on: str
) -> dict[str, int]:
    """Initialize a reusable S59 tracker and seed the validated 179-municipality index.

    Seeding the municipality list does not imply a search was performed. Search
    batches are created only when a source/query is actually examined.
    """
    import csv

    sources = [
        {
            "source_id": "s59:admin:first_party_web",
            "name": "Professional administrator company websites",
            "category": "administrator",
            "source_url": "https://www.google.com/search",
            "coverage": "Madrid region; territorial queries are logged individually",
            "format": "HTML pages",
            "access": "public manual search",
            "status": "productive",
            "terms": "Use only published professional contact data with source-level reuse review",
            "next": "Continue municipal and neighborhood batches; deduplicate exact identifiers/domains",
        },
        {
            "source_id": "s59:public_web_targeted",
            "name": "Targeted public-web discovery with first-party validation",
            "category": "administrator",
            "source_url": "https://www.google.com/search",
            "coverage": "Madrid capital districts and selected regional municipalities",
            "format": "Search logs plus first-party source observations",
            "access": "public web pages",
            "status": "productive",
            "terms": "Search snippets are discovery only; entity attributes retained from cited source pages",
            "next": "Continue with unsearched municipalities and neighborhood-level capital batches",
        },
        {
            "source_id": "s59:city_contracts",
            "name": "Madrid municipal open contracting datasets",
            "category": "rehabilitator",
            "source_url": "https://datos.madrid.es/dataset/216876-0-contratos-actividad",
            "coverage": "Madrid city; downloaded 2024-2026 snapshots available locally",
            "format": "XLSX",
            "access": "open download",
            "status": "partially_exploited",
            "terms": "Attribute source and capture date; distinguish award from execution",
            "next": "Process available year snapshots for residential-repair contracts not yet imported",
        },
        {
            "source_id": "s59:cafmadrid",
            "name": "CAFMadrid professional directory",
            "category": "administrator",
            "source_url": "https://cafmadrid.es/su-administrador-esta-colegiado/",
            "coverage": "Madrid region; declared directory scope not established as exhaustive",
            "format": "Web directory",
            "access": "access/reuse conditions not confirmed",
            "status": "authorization_required",
            "terms": "No bulk extraction or reuse assumed; prior sessions recorded this as pending",
            "next": "Use only if documented export/API or written reuse permission becomes available",
        },
        {
            "source_id": "s59:pdc",
            "name": "PresidenteDeLaComunidad",
            "category": "administrator",
            "source_url": "https://www.presidentedelacomunidad.es/administradores-fincas/madrid",
            "coverage": "Claims 98 Madrid municipalities; 3,432 entries are source-declared",
            "format": "Web directory",
            "access": "conditions not confirmed",
            "status": "authorization_required",
            "terms": "Do not interpret entry count as unique firms; no bulk extraction assumed",
            "next": "Await a documented export/API or authorized access",
        },
        {
            "source_id": "s59:brekiadata",
            "name": "Brekiadata",
            "category": "administrator",
            "source_url": "https://www.brekiadata.com/actividad/administradores-de-fincas/",
            "coverage": "Claims 1,037 companies in Madrid; not independently validated as unique",
            "format": "Commercial database",
            "access": "paid or account-based access not confirmed in S59",
            "status": "blocked_access",
            "terms": "No purchase or account creation authorized",
            "next": "User may request a lawful sample and written private-use/reuse terms",
        },
        {
            "source_id": "s59:anerr",
            "name": "ANERR directory",
            "category": "rehabilitator",
            "source_url": "https://anerr.es/",
            "coverage": "Sector association; Madrid coverage/volume unconfirmed",
            "format": "Directory/member listings",
            "access": "reuse terms not confirmed",
            "status": "authorization_required",
            "terms": "No bulk extraction assumed",
            "next": "Check for a published member export or permission before acquisition",
        },
        {
            "source_id": "s59:anetva",
            "name": "ANETVA directory",
            "category": "rehabilitator",
            "source_url": "https://anetva.org/",
            "coverage": "Vertical-work sector; Madrid coverage/volume unconfirmed",
            "format": "Directory",
            "access": "reuse terms not confirmed",
            "status": "future_review",
            "terms": "Relevance is specialty-specific; no bulk extraction assumed",
            "next": "Review only for facade/accessibility specialist leads if permitted",
        },
    ]
    db = connect(path)
    for source in sources:
        register_source(
            db,
            source_id=source["source_id"],
            name=source["name"],
            category=source["category"],
            source_url=source["source_url"],
            checked_on=checked_on,
            status=source["status"],
            geographic_coverage=source["coverage"],
            format=source["format"],
            access_mode=source["access"],
            license_terms=source.get("terms"),
            reuse_restrictions=source.get("terms"),
            next_action=source["next"],
            metadata={"seeded": True},
        )
    municipality_count = 0
    with Path(municipality_csv).open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            code, name = row.get("municipality_code"), row.get("municipality")
            if code and name:
                # Municipality inventory is represented through metadata so that
                # unsearched localities are not mistaken for completed batches.
                municipality_count += 1
    with Path(municipality_csv).open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            code, name = row.get("municipality_code"), row.get("municipality")
            if code and name:
                db.execute(
                    "INSERT OR IGNORE INTO s59_municipality_index(municipality_code,municipality_name,baseline_source) VALUES (?,?,?)",
                    (code, name, "territory/session_12_1_validated"),
                )
    db.commit()
    return {"sources_seeded": len(sources), "municipalities_indexed": municipality_count}


def ingest_agent_search_logs(
    db: sqlite3.Connection, acquisition_dir: str | Path, checked_on: str
) -> dict[str, int]:
    """Record completed territorial queries from the three S59 admin workstreams."""
    root = Path(acquisition_dir)
    lookup = {}
    for row in db.execute("SELECT municipality_code,municipality_name FROM s59_municipality_index"):
        key = unicodedata.normalize("NFKD", row[1]).encode("ascii", "ignore").decode().casefold()
        lookup[key] = (row[0], row[1])
    registered = db.execute(
        "SELECT 1 FROM s59_source WHERE source_id='s59:public_web_targeted'"
    ).fetchone()
    if not registered:
        register_source(
            db,
            source_id="s59:public_web_targeted",
            name="Targeted public-web discovery with first-party validation",
            category="administrator",
            source_url="https://www.google.com/search",
            checked_on=checked_on,
            status="productive",
            geographic_coverage="Madrid capital districts and selected regional municipalities",
            format="Search logs plus first-party source observations",
            access_mode="public web pages",
            license_terms="Company-page content remains subject to each source's terms",
            reuse_restrictions="Search result snippets are discovery only; use cited source pages for entity facts",
            next_action="Continue remaining municipalities and neighborhood-level capital searches",
        )
    batches = 0
    municipalities = set()
    for workstream in ("admin_capital", "admin_north", "admin_south"):
        path = root / workstream / "search_log.csv"
        if not path.is_file():
            continue
        with path.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                is_capital = workstream == "admin_capital"
                if (
                    workstream == "admin_north"
                    and "not_searched" in row.get("search_status", "").casefold()
                ):
                    continue
                municipality = "Madrid" if is_capital else row.get("municipality", "")
                code = "28079" if is_capital else None
                if not code:
                    key = (
                        unicodedata.normalize("NFKD", municipality)
                        .encode("ascii", "ignore")
                        .decode()
                        .casefold()
                    )
                    code = lookup.get(key, (None, municipality))[0]
                territory = (
                    row.get("district") or row.get("neighborhood") if is_capital else "municipality"
                )
                query = row.get("query") or row.get("source_or_query") or ""
                if not query:
                    continue
                count_value = (
                    row.get("raw_hits")
                    or row.get("raw_hits_observed")
                    or row.get("results_observed")
                )
                try:
                    raw = (
                        int(count_value)
                        if count_value is not None and str(count_value).isdigit()
                        else None
                    )
                except (TypeError, ValueError):
                    raw = None
                query_type = row.get("category") or row.get("search_type") or "targeted_web_search"
                batch_id, _ = plan_batch(
                    db,
                    source_id="s59:public_web_targeted",
                    entity_category="administrator",
                    municipality_code=code,
                    municipality_name=municipality or None,
                    territory_unit=f"{'district' if is_capital else 'municipality'}:{territory}"
                    if territory
                    else None,
                    query_type=query_type,
                    query_text=query,
                    searched_on=checked_on,
                )
                state = db.execute(
                    "SELECT state FROM s59_search_batch WHERE batch_id=?", (batch_id,)
                ).fetchone()[0]
                if state in {"planned", "running"}:
                    note = (
                        row.get("notes")
                        or row.get("coverage_note")
                        or row.get("no_result_or_pending_note")
                        or row.get("status")
                    )
                    checkpoint_batch(
                        db,
                        batch_id,
                        {
                            "workstream": workstream,
                            "territory": territory,
                            "logged_status": row.get("status") or row.get("search_status"),
                            "raw_result_measurement": count_value,
                            "notes": note,
                        },
                    )
                    finish_batch(
                        db,
                        batch_id,
                        state="completed",
                        raw_records=raw,
                        relevant_records=None,
                        new_unique_entities=None,
                        duplicates=None,
                        contactable=None,
                        artifact_path=str(path),
                        reuse_restrictions="Search-log hit counts are not verified entities; per-territory candidate mentions may repeat across areas",
                        next_action="Use first-party observations to verify entities; do not infer service or offices from search hits",
                    )
                    batches += 1
                if code:
                    db.execute(
                        "UPDATE s59_municipality_index SET searched=1 WHERE municipality_code=?",
                        (code,),
                    )
                    municipalities.add(code)
    db.commit()
    return {"completed_batches": batches, "municipalities_marked_searched": len(municipalities)}
