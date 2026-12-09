"""Tests for incremental, idempotent S63 ingestion."""

import sqlite3
import unittest

from madrid_rehab.session62_catalog import CatalogBuilder, ensure_schema
from madrid_rehab.session63_master import import_records


class Session63IncrementalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = sqlite3.connect(":memory:")
        self.db.execute("PRAGMA foreign_keys=ON")
        ensure_schema(self.db)
        CatalogBuilder(self.db).add(
            "s62",
            "existing",
            {"display_name": "Fincas Centro", "website": "https://fincas.example"},
            forced_type="administrator",
            level="B",
        )
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()

    def test_strong_domain_match_enriches_existing_entity(self) -> None:
        result = import_records(
            self.db,
            [
                {
                    "record_id": "new-source-id",
                    "display_name": "Fincas Centro Madrid",
                    "website": "https://www.fincas.example/contacto",
                    "phone": "+34 910000000",
                    "source_url": "https://fincas.example/contacto",
                    "evidence_level": "B",
                }
            ],
            "s63_batch",
            "administrator",
        )
        self.assertEqual(result["net_entity_ids_added"], 0)
        self.assertEqual(self.db.execute("SELECT count(*) FROM commercial_entity").fetchone()[0], 1)
        self.assertEqual(
            self.db.execute(
                "SELECT count(*) FROM commercial_entity_contact WHERE contact_type='phone'"
            ).fetchone()[0],
            1,
        )

    def test_name_only_company_is_admitted_and_import_is_idempotent(self) -> None:
        record = {
            "record_id": "name-only-1",
            "display_name": "Administración Barrios",
            "municipality": "Getafe",
            "source_url": "https://directory.example/ficha/1",
            "evidence_level": "C",
        }
        first = import_records(self.db, [record], "s63_batch", "administrator")
        second = import_records(self.db, [record], "s63_batch", "administrator")
        self.assertEqual(first["net_entity_ids_added"], 1)
        self.assertEqual(second["net_entity_ids_added"], 0)
        self.assertEqual(self.db.execute("SELECT count(*) FROM commercial_entity").fetchone()[0], 2)
        self.assertEqual(
            self.db.execute(
                "SELECT count(*) FROM commercial_entity_source WHERE source_table='s63_batch'"
            ).fetchone()[0],
            1,
        )
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(), [])


if __name__ == "__main__":
    unittest.main()
