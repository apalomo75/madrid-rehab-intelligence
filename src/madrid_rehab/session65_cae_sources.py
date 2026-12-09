"""Preserve corporate role evidence from MITECO's published CAE register."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

from madrid_rehab.session64_borme_acquisition import _fetch
from madrid_rehab.session65_sources import FIELDS

REGISTER = "https://www.miteco.gob.es/es/energia/eficiencia/cae/agentes.html"
LICENSE = "MITECO; https://www.miteco.gob.es/es/atencion-al-ciudadano/aviso-legal.html"
CORPORATE = re.compile(r"[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J]")
MADRID = re.compile(r"\b28\d{3}\b.*\bMadrid\b", re.I)


class DelegateList(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_section = False
        self.current: dict = {}
        self.cards: list[dict] = []
        self.reading: str | None = None
        self.published = ""

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        identifier = values.get("id", "")
        if identifier == "sujetos-delegados":
            self.in_section = True
        if not self.in_section:
            return
        if values.get("data-cmp-hook-accordion") == "item":
            self.current = {"anchor": identifier, "title": "", "paragraphs": []}
            self.cards.append(self.current)
        if values.get("class") == "cmp-accordion__title":
            self.reading = "span"
        if tag == "p":
            self.reading = "p"
            if self.current:
                self.current["paragraphs"].append("")

    def handle_data(self, data):
        if self.reading == "span" and self.current:
            self.current["title"] += data
        elif self.reading == "p":
            if self.current:
                self.current["paragraphs"][-1] += data
            elif "actualización del listado:" in data:
                self.published = data.split(":", 1)[1].strip()

    def handle_endtag(self, tag):
        if self.reading == tag:
            self.reading = None


def parse(raw: bytes) -> tuple[list[dict], dict]:
    parsed = DelegateList()
    parsed.feed(raw.decode("utf-8"))
    published = datetime.strptime(parsed.published, "%d/%m/%Y").date().isoformat()
    fingerprint = hashlib.sha256(raw).hexdigest()
    stats = {"cards_with_corporate_registration": 0, "cards_with_madrid_address": 0}
    records = []
    for card in parsed.cards:
        fields = {}
        for paragraph in card["paragraphs"]:
            label, _, value = paragraph.partition(":")
            fields[label.strip()] = " ".join(value.split())
        nif = fields.get("NIF", "")
        accreditation = fields.get("Código de identificación", "")
        name = " ".join(card["title"].split())
        address = fields.get("Dirección", "")
        if not name or not CORPORATE.fullmatch(nif) or accreditation != f"SD-{nif}":
            continue
        stats["cards_with_corporate_registration"] += 1
        if not MADRID.search(address):
            continue
        stats["cards_with_madrid_address"] += 1
        records.append(
            {
                "id_evidencia": f"MITECO-CAE:{published}:{accreditation}",
                "entidad": name,
                "nif_corporativo": nif,
                "rol": "sujeto_delegado_cae",
                "nivel_evidencia": "A_publicacion_oficial",
                "carril": "direccion_corporativa_en_registro_publico",
                "ubicacion_o_ambito_literal": address,
                "fecha_evidencia": published,
                "estado_fuente": "acreditacion_cae_en_listado",
                "especialidad": "Sujeto delegado CAE",
                "expediente_o_registro": accreditation,
                "localizador_fuente": card["anchor"],
                "fuente_url": REGISTER + "#" + card["anchor"],
                "detalle": "Dirección publicada del sujeto delegado. La acreditación no demuestra obra ni cobertura municipal.",
                "archivo_origen": "Agentes del Sistema de CAE",
                "familia_fuente": "MITECO CAE",
                "sha256_documento": fingerprint,
                "licencia_reutilizacion": LICENSE,
            }
        )
    if not stats["cards_with_corporate_registration"]:
        raise ValueError("No corporate delegate records found in the published register")
    return records, {
        **stats,
        "source_url": REGISTER,
        "published": published,
        "sha256": fingerprint,
        "productive_records": len(records),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    records, stats = parse(_fetch(REGISTER, "text/html"))
    normalized = args.output / "normalized"
    normalized.mkdir(exist_ok=True, parents=True, mode=0o700)
    path = normalized / "MITECO_CAE_Evidencias_barrido_masivo.csv"
    with path.open("x", encoding="utf-8", newline="") as file:
        path.chmod(0o600)
        writer = csv.DictWriter(file, (*FIELDS, "ubicacion_o_ambito_literal"), delimiter=";")
        writer.writeheader()
        writer.writerows(records)
    log = args.output / "cae_productivity.json"
    with log.open("x", encoding="utf-8") as file:
        log.chmod(0o600)
        json.dump(stats, file, ensure_ascii=False, indent=2)
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()
