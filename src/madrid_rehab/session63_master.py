"""Incremental S63 ingestion on a private copy of the S62 commercial catalog."""

from __future__ import annotations

import json
import os
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

from madrid_rehab.session62_catalog import CatalogBuilder, _canonicalize, _norm, _type


def copy_s62_to_s63(source: str | Path, destination: str | Path) -> Path:
    """Create the S63 database once, preserving S62 and refusing overwrite."""
    source_path, destination_path = Path(source), Path(destination)
    if destination_path.exists():
        raise FileExistsError(destination_path)
    destination_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(destination_path.parent, 0o700)
    src = sqlite3.connect(f"file:{source_path}?mode=ro", uri=True)
    dst = sqlite3.connect(destination_path)
    try:
        src.backup(dst)
        dst.execute("PRAGMA foreign_keys=ON")
        dst.commit()
    finally:
        dst.close()
        src.close()
    os.chmod(destination_path, 0o600)
    return destination_path


def _seed_indexes(builder: CatalogBuilder) -> None:
    """Hydrate strong and name-candidate indexes from existing catalog rows."""
    entities: dict[str, dict[str, Any]] = {}
    for row in builder.db.execute("SELECT * FROM commercial_entity"):
        record = dict(row)
        entity_id = str(record["entity_id"])
        role = str(record["entity_type"])
        entities[entity_id] = record
        builder._index(
            role,
            entity_id,
            str(record["display_name"]),
            record.get("tax_id"),
            record.get("website"),
            record,
        )
        builder.name_index.setdefault((role, _norm(record["display_name"])), [])
    for row in builder.db.execute(
        "SELECT entity_id,source_table,raw_json FROM commercial_entity_source"
    ):
        entity_id, source_table, raw_json = row
        entity = entities.get(str(entity_id))
        if not entity:
            continue
        try:
            raw = json.loads(raw_json)
        except (json.JSONDecodeError, TypeError):
            raw = {}
        normalized = _canonicalize(raw if isinstance(raw, dict) else {})
        role = str(entity["entity_type"])
        builder._index(
            role,
            str(entity_id),
            str(normalized.get("display_name") or entity["display_name"]),
            normalized.get("tax_id") or entity.get("tax_id"),
            normalized.get("website") or entity.get("website"),
            normalized,
        )
        key = (role, _norm(normalized.get("display_name") or entity["display_name"]))
        identities = builder.name_index.setdefault(key, [])
        if str(entity_id) not in identities:
            identities.append(str(entity_id))
    # Existing address rows are source-linked and can disambiguate a full-name match.
    for row in builder.db.execute("""SELECT o.entity_id,e.entity_type,e.display_name,o.address,o.municipality
        FROM commercial_entity_office o JOIN commercial_entity e USING(entity_id)
        WHERE o.address IS NOT NULL AND o.municipality IS NOT NULL"""):
        entity_id, role, name, address, municipality = row
        key = (str(role), _norm(name), _norm(address), _norm(municipality))
        builder.address_index.setdefault(key, str(entity_id))


def catalog_counts(db: sqlite3.Connection) -> dict[str, int]:
    return {
        "administrator_organizations": int(
            db.execute(
                "SELECT count(*) FROM commercial_entity WHERE entity_type='administrator'"
            ).fetchone()[0]
        ),
        "administrator_individuals": int(
            db.execute(
                "SELECT count(*) FROM commercial_entity WHERE entity_type='administrator_individual'"
            ).fetchone()[0]
        ),
        "rehabilitators": int(
            db.execute(
                "SELECT count(*) FROM commercial_entity WHERE entity_type='rehabilitator'"
            ).fetchone()[0]
        ),
        "auxiliary_entities": int(
            db.execute(
                "SELECT count(*) FROM commercial_entity WHERE entity_type='auxiliary'"
            ).fetchone()[0]
        ),
        "with_any_contact": int(
            db.execute(
                "SELECT count(DISTINCT entity_id) FROM commercial_entity_contact"
            ).fetchone()[0]
        ),
        "pending_references": int(
            db.execute("SELECT count(*) FROM commercial_reference_pending").fetchone()[0]
        ),
        "possible_duplicate_pairs": int(
            db.execute("SELECT count(*) FROM commercial_identity_candidate").fetchone()[0]
        ),
    }


def import_records(
    db: sqlite3.Connection, records: list[dict[str, Any]], source_key: str, forced_type: str
) -> dict[str, Any]:
    """Import one acquired batch idempotently; keep ambiguous D references pending."""
    before = catalog_counts(db)
    before_ids = {str(r[0]) for r in db.execute("SELECT entity_id FROM commercial_entity")}
    builder = CatalogBuilder(db)
    _seed_indexes(builder)
    imported = 0
    skipped = 0
    by_disposition: Counter[str] = Counter()
    for raw in records:
        if not isinstance(raw, dict):
            skipped += 1
            continue
        record = _canonicalize(raw)
        record_id = str(
            record.get("record_id") or record.get("source_record_id") or record.get("id") or ""
        ).strip()
        name = str(
            record.get("display_name") or record.get("name") or record.get("company_name") or ""
        ).strip()
        if not record_id or not name:
            skipped += 1
            continue
        level = str(record.get("evidence_level") or record.get("admission_level") or "D").upper()
        role = _type(record.get("entity_type"))
        selected_type = role if role == "administrator_individual" else forced_type
        raw_type = str(record.get("entity_type") or "").casefold()
        pending_identity = bool(record.get("identity_ambiguous")) or "reference" in raw_type
        entity_id = builder.add(
            source_key,
            record_id,
            record,
            forced_type=selected_type,
            level=level,
            pending_only=(level == "D" and pending_identity),
        )
        imported += 1
        disposition = (
            "pending"
            if entity_id is None
            else "existing_or_enriched"
            if entity_id in before_ids
            else "new_identity"
        )
        by_disposition[disposition] += 1
    db.commit()
    after = catalog_counts(db)
    source_entity_ids = {
        str(r[0])
        for r in db.execute(
            "SELECT DISTINCT entity_id FROM commercial_entity_source WHERE source_table=?",
            (source_key,),
        )
    }
    return {
        "source_key": source_key,
        "input_records": len(records),
        "processed_records": imported,
        "skipped_invalid_records": skipped,
        "record_dispositions": dict(by_disposition),
        "source_entities_touched": len(source_entity_ids),
        "net_entity_ids_added": len(
            source_entity_ids
            & (
                set(str(r[0]) for r in db.execute("SELECT entity_id FROM commercial_entity"))
                - before_ids
            )
        ),
        "before": before,
        "after": after,
    }


def import_json_file(
    db: sqlite3.Connection, path: str | Path, source_key: str, forced_type: str
) -> dict[str, Any]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    records = payload if isinstance(payload, list) else payload.get("records", [])
    if not isinstance(records, list):
        raise ValueError(f"Expected a list of records: {path}")
    return import_records(db, records, source_key, forced_type)


def import_lifecycle_observations(
    db: sqlite3.Connection, records: list[dict[str, Any]], source_key: str
) -> dict[str, int]:
    """Record current-status research without overwriting original entity evidence."""
    db.execute(
        """CREATE TABLE IF NOT EXISTS session63_lifecycle_observation (
            observation_id TEXT PRIMARY KEY,
            entity_id TEXT,
            entity_name_as_source TEXT NOT NULL,
            registry_sheet_id TEXT,
            lifecycle_status TEXT NOT NULL,
            summary TEXT,
            disposition TEXT,
            source_urls_json TEXT NOT NULL,
            checked_on TEXT,
            source_key TEXT NOT NULL,
            raw_json TEXT NOT NULL
        )"""
    )
    inserted = linked = 0
    for row in records:
        name = str(row.get("entity_name") or row.get("display_name") or "").strip()
        if not name:
            continue
        entity_id = None
        registry_id = str(row.get("registry_sheet_id") or "").strip()
        if registry_id:
            matches = []
            for source_row in db.execute(
                "SELECT entity_id,raw_json FROM commercial_entity_source WHERE source_table LIKE 's63_%'"
            ):
                try:
                    source_payload = json.loads(source_row[1])
                except (TypeError, json.JSONDecodeError):
                    continue
                if str(source_payload.get("registry_sheet_id") or "").strip() == registry_id:
                    matches.append(str(source_row[0]))
            if len(set(matches)) == 1:
                entity_id = matches[0]
        observation_id = "lifecycle:" + str(
            __import__("hashlib")
            .sha256(f"{source_key}\0{registry_id}\0{name}".encode("utf-8"))
            .hexdigest()
        )
        before = db.total_changes
        db.execute(
            """INSERT OR IGNORE INTO session63_lifecycle_observation VALUES(
            ?,?,?,?,?,?,?,?,?,?,?)""",
            (
                observation_id,
                entity_id,
                name,
                registry_id or None,
                str(row.get("current_status") or "status_not_established"),
                str(row.get("lookup_result") or ""),
                str(row.get("disposition") or ""),
                json.dumps(row.get("sources") or [], ensure_ascii=False),
                str(row.get("checked_on") or "2026-12-02"),
                source_key,
                json.dumps(row, ensure_ascii=False),
            ),
        )
        if db.total_changes > before:
            inserted += 1
            linked += int(entity_id is not None)
    db.commit()
    return {"inserted_observations": inserted, "linked_to_entity": linked}
