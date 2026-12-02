"""Focused tests for the private S57 acquisition consolidation."""

import sqlite3
import tempfile
import unittest
from pathlib import Path

from madrid_rehab.session57_master import consolidate


class Session57MasterTests(unittest.TestCase):
    def test_acquisitions_are_kept_separate_and_database_integrity_holds(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.sqlite"
            result = consolidate(path)
            db = sqlite3.connect(path)
            self.assertEqual("ok", db.execute("PRAGMA integrity_check").fetchone()[0])
            self.assertEqual([], db.execute("PRAGMA foreign_key_check").fetchall())
            self.assertEqual(2686, db.execute("SELECT count(*) FROM community").fetchone()[0])
            self.assertEqual(
                46,
                db.execute(
                    "SELECT count(*) FROM session57_professional_observation WHERE entity_type='administrator'"
                ).fetchone()[0],
            )
            self.assertEqual(
                19,
                db.execute(
                    "SELECT count(*) FROM session57_professional_observation WHERE entity_type='rehabilitator'"
                ).fetchone()[0],
            )
            self.assertEqual(
                1,
                db.execute(
                    "SELECT count(*) FROM session57_professional_observation WHERE duplicate_of LIKE 's56-domain:%'"
                ).fetchone()[0],
            )
            self.assertEqual(
                874,
                db.execute("SELECT count(*) FROM session57_community_award_observation").fetchone()[
                    0
                ],
            )
            self.assertEqual(52, result["s57_new_community_h"])
            self.assertEqual(18, result["rehab_contacts"])
            self.assertEqual(
                64,
                db.execute(
                    "SELECT count(*) FROM grant_observation WHERE source='bdns_s57'"
                ).fetchone()[0],
            )
            self.assertEqual(
                2428,
                db.execute(
                    "SELECT count(DISTINCT grant_id) FROM grant_observation WHERE source LIKE 'bdns%'"
                ).fetchone()[0],
            )
            self.assertEqual(
                528,
                db.execute("SELECT count(*) FROM session57_grant_crosswalk_candidate").fetchone()[
                    0
                ],
            )
            self.assertEqual(
                1,
                db.execute(
                    "SELECT count(*) FROM session57_grant_crosswalk_candidate WHERE candidate_count>1"
                ).fetchone()[0],
            )
            db.close()

    def test_refuses_to_overwrite_a_master(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "existing.sqlite"
            path.write_bytes(b"preserve")
            with self.assertRaises(FileExistsError):
                consolidate(path)
            self.assertEqual(b"preserve", path.read_bytes())


if __name__ == "__main__":
    unittest.main()
