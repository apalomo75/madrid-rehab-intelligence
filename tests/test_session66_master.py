"""Focus on S66 admissions, administrative states and source identity."""

import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path

from madrid_rehab.session66_master import (
    SCHEMA,
    digest,
    import_source,
    import_staging,
    resolve_bdns,
    resolve_community,
)


class Session66MasterTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            PRAGMA foreign_keys=ON;
            CREATE TABLE community(nif TEXT PRIMARY KEY,name TEXT NOT NULL);
            CREATE TABLE grant_event(id TEXT PRIMARY KEY);
            CREATE TABLE observation(source,source_id,record_type,entity_id,url,checked_on,
                                     updated_on,reuse_scope,payload,PRIMARY KEY(source,source_id,record_type));
            CREATE TABLE grant_observation(
                source,source_id,record_type,grant_id REFERENCES grant_event,call_id,nif REFERENCES community,
                amount_cents,granted_on,state,amount_kind,PRIMARY KEY(source,source_id),
                FOREIGN KEY(source,source_id,record_type) REFERENCES observation
            );
        """)
        self.db.executescript(SCHEMA)
        self.source = {
            "url": "https://www.comunidad.madrid/listado.pdf",
            "retrieved_at": "2026-12-09",
            "terms": "Fuente pública. Atribución y fecha.",
        }
        self.db.execute(
            "INSERT INTO s66_source VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                "doc",
                self.source["url"],
                "sha",
                "data/file",
                self.source["terms"],
                self.source["retrieved_at"],
                "Madrid",
                1,
                "batch",
                "{}",
            ),
        )

    def save_record(self, identifier):
        self.db.execute(
            "INSERT INTO s66_record(record_id,kind,document_key,status,first_source_id,payload) VALUES(?,?,?,?,?,?)",
            (identifier, "grant", identifier, "published", "doc", "{}"),
        )

    def grant(self):
        return {
            "kind": "grant",
            "status": "concesion_publicada_snpsap",
            "date": "2026-05-04",
            "nif": "H79475125",
            "name": "Comunidad de propietarios",
            "payload": {
                "community_beneficiary": True,
                "source_namespace": "bdns",
                "amount_kind": "grant_award",
                "amount_cents": 75000,
                "call_id": "123",
                "published_concession_id": "456",
                "published_concession_literal": "SB456",
                "canonical_grant_id": "bdns:456",
            },
        }

    def test_explicit_code_is_admitted_once(self):
        row = self.grant()
        self.save_record("record")
        resolve_community(self.db, "record", row, self.source, set())
        resolve_bdns(self.db, "record", row, self.source)
        resolve_bdns(self.db, "record", row, self.source)
        self.assertEqual(self.db.execute("SELECT id FROM grant_event").fetchall(), [("bdns:456",)])
        self.assertEqual(self.db.execute("SELECT nif FROM community").fetchall(), [("H79475125",)])
        self.assertEqual(self.db.execute("SELECT count(*) FROM grant_observation").fetchone()[0], 1)
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_publication_id_conflict_and_non_grant_are_not_promoted(self):
        row = self.grant()
        self.save_record("one")
        self.save_record("two")
        self.save_record("three")
        resolve_community(self.db, "one", row, self.source, set())
        resolve_bdns(self.db, "one", row, self.source)
        row["payload"]["amount_cents"] = 1
        resolve_bdns(self.db, "two", row, self.source)
        row["status"] = "anulacion"
        row["payload"].update(
            published_concession_id="457",
            published_concession_literal="SB457",
            canonical_grant_id="bdns:457",
        )
        resolve_bdns(self.db, "three", row, self.source)
        self.assertEqual(self.db.execute("SELECT count(*) FROM grant_event").fetchone()[0], 1)
        self.assertEqual(
            self.db.execute(
                "SELECT evidence FROM s66_relationship WHERE record_id='two'"
            ).fetchall(),
            [("candidate",)],
        )

    def test_unverified_source_and_invalid_h_are_observations(self):
        row = self.grant()
        self.save_record("third")
        resolve_community(
            self.db, "third", row, {**self.source, "url": "https://example.net/list"}, set()
        )
        self.save_record("fourth")
        row["nif"] = "H79475120"
        resolve_community(self.db, "fourth", row, self.source, set())
        self.assertEqual(self.db.execute("SELECT count(*) FROM community").fetchone()[0], 0)
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM s66_community_reference").fetchone()[0], 2
        )

    def test_checkpoint_skips_untouched_batch_and_rejects_changed_stage(self):
        with tempfile.TemporaryDirectory() as directory:
            staging = Path(directory)
            manifests = staging / "done_sources.jsonl"
            records = staging / "done_records.jsonl"
            manifests.write_text("", encoding="utf-8")
            records.write_text("completed input need not be parsed", encoding="utf-8")
            self.db.execute(
                "INSERT INTO s66_batch_checkpoint VALUES(?,?,?,?,?)",
                ("done", digest(manifests), digest(records), 1, 0),
            )
            before = self.db.total_changes
            self.assertEqual(import_staging(self.db, staging)["s66_batch_checkpoint"], 1)
            self.assertEqual(self.db.total_changes, before)
            records.write_text("changed", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "changed after committed import"):
                import_staging(self.db, staging)

    def test_manifest_capture_hash_and_source_collision(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            capture = root / "data/example"
            capture.parent.mkdir()
            capture.write_bytes(b"evidence")
            source = {
                **self.source,
                "id": "capture",
                "path": "data/example",
                "sha256": hashlib.sha256(b"evidence").hexdigest(),
            }
            import_source(self.db, source, "batch", root)
            import_source(self.db, source, "batch", root)
            with self.assertRaisesRegex(ValueError, "Conflicting source"):
                import_source(self.db, {**source, "sha256": "0" * 64}, "batch", root)
            with self.assertRaisesRegex(ValueError, "Capture hash mismatch"):
                import_source(self.db, {**source, "id": "other", "sha256": "0" * 64}, "batch", root)


if __name__ == "__main__":
    unittest.main()
