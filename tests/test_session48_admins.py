"""Focused integrity checks for the additive S48 administrator import."""

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from madrid_rehab import session48_admins as s48


class Session48AdminTests(unittest.TestCase):
    def test_normalization_and_office_identity(self):
        self.assertEqual(s48._norm("Ángeles & Fincas, S.L."), "angelesfincassl")
        self.assertEqual(
            s48.office_id_for("Calle de la Luna 12, local 3", "28004", "28013"),
            s48.office_id_for("C/ Luna 12", "28004", "28013"),
        )
        self.assertNotEqual(
            s48.office_id_for("C/ Luna 12", "28004", "28013"),
            s48.office_id_for("C/ Luna 12", "28005", "28013"),
        )

    def test_additive_import_rebuilds_and_validates(self):
        source_hash = s48._digest(s48.SOURCE_DB)
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            database = root / "master.sqlite"
            report_path = root / "quality.json"
            result = s48.build(output=database, report=report_path)
            self.assertEqual(result["administrators"]["after_s48"], 62)
            self.assertEqual(result["administrators"]["new_profiles_added"], 10)
            self.assertEqual(result["administrators"]["new_offices_unique"], 11)
            self.assertEqual(result["administrators"]["confirmed_duplicates"], 0)
            self.assertEqual(result["quality"]["integrity_check"], "ok")
            self.assertEqual(result["quality"]["foreign_key_violations"], 0)
            self.assertEqual(result["coverage"]["validated_municipality_count"], 179)
            with sqlite3.connect(database) as db:
                self.assertEqual(
                    db.execute(
                        "SELECT count(*) FROM professional WHERE role='administrator'"
                    ).fetchone()[0],
                    62,
                )
                self.assertEqual(
                    db.execute(
                        "SELECT count(*) FROM administrator_desk WHERE desk_id LIKE 'admin-s48-%'"
                    ).fetchone()[0],
                    10,
                )
                self.assertEqual(db.execute("PRAGMA quick_check").fetchone()[0], "ok")
                self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(
                json.loads(report_path.read_text())["quality"]["database_mode"], "0600"
            )
        self.assertEqual(s48._digest(s48.SOURCE_DB), source_hash)


if __name__ == "__main__":
    unittest.main()
