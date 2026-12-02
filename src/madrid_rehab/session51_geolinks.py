"""Prepare documentary address links and cautious parcel-review candidates for S51."""

import argparse
import hashlib
import json
import os
import tempfile
from collections import defaultdict
from pathlib import Path

import pandas as pd

from . import address_search

BASE_DB = Path("data/private/session_50/master_01.sqlite")
MUNICIPALITIES = Path("data/processed/territory/session_12_1_final_01/municipalities.parquet")
OUTPUT = Path("data/private/session_51/geographic_links/agent_e_geographic_links.json")
SOURCE_URL = "https://sede.comunidad.madrid/medias/listado-beneficiarios-2021106pdf/download"
CHECKED_ON = "2026-12-01"


def _sha(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _parse_key(municipality_code: str | None, address: str) -> tuple | None:
    if not municipality_code:
        return None
    try:
        return (municipality_code, *address_search.parse_query(address))
    except ValueError:
        return None


def prepare(output: Path = OUTPUT) -> dict:
    if output.exists():
        raise FileExistsError(f"S51 geographic evidence already exists: {output}")
    if not BASE_DB.is_file() or not MUNICIPALITIES.is_file():
        raise FileNotFoundError("S50 master or validated municipality catalogue is absent")

    cities = pd.read_parquet(MUNICIPALITIES, columns=["municipality_code", "name"])
    city_codes = {
        address_search.normalize(row.name): row.municipality_code
        for row in cities.itertuples(index=False)
    }
    import sqlite3

    with sqlite3.connect(f"file:{BASE_DB.resolve()}?mode=ro", uri=True) as db:
        source_rows = db.execute(
            """SELECT source_award_id, source_row_id, community_nif, address,
              municipality_label, source_url, checked_on
              FROM session50_source_award ORDER BY source_award_id"""
        ).fetchall()
        address_rows = db.execute(
            "SELECT id, label, municipality FROM property WHERE kind='documented_address'"
        ).fetchall()
        address_parcels: dict[str, set[str]] = defaultdict(set)
        for address_id, parcel_id in db.execute(
            """SELECT from_id, to_id FROM relation
            WHERE type='address_parcel' AND quality='confirmed_parcel'"""
        ):
            address_parcels[address_id].add(parcel_id)

    property_by_key: dict[tuple, list[str]] = defaultdict(list)
    for property_id, label, municipality_code in address_rows:
        key = _parse_key(municipality_code, label)
        if key:
            property_by_key[key].append(property_id)

    evidence_rows = []
    unknown_municipalities = set()
    candidate_counts = defaultdict(int)
    for award_id, source_id, nif, address, municipality, url, checked in source_rows:
        code = city_codes.get(address_search.normalize(municipality))
        if code is None:
            unknown_municipalities.add(municipality)
        parsed_key = _parse_key(code, address)
        address_matches = property_by_key.get(parsed_key, []) if parsed_key else []
        parcel_matches = sorted(
            {
                parcel_id
                for property_id in address_matches
                for parcel_id in address_parcels.get(property_id, set())
            }
        )
        if len(parcel_matches) == 1:
            match_status = "candidate_exact_address_one_existing_parcel_pending_review"
        elif len(parcel_matches) > 1:
            match_status = "candidate_exact_address_multiple_existing_parcels_ambiguous"
        elif address_matches:
            match_status = "candidate_exact_address_property_without_confirmed_parcel"
        else:
            match_status = "no_exact_existing_property_match"
        candidate_counts[match_status] += 1
        evidence_rows.append(
            {
                "source_award_id": award_id,
                "source_row_id": source_id,
                "community_nif": nif,
                "address_as_published": address,
                "municipality_as_published": municipality,
                "municipality_code": code,
                "postal_code": None,
                "address_evidence": "direct_official_beneficiary_row",
                "source_url": url,
                "checked_on": checked,
                "parcel_link_status": match_status,
                "exact_existing_address_ids": address_matches,
                "parcel_candidates_not_confirmed": parcel_matches,
            }
        )

    if unknown_municipalities:
        raise ValueError(f"Official municipality names not mapped: {sorted(unknown_municipalities)}")
    if len(evidence_rows) != 315 or len({row["source_award_id"] for row in evidence_rows}) != 315:
        raise ValueError("S50 official beneficiary evidence row count or uniqueness changed")
    payload = {
        "schema_version": "1.0",
        "session": 51,
        "checked_on": CHECKED_ON,
        "input_master": str(BASE_DB),
        "input_master_sha256": _sha(BASE_DB),
        "municipality_catalogue": str(MUNICIPALITIES),
        "municipality_catalogue_sha256": _sha(MUNICIPALITIES),
        "source": {
            "name": "Comunidad de Madrid, definitive beneficiaries of 2021 conservation/accessibility housing grants",
            "url": SOURCE_URL,
            "reuse_terms": "No explicit open-data license verified; private analytical use only.",
        },
        "metrics": {
            "source_award_rows_reviewed": len(source_rows),
            "unique_community_nifs": len({row["community_nif"] for row in evidence_rows}),
            "direct_documentary_address_links_prepared": len(evidence_rows),
            "municipality_codes_resolved": len({row["municipality_code"] for row in evidence_rows}),
            "exact_existing_address_matches": sum(bool(row["exact_existing_address_ids"]) for row in evidence_rows),
            "parcel_candidate_status_counts": dict(candidate_counts),
            "confirmed_parcel_links_prepared": 0,
            "canonical_grant_events_created": 0,
        },
        "records": evidence_rows,
    }
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
            temp.replace(output)
        finally:
            temp.unlink(missing_ok=True)
    os.chmod(output, 0o600)
    return payload["metrics"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    print(json.dumps(prepare(args.output), ensure_ascii=False))


if __name__ == "__main__":
    main()
