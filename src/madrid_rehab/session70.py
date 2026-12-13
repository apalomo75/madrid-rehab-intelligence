"""Resumable, private semantic sidecars for the S69 package."""

import argparse
import csv
import fcntl
import hashlib
import json
import mmap
import os
import sqlite3
from contextlib import closing
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from shapely import to_wkb
from shapely.geometry import shape

from madrid_rehab.acquisition.archive import blob_path
from madrid_rehab.acquisition.readers import read
from madrid_rehab.session65_master import attach_readonly, has_missing_rows, table_names
from madrid_rehab.session69 import ROOT, SESSION, STORE
from madrid_rehab.session70_history import bind_alternatives
from madrid_rehab.session70_links import reconcile_events
from madrid_rehab.session70_models import contract_for

WORK = ROOT / "data/private/session_70"
REPORT = ROOT / "reports/session_70"
BASE = SESSION / "master_session69.sqlite"
DESTINATION = WORK / "master_session70.sqlite"
WORKING = WORK / "working.sqlite"
DDL = """
CREATE TABLE IF NOT EXISTS s70_dataset (
 source_hash TEXT NOT NULL, dataset TEXT NOT NULL, family TEXT NOT NULL,
 unit TEXT NOT NULL, key_columns TEXT NOT NULL, state TEXT NOT NULL,
 file TEXT NOT NULL UNIQUE, file_hash TEXT NOT NULL, schema_text TEXT NOT NULL,
 rows INTEGER NOT NULL CHECK(rows>=0), missing_keys INTEGER NOT NULL CHECK(missing_keys>=0),
 PRIMARY KEY(source_hash,dataset)
);
CREATE TABLE IF NOT EXISTS s70_resource (
 route TEXT PRIMARY KEY, source_hash TEXT NOT NULL, name TEXT NOT NULL,
 occurrences INTEGER NOT NULL CHECK(occurrences>=0), state TEXT NOT NULL
);
"""


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def readonly(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def csv_report(name, rows):
    if not rows:
        return
    with (REPORT / name).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def source_rows(path, fmt):
    for dataset, locator, row, state in read(path, fmt):
        if state == "object_pending":
            continue
        if state != "readable" or not isinstance(row, dict):
            raise ValueError(f"Unusable row {dataset}:{locator} ({state})")
        if fmt == "geojson":
            geometry = row.get("geometry")
            row = {
                **(row.get("properties") or {}),
                "_geojson_id": row.get("id"),
                "_geometry_wkb": to_wkb(shape(geometry)) if geometry else None,
            }
        yield dataset, locator, row


def physical_type(key, sample):
    if key == "_geometry_wkb" or isinstance(sample, bytes):
        return pa.binary()
    if type(sample) is int or key in {
        "viviendas_BU",
        "count_value",
        "pisos_RC20_unicos_con_letra",
        "certificados_observados",
        *(f"pisos_letra_{letter}" for letter in "ABCDEFG"),
    }:
        return pa.int64()
    if type(sample) is float or key in {
        "lon",
        "lat",
        "x_etrs89",
        "y_etrs89",
        "fraccion_area_altura_modal",
        "fraccion_area_partes_4_mas",
    }:
        return pa.float64()
    return pa.string()


def convert(value, kind):
    if value is None:
        return None
    if pa.types.is_string(kind):
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False, sort_keys=True)
        return str(value)
    if pa.types.is_binary(kind):
        return value
    if value == "":
        return None
    if pa.types.is_integer(kind):
        return int(value)
    return float(value)


class Dataset:
    def __init__(self, source_hash, dataset, contract, workspace=None):
        self.contract = contract
        self.dataset = dataset
        self.source_hash = source_hash
        key = hashlib.sha256(dataset.encode()).hexdigest()[:16]
        self.file = Path("datasets") / contract.family / f"{source_hash}-{key}.parquet"
        self.path = (workspace or WORK) / self.file
        self.temp = self.path.with_suffix(".tmp")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.writer = None
        self.buffer = []
        self.rows = 0
        self.missing_keys = 0

    def append(self, locator, row):
        if not set(self.contract.keys) <= row.keys():
            raise ValueError(f"Missing contract columns: {set(self.contract.keys) - row.keys()}")
        if "_source_locator" in row:
            raise ValueError("Reserved source locator")
        self.missing_keys += any(row[key] in ("", None) for key in self.contract.keys)
        self.buffer.append({"_source_locator": locator, **row})
        self.rows += 1
        if len(self.buffer) >= 16384:
            self.flush()

    def flush(self):
        if not self.buffer:
            return
        keys = list(dict.fromkeys(key for row in self.buffer for key in row))
        if self.writer is None:
            self.schema = pa.schema(
                [
                    (
                        key,
                        physical_type(
                            key,
                            next(
                                (row[key] for row in self.buffer if row.get(key) is not None), None
                            ),
                        ),
                    )
                    for key in keys
                ]
            )
            self.writer = pq.ParquetWriter(self.temp, self.schema, compression="zstd")
        if not set(keys) <= set(self.schema.names):
            raise ValueError("Columns changed within resource")
        arrays = [
            pa.array(
                [convert(row.get(field.name), field.type) for row in self.buffer], type=field.type
            )
            for field in self.schema
        ]
        self.writer.write_table(pa.Table.from_arrays(arrays, schema=self.schema))
        self.buffer.clear()

    def finish(self):
        self.flush()
        self.writer.close()
        self.writer = None
        os.replace(self.temp, self.path)
        return (
            self.source_hash,
            self.dataset,
            self.contract.family,
            self.contract.unit,
            json.dumps(self.contract.keys),
            self.contract.state,
            str(self.file),
            digest(self.path),
            str(self.schema),
            self.rows,
            self.missing_keys,
        )

    def cleanup(self):
        if self.writer:
            self.writer.close()
        self.temp.unlink(missing_ok=True)


def integrate(db, record):
    route = record["route"]
    member_path = json.loads(route)[-1]
    name = member_path.rsplit("/", 1)[-1]
    sha = record["sha256"]
    expected = int(record["structured_rows"] or 0)
    contracts = contract_for(member_path, record["format"])
    if not contracts or not expected or int(record["semantic_occurrences"]) == expected:
        return False
    if db.execute("SELECT 1 FROM s70_resource WHERE route=?", (route,)).fetchone():
        return False
    prior = db.execute(
        "SELECT coalesce(sum(rows),0) FROM s70_dataset WHERE source_hash=?", (sha,)
    ).fetchone()[0]
    state = "duplicate_with_semantic_provenance" if prior else "typed_sidecar"
    if prior and expected != prior:
        raise ValueError("Conflicting counts for the same SHA-256")
    with db:
        if not prior:
            path = blob_path(STORE, sha)
            if digest(path) != sha:
                raise ValueError("Original hash mismatch")
            datasets = {}
            try:
                for dataset, locator, row in source_rows(path, record["format"]):
                    if dataset not in datasets:
                        datasets[dataset] = Dataset(sha, dataset, contracts[dataset])
                    datasets[dataset].append(locator, row)
                if sum(d.rows for d in datasets.values()) != expected:
                    raise ValueError("Row count differs from the S69 ledger")
                db.executemany(
                    "INSERT INTO s70_dataset VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    [dataset.finish() for dataset in datasets.values()],
                )
            finally:
                for dataset in datasets.values():
                    dataset.cleanup()
        db.execute(
            "INSERT INTO s70_resource VALUES(?,?,?,?,?)", (route, sha, name, expected, state)
        )
    return True


def input_records():
    with (ROOT / "reports/session_69/row_reconciliation.csv").open(newline="") as stream:
        return list(csv.DictReader(stream))


def historical_changes(db, path, tables, base=None):
    """Compare intact B-trees by page, with a relational fallback for relocated tables."""
    before = dict(
        (name, (rootpage, sql))
        for name, rootpage, sql in db.execute(
            "SELECT name,rootpage,sql FROM baseline.sqlite_schema WHERE type='table'"
        )
    )
    after = dict(
        (name, (rootpage, sql))
        for name, rootpage, sql in db.execute(
            "SELECT name,rootpage,sql FROM main.sqlite_schema WHERE type='table'"
        )
    )
    missing_schema = {
        name for name in tables if name not in after or before[name][1] != after[name][1]
    }
    fallback = {name for name in tables if after.get(name) != before[name]}
    try:
        # A table root and the full bytes of every reachable page prove historical
        # row equivalence without one lookup per record. Schema pages are checked above.
        with (
            (base or BASE).open("rb") as old,
            path.open("rb") as new,
            mmap.mmap(old.fileno(), 0, access=mmap.ACCESS_READ) as baseline,
            mmap.mmap(new.fileno(), 0, access=mmap.ACCESS_READ) as working,
        ):
            for name, offset, length in db.execute("""
                SELECT name,pgoffset,pgsize FROM dbstat('baseline') ORDER BY pageno
            """):
                if name in before and name in after and name not in fallback:
                    end = offset + length
                    if baseline[offset:end] != working[offset:end]:
                        fallback.add(name)
    except (OSError, sqlite3.Error):
        fallback = set(tables)
    changed = [
        name
        for name in sorted(fallback - missing_schema)
        if name in tables and has_missing_rows(db, name, "baseline", "main")
    ]
    return sorted(missing_schema | set(changed)), len(fallback)


def verify(db, path):
    print("SQLite integrity check", flush=True)
    integrity = [r[0] for r in db.execute("PRAGMA integrity_check")]
    print("SQLite foreign key check", flush=True)
    foreign = db.execute("PRAGMA foreign_key_check").fetchall()
    attach_readonly(db, BASE, "baseline")
    tables = sorted(table_names(db, "baseline"))
    print("Historical table comparison", flush=True)
    missing, fallback_tables = historical_changes(db, path, tables)
    print("Sidecar hashes and row counts", flush=True)
    sidecar_errors = []
    for file, sha, count in db.execute("SELECT file,file_hash,rows FROM s70_dataset"):
        path = WORK / file
        if digest(path) != sha or pq.ParquetFile(path).metadata.num_rows != count:
            sidecar_errors.append(file)
    committed = {row[0] for row in db.execute("SELECT route FROM s70_resource")}
    replay = sum(integrate(db, row) for row in input_records() if row["route"] in committed)
    baseline_sha256 = digest(BASE)
    hash_file = WORK / "input_hashes.sha256"
    baseline_hash_matches = (
        baseline_sha256 == hash_file.read_text().split()[0] if hash_file.exists() else None
    )
    alt_replay = bind_alternatives(db, ROOT)
    edge_replay = reconcile_events(db, WORK)
    ok = (
        integrity == ["ok"]
        and not (foreign or missing or sidecar_errors or replay or alt_replay or edge_replay)
        and baseline_hash_matches is not False
    )
    result = {
        "ok": ok,
        "integrity_check": integrity,
        "foreign_key_violations": foreign,
        "baseline_tables_compared": len(tables),
        "baseline_tables_missing_or_changed": missing,
        "historical_fallback_tables": fallback_tables,
        "sidecar_errors": sidecar_errors,
        "replay_resources_written": replay,
        "replay_historical_links_written": alt_replay,
        "replay_event_portal_links_written": edge_replay,
        "baseline_sha256": baseline_sha256,
        "baseline_hash_matches_start": baseline_hash_matches,
    }
    save(REPORT / "integration_validation.json", result)
    if not ok:
        raise ValueError(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validate", action="store_true")
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    REPORT.mkdir(parents=True, exist_ok=True)
    with (WORK / "integration.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run(args.validate)


def run(validate):
    path = DESTINATION if DESTINATION.is_file() else WORKING
    if not path.is_file():
        temp = path.with_suffix(".backup")
        with closing(readonly(BASE)) as source, closing(sqlite3.connect(temp)) as output:
            source.backup(output)
        os.replace(temp, path)
    errors = {}
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True, timeout=60)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA cache_size=-131072")
        db.execute("PRAGMA mmap_size=6442450944")
        db.executescript(DDL)
        for record in input_records():
            try:
                if integrate(db, record):
                    print(record["structured_rows"], record["route"], flush=True)
            except (ValueError, KeyError, TypeError, OSError, sqlite3.Error) as error:
                errors[record["route"]] = str(error)
        print("Historical semantic links added:", bind_alternatives(db, ROOT), flush=True)
        print("Source event/portal bridges added:", reconcile_events(db, WORK), flush=True)
        save(WORK / "errors.json", errors)
        if validate:
            verify(db, path)
    if validate and path == WORKING:
        os.link(WORKING, DESTINATION)
        WORKING.unlink()


if __name__ == "__main__":
    main()
