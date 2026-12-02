"""Focused tests for S58's flexible, traceable acquisition lane."""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from madrid_rehab.session58_master import _schema, import_observations


class Session58MasterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.acq = self.root / "acquisition" / "admins"
        self.acq.mkdir(parents=True)
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE TABLE administrator_desk(tax_id TEXT, website TEXT)")
        self.db.execute("CREATE TABLE professional(role TEXT, company_tax_id TEXT, website TEXT)")
        _schema(self.db)

    def tearDown(self) -> None:
        self.db.close()
        self.tmp.cleanup()

    def _write(self, records: list[dict[str, object]]) -> Path:
        path = self.acq / "records.json"
        path.write_text(json.dumps({"records": records}), encoding="utf-8")
        return path

    def test_name_and_phone_is_retained_as_contact(self) -> None:
        path = self._write([{"name": "Fincas Norte", "phone": "910000000", "source_url": "https://example.test/profile"}])
        result = import_observations(self.db, [path])
        row = self.db.execute(
            "SELECT display_name,phone,admission_status,evidence_level FROM session58_acquisition_observation"
        ).fetchone()
        self.assertEqual(result["unique_entities"], 1)
        self.assertEqual(row, ("Fincas Norte", "910000000", "contact_usable", "D"))

    def test_exact_domain_duplicate_does_not_increase_unique_count(self) -> None:
        path = self._write([
            {"name": "Fincas Uno", "website": "https://www.fincasuno.example", "source_record_id": "a"},
            {"name": "Fincas Uno S.L.", "website": "http://fincasuno.example/contact", "source_record_id": "b"},
        ])
        result = import_observations(self.db, [path])
        self.assertEqual(result["unique_entities"], 1)
        self.assertEqual(result["duplicate_observations"], 1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM session58_acquisition_observation").fetchone()[0], 2)

    def test_candidate_remains_distinct_from_verified_status(self) -> None:
        path = self._write([{"name": "Gestión Comunitaria Norte", "municipality": "Getafe", "evidence_level": "C"}])
        import_observations(self.db, [path])
        row = self.db.execute(
            "SELECT evidence_level,admission_status,phone,website FROM session58_acquisition_observation"
        ).fetchone()
        self.assertEqual(row, ("C", "prospect_pending_enrichment", None, None))

    def test_source_url_is_retained(self) -> None:
        path = self._write([{"name": "Rehab Ejemplo", "website": "https://rehab.example", "source_url": "https://source.example/record/1"}])
        import_observations(self.db, [path])
        self.assertEqual(
            self.db.execute("SELECT source_url FROM session58_acquisition_observation").fetchone()[0],
            "https://source.example/record/1",
        )


if __name__ == "__main__":
    unittest.main()
