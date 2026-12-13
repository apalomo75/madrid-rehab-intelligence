import csv
import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import pyarrow.parquet as pq

from madrid_rehab import session71
from madrid_rehab.session71_models import contract


class ArchiveClosure(unittest.TestCase):
    def test_control_indicators_keep_source_occurrence_distinct_from_leaf_count(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "validacion.json"
            path.write_text(json.dumps({"included": 5, "phase": {"pending": 2}}))
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            record = {
                "route": json.dumps(["validacion.json"]),
                "sha256": sha,
                "format": "json",
                "structured_rows": "1",
                "s70_semantic": "0",
            }
            with (
                closing(sqlite3.connect(":memory:")) as db,
                patch.object(session71, "WORK", root),
                patch.object(session71, "blob_path", return_value=path),
            ):
                db.executescript(session71.DDL)
                self.assertTrue(session71.ingest_resource(db, record))
                self.assertFalse(session71.ingest_resource(db, record))
                self.assertEqual(
                    db.execute("SELECT count(*) FROM s71_disposition").fetchone()[0], 1
                )
                parquet = db.execute("SELECT file FROM s71_dataset").fetchone()[0]
                leaves = pq.read_table(root / parquet).to_pylist()
                self.assertEqual([leaf["count_value"] for leaf in leaves], [5, 2])
                self.assertEqual({leaf["document_locator"] for leaf in leaves}, {"1"})
                alias = record | {"route": json.dumps(["other.zip", "validacion.json"])}
                self.assertTrue(session71.ingest_resource(db, alias))
                self.assertEqual(db.execute("SELECT count(*) FROM s71_dataset").fetchone()[0], 1)

    def test_only_the_uncovered_row_is_added_for_partial_csv(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "Administradores_candidatos.csv"
            with path.open("w", newline="") as stream:
                csv.writer(stream).writerows([("id", "nombre"), ("001", "A"), ("002", "B")])
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            with (
                closing(sqlite3.connect(":memory:")) as db,
                patch.object(session71, "WORK", root),
                patch.object(session71, "blob_path", return_value=path),
                patch.object(session71, "already_covered", return_value={("", "1")}),
            ):
                db.executescript(session71.DDL)
                session71.ingest_resource(
                    db,
                    {
                        "route": json.dumps([path.name]),
                        "sha256": sha,
                        "format": "csv",
                        "structured_rows": "2",
                        "s70_semantic": "1",
                    },
                )
                self.assertEqual(
                    db.execute("SELECT locator,state FROM s71_disposition").fetchall(),
                    [("2", "candidate")],
                )

    def test_contract_retains_hypothesis(self):
        spec = contract("02_Pares_candidato_referencia.csv", "", {"rc14"})
        self.assertEqual(spec.state, "candidate")
        self.assertEqual(spec.keys, ("rc14",))


if __name__ == "__main__":
    unittest.main()
