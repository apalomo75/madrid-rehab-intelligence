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

from madrid_rehab import session70
from madrid_rehab.gap_analysis.model import semantic_sidecar_gaps


class SemanticSidecarTest(unittest.TestCase):
    def test_typed_aggregate_and_repeat_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            file = root / "example.csv"
            with file.open("w", newline="") as stream:
                csv.writer(stream).writerows(
                    [
                        ("codigo_ine", "rc14", "pisos_letra_A", "viviendas_BU"),
                        ("28079", "12345678901234", "5", "20"),
                        ("28079", "", "2", "7"),
                    ]
                )
            sha = hashlib.sha256(file.read_bytes()).hexdigest()
            filename = "04_CEE_pisos_indicio_agregado_por_RC14.csv"
            record = {
                "route": json.dumps([filename]),
                "sha256": sha,
                "format": "csv",
                "structured_rows": "2",
                "semantic_occurrences": "0",
            }
            with (
                closing(sqlite3.connect(":memory:")) as db,
                patch.object(session70, "WORK", root),
                patch.object(session70, "blob_path", return_value=file),
            ):
                db.row_factory = sqlite3.Row
                db.executescript(session70.DDL)
                self.assertTrue(session70.integrate(db, record))
                self.assertFalse(session70.integrate(db, record))
                duplicate = record | {"route": json.dumps(["second.zip", filename])}
                self.assertTrue(session70.integrate(db, duplicate))
                file = db.execute("SELECT file FROM s70_dataset").fetchone()[0]
                data = pq.read_table(root / file).to_pylist()
                self.assertEqual(sum(r["viviendas_BU"] for r in data), 27)
                self.assertEqual(data[0]["_source_locator"], "1")
                self.assertEqual(
                    semantic_sidecar_gaps(db)[0]["occurrences_missing_declared_keys"], 1
                )
                self.assertEqual(db.execute("SELECT count(*) FROM s70_dataset").fetchone()[0], 1)
                self.assertEqual(db.execute("SELECT count(*) FROM s70_resource").fetchone()[0], 2)

    def test_historical_verification_detects_changed_record(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            base = root / "base.sqlite"
            work = root / "work.sqlite"
            with (
                closing(sqlite3.connect(base)) as source,
                closing(sqlite3.connect(work.as_uri(), uri=True)) as target,
            ):
                source.executescript(
                    "CREATE TABLE items(id INTEGER PRIMARY KEY, label TEXT);"
                    "INSERT INTO items VALUES(1,'first'),(2,'second');"
                )
                source.backup(target)
                session70.attach_readonly(target, base, "baseline")
                with patch.object(session70, "BASE", base):
                    self.assertEqual(session70.historical_changes(target, work, ["items"])[0], [])
                    with target:
                        target.execute("UPDATE items SET label='changed' WHERE id=2")
                    self.assertEqual(
                        session70.historical_changes(target, work, ["items"])[0], ["items"]
                    )


if __name__ == "__main__":
    unittest.main()
