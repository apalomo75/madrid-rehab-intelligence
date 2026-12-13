"""Extract dwelling inspection obligations from the reviewed Rivas and Pozuelo notices."""

import argparse
import hashlib
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

from madrid_rehab.session66_madrid_grants import _write

RIVAS_URL = (
    "https://sede-electronica.rivasciudad.es/wp-content/uploads/sites/6/"
    "2018/10/Listados-ITE-2026-BOE.pdf"
)
RIVAS_OFFICIAL = "BOE-N-2025-a8fcebb10222158756f3d08f59ae8f546d0d35e5"
POZUELO_URL = "https://www.bocm.es/boletin/CM_Orden_BOCM/2023/12/04/BOCM-20231204-114.PDF"
TERMS = (
    "Extracción fiel de campos factuales de los inmuebles en acto administrativo público "
    "publicado en boletín oficial (art. 13 TRLPI); fuente y fecha atribuidas."
)
RIVAS_ROW = re.compile(
    r"^\s*(?P<address>[A-Z]{2,3}\s+.+?)\s+"
    r"(?P<rc>[A-Z0-9]{7}\s*[A-Z]{2}\d{4}[A-Z])\s*(?P<extent>\([^)]*\))?"
    r"\s*(?P<case>\d{4,5}/2025)\b"
)
POZUELO_ROW = re.compile(
    r"^\s*(?P<age_year>\d{4})\s+(?P<rc>[A-Z0-9]{14})\s+"
    r"(?P<address>[A-Z]{2}\s+.+?)\s+(?P<number>\d{4}[A-Z]?)\s+(?P<postal>28\d{3})\s*$"
)


def rivas(text):
    if RIVAS_OFFICIAL not in text or "año 2026" not in text:
        raise ValueError("No corresponde al padrón ITE 2026 de Rivas")
    age = None
    entries = []
    for page_number, page in enumerate(text.split("\f"), start=1):
        for line_number, line in enumerate(page.splitlines(), start=1):
            if match := re.search(r"habrán superado los (\d{2}) años", line):
                age = int(match[1])
            if not re.search(r"\b\d{4,5}/2025\b", line):
                continue
            match = RIVAS_ROW.search(line)
            if match is None or age not in {30, 40}:
                raise ValueError(f"Fila pendiente de revisión Rivas {page_number}:{line_number}")
            case = match["case"]
            rc = "".join(match["rc"].split())
            entries.append(
                {
                    "source": "rivas_ite_2026_boe",
                    "kind": "inspection",
                    "key": f"28123:ite:2026:{case}",
                    "locator": f"p. {page_number}, línea {line_number} del texto tabulado, exp. {case}",
                    "status": "obligacion_ite_publicada",
                    "municipality": "Rivas-Vaciamadrid",
                    "address": " ".join(match["address"].split()),
                    "date": "2025-12-16",
                    "case_id": case,
                    "name": "",
                    "nif": "",
                    "role": "",
                    "payload": {
                        "ine": "28123",
                        "obligation_year": 2026,
                        "obligation_type": "ITE",
                        "deadline": "2026-12-31",
                        "rc14_published": rc,
                        "published_reference_extent": match["extent"] or "",
                        "published_age_cohort": age,
                        "official_notice": RIVAS_OFFICIAL,
                    },
                }
            )
    return entries


def pozuelo(text):
    if "BOCM-20231204-114" not in text or "31 de diciembre de 2027" not in text:
        raise ValueError("No corresponde al padrón IEE 2027 de Pozuelo")
    entries = []
    for page_number, page in enumerate(text.split("\f"), start=1):
        for line_number, line in enumerate(page.splitlines(), start=1):
            if not re.search(r"^\s*\d{4}\s+[A-Z0-9]{14}\s+", line):
                continue
            match = POZUELO_ROW.search(line)
            if match is None:
                raise ValueError(f"Fila pendiente de revisión Pozuelo {page_number}:{line_number}")
            address = " ".join(match["address"].split()) + " " + match["number"]
            rc = match["rc"]
            entries.append(
                {
                    "source": "pozuelo_iee_2027_bocm",
                    "kind": "inspection",
                    "key": f"28115:iee:2027:{address}:{rc}",
                    "locator": f"p. {page_number}, línea {line_number} del texto tabulado",
                    "status": "obligacion_primer_iee_publicada",
                    "municipality": "Pozuelo de Alarcón",
                    "address": address,
                    "date": "2023-12-04",
                    "case_id": "BOCM-20231204-114",
                    "name": "",
                    "nif": "",
                    "role": "",
                    "payload": {
                        "ine": "28115",
                        "obligation_year": 2027,
                        "obligation_type": "IEE",
                        "deadline_published": "anterioridad al 31/12/2027",
                        "rc14_published": rc,
                        "postal_code": match["postal"],
                        "published_age_year": int(match["age_year"]),
                    },
                }
            )
    return entries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, required=True)
    parser.add_argument("--staging", type=Path, required=True)
    parser.add_argument("--date", required=True)
    args = parser.parse_args()
    sources = []
    records = []
    totals = Counter()
    for name, normalize, url in (
        ("rivas_2026.pdf", rivas, RIVAS_URL),
        ("pozuelo_iee_2027.pdf", pozuelo, POZUELO_URL),
    ):
        path = args.raw_dir / name
        text = subprocess.check_output(["pdftotext", "-layout", str(path), "-"], text=True)
        entries = normalize(text)
        metrics = {
            "examined": len(entries),
            "distinct_obligations": len({entry["key"] for entry in entries}),
        }
        records.extend(entries)
        totals.update(metrics)
        sources.append(
            {
                "id": entries[0]["source"],
                "url": url,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "path": str(path),
                "terms": TERMS,
                "municipality": entries[0]["municipality"],
                "examined": len(entries),
                "retrieved_at": args.date,
                "metrics": metrics,
            }
        )
    _write(args.staging / "inspection_bulletins_sources.jsonl", sources)
    _write(args.staging / "inspection_bulletins_records.jsonl", records)
    print(json.dumps(totals, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
