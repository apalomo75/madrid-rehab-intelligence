"""Find reviewable S65 community matches in official S66 beneficiary lists."""

import argparse
import csv
import json
import re
import sqlite3
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from madrid_rehab.bdns import normalize_nif
from madrid_rehab.session66_madrid_grants import CALLS, SOURCE, _write

PREFIX = re.compile(
    r"^(?:COMUNIDAD(?: DE)? PROPIETARIOS|COMUNIDAD PROP|COM PROP|CDAD PROP|CDAD DE PROP|C P)"
    r"(?: DE)?\b\s*"
)
ROAD_PREFIX = re.compile(
    r"^(?:CALLE|CL|C|AVENIDA|AVDA|AV|PLAZA|PL|PZ|PASEO|PS|TRAVES[IÍ]A|TR)"
    r"\b\s*(?:DE\s+)?"
)
NUMBER = re.compile(r"^(?P<road>.+?)\s+(?:NUMERO\s+|NUM\s+|N\s+)?(?P<door>\d{1,4}[A-Z]?)$")
TOKEN = re.compile(r"[^A-Z0-9 ]")
MIXED_DOOR = re.compile(r"\d\s*[-/,]\s*\d|\d\s+Y\s+\d", re.IGNORECASE)


def plain(value):
    ascii_value = (
        unicodedata.normalize("NFKD", value or "").encode("ascii", "ignore").decode("ascii")
    )
    return " ".join(TOKEN.sub(" ", ascii_value.upper()).split())


def address_key(value, municipality, *, beneficiary=False):
    if not value or MIXED_DOOR.search(value):
        return None
    literal = plain(value)
    city = plain(municipality)
    if beneficiary:
        literal, count = PREFIX.subn("", literal)
        if not count:
            return None
    if city:
        literal = literal.removesuffix(f" {city}")
    literal = ROAD_PREFIX.sub("", literal)
    match = NUMBER.fullmatch(literal)
    if not (match and city):
        return None
    road = match["road"].removesuffix(" N").removesuffix(" NUM").removesuffix(" NUMERO")
    if len(road) < 4:
        return None
    return city, road, match["door"]


def municipality_awards(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for index, row in enumerate(csv.DictReader(stream, delimiter=";"), start=2):
            if (
                row["id_convocatoria"] not in CALLS
                or row["publicable"] != "SI"
                or "COMUNIDADES PROPIETARIOS" not in row["naturaleza_juridica_title"]
            ):
                continue
            nif = normalize_nif(row["adjudicatario_id"])
            if nif and nif.startswith("H"):
                yield {
                    "source": SOURCE,
                    "name": row["adjudicatario_title"],
                    "nif": nif,
                    "municipality": row["municipio_title"],
                    "date": row["fecha_adjudicacion"],
                    "locator": f"línea CSV {index}; id={row['id']}",
                    "key": f"{SOURCE}:{row['id']}",
                }


def compare(baseline, beneficiaries):
    metrics = Counter()
    by_address = defaultdict(list)
    for beneficiary in beneficiaries:
        metrics["h_beneficiary_public_rows"] += 1
        key = address_key(beneficiary["name"], beneficiary["municipality"], beneficiary=True)
        if key:
            by_address[key].append(beneficiary)
            metrics["complete_beneficiary_literals"] += 1
    pending = defaultdict(dict)
    with sqlite3.connect(f"{baseline.resolve().as_uri()}?mode=ro", uri=True) as db:
        for (
            identifier,
            oid,
            name,
            address,
            municipality,
            locator,
            source,
            resource,
            case,
        ) in db.execute(
            """SELECT c.community_key,c.observation_id,c.published_name,c.published_address,
                c.municipality,o.locator,o.source_url,o.resource_id,a.case_id
            FROM s65_community_reference c JOIN s65_observation o USING(observation_id)
            LEFT JOIN s65_administrative_observation a USING(observation_id)
            WHERE c.identity_status='named_community_no_nif_reference' AND c.community_key IS NOT NULL"""
        ):
            key = address_key(address, municipality) or address_key(
                name, municipality, beneficiary=True
            )
            previous = pending[identifier]
            previous["keys"] = previous.get("keys", set()) | ({key} if key else set())
            previous.setdefault("evidence", []).append(
                {
                    "s65_observation_id": oid,
                    "s65_published_name": name or "",
                    "s65_published_address": address or "",
                    "s65_locator": locator,
                    "s65_source": source or "",
                    "s65_resource": resource,
                    "s65_case": case or "",
                }
            )
    metrics["historical_distinct_keys_examined"] = len(pending)
    results = []
    for identifier, ref in pending.items():
        evidence = ref["evidence"]
        metrics["historical_with_exact_address"] += bool(ref["keys"])
        metrics["historical_multidocument"] += len({item["s65_resource"] for item in evidence}) > 1
        metrics["historical_with_case"] += any(item["s65_case"] for item in evidence)
        matches = [item for key in ref["keys"] for item in by_address.get(key, ())]
        identities = {item["nif"] for item in matches}
        if not identities:
            continue
        metrics["historical_keys_with_candidates"] += 1
        metrics["historical_keys_multiple_nifs"] += len(identities) > 1
        for nif in sorted(identities):
            rows = [item for item in matches if item["nif"] == nif]
            best = sorted(rows, key=lambda row: (row["source"] != SOURCE, row["key"]))[0]
            results.append(
                {
                    "source": best["source"],
                    "kind": "community_candidate",
                    "key": f"{identifier}:{nif}",
                    "locator": best["locator"],
                    "status": "candidata_por_literal_municipio_y_numero",
                    "municipality": best["municipality"],
                    "address": "",
                    "date": best["date"],
                    "case_id": "",
                    "name": best["name"],
                    "nif": "",
                    "role": "candidata_sin_fusion",
                    "payload": {
                        "s65_community_key": identifier,
                        "candidate_h": nif,
                        "number_of_distinct_h_candidates": len(identities),
                        "s65_evidence": evidence,
                        "candidate_evidence": [
                            {"source": row["source"], "key": row["key"], "locator": row["locator"]}
                            for row in rows
                        ],
                        "basis": "Coincidencia literal de vía, número único y ámbito. Dirección publicada "
                        "o texto de denominación. No acredita identidad del expediente ni portal físico.",
                    },
                }
            )
    metrics["candidate_pairs"] = len(results)
    return results, dict(metrics)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--staging", type=Path, required=True)
    args = parser.parse_args()
    corporate = list(municipality_awards(args.csv))
    with (args.staging / "grants_errp_records.jsonl").open(encoding="utf-8") as file:
        corporate.extend(row for line in file if (row := json.loads(line))["nif"].startswith("H"))
    candidates, metrics = compare(args.baseline, corporate)
    _write(args.staging / "grants_community_compare_sources.jsonl", [])
    _write(args.staging / "grants_community_compare_records.jsonl", candidates)
    _write(args.staging / "grants_community_compare_metrics.jsonl", [metrics])
    print(json.dumps(metrics, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
