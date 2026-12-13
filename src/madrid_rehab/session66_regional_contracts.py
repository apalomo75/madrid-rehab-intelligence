"""Read selected public housing procurement records from preserved portal pages."""

import argparse
import re
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path

from madrid_rehab.bdns import normalize_nif
from madrid_rehab.session65_contract_sources import fold
from madrid_rehab.session66_municipal import source, stable, write_staging
from madrid_rehab.session66_placsp import REGIONAL_TERMS

ROOT = "https://contratos-publicos.comunidad.madrid/contrato-publico/"
FIELDS = {
    "numero-expediente",
    "estado-licitacion",
    "tipo-resolucion",
    "objeto-contrato",
    "tipo-publicacion",
    "resultado-lote",
    "nombre-adjudicatario",
    "nif-adjudicatario",
    "fecha-pg",
    "lote-pg",
    "numero-lote",
}


class PortalFields(HTMLParser):
    """Keep labeled field values and their enclosing publication result."""

    def __init__(self):
        super().__init__()
        self.values = defaultdict(dict)
        self.stack = []
        self.active_items = []
        self.result_count = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "time" and self.active_items:
            self.active_items[-1][3] = attrs.get("datetime", "")[:10]
        if tag != "div":
            return
        classes = attrs.get("class", "").split()
        group, field = self.stack[-1][:2] if self.stack else (0, "")
        if "paragraph--type--pcon-adjudicacion" in classes:
            self.result_count += 1
            group = self.result_count
        for item in classes:
            if item.startswith("field--name-field-pcon-"):
                field = item.removeprefix("field--name-field-pcon-")
                break
        capture = "field__item" in classes and field in FIELDS
        self.stack.append((group, field, capture))
        if capture:
            self.active_items.append([group, field, [], ""])

    def handle_data(self, data):
        if self.active_items:
            self.active_items[-1][2].append(data)

    def handle_endtag(self, tag):
        if tag != "div" or not self.stack:
            return
        _, _, capture = self.stack.pop()
        if capture:
            group, field, words, date = self.active_items.pop()
            self.values[group][field] = date or " ".join(" ".join(words).split())


def normalize_reference(reference):
    return reference.translate(str.maketrans("‐‑–—", "----"))


def extract(path):
    html = path.read_text(encoding="utf-8")
    page = PortalFields()
    page.feed(html)
    fields = page.values[0]
    case_raw = fields.get("numero-expediente", "")
    detail = fields.get("objeto-contrato", "")
    update_match = re.search(r"Fecha y hora de la última actualización:\s*([^<]+)", html)
    update = update_match[1].strip() if update_match else ""
    src = source(
        path,
        {"name": path.stem, "url": ROOT + path.stem},
        page.result_count or 1,
        family="contract",
        publisher_update=update,
    )
    src["terms"] = REGIONAL_TERMS
    src["municipality"] = "Comunidad de Madrid"
    if not case_raw or not detail:
        raise ValueError(f"Missing dossier fields in {path.name}")
    case = normalize_reference(case_raw)
    page_status = fields.get("estado-licitacion", "")
    records = []
    for group, result in sorted(page.values.items()):
        status = (
            result.get("resultado-lote", "")
            if group
            else (fields.get("tipo-resolucion") or page_status)
        )
        if page.result_count and not group:
            continue
        if not status:
            continue
        nif = normalize_nif(result.get("nif-adjudicatario", "")) or ""
        name = result.get("nombre-adjudicatario", "") if nif else ""
        day = result.get("fecha-pg", "") if group else ""
        lot = result.get("lote-pg") or result.get("numero-lote", "")
        reference = f"Expediente {case_raw}" + (f", resultado publicado {group}" if group else "")
        records.append(
            {
                "source": src["id"],
                "kind": "contract",
                "key": stable("PCPCM AVS", case, fold(status), nif, day, lot or group),
                "locator": reference,
                "status": "pcpcm_" + fold(status).lower().replace(" ", "_"),
                "municipality": "Comunidad de Madrid",
                "case_id": case,
                "date": day,
                "name": name,
                "nif": nif,
                "role": "",
                "payload": {
                    "published_detail": detail,
                    "published_status": status,
                    "published_reference": case_raw,
                    "publisher_update": update,
                    "published_lot": lot,
                    "publication_type": fields.get("tipo-publicacion", ""),
                    "party_role": "adjudicatario" if name else "",
                    "contracting_organization": "Agencia de Vivienda Social de la Comunidad de Madrid",
                    "scope": "public_housing_procurement",
                },
            }
        )
    return src, records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("data/private/session_66"))
    args = parser.parse_args()
    sources = []
    records = []
    for path in sorted((args.root / "regional_contracts_raw").glob("*.html")):
        src, rows = extract(path)
        sources.append(src)
        records.extend(rows)
    write_staging(args.root / "staging", "regional_contracts", sources, records)


if __name__ == "__main__":
    main()
