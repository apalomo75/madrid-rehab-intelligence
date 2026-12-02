"""Bounded acquisition of publicable community awards from Madrid open data."""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
import unicodedata
from datetime import date
from pathlib import Path
from typing import Any

API = "https://datos.madrid.es/api/3/action/datastore_search"
RESOURCE = "300349-0-subvenciones-csv"
SOURCE_URL = "https://datos.madrid.es/dataset/300349-0-subvenciones"
LICENSE = "CC BY 4.0"
ROOT = Path(__file__).resolve().parents[2]
BASE_DB = ROOT / "data/private/session_56/master_session56_final_04.sqlite"
OUT = ROOT / "data/private/session_57/acquisition/funding/madrid_city_rehabilita"
REPORT = ROOT / "reports/session_57"


def _read_page(term: str, offset: int, limit: int, *, opener=urllib.request.urlopen) -> dict[str, Any]:
    query = urllib.parse.urlencode({
        "resource_id": RESOURCE, "limit": limit, "offset": offset, "q": term,
    })
    request = urllib.request.Request(
        f"{API}?{query}", headers={"User-Agent": "Madrid-Rehab-Intelligence/57 (public open-data query)"}
    )
    for attempt in range(3):
        try:
            with opener(request, timeout=45) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if not payload.get("success"):
                raise RuntimeError("Official datastore API returned success=false")
            return payload["result"]
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            if attempt == 2:
                raise
            time.sleep(2**attempt)
    raise RuntimeError("unreachable")


def normalize_record(row: dict[str, Any], *, source_url: str = SOURCE_URL) -> dict[str, Any] | None:
    """Keep only published residential rehabilitation awards to owner communities.

    The source marks rows not intended for publication. They are discarded before
    normalization, so beneficiary identity fields from those rows are never saved.
    """
    nature = str(row.get("naturaleza_juridica_title") or "").upper()
    searchable = " ".join(str(row.get(key) or "") for key in (
        "title", "linea_financiacion_title", "proyecto_subvencionado"
    )).upper()
    if str(row.get("publicable") or "").upper() != "SI":
        return None
    if "COMUNIDADES PROPIETARIOS" not in nature:
        return None
    if "REHABILITA" not in searchable:
        return None
    source_id = str(row.get("id_subvencion") or row.get("id") or "").strip()
    if not source_id:
        return None
    amount = _amount_cents(row.get("importe"))
    tax_id = str(row.get("adjudicatario_id") or "").strip().upper() or None
    project_text = row.get("proyecto_subvencionado")
    address_match = re.search(r"\bREHABILITA\s+20\d\d\s+(.+)$", str(project_text or ""), re.I)
    address_text = address_match.group(1).strip(" ,;") if address_match else None
    return {
        "record_id": f"madrid_open_grants:{source_id}",
        "source_id": source_id,
        "source_url": source_url,
        "checked_on": date.today().isoformat(),
        "source_updated_on": "2026-11-13",
        "license": LICENSE,
        "entity_type": "community_aid_observation",
        "admission_level": "A" if tax_id and tax_id.startswith("H") else "C",
        "administrative_status": "official_municipal_concession_record",
        "community_nif": tax_id,
        "community_name": row.get("adjudicatario_title"),
        "municipality": row.get("municipio_title") or "Madrid",
        "address_text": address_text,
        "program": row.get("title"),
        "funding_line": row.get("linea_financiacion_title"),
        "project_text": row.get("proyecto_subvencionado"),
        "amount_cents": amount,
        "award_date": row.get("fecha_adjudicacion"),
        "call_id": row.get("id_convocatoria"),
        "source_award_id": row.get("id"),
        "published_beneficiary": True,
        "fields_observed": [
            "beneficiary_id", "beneficiary_name", "municipality", "program",
            "project_text", "amount", "award_date", "call_id",
        ],
        "fields_missing": ["cadastral_parcel", "neighborhood", "payment_status", "work_completion"],
        "territorial_evidence": "municipal_concession_dataset_project_text; address is not geocoded",
        "reuse_restriction": "CC BY 4.0; retain attribution; only source rows flagged publicable=SI included",
        "raw": {
            "title": row.get("title"), "area_title": row.get("area_title"),
            "importe": row.get("importe"), "fecha_adjudicacion": row.get("fecha_adjudicacion"),
            "id_convocatoria": row.get("id_convocatoria"),
        },
    }


def _amount_cents(value: Any) -> int | None:
    if value is None or value == "":
        return None
    text = re.sub(r"[^0-9,.-]", "", str(value))
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        return round(float(text) * 100)
    except ValueError:
        return None


def _norm_address(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode("ascii").upper()
    text = re.sub(r"\b(?:CL\.?|C/|CALLE)\b", " ", text)
    return re.sub(r"[^A-Z0-9]+", " ", text).strip()


def _baseline_sets(db_path: Path) -> tuple[set[str], set[tuple[str, str, int | None]]]:
    db = sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True)
    nifs = {str(r[0]).upper() for r in db.execute("SELECT nif FROM community")}
    grants = {
        (str(nif or "").upper(), str(call_id or ""), amount)
        for nif, call_id, amount in db.execute(
            "SELECT DISTINCT nif,call_id,amount_cents FROM grant_observation "
            "WHERE record_type='grant' AND source LIKE 'bdns%'"
        )
    }
    db.close()
    return nifs, grants


def acquire(*, output_dir: Path = OUT, report_dir: Path = REPORT,
            base_db: Path = BASE_DB, term: str = "Rehabilita", limit: int = 100,
            request_pause: float = 0.35) -> dict[str, Any]:
    output_dir, report_dir, base_db = output_dir.resolve(), report_dir.resolve(), base_db.resolve()
    if output_dir.exists():
        raise FileExistsError(output_dir)
    if not base_db.is_file():
        raise FileNotFoundError(base_db)
    output_dir.mkdir(parents=True)
    all_records: list[dict[str, Any]] = []
    source_total: int | None = None
    offset = 0
    while source_total is None or offset < source_total:
        page = _read_page(term, offset, limit)
        source_total = int(page["total"])
        rows = page["records"]
        if not rows:
            break
        for row in rows:
            normalized = normalize_record(row)
            if normalized:
                all_records.append(normalized)
        offset += len(rows)
        if offset < source_total:
            time.sleep(request_pause)
    normalized_rows = len(all_records)
    by_id = {row["record_id"]: row for row in all_records}
    records = list(by_id.values())
    base_nifs, base_awards = _baseline_sets(base_db)
    valid_nif_rows = [r for r in records if r.get("community_nif", "").startswith("H")]
    new_nifs = {r["community_nif"] for r in valid_nif_rows} - base_nifs
    crosswalk_dupes = {
        r["record_id"] for r in valid_nif_rows
        if (r["community_nif"], str(r.get("call_id") or ""), r.get("amount_cents")) in base_awards
    }
    duplicate_source_award = normalized_rows - len(by_id)
    metrics = {
        "source": SOURCE_URL, "resource_id": RESOURCE, "license": LICENSE,
        "checked_on": date.today().isoformat(), "source_updated_on": "2026-11-13",
        "query": {"q": term, "page_limit": limit, "request_pause_seconds": request_pause},
        "raw_query_rows_observed": offset,
        "raw_total_reported_by_api": source_total,
        "normalized_rows_before_source_id_dedup": normalized_rows,
        "normalized_publicable_community_rehabilita_records": len(records),
        "distinct_source_award_ids": len(by_id), "duplicate_rows_in_query": duplicate_source_award,
        "records_with_H_nif": len(valid_nif_rows), "new_H_nifs_vs_S56": len(new_nifs),
        "distinct_H_nifs": len({r["community_nif"] for r in valid_nif_rows}),
        "concession_crosswalk_candidates_exact_nif_call_amount": len(crosswalk_dupes),
        "records_with_project_text": sum(bool(r.get("project_text")) for r in records),
        "records_with_amount": sum(r.get("amount_cents") is not None for r in records),
        "records_with_award_date": sum(bool(r.get("award_date")) for r in records),
        "warning": "Dataset records concessions; it does not prove payment or completed works. Project text is not a geocoded address. Crosswalk candidates remain separate until source IDs are reconciled.",
    }
    payload = {
        "schema_version": "session57_madrid_city_rehabilitation_award_v1",
        "records": records,
        "source": {"url": SOURCE_URL, "api": API, "resource_id": RESOURCE,
                   "license": LICENSE, "attribution": "Ayuntamiento de Madrid, Portal de Datos Abiertos; Subvenciones. Datos desde 2019; CC BY 4.0."},
    }
    for path, data in ((output_dir / "records.json", payload), (output_dir / "metrics.json", metrics)):
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        path.chmod(0o600)
    report_dir.mkdir(parents=True, exist_ok=True)
    report = report_dir / "madrid_rehabilita_acquisition.json"
    report.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report.chmod(0o600)
    return metrics


def repair_capture(*, source_dir: Path, output_dir: Path, report_dir: Path = REPORT,
                   base_db: Path = BASE_DB) -> dict[str, Any]:
    """Recalculate amount fields from an existing filtered capture, without refetching."""
    source_dir, output_dir, report_dir, base_db = (
        source_dir.resolve(), output_dir.resolve(), report_dir.resolve(), base_db.resolve()
    )
    if output_dir.exists():
        raise FileExistsError(output_dir)
    old = json.loads((source_dir / "records.json").read_text(encoding="utf-8"))
    old_metrics = json.loads((source_dir / "metrics.json").read_text(encoding="utf-8"))
    records = old["records"]
    for row in records:
        row["amount_cents"] = _amount_cents((row.get("raw") or {}).get("importe"))
    base_nifs, base_awards = _baseline_sets(base_db)
    h_records = [r for r in records if str(r.get("community_nif") or "").upper().startswith("H")]
    new_h_nifs = {r["community_nif"] for r in h_records} - base_nifs
    base_db_conn = sqlite3.connect(f"file:{base_db}?mode=ro", uri=True)
    grant_rows = base_db_conn.execute(
        "SELECT nif,amount_cents,granted_on,call_id,source_id,grant_id FROM grant_observation "
        "WHERE record_type='grant' AND source LIKE 'bdns%'"
    ).fetchall()
    base_db_conn.close()
    by_nif_amount_date: dict[tuple[str, int | None, str | None], list[tuple[Any, ...]]] = {}
    by_nif_amount: dict[tuple[str, int | None], list[tuple[Any, ...]]] = {}
    for grant in grant_rows:
        nif = str(grant[0] or "").upper()
        by_nif_amount_date.setdefault((nif, grant[1], grant[2]), []).append(grant)
        by_nif_amount.setdefault((nif, grant[1]), []).append(grant)
    address_db = sqlite3.connect(f"file:{base_db.resolve()}?mode=ro", uri=True)
    documented_addresses = address_db.execute(
        "SELECT r.from_id,p.id,p.label FROM relation r JOIN property p ON p.id=r.to_id "
        "WHERE r.type='community_property' AND r.quality='documented_address'"
    ).fetchall()
    address_db.close()
    addresses_by_nif: dict[str, dict[str, str]] = {}
    for nif, property_id, label in documented_addresses:
        addresses_by_nif.setdefault(str(nif).upper(), {})[_norm_address(label)] = property_id
    exact_ids: dict[str, str] = {}
    exact_candidates = ambiguous_candidates = amount_candidates = call_amount_candidates = 0
    address_link_candidates = 0
    for row in h_records:
        nif, amount, award_date = row["community_nif"].upper(), row.get("amount_cents"), row.get("award_date")
        source_award_id = str(row.get("source_award_id") or "")
        address_match = re.search(
            r"\bREHABILITA\s+20\d\d\s+(.+)$", str(row.get("project_text") or ""), re.I
        )
        row["address_text"] = address_match.group(1).strip(" ,;") if address_match else row.get("address_text")
        id_matches = [g for g in grant_rows if source_award_id and source_award_id in {str(g[4] or ""), str(g[5] or "").removeprefix("bdns:")}]
        if len(id_matches) == 1:
            exact_ids[row["record_id"]] = str(id_matches[0][5])
        elif len(id_matches) > 1:
            ambiguous_candidates += 1
        candidate = by_nif_amount_date.get((nif, amount, award_date), [])
        if len(candidate) == 1:
            exact_candidates += 1
        elif len(candidate) > 1:
            ambiguous_candidates += 1
        if by_nif_amount.get((nif, amount)):
            amount_candidates += 1
        if (nif, str(row.get("call_id") or ""), amount) in base_awards:
            call_amount_candidates += 1
        if len(candidate) == 1:
            row["possible_bdns_crosswalk"] = {
                "grant_id_candidate": candidate[0][5],
                "match_basis": "same H-NIF + exact amount + exact award date; candidate only",
                "confirmed": False,
            }
        if len(candidate) > 1:
            row["possible_bdns_crosswalk"] = {
                "grant_ids_candidates": [g[5] for g in candidate],
                "match_basis": "same H-NIF + exact amount + exact award date; ambiguous",
                "confirmed": False,
            }
        address_text = _norm_address(row.get("address_text"))
        property_id = addresses_by_nif.get(nif, {}).get(address_text) if address_text else None
        if property_id:
            address_link_candidates += 1
            row["possible_address_link"] = {
                "property_id_candidate": property_id,
                "match_basis": "same H-NIF + exact normalized address text; candidate only",
                "confirmed": False,
            }
    address_regex = re.compile(r"\b(?:CL\.?|C/|CALLE|AV\.?|AVDA\.?|PZA\.?|PLAZA|PASEO|Pº|TRAVES[IÍ]A|CAMINO)\b", re.I)
    address_rows = [r for r in records if address_regex.search(str(r.get("project_text") or ""))]
    metrics = {
        **old_metrics,
        "amount_normalization_version": "decimal-dot-or-comma-v2",
        "records_with_amount": sum(r.get("amount_cents") is not None for r in records),
        "records_with_address_like_project_text": len(address_rows),
        "records_with_H_nif": len(h_records),
        "distinct_H_nifs": len({r["community_nif"] for r in h_records}),
        "new_H_nifs_vs_S56": len(new_h_nifs),
        "H_nif_call_amount_exact_crosswalk_candidates": call_amount_candidates,
        "H_nif_amount_date_unique_crosswalk_candidates": exact_candidates,
        "H_nif_amount_date_ambiguous_candidates": ambiguous_candidates,
        "H_nif_amount_candidates_without_date_confirmation": amount_candidates,
        "source_award_id_exact_bdns_links": len(exact_ids),
        "H_nif_exact_address_crosswalk_candidates": address_link_candidates,
        "quality_note": "All records are CC BY source rows marked publicable=SI and legal community beneficiaries. Matching coincidences remain candidates, not links, until one-to-one call/source identifiers are reconciled.",
    }
    output_dir.mkdir(parents=True)
    payload = {**old, "records": records, "normalization_version": "decimal-dot-or-comma-v2"}
    for path, data in ((output_dir / "records.json", payload), (output_dir / "metrics.json", metrics)):
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        path.chmod(0o600)
    report_dir.mkdir(parents=True, exist_ok=True)
    report = report_dir / "madrid_rehabilita_acquisition.json"
    report.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report.chmod(0o600)
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUT)
    parser.add_argument("--report-dir", type=Path, default=REPORT)
    parser.add_argument("--base-db", type=Path, default=BASE_DB)
    parser.add_argument("--term", default="Rehabilita")
    args = parser.parse_args()
    print(json.dumps(acquire(output_dir=args.output_dir, report_dir=args.report_dir,
                             base_db=args.base_db, term=args.term), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
