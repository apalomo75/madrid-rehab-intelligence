"""Audit typed source identifiers against the maintained territorial snapshots."""

from __future__ import annotations

import hashlib
import re
import sqlite3
from pathlib import Path

import pyarrow.parquet as pq

from madrid_rehab.session65_raw import stable_id, write_report

SCHEMA = """
CREATE TABLE IF NOT EXISTS s65_local_key_match (
    key_id TEXT NOT NULL REFERENCES s65_territorial_key,
    local_resource TEXT NOT NULL, local_sha256 TEXT NOT NULL,
    local_identifier TEXT NOT NULL, match_basis TEXT NOT NULL,
    PRIMARY KEY(key_id,local_resource,local_identifier)
) WITHOUT ROWID;
"""


def values(path: Path, column: str):
    for batch in pq.ParquetFile(path).iter_batches(columns=[column]):
        yield from batch.column(0).to_pylist()


def local_sources(processed: Path):
    address = processed / "addresses/session_20_01/addresses.sqlite"
    if address.is_file():
        with sqlite3.connect(address.resolve().as_uri() + "?mode=ro", uri=True) as db:
            accesses = [
                (ine, access.removeprefix(ine + ":ndp:"))
                for ine, access in db.execute(
                    "SELECT DISTINCT municipality,access_id FROM addresses "
                    "WHERE access_id LIKE '28079:ndp:%'"
                )
            ]
        yield "CADMA_NDP", address, accesses
    energy = processed / "energy/session_13_final_03/energy_source_records.parquet"
    if energy.is_file():
        yield "CEEE", energy, (("", item) for item in values(energy, "edif_codreg"))
    parcels = processed / "session_7_final/parcel_features.parquet"
    if parcels.is_file():
        yield "RC14", parcels, (("28079", item) for item in values(parcels, "parcel_ref14"))
    partial = processed / "cadastre/session_12_2_partial_validated_01"
    for path in sorted(partial.glob("*/cp.parquet")):
        yield "RC14", path, ((path.parent.name, item) for item in values(path, "parcel_ref14"))


def index_historical_certificates(db: sqlite3.Connection) -> None:
    rows = db.execute(
        """SELECT o.observation_id,json_extract(payload_json,'$.codigo_ine'),
                  json_extract(payload_json,'$.expediente')
           FROM s65_observation o JOIN s65_resource r USING(resource_id)
           WHERE r.path LIKE '%/Tercer_barrido_general.csv'
             AND json_extract(payload_json,'$.tipo')='cee_bloque_completo'"""
    )
    for observation_id, municipality, code in rows:
        if not (
            re.fullmatch(r"28\d{3}", municipality or "")
            and re.fullmatch(r"\d{2}/\d{6}\.\d/\d{2}", code or "")
        ):
            continue
        key_id = stable_id("CEEE", municipality, code)
        db.execute(
            "INSERT OR IGNORE INTO s65_territorial_key VALUES(?,?,?,?)",
            (key_id, "CEEE", municipality, code),
        )
        db.execute(
            "INSERT OR IGNORE INTO s65_territorial_evidence VALUES(?,?,?)",
            (key_id, observation_id, "historical_certificate_register_observation"),
        )


def reconcile_territory(db: sqlite3.Connection, processed: Path, reports: Path) -> list:
    db.executescript(SCHEMA)
    index_historical_certificates(db)
    keys: dict[tuple[str, str, str], list[str]] = {}
    for key_id, namespace, scope, key in db.execute("SELECT * FROM s65_territorial_key"):
        keys.setdefault((namespace, "" if namespace == "CEEE" else scope, key), []).append(key_id)
    # Keep certificate code evidence separate from CP, BU and address identity.
    for namespace, path, source_keys in local_sources(processed):
        with path.open("rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        relative = path.relative_to(processed).as_posix()
        db.executemany(
            "INSERT OR IGNORE INTO s65_local_key_match VALUES(?,?,?,?,?)",
            (
                (
                    key_id,
                    relative,
                    digest,
                    key,
                    "same_registry_code" if namespace == "CEEE" else "same_scoped_identifier",
                )
                for scope, key in source_keys
                for key_id in keys.get((namespace, scope, key), ())
            ),
        )
    db.commit()
    write_report(
        reports / "territorial_reconciliation.csv",
        ["namespace", "scope", "identifier", "local_resource", "local_sha256", "match_basis"],
        db.execute("""SELECT k.namespace,k.scope,k.source_key,m.local_resource,m.local_sha256,
                      m.match_basis FROM s65_territorial_key k JOIN s65_local_key_match m
                      USING(key_id) ORDER BY 1,2,3,4"""),
    )
    write_report(
        reports / "territorial_reconciliation_by_file.csv",
        [
            "lot",
            "file",
            "namespace",
            "observations",
            "distinct_keys",
            "keys_in_local_snapshot",
            "local_snapshot_scope",
        ],
        db.execute("""SELECT r.lot,r.path,k.namespace,count(DISTINCT o.observation_id),
             count(DISTINCT k.key_id),count(DISTINCT m.key_id),
             group_concat(DISTINCT m.local_resource)
             FROM s65_territorial_key k JOIN s65_territorial_evidence e USING(key_id)
             JOIN s65_observation o USING(observation_id) JOIN s65_resource r USING(resource_id)
             LEFT JOIN s65_local_key_match m ON m.key_id=k.key_id
             GROUP BY r.resource_id,k.namespace ORDER BY r.lot,r.path,k.namespace"""),
    )
    return [
        dict(row)
        for row in db.execute(
            """SELECT k.namespace,count(*) AS package_keys,
                  sum(EXISTS(SELECT 1 FROM s65_local_key_match m WHERE m.key_id=k.key_id))
                    AS keys_in_compared_snapshots
           FROM s65_territorial_key k GROUP BY 1 ORDER BY 1"""
        )
    ]
