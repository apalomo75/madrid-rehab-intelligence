"""Import the open Madrid City Council 2017-2018 residential awards subset.

The source is the municipal open-data CSV (CC BY 4.0). Only rows whose
beneficiary is explicitly a community and whose call identifies residential
building rehabilitation are retained. The source does not establish payment,
completion, or the exact work address.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import re
import sqlite3
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from madrid_rehab.bdns import normalize_nif

SOURCE_URLS = {
    2017: "https://datos.madrid.es/dataset/300349-0-subvenciones/resource/300349-4-subvenciones-csv/download/300349-4-subvenciones-csv.csv",
    2018: "https://datos.madrid.es/dataset/300349-0-subvenciones/resource/300349-13-subvenciones-csv/download/300349-13-subvenciones-csv.csv",
}
SOURCE_FILES = {2017: "300349-4-subvenciones-csv.csv", 2018: "300349-13-subvenciones-csv.csv"}
COMMUNITY = re.compile(r"\b(COMUNIDAD|COMUN\.\s*PROP|COMUNIDAD DE PROPIETARIOS)\b", re.I)
RESIDENTIAL_CALL = re.compile(
    r"ACCESIB|CONSERV|EFIC.{0,12}ENERG|EDIF.{0,20}RESIDEN|REHABILIT|FACHAD.{0,30}ORCASITAS",
    re.I,
)


def _value(row: dict[str, str], *keys: str) -> str:
    return next((str(row.get(k) or "").strip() for k in keys if row.get(k)), "")


def _cents(value: str) -> int | None:
    text = value.strip().replace(".", "").replace(",", ".")
    try:
        amount = Decimal(text)
    except (InvalidOperation, ValueError):
        return None
    if not amount.is_finite() or amount < 0:
        return None
    return int(amount * 100)


def _iso_date(value: str, year: int) -> str | None:
    value = value.strip()
    for pattern in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(value, pattern).date().isoformat()
        except ValueError:
            pass
    months = {
        "ene": "Jan",
        "feb": "Feb",
        "mar": "Mar",
        "abr": "Apr",
        "may": "May",
        "jun": "Jun",
        "jul": "Jul",
        "ago": "Aug",
        "sep": "Sep",
        "oct": "Oct",
        "nov": "Nov",
        "dic": "Dec",
    }
    parts = value.casefold().split("-")
    if len(parts) == 3 and parts[1] in months:
        try:
            day, month, short_year = parts
            date = dt.datetime.strptime(f"{day}-{months[month]}-{short_year}", "%d-%b-%y").date()
            if date.year != year:
                return None
            return date.isoformat()
        except ValueError:
            pass
    return None


def extract_records(
    raw_dir: str | Path, checked_on: str
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    raw_dir = Path(raw_dir)
    records: list[dict[str, Any]] = []
    metrics: dict[str, Any] = {
        "files": {},
        "rows_selected": 0,
        "invalid_nif": 0,
        "invalid_amount": 0,
        "invalid_date": 0,
        "exact_source_duplicates": 0,
    }
    seen_signatures: set[tuple[Any, ...]] = set()
    for year, url in SOURCE_URLS.items():
        source_file = raw_dir / SOURCE_FILES[year]
        if not source_file.is_file():
            raise FileNotFoundError(f"Missing official CSV for {year}: {source_file}")
        with source_file.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter=";"))
        selected = 0
        for index, row in enumerate(rows, start=1):
            call = _value(row, "Titulo_convocatoria", "Título_convocatoria")
            beneficiary = _value(row, "Beneficiario")
            if not COMMUNITY.search(beneficiary) or not RESIDENTIAL_CALL.search(call):
                continue
            nif_raw = _value(row, "N_Identificacion_fiscal", "N_Identificación_fiscal")
            nif = normalize_nif(nif_raw)
            if not nif or not nif.startswith("H"):
                metrics["invalid_nif"] += 1
                continue
            cents = _cents(_value(row, "Importe_Concedido"))
            if cents is None:
                metrics["invalid_amount"] += 1
                continue
            date_raw = _value(row, "Fecha_Concesión", "Fecha_Concesion")
            grant_date = _iso_date(date_raw, year)
            if not grant_date:
                metrics["invalid_date"] += 1
                continue
            signature = (year, nif, beneficiary, call, cents, date_raw)
            if signature in seen_signatures:
                metrics["exact_source_duplicates"] += 1
                continue
            seen_signatures.add(signature)
            origin_payload = {k: v for k, v in row.items() if v not in (None, "")}
            source_id = f"{year}:{hashlib.sha256(json.dumps(origin_payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:24]}"
            records.append(
                {
                    "source": "madrid_open_grants_2017_2018",
                    "source_record_id": source_id,
                    "year": year,
                    "beneficiary_nif": nif,
                    "beneficiary_name": beneficiary,
                    "address": None,
                    "municipality": None,
                    "program": call,
                    "amount_cents": cents,
                    "grant_date": grant_date,
                    "grant_date_source_text": date_raw,
                    "state": "granted_in_published_municipal_dataset",
                    "amount_kind": "grant_award",
                    "evidence_level": "A",
                    "source_url": url,
                    "checked_on": checked_on,
                    "reuse_scope": "CC BY 4.0; source-level attribution retained; private analytical use",
                    "territorial_note": "Madrid City Council dataset; no specific work address was published in this row",
                    "source_fields": origin_payload,
                }
            )
            selected += 1
        metrics["files"][str(year)] = {
            "raw_rows": len(rows),
            "selected_valid_community_awards": selected,
            "source_url": url,
            "sha256": hashlib.sha256(source_file.read_bytes()).hexdigest(),
        }
    metrics["rows_selected"] = len(records)
    return records, metrics


def integrate(master_path: str | Path, records: list[dict[str, Any]]) -> dict[str, int]:
    db = sqlite3.connect(master_path)
    db.execute("PRAGMA foreign_keys=ON")
    added_awards = added_communities = duplicates = 0
    try:
        db.execute("BEGIN IMMEDIATE")
        for row in records:
            src, source_id = row["source"], row["source_record_id"]
            if db.execute(
                "SELECT 1 FROM observation WHERE source=? AND source_id=?", (src, source_id)
            ).fetchone():
                duplicates += 1
                continue
            nif = row["beneficiary_nif"]
            name = row["beneficiary_name"]
            if not db.execute("SELECT 1 FROM community WHERE nif=?", (nif,)).fetchone():
                db.execute("INSERT INTO community(nif,name) VALUES(?,?)", (nif, name))
                added_communities += 1
            grant_id = f"{src}:{source_id}"
            payload = {k: v for k, v in row.items() if k != "source_fields"}
            db.execute("INSERT INTO grant_event(id) VALUES(?)", (grant_id,))
            db.execute(
                """INSERT INTO observation(source,source_id,record_type,entity_id,url,checked_on,
                updated_on,reuse_scope,payload_json) VALUES(?,?,?,?,?,?,?,?,?)""",
                (
                    src,
                    source_id,
                    "grant",
                    grant_id,
                    row["source_url"],
                    row["checked_on"],
                    None,
                    row["reuse_scope"],
                    json.dumps(payload, ensure_ascii=False, sort_keys=True),
                ),
            )
            db.execute(
                """INSERT INTO grant_observation(source,source_id,record_type,grant_id,call_id,nif,
                amount_cents,granted_on,state,amount_kind) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (
                    src,
                    source_id,
                    "grant",
                    grant_id,
                    row["program"],
                    nif,
                    row["amount_cents"],
                    row["grant_date"],
                    row["state"],
                    row["amount_kind"],
                ),
            )
            added_awards += 1
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    return {
        "new_community_nifs": added_communities,
        "new_award_observations": added_awards,
        "already_integrated_observations": duplicates,
    }
