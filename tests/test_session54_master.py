import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

from madrid_rehab import session54_master as s54


class Session54MasterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "master.sqlite"
        shutil.copy2(s54.BASELINE, self.db_path)
        self.db = sqlite3.connect(self.db_path)

    def tearDown(self):
        self.db.close()
        self.temp.cleanup()

    def test_new_admin_office_and_candidate_are_separated(self):
        rows = [
            {
                "record_id": "new1",
                "entity_type": "administrator",
                "name": "New Admin 54",
                "website": "https://newadmin54.example/",
                "phone": "910000000",
                "address": "Calle Uno 1",
                "municipality": "Madrid",
                "area_name": "Orcasitas",
                "relationship_type": "office",
                "status": "new",
                "evidence_url": "https://newadmin54.example/contacto",
                "quality": "high",
            },
            {
                "record_id": "cand1",
                "entity_type": "administrator",
                "name": "Candidate 54",
                "website": "https://candidate54.example/",
                "area_name": "Orcasitas",
                "relationship_type": "candidate",
                "status": "candidate",
                "evidence_url": "https://directory.example/candidate",
                "quality": "low",
            },
        ]
        counts = s54.integrate_records(self.db, rows)
        self.assertEqual(counts["new_professionals"], 1)
        self.assertEqual(
            self.db.execute(
                "SELECT count(*) FROM professional WHERE name='Candidate 54'"
            ).fetchone()[0],
            0,
        )
        self.assertEqual(
            self.db.execute(
                "SELECT count(*) FROM administrator_office WHERE address='Calle Uno 1'"
            ).fetchone()[0],
            1,
        )
        self.assertEqual(
            self.db.execute(
                "SELECT count(*) FROM administrator_desk_office l JOIN administrator_desk d ON d.desk_id=l.desk_id WHERE d.display_name='New Admin 54'"
            ).fetchone()[0],
            1,
        )
        self.assertEqual(self.db.execute("PRAGMA quick_check").fetchone()[0], "ok")

    def test_award_nif_is_added_without_inventing_parcel_or_admin_link(self):
        row = {
            "record_id": "award1",
            "entity_type": "community",
            "name": "Comunidad Plaza 54",
            "tax_id": "H79827234",
            "community_nif": "H79827234",
            "area_name": "Meseta de Orcasitas",
            "relationship_type": "community_award",
            "status": "new",
            "evidence_url": "https://boam.example/award.pdf",
            "expediente": "123/2024",
            "grant_amount_eur": 1000,
            "quality": "official award annex",
        }
        s54.integrate_records(self.db, [row])
        self.assertEqual(
            self.db.execute("SELECT name FROM community WHERE nif='H79827234'").fetchone()[0],
            "Comunidad Plaza 54",
        )
        self.assertEqual(
            self.db.execute(
                "SELECT count(*) FROM relation WHERE type='community_property' AND from_id='H79827234'"
            ).fetchone()[0],
            0,
        )
        self.assertEqual(
            self.db.execute(
                "SELECT count(*) FROM session54_relationship WHERE relationship_type='community_award'"
            ).fetchone()[0],
            1,
        )
        self.assertEqual(
            self.db.execute(
                "SELECT count(*) FROM session54_relationship WHERE relationship_type='administrator_community_confirmed'"
            ).fetchone()[0],
            0,
        )

    def test_exact_award_duplicates_collapse_but_source_count_is_retained(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "south").mkdir()
            row = {
                "record_id": "a",
                "entity_type": "community",
                "name": "Community",
                "tax_id": "H12345678",
                "community_nif": "H12345678",
                "expediente": "1/2024",
                "evidence_url": "https://source.example/a.pdf",
                "relationship_type": "community_award",
                "status": "new",
            }
            s54._write_private_json(root / "south/records.json", {"records": [row]})
            (root / "relationships").mkdir()
            duplicate = dict(row, record_id="b", status="existing_enrichment")
            s54._write_private_json(root / "relationships/records.json", {"records": [duplicate]})
            records, counts = s54.load_records(root)
            self.assertEqual(counts["south"] + counts["relationships"], 2)
            self.assertEqual(len(records), 1)
            self.assertEqual(len(records[0]["_source_record_ids"]), 2)

    def test_weak_name_collision_is_candidate_not_new_business(self):
        row = {
            "entity_type": "administrator",
            "name": "Administraciones Prieto",
            "website": "https://different-domain.example/",
            "status": "new",
        }
        result = s54._integrate_professional(self.db, row)
        self.assertEqual(result[1], "candidate_weak_name_collision_review")
        self.assertEqual(
            self.db.execute(
                "SELECT count(*) FROM professional WHERE name='Administraciones Prieto'"
            ).fetchone()[0],
            0,
        )

    def test_generic_admin_words_do_not_block_distinct_company(self):
        row = {
            "entity_type": "administrator",
            "name": "IAMP Administración de Fincas",
            "website": "https://iamp.example/",
            "status": "new",
        }
        result = s54._integrate_professional(self.db, row)
        self.assertEqual(result[1], "new_integrated")


if __name__ == "__main__":
    unittest.main()
