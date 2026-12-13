"""Normalize Alcobendas ITE and IEE administrative notices published in BOCM."""

import argparse
import hashlib
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

from madrid_rehab.session66_madrid_grants import _write

ROOT = "https://www.bocm.es/boletin/CM_Orden_BOCM/"
TERMS = (
    "Ayuntamiento de Alcobendas, actos administrativos publicados en BOCM. "
    "Art. 13 TRLPI. Extracción fiel de campos factuales de los inmuebles, con atribución y fecha."
)
NOTICES = {
    "20210120-35": (2021, ("12992", "12993"), "BOCM-20210120-35.PDF"),
    "20221219-78": (2023, ("18625", "18626"), "BOCM-20221219-78.PDF"),
    "20231130-43": (2024, ("16267", "16270"), "BOCM-20231130-43.PDF"),
    "20241129-53": (2025, ("15691", "15692"), "BOCM-20241129-53.PDF"),
    "20251202-52": (2026, ("16493", "16492"), "BOCM-20251202-52.PDF"),
    "20261109-18": (2027, ("2026-15142", "2026-15143"), "alcobendas_2027.pdf"),
}
ROW = re.compile(
    r"^\s*(?:(?P<ordinal>\d{1,3})\s+)?(?P<reference>[A-Z0-9]{14}(?:[A-Z0-9]{6})?)\s+"
    r"(?P<address>\S.*?)\s{2,}(?P<year>\d{4,5})\s*$"
)
REFERENCE_START = re.compile(r"^\s*(?:\d{1,3}\s+)?[A-Z0-9]{14}(?:[A-Z0-9]{6})?\s+[A-Z]{2}")


def normalize_text(document_id, text):
    year, decrees, _ = NOTICES[document_id]
    source = f"alcobendas_padron:{document_id}"
    document_date = f"{document_id[:4]}-{document_id[4:6]}-{document_id[6:8]}"
    if "ALCOBENDAS" not in text or str(year) not in text or not all(c in text for c in decrees):
        raise ValueError(f"No se reconoce el edicto {document_id}")
    current = ""
    stats = Counter()
    entries = []
    for page_number, page in enumerate(text.split("\f"), start=1):
        for line_number, line in enumerate(page.splitlines(), start=1):
            heading = line.strip()
            if heading.startswith("INFORME DE EVALUACIÓN"):
                current = "IEE"
            elif heading.startswith(("INFORME DE INSPECCIÓN", "INSPECCIÓN TÉCNICA DE EDIF")):
                current = "ITE"
            if not REFERENCE_START.search(line):
                continue
            match = ROW.fullmatch(line)
            if not (match and current):
                raise ValueError(
                    f"Fila pendiente de revisión {document_id}, {page_number}:{line_number}"
                )
            rc = match["reference"]
            address = " ".join(match["address"].split())
            construction = int(match["year"])
            if not 1800 <= construction <= year:
                stats["invalid_construction_year"] += 1
                construction = None
            if len(rc) == 20:
                stats["published_rc20"] += 1
            payload = {
                "ine": "28006",
                "obligation_year": year,
                "obligation_type": current,
                "deadline": f"{year}-12-31",
                "published_construction_year_text": match["year"],
                "construction_year": construction,
                "rc14_published": rc if len(rc) == 14 else "",
                "rc20_published": rc if len(rc) == 20 else "",
                "published_ordinal": match["ordinal"] or "",
                "decrees": decrees,
                "date_scope": "fecha publicacion BOCM",
            }
            if year == 2027:
                payload["published_decree_date_inconsistency"] = (
                    "El texto declara 23/11/2026 y el número BOCM está fechado el 09/11/2026. "
                    "El pie del acto indica 27/10/2026. No se asigna fecha normalizada al decreto."
                )
            entries.append(
                {
                    "source": source,
                    "kind": "inspection",
                    "key": f"28006:{year}:{current}:{address}:{rc}",
                    "locator": f"p. {page_number}, línea {line_number} del texto tabulado",
                    "status": f"obligacion_{current.lower()}_publicada",
                    "municipality": "Alcobendas",
                    "address": address,
                    "date": document_date,
                    "case_id": f"BOCM-{document_id}",
                    "name": "",
                    "nif": "",
                    "role": "",
                    "payload": payload,
                }
            )
            stats[current] += 1
    stats["published_rows"] = len(entries)
    stats["distinct_obligations"] = len({entry["key"] for entry in entries})
    if not (stats["IEE"] and stats["ITE"]):
        raise ValueError(f"Falta uno de los anexos de {document_id}")
    return entries, dict(stats)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, required=True)
    parser.add_argument("--staging", type=Path, required=True)
    parser.add_argument("--date", required=True)
    args = parser.parse_args()
    sources = []
    records = []
    totals = Counter()
    for doc, (_, _, name) in NOTICES.items():
        path = args.raw_dir / name
        text = subprocess.check_output(["pdftotext", "-layout", str(path), "-"], text=True)
        entries, stats = normalize_text(doc, text)
        records.extend(entries)
        totals.update(stats)
        url = f"{ROOT}{doc[:4]}/{doc[4:6]}/{doc[6:8]}/BOCM-{doc}.PDF"
        sources.append(
            {
                "id": entries[0]["source"],
                "url": url,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "path": str(path),
                "terms": TERMS,
                "municipality": "Alcobendas",
                "examined": len(entries),
                "retrieved_at": args.date,
                "metrics": stats,
            }
        )
    _write(args.staging / "inspection_alcobendas_sources.jsonl", sources)
    _write(args.staging / "inspection_alcobendas_records.jsonl", records)
    print(json.dumps(totals, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
