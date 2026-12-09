"""Checkpointed extraction of Madrid company leads from the official BORME API.

Only company names and minimal activity evidence are retained. The official
BOE license permits commercial and non-commercial reuse with attribution;
records remain private until the project separately reviews public release.
"""

from __future__ import annotations

import argparse
import csv
import json
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path
from typing import Any

BASE_API = "https://boe.es/datosabiertos/api/borme/sumario/{}"
TERMS = (
    "administracion de fincas",
    "administración de fincas",
    "administracion de comunidades de propietarios",
    "administración de comunidades de propietarios",
    "gestion de comunidades de propietarios",
    "gestión de comunidades de propietarios",
    "administracion de fincas rusticas",
    "administración de fincas rústicas",
)
LICENSE = (
    "BOE reuse conditions dated 2024-06-28: commercial/non-commercial reuse allowed; "
    "attribute 'Basado en datos de la Agencia Estatal Boletín Oficial del Estado', "
    "preserve update date and distinguish adapted content; private S64 record."
)


def _items(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _fetch(url: str, accept: str, timeout: float = 25.0) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "Accept": accept,
            "User-Agent": "Madrid-Rehab-Intelligence/1.0 (official data research)",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read()


def _madrid_section_a_url(payload: dict[str, Any]) -> tuple[str | None, str | None]:
    data = payload.get("data", {})
    summary = data.get("sumario", {}) if isinstance(data, dict) else {}
    for daily in _items(summary.get("diario")):
        for section in _items(daily.get("seccion")):
            title = str(section.get("titulo") or "").strip().casefold()
            code = str(section.get("codigo") or "").strip().upper()
            if code != "A" or title not in {"madrid", "madrid capital"}:
                continue
            for item in _items(section.get("item")):
                url = item.get("url_xml")
                if isinstance(url, dict):
                    url = url.get("texto")
                if url:
                    return str(url), str(item.get("identificador") or "")
    return None, None


def _entry_records(xml_bytes: bytes, doc_id: str, url: str, checked_on: str) -> list[dict[str, Any]]:
    root = ET.fromstring(xml_bytes)
    text_node = root.find("texto")
    if text_node is None:
        return []
    entries: list[tuple[str, list[str]]] = []
    current_name: str | None = None
    current_paragraphs: list[str] = []
    for node in list(text_node):
        text = " ".join("".join(node.itertext()).split())
        if node.attrib.get("class") == "articulo":
            if current_name:
                entries.append((current_name, current_paragraphs))
            current_name, current_paragraphs = text, []
        elif node.attrib.get("class") == "parrafo" and current_name:
            current_paragraphs.append(text)
    if current_name:
        entries.append((current_name, current_paragraphs))

    records: list[dict[str, Any]] = []
    for ordinal, (heading, paragraphs) in enumerate(entries, start=1):
        heading_folded = heading.casefold()
        body = " ".join(paragraphs)
        body_folded = body.casefold()
        matched = [term for term in TERMS if term in heading_folded or term in body_folded]
        if not matched:
            continue
        # A match only in the company's published name is retained as a lead;
        # an object/activity match is stronger but still not proof of current
        # service delivery. Never retain administrator/director personal names.
        evidence = "company_name_match" if any(term in heading_folded for term in matched) else "corporate_act_activity_match"
        records.append(
            {
                "record_id": f"{doc_id}:article:{ordinal}",
                "display_name": heading,
                "entity_type": "administrator",
                "evidence_level": "C",
                "source_name": "Official BOE BORME open API / section A Madrid",
                "source_url": url,
                "source_document_id": doc_id,
                "checked_on": checked_on,
                "published_date": checked_on,
                "activity_match_terms": matched,
                "activity_evidence_type": evidence,
                "municipality": "Madrid province (BORME section)" if evidence == "company_name_match" else None,
                "reuse_scope": LICENSE,
                "contact_status": "not sought in this structured BORME extraction",
                "limitation": "Registry act/name identifies a company lead; it does not prove current operations, community clients, or a present office beyond the provincial publication section.",
            }
        )
    return records


def harvest(start: date, end: date, output_dir: str | Path, delay: float = 0.15) -> dict[str, Any]:
    """Fetch one official daily summary at a time and checkpoint each date.

    Stop immediately on access restriction, throttling, server error, or malformed
    response; resumptions skip dates already checkpointed.
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True, mode=0o700)
    checkpoint_dir = out / "checkpoints"
    checkpoint_dir.mkdir(exist_ok=True, mode=0o700)
    status_path = out / "processed_dates.csv"
    records_path = out / "records.json"
    statuses: dict[str, dict[str, str]] = {}
    if status_path.exists():
        with status_path.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                statuses[row["date"]] = row
    records_by_id: dict[str, dict[str, Any]] = {}
    if records_path.exists():
        saved = json.loads(records_path.read_text(encoding="utf-8"))
        for row in saved.get("records", []):
            records_by_id[row["record_id"]] = row

    current = start
    requests_made = 0
    while current <= end:
        key = current.strftime("%Y%m%d")
        checkpoint = checkpoint_dir / f"{key}.json"
        if key in statuses and checkpoint.exists():
            current += timedelta(days=1)
            continue
        summary_url = BASE_API.format(key)
        try:
            raw = _fetch(summary_url, "application/json")
            requests_made += 1
            payload = json.loads(raw)
            code = str(payload.get("status", {}).get("code", ""))
            if code != "200":
                raise RuntimeError(f"Official BORME API returned status {code} for {key}")
            xml_url, doc_id = _madrid_section_a_url(payload)
            day_records: list[dict[str, Any]] = []
            if xml_url and doc_id:
                time.sleep(delay)
                xml_bytes = _fetch(xml_url, "application/xml")
                requests_made += 1
                day_records = _entry_records(xml_bytes, doc_id, xml_url, current.isoformat())
                for row in day_records:
                    records_by_id[row["record_id"]] = row
                section_status = "madrid_a_processed"
            else:
                section_status = "no_madrid_section_a"
            checkpoint.write_text(
                json.dumps(
                    {
                        "date": current.isoformat(),
                        "summary_url": summary_url,
                        "madrid_section_a_xml": xml_url,
                        "source_document_id": doc_id,
                        "candidate_records": len(day_records),
                        "status": section_status,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            statuses[key] = {
                "date": key,
                "status": section_status,
                "source_document_id": doc_id or "",
                "candidate_records": str(len(day_records)),
                "error": "",
            }
            records_path.write_text(
                json.dumps(
                    {"source": "BOE official BORME API", "records": list(records_by_id.values())},
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            with status_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=["date", "status", "source_document_id", "candidate_records", "error"])
                writer.writeheader()
                writer.writerows(statuses[k] for k in sorted(statuses))
            for path in (checkpoint, records_path, status_path):
                path.chmod(0o600)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                # Weekends and official holidays usually lack a daily BORME.
                statuses[key] = {"date": key, "status": "no_issue_404", "source_document_id": "", "candidate_records": "0", "error": ""}
                with status_path.open("w", encoding="utf-8", newline="") as handle:
                    writer = csv.DictWriter(handle, fieldnames=["date", "status", "source_document_id", "candidate_records", "error"])
                    writer.writeheader()
                    writer.writerows(statuses[k] for k in sorted(statuses))
                (checkpoint_dir / f"{key}.json").write_text(json.dumps({"date":current.isoformat(),"status":"no_issue_404","summary_url":summary_url}),encoding="utf-8")
                status_path.chmod(0o600); (checkpoint_dir / f"{key}.json").chmod(0o600)
            else:
                raise RuntimeError(f"BORME access stopped at {key}: HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ET.ParseError, RuntimeError) as exc:
            raise RuntimeError(f"BORME extraction stopped at {key}; checkpointed work is resumable: {exc}") from exc
        if delay:
            time.sleep(delay)
        current += timedelta(days=1)
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "dates_checkpointed": len(statuses),
        "madrid_company_act_documents": sum(v["status"] == "madrid_a_processed" for v in statuses.values()),
        "candidate_records": len(records_by_id),
        "requests_this_run": requests_made,
        "output_dir": str(out),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", required=True, help="YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="YYYY-MM-DD")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--delay", type=float, default=0.15)
    args = parser.parse_args()
    result = harvest(date.fromisoformat(args.start), date.fromisoformat(args.end), args.output_dir, args.delay)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
