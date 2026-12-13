"""Reconcile official CEEE codes and INSPIRE AD identifiers against private S65."""

from __future__ import annotations

import argparse
import codecs
import csv
import io
import json
import re
import sqlite3
import zipfile
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from xml.etree import ElementTree

from madrid_rehab.session65_territory import values
from madrid_rehab.session66_master import BASELINE, ROOT, SESSION, compact, digest

CODE = re.compile(r"[0-9]{2}/[0-9]{6}\.[0-9]/[0-9]{2}")
AD_NS = "{urn:x-inspire:specification:gmlas:Addresses:3.0}"
BASE_NS = "{urn:x-inspire:specification:gmlas:BaseTypes:3.2}"
GML_NS = "{http://www.opengis.net/gml/3.2}"
XLINK_NS = "{http://www.w3.org/1999/xlink}"


@contextmanager
def output(staging: Path, label: str):
    """Publish a complete pair. The source manifest is visible before its records."""
    paths = [staging / f"{label}_{suffix}.jsonl" for suffix in ("sources", "records")]
    temporary = [path.with_suffix(".tmp") for path in paths]
    with (
        temporary[0].open("w", encoding="utf-8") as sources,
        temporary[1].open("w", encoding="utf-8") as records,
    ):
        yield sources, records
    for part, path in zip(temporary, paths, strict=True):
        part.chmod(0o600)
        part.replace(path)


def emit(file, row: dict) -> None:
    file.write(compact(row) + "\n")


def resource(path, url, examined, metadata, source_id, terms, municipality=None) -> dict:
    return {
        "id": source_id,
        "url": url,
        "sha256": digest(path),
        "path": str(path.relative_to(ROOT)),
        "terms": terms,
        "municipality": municipality,
        "retrieved_at": "2026-12-09",
        "examined": examined,
        "metrics": metadata,
    }


def ad_objects(path: Path):
    with zipfile.ZipFile(path) as archive:
        (member,) = [name for name in archive.namelist() if name.endswith(".gml")]
        with archive.open(member) as file:
            events = ElementTree.iterparse(file, events=("start", "end"))
            _, root = next(events)
            for event, member_element in events:
                if event != "end" or member_element.tag != GML_NS + "featureMember":
                    continue
                address = member_element.find(AD_NS + "Address")
                if address is not None:
                    identifier = address.findtext(".//" + BASE_NS + "localId")
                    namespace = address.findtext(".//" + BASE_NS + "namespace")
                    if namespace == "ES.SDGC.AD" and identifier:
                        yield (
                            member,
                            identifier,
                            {
                                "specification": address.findtext(".//" + AD_NS + "specification"),
                                "designator": address.findtext(
                                    ".//" + AD_NS + "LocatorDesignator/" + AD_NS + "designator"
                                ),
                                "components": [
                                    item.get(XLINK_NS + "href")
                                    for item in address.findall(AD_NS + "component")
                                ],
                                "version_start": address.findtext(AD_NS + "beginLifespanVersion"),
                            },
                        )
                root.clear()


def stage_ad(db, capture, staging):
    historical = {
        row[0]: (row[1], row[2])
        for row in db.execute(
            "SELECT source_key,key_id,scope FROM s65_territorial_key WHERE namespace='INSPIRE_AD'"
        )
    }
    with (
        (capture / "ad_fetch.csv").open(newline="", encoding="utf-8") as file,
        output(staging, "territory_ad") as (sources, records),
    ):
        for row in csv.DictReader(file):
            if row["result"] != "ok":
                continue
            path = ROOT / row["path"]
            title = row["title"].removesuffix(" addresses").strip()
            municipality = title.split("-", 1)[-1]
            metrics = Counter()
            source_id = "INSPIRE-AD-" + row["code"]
            for member, identifier, payload in ad_objects(path):
                metrics["examined"] += 1
                match = historical.get(identifier)
                status = (
                    "scoped_catalogue_identifier" if match else "identifier_new_to_s65_inventory"
                )
                metrics[status] += 1
                emit(
                    records,
                    {
                        "source": source_id,
                        "kind": "inspire_ad",
                        "key": identifier,
                        "locator": f"{member}#{identifier}:address:{metrics['examined']}",
                        "status": status,
                        "municipality": municipality,
                        "payload": {
                            **payload,
                            "cadastral_feed_code": row["code"],
                            "feed_updated": row["updated"],
                            "s65_key_id": match[0] if match else None,
                            "s65_scope": match[1] if match else None,
                        },
                    },
                )
            emit(
                sources,
                resource(
                    path,
                    row["url"],
                    metrics["examined"],
                    dict(metrics),
                    source_id,
                    "Dirección General del Catastro, Ministerio de Hacienda, autor y titular. "
                    "Condiciones de reutilización del feed oficial INSPIRE AD.",
                    municipality,
                ),
            )


@contextmanager
def csv_members(path):
    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as archive:
            yield [
                (member, lambda member=member: archive.open(member))
                for member in archive.namelist()
                if member.endswith(".csv")
            ]
    else:
        yield [(path.name, lambda: path.open("rb"))]


def stage_energy(db, capture, staging):
    energy = ROOT / "data/processed/energy/session_13_final_03/energy_source_records.parquet"
    local_codes = set(values(energy, "edif_codreg"))
    historical = {}
    local_matches = set()
    for code, key_id, local in db.execute("""
        SELECT k.source_key,k.key_id,EXISTS(SELECT 1 FROM s65_local_key_match m WHERE m.key_id=k.key_id)
        FROM s65_territorial_key k WHERE k.namespace='CEEE'
    """):
        historical.setdefault(code, []).append(key_id)
        if local:
            local_matches.add(code)
    catalogue = json.loads((capture / "ceee_catalog.json").read_bytes())["result"]
    for item in catalogue["resources"]:
        label = "territory_ceee_" + item["id"]
        if (staging / f"{label}_sources.jsonl").is_file() and (
            staging / f"{label}_records.jsonl"
        ).is_file():
            continue
        with output(staging, label) as (sources, records):
            path = capture / item["url"].rsplit("/", 1)[1]
            source_id = "CEEE-" + item["id"]
            metrics = Counter()
            with csv_members(path) as members:
                for member, open_member in members:
                    with io.BufferedReader(open_member()) as raw:
                        try:
                            codecs.getincrementaldecoder("utf-8-sig")().decode(raw.peek(65536))
                            encoding = "utf-8-sig"
                        except UnicodeDecodeError:
                            encoding = "cp1252"
                        with io.TextIOWrapper(
                            raw, encoding=encoding, errors="replace", newline=""
                        ) as file:
                            row_iterator = csv.reader(file, delimiter=";")
                            header = next(row_iterator)
                            code_column = header.index("edif_codreg")
                            fields = (
                                "edif_muni",
                                "edif_direc",
                                "edif_tipo",
                                "edif_tiporeg",
                                "edif_refcat",
                                "edif_fecha",
                                "edif_codpost",
                                "cal_norenovglobal",
                                "cal_co2global",
                            )
                            positions = {
                                field: header.index(field) for field in fields if field in header
                            }
                            for logical_row, values_row in enumerate(row_iterator, 2):
                                metrics["examined"] += 1
                                code = (
                                    values_row[code_column].strip()
                                    if len(values_row) > code_column
                                    else ""
                                )
                                if not CODE.fullmatch(code):
                                    metrics["unusable_register_code"] += 1
                                    continue
                                if (
                                    code in local_matches
                                    or code in local_codes
                                    and code not in historical
                                ):
                                    metrics["already_in_local_ceee"] += 1
                                    continue
                                status = (
                                    "s65_code_recovered"
                                    if code in historical
                                    else "register_code_not_in_compared_snapshots"
                                )
                                metrics[status] += 1
                                selected = {
                                    field: values_row[column] if len(values_row) > column else None
                                    for field, column in positions.items()
                                }
                                if any("\ufffd" in (value or "") for value in selected.values()):
                                    metrics["rows_with_undecodable_selected_text"] += 1
                                emit(
                                    records,
                                    {
                                        "source": source_id,
                                        "kind": "ceee",
                                        "key": code,
                                        "locator": f"{member}:record:{logical_row}",
                                        "status": status,
                                        "municipality": selected.pop("edif_muni", None),
                                        "address": selected.pop("edif_direc", None),
                                        "payload": selected
                                        | {"s65_key_ids": sorted(historical.get(code, []))},
                                    },
                                )
            emit(
                sources,
                resource(
                    path,
                    item["url"],
                    metrics["examined"],
                    dict(metrics),
                    source_id,
                    "Creative Commons Attribution. Registro CEEE, Comunidad de Madrid. Selección S66 de campos y comparación.",
                ),
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("family", choices=["ad", "ceee"])
    args = parser.parse_args()
    with sqlite3.connect(BASELINE.resolve().as_uri() + "?mode=ro", uri=True) as db:
        handler = stage_ad if args.family == "ad" else stage_energy
        handler(db, SESSION / "territory", SESSION / "staging")


if __name__ == "__main__":
    main()
