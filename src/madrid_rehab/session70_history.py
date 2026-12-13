"""Reuse proven historical CSV/SQLite correspondences from S67."""

import csv
import gzip

SCHEMA = """
CREATE TABLE IF NOT EXISTS s70_historical_semantic_link(
 source_hash TEXT NOT NULL, source_dataset TEXT NOT NULL, source_locator TEXT NOT NULL,
 target_hash TEXT NOT NULL, target_dataset TEXT NOT NULL DEFAULT '' CHECK(target_dataset=''),
 target_locator TEXT NOT NULL, observation_id TEXT NOT NULL REFERENCES s65_observation,
 PRIMARY KEY(source_hash,source_dataset,source_locator),
 FOREIGN KEY(target_hash,target_dataset) REFERENCES s70_dataset(source_hash,dataset)
) WITHOUT ROWID;
"""


def bind_alternatives(db, root):
    db.executescript(SCHEMA)
    register = root / "reports/session_67"
    with (register / "zip_row_reconciliation.csv").open(newline="") as stream:
        hashes = {
            (row["resource"], row["dataset"]): row["sha256"]
            for row in csv.DictReader(stream)
            if row["dataset"] and row["F"] and int(row["F"]) > 0
        }

    targets = {}
    for observation, sha, locator, count in db.execute("""
        SELECT o.observation_id,r.sha256,o.locator,d.rows
        FROM s70_dataset d JOIN s65_resource r ON d.source_hash=r.sha256 AND d.dataset=''
        JOIN s65_observation o USING(resource_id)
    """):
        if locator.isascii() and locator.isdecimal() and 1 <= int(locator) <= count:
            targets[observation] = (sha, locator)

    def equivalent_rows(stream):
        for row in csv.DictReader(stream):
            sha = hashes.get((row["resource"], row["dataset"]))
            target = targets.get(row["observation_id"])
            if sha and target and row["state"] == "F" and row["s66_match"] == "1":
                yield (
                    sha,
                    row["dataset"],
                    row["locator"],
                    target[0],
                    target[1],
                    row["observation_id"],
                )

    with db, gzip.open(register / "zip_row_ledger.csv.gz", "rt", newline="") as stream:
        cursor = db.executemany(
            """INSERT OR IGNORE INTO s70_historical_semantic_link
               (source_hash,source_dataset,source_locator,target_hash,target_locator,observation_id)
               VALUES(?,?,?,?,?,?)""",
            equivalent_rows(stream),
        )
        return cursor.rowcount
