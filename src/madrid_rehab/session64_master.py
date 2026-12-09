"""Private, idempotent S64 copy and incremental professional imports."""

from __future__ import annotations

import os
import hashlib
import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from madrid_rehab.session63_master import catalog_counts, import_records


def _adapt_record(record: dict[str, Any]) -> dict[str, Any]:
    """Map the independent-agent schema to the shared catalog contract."""
    row = dict(record)
    if not row.get("record_id"):
        candidate = row.get("source_record_id") or row.get("id")
        if not candidate:
            evidence_sources = row.get("sources") or []
            first_url = next(
                (
                    str(item.get("url"))
                    for item in evidence_sources
                    if isinstance(item, dict) and item.get("url")
                ),
                "",
            )
            identity_seed = "\0".join(
                str(value or "")
                for value in (
                    row.get("display_name") or row.get("entity_name") or row.get("name"),
                    row.get("office_municipality") or row.get("municipality"),
                    first_url,
                )
            )
            candidate = "s64-" + hashlib.sha256(identity_seed.encode("utf-8")).hexdigest()[:20]
        row["record_id"] = re.sub(r"[^A-Za-z0-9._:-]+", "-", str(candidate)).strip("-")
    if not row.get("display_name"):
        row["display_name"] = row.get("entity_name") or row.get("name")
    if not row.get("phone"):
        row["phone"] = (
            row.get("professional_phones") or row.get("professional_phone") or row.get("phones")
        )
    if not row.get("email"):
        row["email"] = (
            row.get("professional_emails") or row.get("professional_email") or row.get("emails")
        )
    if not row.get("website"):
        row["website"] = row.get("official_website") or row.get("web")
    if not row.get("municipality"):
        row["municipality"] = row.get("office_municipality")
    if not row.get("source_url"):
        urls = row.get("source_urls") or row.get("evidence_urls") or []
        if isinstance(urls, list) and urls:
            row["source_url"] = urls[0]
    if not row.get("source_url") and isinstance(row.get("sources"), list):
        source = next(
            (item for item in row["sources"] if isinstance(item, dict) and item.get("url")),
            None,
        )
        if source:
            row["source_url"] = source["url"]
            row.setdefault("source_name", source.get("source_type"))
    row.setdefault("source_name", row.get("source_type") or "S64 acquisition")
    # Keep all agent-specific fields as source evidence; adaptation only adds aliases.
    return row


def copy_s63_to_s64(source: str | Path, destination: str | Path) -> Path:
    """Back up S63 once, preserving its schema and refusing to replace S64."""
    src_path, dst_path = Path(source), Path(destination)
    if not src_path.is_file():
        raise FileNotFoundError(src_path)
    if dst_path.exists():
        raise FileExistsError(dst_path)
    dst_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(dst_path.parent, 0o700)
    src = sqlite3.connect(f"file:{src_path}?mode=ro", uri=True)
    dst = sqlite3.connect(dst_path)
    try:
        src.backup(dst)
        dst.execute("PRAGMA foreign_keys=ON")
        dst.commit()
    finally:
        dst.close()
        src.close()
    os.chmod(dst_path, 0o600)
    return dst_path


def import_batch(
    db_path: str | Path, records: list[dict[str, Any]], source_key: str, forced_type: str
) -> dict[str, Any]:
    """Import an independent agent batch to the S64 catalog, idempotently."""
    if forced_type not in {"administrator", "rehabilitator", "auxiliary"}:
        raise ValueError(f"Unsupported S64 entity type: {forced_type}")
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        result = import_records(
            db, [_adapt_record(record) for record in records], source_key, forced_type
        )
        office_rows_added = 0
        for raw in records:
            record = _adapt_record(raw)
            record_id = str(record.get("record_id") or "")
            if not record_id or not isinstance(record.get("offices"), list):
                continue
            source = db.execute(
                "SELECT source_link_id,entity_id,evidence_level FROM commercial_entity_source WHERE source_table=? AND source_record_id=?",
                (source_key, record_id),
            ).fetchone()
            if not source:
                continue
            # The first office is already normalized by CatalogBuilder; only add
            # additional locations here to avoid duplicating its primary row.
            for office in record["offices"][1:]:
                if not isinstance(office, dict):
                    continue
                address = office.get("address")
                municipality = office.get("municipality") or record.get("office_municipality")
                postal_code = office.get("postal_code")
                if not any((address, municipality, postal_code)):
                    continue
                office_id = (
                    "office:"
                    + hashlib.sha256(
                        f"{source['entity_id']}\0{address}\0{municipality}\0{postal_code}\0{source['source_link_id']}".encode()
                    ).hexdigest()
                )
                cur = db.execute(
                    "INSERT OR IGNORE INTO commercial_entity_office VALUES(?,?,?,?,?,?,?,?,?)",
                    (
                        office_id,
                        source["entity_id"],
                        address,
                        postal_code,
                        municipality,
                        office.get("neighborhood"),
                        office.get("office_type") or "office_as_published",
                        source["source_link_id"],
                        source["evidence_level"],
                    ),
                )
                office_rows_added += cur.rowcount
        db.commit()
        result["additional_office_rows_added"] = office_rows_added
        result["catalog_counts"] = catalog_counts(db)
        return result
    finally:
        db.close()


def import_batch_file(
    db_path: str | Path, json_path: str | Path, source_key: str, forced_type: str
) -> dict[str, Any]:
    """Import an agent JSON payload to S64, preserving source-record ids."""
    if forced_type not in {"administrator", "rehabilitator", "auxiliary"}:
        raise ValueError(f"Unsupported S64 entity type: {forced_type}")
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        import json

        payload = json.loads(Path(json_path).read_text(encoding="utf-8"))
        records = payload if isinstance(payload, list) else payload.get("records", [])
        if not isinstance(records, list):
            raise ValueError(f"Expected a list of records: {json_path}")
        result = import_records(
            db, [_adapt_record(record) for record in records], source_key, forced_type
        )
        result["catalog_counts"] = catalog_counts(db)
        return result
    finally:
        db.close()


def import_linked_enrichments(
    db_path: str | Path, records: list[dict[str, Any]], source_key: str
) -> dict[str, int]:
    """Attach source observations to explicit existing entity IDs without fuzzy matching."""
    db = sqlite3.connect(db_path)
    db.execute("PRAGMA foreign_keys=ON")
    inserted = offices = areas = specialties_added = skipped = 0
    try:
        for row in records:
            entity_id = str(row.get("existing_entity_id") or "")
            if (
                not entity_id
                or not db.execute(
                    "SELECT 1 FROM commercial_entity WHERE entity_id=? AND entity_type IN ('administrator','administrator_individual','rehabilitator')",
                    (entity_id,),
                ).fetchone()
            ):
                skipped += 1
                continue
            record_id = str(
                row.get("record_id")
                or row.get("source_record_id")
                or entity_id + ":" + row.get("type", "enrichment")
            )
            link_id = "source:" + hashlib.sha256(f"{source_key}\0{record_id}".encode()).hexdigest()
            source_row = db.execute(
                "INSERT OR IGNORE INTO commercial_entity_source VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (
                    link_id,
                    entity_id,
                    source_key,
                    record_id,
                    row.get("source_type"),
                    row.get("source_url"),
                    row.get("checked_on"),
                    "B",
                    "enrichment",
                    "private_internal_review",
                    json.dumps(row, ensure_ascii=False),
                ),
            )
            if db.total_changes and source_row.rowcount:
                inserted += 1
            contact_values = (
                row.get("new_contact_values")
                or row.get("contact_values_reconfirmed")
                or row.get("contacts")
                or {}
            )
            if not isinstance(contact_values, dict):
                contact_values = {}
            for kind in ("phone", "email", "website"):
                values = contact_values.get(kind) or []
                if isinstance(values, str):
                    values = [values]
                for value in values:
                    value = str(value).strip()
                    if not value:
                        continue
                    db.execute(
                        "INSERT OR IGNORE INTO commercial_entity_contact VALUES(?,?,?,?,?,?)",
                        (
                            "contact:"
                            + hashlib.sha256(
                                f"{entity_id}\0{kind}\0{value}\0{link_id}".encode()
                            ).hexdigest(),
                            entity_id,
                            kind,
                            value,
                            link_id,
                            "B",
                        ),
                    )
                    # Contact observations retain source provenance, even when
                    # the same channel value is already known from another source.
            address, municipality = row.get("office_address"), row.get("office_municipality")
            if address or municipality:
                office_id = (
                    "office:"
                    + hashlib.sha256(
                        f"{entity_id}\0{address}\0{municipality}\0{link_id}".encode()
                    ).hexdigest()
                )
                cur = db.execute(
                    "INSERT OR IGNORE INTO commercial_entity_office VALUES(?,?,?,?,?,?,?,?,?)",
                    (
                        office_id,
                        entity_id,
                        address,
                        None,
                        municipality,
                        None,
                        row.get("type", "office"),
                        link_id,
                        "B",
                    ),
                )
                offices += cur.rowcount
            extra_fields = row.get("fields_added") or {}
            specialties = (
                row.get("new_specialties")
                or row.get("specialties")
                or extra_fields.get("specialties", [])
            )
            for specialty in specialties:
                specialty = str(specialty).strip()
                if not specialty:
                    continue
                cur = db.execute(
                    "INSERT OR IGNORE INTO commercial_entity_specialty VALUES(?,?,?,?,?,?)",
                    (
                        "specialty:"
                        + hashlib.sha256(
                            f"{entity_id}\0{specialty}\0{link_id}".encode()
                        ).hexdigest(),
                        entity_id,
                        specialty,
                        "declared",
                        link_id,
                        "B",
                    ),
                )
                specialties_added += cur.rowcount
            for area in (
                row.get("service_area_declared")
                or row.get("service_area_additions")
                or row.get("new_service_areas_declared")
                or row.get("new_service_areas")
                or []
            ):
                area_id = (
                    "area:" + hashlib.sha256(f"{entity_id}\0{area}\0{link_id}".encode()).hexdigest()
                )
                cur = db.execute(
                    "INSERT OR IGNORE INTO commercial_entity_service_area VALUES(?,?,?,?,?,?,?)",
                    (area_id, entity_id, area, "declared", "first_party_declaration", link_id, "B"),
                )
                areas += cur.rowcount
        db.commit()
        return {
            "observations_added": inserted,
            "offices_added": offices,
            "service_areas_added": areas,
            "specialties_added": specialties_added,
            "unmatched_skipped": skipped,
        }
    finally:
        db.close()


def import_pending_references(
    db_path: str | Path, records: list[dict[str, Any]], source_key: str, forced_type: str
) -> dict[str, int]:
    """Preserve ambiguous source leads without counting them as businesses."""
    db = sqlite3.connect(db_path)
    inserted = 0
    try:
        for row in records:
            record_id = str(
                row.get("reference_id") or row.get("record_id") or row.get("source_record_id") or ""
            ).strip()
            name = str(
                row.get("display_name")
                or row.get("entity_name")
                or row.get("name_as_reported")
                or row.get("reference_name")
                or ""
            ).strip()
            if not record_id:
                continue
            cur = db.execute(
                "INSERT OR IGNORE INTO commercial_reference_pending VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    "ref:" + hashlib.sha256(f"{source_key}\0{record_id}".encode()).hexdigest(),
                    forced_type,
                    name or None,
                    source_key,
                    record_id,
                    "D",
                    str(row.get("reason") or row.get("action") or "identity_requires_review"),
                    row.get("source_url")
                    or row.get("url")
                    or ((row.get("source_urls") or [None])[0]),
                    json.dumps(row, ensure_ascii=False),
                ),
            )
            inserted += cur.rowcount
        db.commit()
        return {"input_references": len(records), "new_pending_references": inserted}
    finally:
        db.close()


def import_award_observations(
    db_path: str | Path, records: list[dict[str, Any]], source_key: str
) -> dict[str, int]:
    """Store source award rows without promoting them to canonical grants/communities."""
    db = sqlite3.connect(db_path)
    inserted = 0
    try:
        db.execute(
            """CREATE TABLE IF NOT EXISTS session64_award_observation (
                observation_id TEXT PRIMARY KEY,
                source_record_id TEXT NOT NULL,
                record_type TEXT NOT NULL,
                program TEXT,
                municipality_as_published TEXT,
                case_id TEXT,
                source_address TEXT,
                address_is_case_alias INTEGER NOT NULL,
                dwellings INTEGER,
                eligible_cost_cents INTEGER,
                approved_grant_cents INTEGER,
                administrative_status TEXT NOT NULL,
                payment_status TEXT NOT NULL,
                works_completion_status TEXT NOT NULL,
                source_url TEXT NOT NULL,
                source_document_id TEXT,
                checked_on TEXT,
                evidence_level TEXT NOT NULL,
                reuse_scope TEXT,
                source_key TEXT NOT NULL,
                raw_json TEXT NOT NULL,
                reported_amount_cents INTEGER,
                future_annuality_amount_cents INTEGER,
                canonical_concession_id TEXT,
                postal_code TEXT,
                application_registry_number TEXT,
                UNIQUE(source_key, source_record_id)
            )"""
        )
        existing_columns = {
            row[1] for row in db.execute("PRAGMA table_info(session64_award_observation)")
        }
        for column in (
            "reported_amount_cents",
            "future_annuality_amount_cents",
            "canonical_concession_id",
            "postal_code",
            "application_registry_number",
        ):
            if column not in existing_columns:
                column_type = "INTEGER" if column.endswith("_cents") else "TEXT"
                db.execute(
                    f"ALTER TABLE session64_award_observation ADD COLUMN {column} {column_type}"
                )
        # Backfill observations imported before these explicit amount columns
        # existed; the original row remains intact in raw_json.
        for saved in db.execute(
            "SELECT observation_id,raw_json,reported_amount_cents,future_annuality_amount_cents "
            "FROM session64_award_observation"
        ).fetchall():
            try:
                original = json.loads(saved[1])
            except (TypeError, json.JSONDecodeError):
                continue
            reported = original.get("amount_cents")
            if reported is None and original.get("amount_eur") is not None:
                reported = round(float(original["amount_eur"]) * 100)
            future = original.get("future_annuality_amount_cents")
            if future is None and original.get("future_annuality_amount_eur") is not None:
                future = round(float(original["future_annuality_amount_eur"]) * 100)
            if saved[2] is None and reported is not None:
                db.execute(
                    "UPDATE session64_award_observation SET reported_amount_cents=? WHERE observation_id=?",
                    (reported, saved[0]),
                )
            if saved[3] is None and future is not None:
                db.execute(
                    "UPDATE session64_award_observation SET future_annuality_amount_cents=? WHERE observation_id=?",
                    (future, saved[0]),
                )
        for row in records:
            record_id = str(row.get("record_id") or row.get("source_record_id") or "").strip()
            source_url = str(row.get("source_url") or "").strip()
            if not record_id or not source_url:
                continue
            observation_id = (
                "s64-award:" + hashlib.sha256(f"{source_key}\0{record_id}".encode()).hexdigest()
            )
            cur = db.execute(
                """INSERT OR IGNORE INTO session64_award_observation(
                observation_id,source_record_id,record_type,program,municipality_as_published,
                case_id,source_address,address_is_case_alias,dwellings,eligible_cost_cents,
                approved_grant_cents,administrative_status,payment_status,works_completion_status,
                source_url,source_document_id,checked_on,evidence_level,reuse_scope,source_key,
                raw_json,reported_amount_cents,future_annuality_amount_cents,
                canonical_concession_id,postal_code,application_registry_number)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    observation_id,
                    record_id,
                    str(row.get("record_type") or "award_observation"),
                    row.get("program"),
                    row.get("municipality_as_published"),
                    row.get("case_id"),
                    row.get("address_as_published"),
                    int(bool(row.get("address_is_case_alias"))),
                    row.get("dwellings"),
                    round(float(row["eligible_cost_eur"]) * 100)
                    if row.get("eligible_cost_eur") is not None
                    else None,
                    round(float(row["approved_grant_eur"]) * 100)
                    if row.get("approved_grant_eur") is not None
                    else None,
                    str(row.get("administrative_status") or "status_unspecified"),
                    str(row.get("payment_status") or "not_confirmed"),
                    str(row.get("works_completion_status") or "not_confirmed"),
                    source_url,
                    row.get("source_document_id"),
                    row.get("checked_on"),
                    str(row.get("evidence_level") or "D"),
                    row.get("reuse_scope"),
                    source_key,
                    json.dumps(row, ensure_ascii=False),
                    row.get("amount_cents")
                    if row.get("amount_cents") is not None
                    else round(float(row["amount_eur"]) * 100)
                    if row.get("amount_eur") is not None
                    else None,
                    row.get("future_annuality_amount_cents")
                    if row.get("future_annuality_amount_cents") is not None
                    else round(float(row["future_annuality_amount_eur"]) * 100)
                    if row.get("future_annuality_amount_eur") is not None
                    else None,
                    row.get("matched_existing_canonical_concession_id")
                    or row.get("canonical_concession_id"),
                    row.get("postal_code_as_published") or row.get("postal_code"),
                    row.get("application_registry_number") or row.get("source_application_number"),
                ),
            )
            inserted += cur.rowcount
        db.commit()
        return {"input_observations": len(records), "new_observations": inserted}
    finally:
        db.close()
