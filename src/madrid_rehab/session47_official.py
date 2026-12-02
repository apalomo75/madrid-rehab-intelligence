"""Offline normalization of reviewed official accessibility and city grant publications."""

import argparse
import csv
import hashlib
import json
import re
import subprocess
import unicodedata
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree

from madrid_rehab.bdns import normalize_nif
from madrid_rehab.territorial_summary import BOUNDARIES, checked_read

ROOT = Path("data/private/session_47/official")
CITY_URL = (
    "https://datos.madrid.es/dataset/300349-0-subvenciones/resource/"
    "300349-0-subvenciones-csv/download/300349-0-subvenciones_38_20261113_212917.csv"
)
CITY_CALLS = frozenset(
    {"510407", "518280", "555437", "566922", "622407", "634401", "717872", "735738", "787053"}
)
MEDIA = "https://sede.comunidad.madrid/medias/"
BOCM = "https://www.bocm.es/boletin/CM_Orden_BOCM/"
PROTECTED_URL = (
    "https://datos.comunidad.madrid/catalogo/dataset/2e6a45fb-59f6-489b-848f-224f28d5ed92/"
    "resource/f2d99b17-6ab3-4354-a25f-fdcc5564d7c5/download/"
    "extraccionesrehabilitacion-protegida-de-los-planes-estatales-y-autonomicos.-solicitudes-y-aproba.csv"
)
CASE = re.compile(r"10-ACV[123]-\d+\.\d/20\d{2}")
DATE = re.compile(r"\d{2}/\d{2}/\d{4}")
SPANISH_MONEY = re.compile(r"(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d{1,2})?")

# PDF coordinates in points, from each fixed published form.
ANNEXES = {
    2022: (
        "654742",
        "2023-10-19",
        BOCM + "2023/11/03/BOCM-20231103-43.PDF",
        MEDIA + "3428listadobeneficiariosdefinitivopdf/download",
        (157, 205, 275, 295, 340, 403, 450, 490),
    ),
    2023: (
        "CAM-ACCESS-2023",
        "2024-12-16",
        BOCM + "2024/12/23/BOCM-20241223-23.PDF",
        MEDIA + "peacc2023beneficiarios-definitivoa10122024pdf/download",
        (327, 380, 450, 495, 540, 607, 652, 705),
    ),
    2025: (
        "833394",
        "2025-12-16",
        BOCM + "2026/01/02/BOCM-20260102-28.PDF",
        MEDIA + "beneficiariosid20256418591pdf/download",
        (131, 175, 295, 329, 360, 443, 495, 529),
    ),
}


def locality_key(value):
    if "," in value:
        noun, article = value.rsplit(",", 1)
        if article.strip().casefold() in {"el", "la", "los", "las"}:
            value = f"{article.strip()} {noun}"
    ascii_value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", ascii_value.casefold()).split())


def municipalities():
    frame = checked_read(
        BOUNDARIES, "municipality_boundaries.parquet", ["municipality_code", "name"], {}
    )
    by_name = {}
    for entry in frame.itertuples(index=False):
        name = entry.name
        key = locality_key(name)
        if key in by_name:
            raise ValueError("Ambiguous official locality spelling")
        by_name[key] = entry.municipality_code
    return by_name


def _words(page):
    return [
        (float(node.attrib["xMin"]), float(node.attrib["yMin"]), node.text or "")
        for node in page.findall(".//{*}word")
    ]


def _column(words, start, end):
    selected = [(x, y, value) for x, y, value in words if start <= x < end]
    return " ".join(value for _, _, value in sorted(selected, key=lambda a: (round(a[1]), a[0])))


def _rows(page):
    words = _words(page)
    cases = sorted((y, value) for _, y, value in words if CASE.fullmatch(value))
    for index, (y, case) in enumerate(cases):
        left = (cases[index - 1][0] + y) / 2 if index else y - 7
        right = (cases[index + 1][0] + y) / 2 if index + 1 < len(cases) else y + 9
        yield case, [word for word in words if left <= word[1] < right]


def _community(row, name=None):
    keep = (
        "source",
        "source_id",
        "nif",
        "address",
        "postal_code",
        "municipality_code",
        "source_url",
        "checked_on",
        "locality",
    )
    return {
        **{key: row.get(key) for key in keep},
        "id": row["nif"],
        "name": name,
        "quality": "official_h_entity",
        "reuse": row["reuse"],
    }


def normalize_annex(path, year, checked_on, locality_codes):
    call, granted_on, order, url, columns = ANNEXES[year]
    way, street, door, postal, locality, score, document_date, award = columns
    result = subprocess.run(
        ["pdftotext", "-bbox-layout", str(path), "-"], check=True, capture_output=True
    )
    document = ElementTree.fromstring(result.stdout)
    grants, communities = [], []
    counts = Counter()
    seen = set()
    for page_number, page in enumerate(document.findall(".//{*}page"), 1):
        for case, words in _rows(page):
            counts["raw"] += 1
            if case in seen:
                raise ValueError(f"Duplicate accessibility source case in {year}")
            seen.add(case)
            amounts = [
                token
                for token in _column(words, award, float("inf")).split()
                if SPANISH_MONEY.fullmatch(token)
            ]
            dates = [
                token
                for token in _column(words, document_date, award).split()
                if DATE.fullmatch(token)
            ]
            if len(amounts) != 1 or len(dates) != 1:
                counts["unreconciled_award_cells"] += 1
                continue
            geo_name = _column(words, locality, score)
            municipality = locality_codes.get(locality_key(geo_name))
            zip_matches = re.findall(r"\b28\d{3}\b", _column(words, postal, locality))
            street_type = _column(words, way, street)
            street_name = _column(words, street, door)
            door_number = _column(words, door, postal)
            address = (
                f"{street_type} {street_name} {door_number}"
                if street_type and street_name and re.search(r"\d", door_number)
                else None
            )
            identifiers = (
                re.findall(r"\bH\d{8}\b", _column(words, 260, way)) if year == 2023 else []
            )
            nif = normalize_nif(identifiers[0]) if len(identifiers) == 1 else None
            if identifiers and nif is None:
                counts["invalid_h_nif"] += 1
            row = {
                "source": f"cam_access_{year}",
                "source_id": case,
                "call_id": call,
                "nif": nif,
                "amount_cents": int(Decimal(amounts[0].replace(".", "").replace(",", ".")) * 100),
                "granted_on": granted_on,
                "state": "granted",
                "amount_kind": "grant_award",
                "address": address,
                "postal_code": zip_matches[0] if len(zip_matches) == 1 else None,
                "locality": geo_name or None,
                "municipality_code": municipality,
                "source_url": url,
                "checked_on": checked_on,
                "page": page_number,
                "order_url": order,
                "quality": "official_award",
                "reuse": "private_analysis",
            }
            if year == 2023:
                row["candidate_bdns_calls"] = ["722886", "722972"]
            grants.append(row)
            if nif:
                communities.append(_community(row))
            counts["grants"] += 1
            counts["with_municipality"] += bool(municipality)
            counts["with_address"] += bool(address)
    if not grants:
        raise ValueError(f"No valid official award rows in {year}")
    counts["communities"] = len({row["nif"] for row in communities})
    counts["municipalities"] = len({g["municipality_code"] for g in grants} - {None})
    return communities, grants, dict(counts)


def normalize_city(path, checked_on):
    counts = Counter()
    grants, communities = [], []
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for record in csv.DictReader(stream, delimiter=";"):
            counts["raw"] += 1
            call = record["id_convocatoria"]
            if call not in CITY_CALLS or record["linea_financiacion_id"] != "08":
                continue
            counts["selected_calls"] += 1
            if record["publicable"] != "SI":
                counts["not_publicable"] += 1
                continue
            if "comunidades propietarios" not in record["naturaleza_juridica_title"].casefold():
                counts["other_recipient_type"] += 1
                continue
            source_id = record["id"]
            if not source_id.isdecimal() or source_id in seen:
                raise ValueError("Invalid or repeated municipal publication row identifier")
            seen.add(source_id)
            raw = record["adjudicatario_id"].strip()
            nif = normalize_nif(raw) if raw.startswith("H") else None
            if raw.startswith("H") and not nif:
                counts["invalid_h_nif"] += 1
            amount = Decimal(record["importe"])
            if amount < 0:
                counts["negative_amount"] += 1
                continue
            row = {
                "source": "madrid_open_grants",
                "source_id": source_id,
                "call_id": call,
                "nif": nif,
                "amount_cents": int(amount * 100),
                "granted_on": date.fromisoformat(record["fecha_adjudicacion"]).isoformat(),
                "state": "granted",
                "amount_kind": "grant_award",
                "address": None,
                "municipality_code": None,
                "source_url": CITY_URL,
                "checked_on": checked_on,
                "local_subsidy_id": record["id_subvencion"],
                "publisher_municipality_code": "28079",
                "quality": "municipal_award_observation",
                "reuse": "CC-BY-4.0; private_analysis",
            }
            grants.append(row)
            if nif:
                name = record["adjudicatario_title"].strip()
                communities.append(_community(row, name or None))
    counts["grants"] = len(grants)
    counts["communities"] = len({row["nif"] for row in communities})
    counts["without_h_nif"] = sum(row["nif"] is None for row in grants)
    return communities, grants, dict(counts)


def _protected(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream, delimiter=";"))


def run(root, checked_on):
    locality_codes = municipalities()
    communities, grants, metrics = [], [], {}
    for year in ANNEXES:
        ids, records, counts = normalize_annex(
            root / f"access_{year}.pdf", year, checked_on, locality_codes
        )
        communities.extend(ids)
        grants.extend(records)
        metrics[f"cam_access_{year}"] = counts
    ids, records, counts = normalize_city(root / "city_20261113.csv", checked_on)
    communities.extend(ids)
    grants.extend(records)
    metrics["madrid_open_grants"] = counts
    protected = _protected(root / "protected.csv")
    metrics["protected_statistics"] = {
        "raw": len(protected),
        "territories": sorted({r["Territorio"] for r in protected}),
        "start_year": min(r["Año"] for r in protected),
        "end_year": max(r["Año"] for r in protected),
        "individual_grants": 0,
        "source_url": PROTECTED_URL,
    }
    sources = {
        filename: hashlib.sha256((root / filename).read_bytes()).hexdigest()
        for filename in [
            *(f"access_{year}.pdf" for year in ANNEXES),
            "city_20261113.csv",
            "protected.csv",
        ]
    }
    payload = {
        "schema_version": 1,
        "communities": communities,
        "grants": grants,
        "metrics": metrics,
        "input_sha256": sources,
    }
    return payload, protected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--checked-on", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    payload, protected = run(args.root, args.checked_on.isoformat())
    for name, value in (
        ("normalized.json", payload),
        ("protected_series.json", {"source_url": PROTECTED_URL, "rows": protected}),
    ):
        with (args.root / name).open("x", encoding="utf-8") as file:
            json.dump(value, file, ensure_ascii=False, indent=2)
            file.write("\n")
    print(json.dumps(payload["metrics"], ensure_ascii=False))


if __name__ == "__main__":
    main()
