"""Tests for the S59 resumable source and territorial acquisition tracker."""

from __future__ import annotations

import tempfile
import csv
import unittest
from pathlib import Path

from madrid_rehab.session59_acquisition import (
    BatchAlreadyRecorded,
    checkpoint_batch,
    connect,
    finish_batch,
    plan_batch,
    register_source,
    save_observation,
    seed_session_tracker,
)
from madrid_rehab.session59_master import _entity_type, _normalize


class Session59AcquisitionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db = connect(Path(self.tmp.name) / "tracker.sqlite")
        register_source(
            self.db,
            source_id="open-dir",
            name="Open business directory",
            category="administrators",
            source_url="https://example.test/directory",
            checked_on="2026-12-02",
            status="partially_exploited",
        )

    def tearDown(self) -> None:
        self.db.close()
        self.tmp.cleanup()

    def test_batch_is_resumable_and_checkpoint_survives(self) -> None:
        batch, created = plan_batch(
            self.db,
            source_id="open-dir",
            entity_category="administrator",
            municipality_code="28065",
            municipality_name="Getafe",
            territory_unit="municipality",
            query_type="phrase_search",
            query_text="administrador de fincas Getafe",
            searched_on="2026-12-02",
        )
        self.assertTrue(created)
        checkpoint_batch(self.db, batch, {"page": 2, "last_record_id": "r17"})
        same_batch, created_again = plan_batch(
            self.db,
            source_id="open-dir",
            entity_category="administrator",
            municipality_code="28065",
            municipality_name="Getafe",
            territory_unit="municipality",
            query_type="phrase_search",
            query_text="administrador de fincas Getafe",
            searched_on="2026-12-03",
        )
        self.assertFalse(created_again)
        self.assertEqual(batch, same_batch)
        self.assertEqual(
            self.db.execute(
                "SELECT state FROM s59_search_batch WHERE batch_id=?", (batch,)
            ).fetchone()[0],
            "running",
        )
        self.assertIn(
            '"page": 2',
            self.db.execute(
                "SELECT checkpoint_json FROM s59_search_batch WHERE batch_id=?", (batch,)
            ).fetchone()[0],
        )

    def test_zero_result_query_is_recorded_and_not_repeated_implicitly(self) -> None:
        batch, _ = plan_batch(
            self.db,
            source_id="open-dir",
            entity_category="administrator",
            municipality_code="28065",
            municipality_name="Getafe",
            territory_unit="municipality",
            query_type="search",
            query_text="administrador colegiado subarea test",
            searched_on="2026-12-02",
        )
        finish_batch(
            self.db,
            batch,
            state="completed",
            raw_records=0,
            relevant_records=0,
            new_unique_entities=0,
        )
        self.assertEqual(
            self.db.execute(
                "SELECT zero_results FROM s59_search_batch WHERE batch_id=?", (batch,)
            ).fetchone()[0],
            1,
        )
        with self.assertRaises(BatchAlreadyRecorded):
            plan_batch(
                self.db,
                source_id="open-dir",
                entity_category="administrator",
                municipality_code="28065",
                municipality_name="Getafe",
                territory_unit="municipality",
                query_type="search",
                query_text="administrador colegiado subarea test",
                searched_on="2026-12-03",
            )
        new_batch, created = plan_batch(
            self.db,
            source_id="open-dir",
            entity_category="administrator",
            municipality_code="28065",
            municipality_name="Getafe",
            territory_unit="municipality",
            query_type="search",
            query_text="administrador colegiado subarea test",
            searched_on="2026-12-04",
            refresh_reason="Updated source snapshot published",
        )
        self.assertTrue(created)
        self.assertNotEqual(batch, new_batch)

    def test_unknown_search_volume_is_not_recorded_as_zero_results(self) -> None:
        batch, _ = plan_batch(
            self.db,
            source_id="open-dir",
            entity_category="administrator",
            municipality_code=None,
            municipality_name="Madrid",
            territory_unit="district:Centro",
            query_type="web_search",
            query_text="administrador de fincas Centro",
            searched_on="2026-12-02",
        )
        finish_batch(
            self.db,
            batch,
            state="completed",
            raw_records=None,
            relevant_records=None,
            new_unique_entities=None,
            contactable=None,
        )
        row = self.db.execute(
            "SELECT raw_records,zero_results FROM s59_search_batch WHERE batch_id=?", (batch,)
        ).fetchone()
        self.assertIsNone(row[0])
        self.assertIsNone(row[1])

    def test_only_exact_tax_or_domain_causes_automatic_duplicate(self) -> None:
        first = save_observation(
            self.db,
            source_id="open-dir",
            entity_category="administrator",
            origin_record_id="a",
            observed_on="2026-12-02",
            source_url="https://example.test/a",
            evidence_level="B",
            payload={},
            entity_name="Fincas A",
            tax_id="B-12345678",
            website="https://shared.example/",
        )
        second = save_observation(
            self.db,
            source_id="open-dir",
            entity_category="administrator",
            origin_record_id="b",
            observed_on="2026-12-02",
            source_url="https://example.test/b",
            evidence_level="C",
            payload={},
            entity_name="Fincas B",
            tax_id="B-87654321",
            website="https://shared.example/",
        )
        third = save_observation(
            self.db,
            source_id="open-dir",
            entity_category="administrator",
            origin_record_id="c",
            observed_on="2026-12-02",
            source_url="https://example.test/c",
            evidence_level="D",
            payload={},
            entity_name="Fincas A",
            tax_id="b12345678",
        )
        self.assertIsNone(
            self.db.execute(
                "SELECT duplicate_of FROM s59_source_observation WHERE observation_id=?", (first,)
            ).fetchone()[0]
        )
        self.assertIsNone(
            self.db.execute(
                "SELECT duplicate_of FROM s59_source_observation WHERE observation_id=?", (second,)
            ).fetchone()[0]
        )
        self.assertEqual(
            self.db.execute(
                "SELECT duplicate_of FROM s59_source_observation WHERE observation_id=?", (third,)
            ).fetchone()[0],
            first,
        )

    def test_seed_indexes_municipalities_without_marking_them_searched(self) -> None:
        root = Path(self.tmp.name)
        municipal = root / "municipalities.csv"
        with municipal.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=["municipality_code", "municipality"])
            writer.writeheader()
            writer.writerow({"municipality_code": "28001", "municipality": "La Acebeda"})
        counts = seed_session_tracker(root / "seed.sqlite", municipal, "2026-12-02")
        db = connect(root / "seed.sqlite")
        self.assertEqual(counts["municipalities_indexed"], 1)
        self.assertEqual(db.execute("SELECT searched FROM s59_municipality_index").fetchone()[0], 0)
        self.assertEqual(db.execute("SELECT count(*) FROM s59_search_batch").fetchone()[0], 0)
        self.assertGreater(counts["sources_seeded"], 1)
        db.close()

    def test_incomplete_professional_and_partial_award_remain_admissible(self) -> None:
        admin = _normalize(
            {"name": "Fincas Ejemplo", "phone": "910000000", "municipality": "Getafe"},
            "administrator",
            "admin_south",
            1,
        )
        self.assertEqual(admin["display_name"], "Fincas Ejemplo")
        self.assertEqual(admin["phone"], "910000000")
        grant = {
            "program": "rehabilitation",
            "amount_cents": 100,
            "administrative_status": "listed",
        }
        self.assertEqual(_entity_type(grant, "grants_historical/records.json"), "grant_observation")


if __name__ == "__main__":
    unittest.main()
