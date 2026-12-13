"""Normalize Colmenar Viejo's 2027 public ITE/IEE joint obligation register."""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

from madrid_rehab.session66_madrid_grants import _write

ROOT = "https://carpeta.colmenarviejo.es/eAdmin/"
CATALOG = ROOT + "Tablon.do?action=verAnuncio&id=DC9239F93554DD4D"
URL = ROOT + "ValidarDocumento.do?id_Documento=5zIQzhm/klE=&tipo=doc&mode=ori"
TERMS = (
    "Ayuntamiento de Colmenar Viejo, tablón edicto 4806373, publicado el 25/11/2026. "
    "Reutilización con atribución, fecha y fidelidad conforme a "
    "https://carpeta.colmenarviejo.es/eAdmin/InfoSede.do?pagina=avisoLegal."
)
SOURCE = "colmenar_viejo_ite_iee_padron_2027"
RC14 = r"\d{7}[A-Z]{2}\d{4}[A-Z]"
ENTRY = re.compile(rf"(?m)^(CL|AV|CJ|PS|PZ|TR)\s+([^\f]*?)\s+(\d{{1,4}}(?: ?[A-Z])?)\s+({RC14})$")


def normalize_text(text):
    if not all(token in text for token in ("18943/2026", "3057/2026", "AÑO 2027", "Anexo I")):
        raise ValueError("El texto no corresponde al edicto revisado")
    records = []
    for page_number, page in enumerate(text.split("\f"), start=1):
        for row_number, (way_type, street, door, reference) in enumerate(ENTRY.findall(page), 1):
            address = f"{way_type} {' '.join(street.split())} {door}"
            records.append(
                {
                    "source": SOURCE,
                    "kind": "inspection",
                    "key": f"28045:2027:ite_iee:{address}:{reference}",
                    "locator": f"p. {page_number}, fila {row_number} de anexo I",
                    "status": "obligacion_padron_ite_o_iee",
                    "municipality": "Colmenar Viejo",
                    "address": address,
                    "date": "2026-11-17",
                    "case_id": "18943/2026",
                    "name": "",
                    "nif": "",
                    "role": "",
                    "payload": {
                        "ine": "28045",
                        "rc14_published": reference,
                        "obligation_year": 2027,
                        "decree": "3057/2026",
                        "publication_date": "2026-11-25",
                        "qualification": "Padrón conjunto de obligación ITE o IEE; la fila no indica cuál.",
                    },
                }
            )
    if len(records) != len(re.findall(rf"(?m)\b{RC14}$", text)):
        raise ValueError("No se pudieron leer todas las filas con RC14")
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--staging", type=Path, required=True)
    parser.add_argument("--date", required=True)
    args = parser.parse_args()
    text = subprocess.check_output(["pdftotext", "-raw", str(args.pdf), "-"], text=True)
    records = normalize_text(text)
    metrics = {
        "published_rows": len(records),
        "distinct_address_rc14": len({r["key"] for r in records}),
        "distinct_referenced_rc14": len({r["payload"]["rc14_published"] for r in records}),
        "distinct_published_address": len({r["address"] for r in records}),
    }
    sources = [
        {
            "id": SOURCE,
            "url": URL,
            "sha256": hashlib.sha256(args.pdf.read_bytes()).hexdigest(),
            "path": str(args.pdf),
            "terms": TERMS,
            "municipality": "Colmenar Viejo",
            "examined": len(records),
            "retrieved_at": args.date,
            "catalog": CATALOG,
            "metrics": metrics,
        }
    ]
    _write(args.staging / "inspection_colmenar_sources.jsonl", sources)
    _write(args.staging / "inspection_colmenar_records.jsonl", records)
    print(json.dumps(metrics, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
