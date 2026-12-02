import csv
import tempfile
import unittest
from pathlib import Path

from madrid_rehab.session60_acquisition import (
    add_observation,
    connect,
    import_search_logs,
    plan_batch,
    record_batch,
    register_source,
)


class Session60AcquisitionTests(unittest.TestCase):
    def test_batch_is_idempotent_and_checkpointed(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = connect(Path(tmp) / "tracker.sqlite")
            db.execute(
                "INSERT INTO s60_territory VALUES(?,?,?,?,?,?,?)",
                (
                    "municipality:28001",
                    "municipality",
                    "28001",
                    "La Acebeda",
                    None,
                    "not_started",
                    "fixture",
                ),
            )
            register_source(
                db,
                source_id="web",
                name="Official company pages",
                category="admin",
                url="https://example.test",
                access_status="open",
            )
            first = plan_batch(
                db,
                source_id="web",
                territory_id="municipality:28001",
                category="administrator",
                query_text="administrador La Acebeda",
                searched_on="2026-12-02",
            )
            second = plan_batch(
                db,
                source_id="web",
                territory_id="municipality:28001",
                category="administrator",
                query_text="administrador La Acebeda",
                searched_on="2026-12-03",
            )
            self.assertEqual(first, second)
            record_batch(
                db,
                first,
                status="completed",
                raw_records=2,
                relevant_records=1,
                new_unique=1,
                contactable=1,
                checkpoint={"page": 1},
            )
            add_observation(
                db,
                batch=first,
                entity_type="administrator",
                source_record_id="1",
                display_name="Despacho ejemplo",
                evidence_level="B",
                disposition="new_contact",
                source_url="https://example.test/1",
                payload={"phone": "+34 910000000"},
            )
            self.assertEqual(db.execute("SELECT count(*) FROM s60_batch").fetchone()[0], 1)
            self.assertEqual(
                db.execute("SELECT checkpoint_json FROM s60_batch").fetchone()[0], '{"page": 1}'
            )
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            db.close()

    def test_rejects_bad_evidence_and_unknown_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = connect(Path(tmp) / "tracker.sqlite")
            with self.assertRaises(ValueError):
                add_observation(
                    db,
                    batch="missing",
                    entity_type="admin",
                    source_record_id="x",
                    display_name="x",
                    evidence_level="Z",
                    disposition="pending",
                    source_url=None,
                    payload={},
                )
            with self.assertRaises(KeyError):
                record_batch(db, "missing", status="failed")
            db.close()

    def test_imports_agent_logs_without_fabricating_unknown_search_volume(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tracker = root / "tracker.sqlite"
            db = connect(tracker)
            db.execute(
                "INSERT INTO s60_territory VALUES(?,?,?,?,?,?,?)",
                (
                    "municipality:28001",
                    "municipality",
                    "28001",
                    "La Acebeda",
                    None,
                    "not_started",
                    "fixture",
                ),
            )
            db.commit()
            db.close()
            folder = root / "acquisition" / "admin_north"
            folder.mkdir(parents=True)
            with (folder / "search_log.csv").open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(
                    handle,
                    fieldnames=[
                        "municipality",
                        "query_texts",
                        "status",
                        "raw_hit_count",
                        "new_entities_verified",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "municipality": "La Acebeda",
                        "query_texts": "administrador La Acebeda",
                        "status": "partial_search_multiple_sources",
                        "raw_hit_count": "not measurable",
                        "new_entities_verified": "0",
                    }
                )
            result = import_search_logs(tracker, root / "acquisition")
            self.assertEqual(result["logs_imported"], 1)
            db = connect(tracker)
            batch = db.execute(
                "SELECT raw_records,new_unique,status,checkpoint_json FROM s60_batch"
            ).fetchone()
            self.assertIsNone(batch[0])
            self.assertEqual(batch[1], 0)
            self.assertEqual(batch[2], "completed")
            self.assertIn("not measurable", batch[3])
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            db.close()


if __name__ == "__main__":
    unittest.main()
