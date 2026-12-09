"""Parser for Fuenlabrada's official 2025 residential accessibility award PDF."""

from __future__ import annotations

import re
import json
import sqlite3
from decimal import Decimal
from typing import Any

from madrid_rehab.bdns import normalize_nif


AWARD_SOURCE_URL = (
    "https://www.ayto-fuenlabrada.es/documents/36561/1321797/"
    "61.6%2BPublicaciones%2BJGL%2B251219.report.pdf/"
    "4f31ffaa-3acc-4f85-42ca-1494ad88e68e?t=1766409688307"
)
CHECKED_ON = "2026-12-02"


def _euros_to_cents(value: str) -> int:
    return int(Decimal(value.replace(".", "").replace(",", ".")) * 100)


def parse_fuenlabrada_2025_accessibility(text: str, checksum: str) -> list[dict[str, Any]]:
    """Extract final community awards and the one excluded community reference."""
    award_start = text.find("RELACIÓN DEFINITIVA DE BENEFICIARIOS E IMPORTE POR")
    if award_start < 0:
        raise ValueError("beneficiary list heading not found")
    award_end = text.find("PRESUPUESTO TOTAL SUBVENCIÓN", award_start)
    if award_end < 0:
        raise ValueError("beneficiary list end marker not found")
    lines = text[award_start:award_end].splitlines()
    nonempty = [(index, line.strip()) for index, line in enumerate(lines) if line.strip()]
    starts: list[tuple[int, int]] = []
    for pos, (_, value) in enumerate(nonempty[:-1]):
        if (
            value.isdigit()
            and 1 <= int(value) <= 34
            and re.fullmatch(r"\d{2}/\d{2}/\d{4}", nonempty[pos + 1][1])
        ):
            starts.append((pos, int(value)))
    if len(starts) != 34 or {number for _, number in starts} != set(range(1, 35)):
        raise ValueError(f"expected 34 ordered award rows, found {len(starts)}")

    records: list[dict[str, Any]] = []
    for index, (pos, order) in enumerate(starts):
        stop = starts[index + 1][0] if index + 1 < len(starts) else len(nonempty)
        row_text = " ".join(value for _, value in nonempty[pos + 1 : stop])
        match = re.search(
            r"(?P<case>\d{7}[A-Z])\s+(?P<nif>H\d{8})\s+(?P<name>.*?)\s+Favorable\s+"
            r"(?P<activity>.+?)\s+(?P<base>[\d.,]+)\s*€\s+(?P<amount>[\d.,]+)\s*€",
            row_text,
        )
        if not match:
            raise ValueError(f"could not parse award row {order}")
        nif = normalize_nif(match.group("nif"))
        if not nif:
            raise ValueError(f"invalid published H NIF in award row {order}")
        name = " ".join(match.group("name").split())
        address = re.sub(r"^C\.?\s*P\.?\s*", "", name, flags=re.IGNORECASE).strip()
        records.append(
            {
                "record_id": f"fuenlabrada-2025-accessibility-award-{order:02d}",
                "record_type": "community_grant_observation",
                "beneficiary_nif": nif,
                "beneficiary_name": name,
                "municipality": "Fuenlabrada",
                "address": address,
                "program": "Fuenlabrada residential accessibility grants 2025, Program 1",
                "application_case": match.group("case"),
                "amount_cents": _euros_to_cents(match.group("amount")),
                "eligible_cost_cents": _euros_to_cents(match.group("base")),
                "awarded_on": None,
                "administrative_state": "final_beneficiary_list_and_obligation_recognition",
                "payment_status": "not_confirmed",
                "works_status": "not_confirmed",
                "source_url": AWARD_SOURCE_URL,
                "checked_on": CHECKED_ON,
                "evidence_level": "A",
                "reuse_scope": "private_internal_analysis; official source attribution retained; redistribution terms not separately cleared",
                "source_document_sha256": checksum,
                "source_order": order,
                "declared_action_type": " ".join(match.group("activity").split()),
            }
        )

    excluded_start = text.find("RELACIÓN DEFINITIVA DE EXCLUIDOS Y MOTIVOS DE", award_end)
    if excluded_start >= 0:
        excluded_end = text.find("MOTIVO DE EXCLUSIÓN", excluded_start)
        excluded_text = text[excluded_start : excluded_end if excluded_end >= 0 else len(text)]
        excluded_match = re.search(
            r"(?m)^\s*1\s+(?P<date>\d{2}/\d{2}/\d{4})\s+[\d:]+\s+"
            r"(?P<case>\d{7}[A-Z])\s+(?P<nif>H\d{8})\s+"
            r"(?P<name>C\.?\s*P\.?\s+.+?)\s+Desfavorable\s+(?P<reason>\S+)",
            excluded_text,
        )
        if excluded_match:
            nif = normalize_nif(excluded_match.group("nif"))
            if not nif:
                raise ValueError("invalid published H NIF in excluded community row")
            name = " ".join(excluded_match.group("name").split())
            records.append(
                {
                    "record_id": "fuenlabrada-2025-accessibility-excluded-01",
                    "record_type": "community_application_reference",
                    "beneficiary_nif": nif,
                    "beneficiary_name": name,
                    "municipality": "Fuenlabrada",
                    "address": re.sub(r"^C\.?\s*P\.?\s*", "", name, flags=re.IGNORECASE).strip(),
                    "program": "Fuenlabrada residential accessibility grants 2025, Program 1",
                    "application_case": excluded_match.group("case"),
                    "amount_cents": None,
                    "eligible_cost_cents": None,
                    "awarded_on": None,
                    "administrative_state": "final_excluded_application",
                    "exclusion_reason_code": excluded_match.group("reason"),
                    "payment_status": "not_applicable",
                    "works_status": "not_confirmed",
                    "source_url": AWARD_SOURCE_URL,
                    "checked_on": CHECKED_ON,
                    "evidence_level": "A",
                    "reuse_scope": "private_internal_analysis; official source attribution retained; redistribution terms not separately cleared",
                    "source_document_sha256": checksum,
                }
            )
    return records


def integrate_source_observations(
    db: sqlite3.Connection, records: list[dict[str, Any]]
) -> dict[str, int]:
    """Store source rows without duplicating already-canonical awards."""
    db.execute("""CREATE TABLE IF NOT EXISTS session63_grant_source_observation (
        source_observation_id TEXT PRIMARY KEY,
        record_type TEXT NOT NULL,
        beneficiary_nif TEXT NOT NULL,
        beneficiary_name TEXT,
        municipality TEXT,
        address TEXT,
        application_case TEXT,
        amount_cents INTEGER,
        administrative_state TEXT NOT NULL,
        existing_grant_id TEXT,
        source_url TEXT NOT NULL,
        checked_on TEXT NOT NULL,
        source_document_sha256 TEXT NOT NULL,
        reuse_scope TEXT,
        raw_json TEXT NOT NULL
    )""")
    inserted_awards = inserted_exclusions = duplicate_awards = new_grants = 0
    for row in records:
        existing_id = None
        if row.get("record_type") == "community_grant_observation":
            old = db.execute(
                """SELECT grant_id FROM grant_observation
                   WHERE source='fuenlabrada_accessibility_2025_award' AND nif=? AND amount_cents=?
                     AND call_id='Ayudas accesibilidad arquitectónica en edificios residenciales 2025, Programa 1' LIMIT 1""",
                (row["beneficiary_nif"], row["amount_cents"]),
            ).fetchone()
            if old:
                existing_id = str(old[0])
                duplicate_awards += 1
            else:
                new_grants += 1
        key = "s63-source:" + row["record_id"]
        before = db.total_changes
        db.execute(
            """INSERT OR IGNORE INTO session63_grant_source_observation VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                key,
                row["record_type"],
                row["beneficiary_nif"],
                row.get("beneficiary_name"),
                row.get("municipality"),
                row.get("address"),
                row.get("application_case"),
                row.get("amount_cents"),
                row["administrative_state"],
                existing_id,
                row["source_url"],
                row["checked_on"],
                row["source_document_sha256"],
                row.get("reuse_scope"),
                json.dumps(row, ensure_ascii=False),
            ),
        )
        if db.total_changes > before:
            if row.get("record_type") == "community_grant_observation":
                inserted_awards += 1
            else:
                inserted_exclusions += 1
    db.commit()
    return {
        "source_rows": len(records),
        "award_source_observations_inserted": inserted_awards,
        "excluded_application_references_inserted": inserted_exclusions,
        "awards_matched_to_existing_canonical_observation": duplicate_awards,
        "new_canonical_awards": new_grants,
    }


def integrate_community_references(
    db: sqlite3.Connection, records: list[dict[str, Any]]
) -> dict[str, int]:
    """Keep no-NIF community references outside canonical community entities."""
    db.execute(
        """CREATE TABLE IF NOT EXISTS session63_community_reference (
            reference_id TEXT PRIMARY KEY,
            source_record_id TEXT NOT NULL,
            name_as_published TEXT,
            nif_h TEXT,
            address_as_published TEXT,
            normalized_address TEXT,
            municipality TEXT,
            municipality_code TEXT,
            administrative_state TEXT NOT NULL,
            program TEXT,
            grant_date TEXT,
            amount_eur REAL,
            works_category TEXT,
            source_url TEXT NOT NULL,
            source_document_lines TEXT,
            evidence_level TEXT NOT NULL,
            identity_status TEXT NOT NULL,
            reuse_scope TEXT,
            checked_on TEXT NOT NULL,
            raw_json TEXT NOT NULL
        )"""
    )
    inserted = duplicates = canonical_h_added = invalid_h_references = 0
    for row in records:
        if not row.get("record_id") or not row.get("source_url"):
            continue
        published_nif = str(row.get("nif_h") or "").strip().upper()
        normalized_nif = normalize_nif(published_nif) if published_nif else None
        identity_status = str(row.get("identity_status", "community_reference"))
        if published_nif and (not normalized_nif or not normalized_nif.startswith("H")):
            identity_status = "invalid_published_h_nif"
            invalid_h_references += 1
        elif normalized_nif and normalized_nif.startswith("H"):
            identity_status = "verified_h_community_beneficiary_reference"
        key = f"s63-community-ref:{row['record_id']}"
        before = db.total_changes
        db.execute(
            """INSERT OR IGNORE INTO session63_community_reference VALUES(
            ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                key,
                row["record_id"],
                row.get("name"),
                normalized_nif if normalized_nif and normalized_nif.startswith("H") else None,
                row.get("address_text_as_published"),
                row.get("normalized_address"),
                row.get("municipality"),
                row.get("municipality_code"),
                row.get("administrative_state", "not_specified"),
                row.get("program"),
                row.get("grant_date"),
                row.get("amount_eur"),
                row.get("works_category"),
                row["source_url"],
                row.get("source_document_lines"),
                row.get("evidence_level", "D"),
                identity_status,
                row.get("reuse_scope"),
                row.get("checked_on", "2026-12-02"),
                json.dumps(row, ensure_ascii=False),
            ),
        )
        if db.total_changes > before:
            inserted += 1
        else:
            duplicates += 1
        if normalized_nif and normalized_nif.startswith("H"):
            label = row.get("name") or (
                f"Comunidad de propietarios — {row.get('address_text_as_published')}"
            )
            before_community = db.total_changes
            db.execute(
                "INSERT OR IGNORE INTO community(nif,name) VALUES(?,?)",
                (normalized_nif, label),
            )
            if db.total_changes > before_community:
                canonical_h_added += 1
    db.commit()
    return {
        "inserted_reference_rows": inserted,
        "duplicate_source_rows": duplicates,
        "new_canonical_h_communities": canonical_h_added,
        "invalid_h_references": invalid_h_references,
    }
