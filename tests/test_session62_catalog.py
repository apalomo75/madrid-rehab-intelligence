"""Focused tests for the S62 flexible commercial catalog."""

import sqlite3
import unittest

from madrid_rehab.session62_catalog import CatalogBuilder, ensure_schema


class Session62CatalogTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = sqlite3.connect(":memory:")
        self.db.execute("PRAGMA foreign_keys=ON")
        ensure_schema(self.db)
        self.builder = CatalogBuilder(self.db)

    def tearDown(self) -> None:
        self.db.close()

    def test_name_only_professional_is_admitted_without_contact(self) -> None:
        entity_id = self.builder.add(
            "test_source",
            "admin-1",
            {"display_name": "Fincas Ejemplo", "municipality": "Getafe"},
            forced_type="administrator",
            level="C",
        )
        self.assertIsNotNone(entity_id)
        row = self.db.execute(
            "SELECT display_name,canonical FROM commercial_entity WHERE entity_id=?", (entity_id,)
        ).fetchone()
        self.assertEqual(tuple(row), ("Fincas Ejemplo", 0))
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM commercial_entity_contact").fetchone()[0], 0
        )

    def test_exact_domain_merges_firms_but_keeps_both_observations(self) -> None:
        first = self.builder.add(
            "source_a",
            "1",
            {"display_name": "Alpha Fincas", "website": "https://alpha.example/"},
            forced_type="administrator",
            level="B",
        )
        second = self.builder.add(
            "source_b",
            "2",
            {
                "display_name": "Alpha Administración",
                "website": "https://www.alpha.example/contacto",
            },
            forced_type="administrator",
            level="B",
        )
        self.assertEqual(first, second)
        self.assertEqual(self.db.execute("SELECT count(*) FROM commercial_entity").fetchone()[0], 1)
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM commercial_entity_source").fetchone()[0], 2
        )

    def test_shared_website_does_not_merge_individual_professionals(self) -> None:
        first = self.builder.add(
            "source",
            "p1",
            {"display_name": "Ana Ejemplo", "website": "https://despacho.example"},
            forced_type="administrator_individual",
            level="B",
        )
        second = self.builder.add(
            "source",
            "p2",
            {"display_name": "Luis Ejemplo", "website": "https://despacho.example"},
            forced_type="administrator_individual",
            level="B",
        )
        self.assertNotEqual(first, second)
        self.assertEqual(self.db.execute("SELECT count(*) FROM commercial_entity").fetchone()[0], 2)

    def test_name_match_is_candidate_not_merge(self) -> None:
        first = self.builder.add(
            "source_a",
            "1",
            {"display_name": "Gestión de Fincas", "municipality": "Madrid"},
            forced_type="administrator",
            level="C",
        )
        second = self.builder.add(
            "source_b",
            "2",
            {"display_name": "Gestión de Fincas", "municipality": "Madrid"},
            forced_type="administrator",
            level="C",
        )
        self.assertNotEqual(first, second)
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM commercial_identity_candidate").fetchone()[0], 1
        )

    def test_ambiguous_reference_is_retained_outside_unique_entity_count(self) -> None:
        self.assertIsNone(
            self.builder.add(
                "local_census",
                "x",
                {"display_name": "ABC Administración"},
                forced_type="administrator",
                level="D",
                pending_only=True,
            )
        )
        self.assertEqual(self.db.execute("SELECT count(*) FROM commercial_entity").fetchone()[0], 0)
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM commercial_reference_pending").fetchone()[0], 1
        )

    def test_rebuild_is_deterministic(self) -> None:
        row = {"display_name": "Aislaciones Madrid", "website": "https://aislamientos.example"}
        first = self.builder.add("s", "id", row, forced_type="rehabilitator", level="C")
        self.builder.reset()
        second = self.builder.add("s", "id", row, forced_type="rehabilitator", level="C")
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
