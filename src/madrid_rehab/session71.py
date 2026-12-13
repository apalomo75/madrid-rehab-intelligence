"""Close the S70 pending ledger without changing earlier snapshots."""

import argparse
import csv
import fcntl
import json
import os
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

import pyarrow.parquet as pq

from madrid_rehab.acquisition.archive import blob_path
from madrid_rehab.acquisition.readers import read
from madrid_rehab.session65_master import attach_readonly, table_names
from madrid_rehab.session69_reporting import ACTIVE_STATES
from madrid_rehab.session70 import (
    ROOT,
    STORE,
    Dataset,
    digest,
    historical_changes,
    readonly,
    save,
    source_rows,
)
from madrid_rehab.session70_models import model
from madrid_rehab.session71_models import contract

WORK = ROOT / "data/private/session_71"
REPORT = ROOT / "reports/session_71"
BASE = ROOT / "data/private/session_70/master_session70.sqlite"
MASTER = WORK / "master_session71.sqlite"
WORKING = WORK / "working.sqlite"
PREVIOUS = ROOT / "reports/session_70"
ZIP = Path(
    os.environ.get(
        "MADRID_REHAB_BOTDOT_ZIP",
        Path("/mnt/c/Users")
        / Path.home().name
        / "Downloads"
        / "Madrid_Rehab_Paquete_Unico_para_Codex_2026-12-12.zip",
    )
)
DDL = """
CREATE TABLE IF NOT EXISTS s71_resource (
 route TEXT PRIMARY KEY, sha256 TEXT NOT NULL, original INTEGER NOT NULL,
 prior INTEGER NOT NULL, added INTEGER NOT NULL, reason TEXT NOT NULL,
 CHECK (prior>=0 AND added>=0 AND original>=prior+added)
);
CREATE TABLE IF NOT EXISTS s71_dataset (
 source_hash TEXT NOT NULL, dataset TEXT NOT NULL, family TEXT NOT NULL,
 unit TEXT NOT NULL, key_columns TEXT NOT NULL, state TEXT NOT NULL,
 file TEXT NOT NULL UNIQUE, file_hash TEXT NOT NULL, schema_text TEXT NOT NULL,
 rows INTEGER NOT NULL, missing_keys INTEGER NOT NULL,
 PRIMARY KEY(source_hash,dataset)
);
CREATE TABLE IF NOT EXISTS s71_disposition (
 source_hash TEXT NOT NULL,dataset TEXT NOT NULL,locator TEXT NOT NULL,
 family TEXT NOT NULL,state TEXT NOT NULL,
 PRIMARY KEY(source_hash,dataset,locator)
) WITHOUT ROWID;
"""


def records(file):
    with file.open(newline="") as stream:
        return list(csv.DictReader(stream))


def pending():
    return records(PREVIOUS / "remaining_semantic_gaps.csv")


def already_covered(db, sha, fmt, expected):
    if not expected:
        return set()
    if fmt == "sqlite":
        return set(
            db.execute(
                "SELECT source_dataset,source_locator FROM s70_historical_semantic_link "
                "WHERE source_hash=?",
                (sha,),
            )
        )
    return {
        (dataset, locator)
        for dataset, locator, state in db.execute(
            "SELECT dataset,locator,disposition FROM s69_interpretation WHERE sha256=?", (sha,)
        )
        if state in ACTIVE_STATES
    }


def audit_leaves(value, path=()):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from audit_leaves(child, (*path, key))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from audit_leaves(child, (*path, index))
    else:
        yield {
            "metric_path": json.dumps(path, ensure_ascii=False),
            "value_type": type(value).__name__,
            "count_value": value if type(value) is int and -(2**63) <= value < 2**63 else None,
            "decimal_value": str(value) if type(value) in {int, float} else None,
            "literal_value": str(value) if isinstance(value, (str, bool)) else None,
        }


def archive_rows(path, fmt):
    if fmt != "json":
        yield from source_rows(path, fmt)
        return
    for dataset, locator, row, state in read(path, fmt):
        if state != "readable":
            raise ValueError(f"Unusable control document at {locator}")
        yield dataset, locator, row


def ingest_resource(db, record):
    route, sha, fmt = (record[k] for k in ("route", "sha256", "format"))
    member = json.loads(route)[-1]
    total, prior = (int(record[k]) for k in ("structured_rows", "s70_semantic"))
    if db.execute("SELECT 1 FROM s71_resource WHERE route=?", (route,)).fetchone():
        return False

    cached = db.execute(
        "SELECT original,prior,added FROM s71_resource WHERE sha256=? AND original=prior+added",
        (sha,),
    ).fetchone()
    if cached and tuple(cached[:2]) == (total, prior):
        with db:
            db.execute(
                "INSERT INTO s71_resource VALUES (?,?,?,?,?,?)",
                (
                    route,
                    sha,
                    total,
                    prior,
                    cached[2],
                    "identical resource, shared row destinations",
                ),
            )
        return True

    source = blob_path(STORE, sha)
    if digest(source) != sha:
        raise ValueError("Original hash mismatch")
    covered = already_covered(db, sha, fmt, prior)
    if len(covered) != prior:
        raise ValueError(f"S70 locator coverage differs: {len(covered)} vs {prior}")

    datasets = {}
    counts = Counter()
    dispositions = []
    skipped = set()
    try:
        for name, locator, row in archive_rows(source, fmt):
            key = name, locator
            if key in covered:
                skipped.add(key)
                continue
            if fmt == "json":
                if member.startswith("semillas/"):
                    spec = model(
                        "source_register_note",
                        "API metadata or source manifest entry",
                        "",
                        "observation",
                    )
                else:
                    spec = model(
                        "audit_indicator",
                        "publisher validation or coverage indicator",
                        "",
                        "aggregate",
                    )
                leaves = audit_leaves(row)
            else:
                spec = contract(member, name, row.keys())
                leaves = None
            if spec is None:
                raise ValueError(f"Missing semantic contract for {member}/{name}")
            artifact = datasets.get(name)
            if artifact is None:
                artifact = datasets[name] = Dataset(sha, name, spec, workspace=WORK)
            if leaves is not None:
                for index, leaf in enumerate(leaves, 1):
                    artifact.append(f"{locator}/{index}", {"document_locator": locator, **leaf})
            else:
                artifact.append(locator, row)
            dispositions.append((sha, name, locator, spec.family, spec.state))
            counts[spec.state] += 1
        if skipped != covered or sum(counts.values()) + prior != total:
            raise ValueError(f"Source ledger imbalance: {sum(counts.values())}+{prior}!={total}")
        with db:
            db.executemany(
                "INSERT INTO s71_dataset VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                [artifact.finish() for artifact in datasets.values()],
            )
            db.executemany("INSERT INTO s71_disposition VALUES(?,?,?,?,?)", dispositions)
            db.execute(
                "INSERT INTO s71_resource VALUES(?,?,?,?,?,?)",
                (route, sha, total, prior, sum(counts.values()), "typed remainder"),
            )
    finally:
        for artifact in datasets.values():
            artifact.cleanup()
    return True


def verify(db, path, errors):
    print("Full SQLite integrity check", flush=True)
    integrity = [r[0] for r in db.execute("PRAGMA integrity_check")]
    foreign = db.execute("PRAGMA foreign_key_check").fetchall()
    print("S70 preservation", flush=True)
    attach_readonly(db, BASE, "baseline")
    tables = sorted(table_names(db, "baseline"))
    changed, fallback = historical_changes(db, path, tables, base=BASE)
    sidecars = []
    for file, sha, count in db.execute("SELECT file,file_hash,rows FROM s71_dataset"):
        output = WORK / file
        if digest(output) != sha or pq.ParquetFile(output).metadata.num_rows != count:
            sidecars.append(file)
    replay = sum(ingest_resource(db, row) for row in pending() if row["route"] not in errors)
    package_hash = digest(Path(ZIP))
    expected = json.loads((PREVIOUS / "before_after_metrics.json").read_bytes())["package_sha256"]
    ok = (
        integrity == ["ok"]
        and not any((foreign, changed, sidecars, replay))
        and package_hash == expected
    )
    result = {
        "ok": ok,
        "integrity_check": integrity,
        "foreign_key_violations": foreign,
        "preserved_tables": len(tables),
        "changed_tables": changed,
        "fallback_tables": fallback,
        "sidecar_errors": sidecars,
        "replay_resources_written": replay,
        "zip_sha256": package_hash,
        "zip_hash_matches_s70": package_hash == expected,
        "resources_with_errors": errors,
    }
    save(REPORT / "integration_validation.json", result)
    if not ok:
        raise ValueError(result)


def run(validate):
    path = MASTER if MASTER.is_file() else WORKING
    if not path.is_file():
        temp = path.with_suffix(".backup")
        with closing(readonly(BASE)) as source, closing(sqlite3.connect(temp)) as output:
            source.backup(output)
        os.replace(temp, path)
    errors = {}
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA cache_size=-131072")
        db.execute("PRAGMA mmap_size=2147418112")
        db.executescript(DDL)
        for row in pending():
            try:
                ingest_resource(db, row)
            except (ValueError, KeyError, TypeError, OSError, sqlite3.Error) as error:
                errors[row["route"]] = str(error)
        done, added = db.execute(
            "SELECT count(*),coalesce(sum(added),0) FROM s71_resource"
        ).fetchone()
        print(
            f"Committed resources: {done}. Added source occurrences: {added}. Errors: {len(errors)}.",
            flush=True,
        )
        save(
            REPORT / "checkpoint_status.json",
            {
                "state": "integration_checkpoint",
                "base": str(BASE),
                "work": str(path),
                "committed_resources": done,
                "new_occurrences": added,
                "errors": errors,
                "resume": "PYTHONPATH=src .venv/bin/python -m madrid_rehab.session71 --validate",
            },
        )
        if validate:
            verify(db, path, errors)
    if validate and path == WORKING:
        os.link(WORKING, MASTER)
        WORKING.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validate", action="store_true")
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    REPORT.mkdir(parents=True, exist_ok=True)
    with (WORK / "integration.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run(args.validate)


if __name__ == "__main__":
    main()
