import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from madrid_rehab import session46_directory as directory
from madrid_rehab.session45_professionals import professionals_for_zone

SOURCE = "https://example.test/contact"
AREAS = {
    "municipality:28079": {"municipality_code": "28079", "district_code": None},
    "district:10": {
        "territory_level": "district",
        "municipality_code": "28079",
        "district_code": "10",
    },
    "neighborhood:104": {
        "territory_level": "neighborhood",
        "municipality_code": "28079",
        "district_code": "10",
    },
}


def record(identifier="fixture", **extras):
    return {
        "id": identifier,
        "kind": "administrator",
        "name": "Fixture office",
        "website": SOURCE,
        "source_url": SOURCE,
        "verified_on": "2026-11-30",
        "services": ["Fixture service"],
        "phone": "+34 910 000 000",
        "links": [
            {
                "kind": "office",
                "quality": "self_reported",
                "area_name": "Madrid",
                "source_url": SOURCE,
                "municipality": "28079",
            }
        ],
        **extras,
    }


class DirectoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.batch = Path(temp.name) / "administrators.json"
        patcher = patch.dict(os.environ, {"MADRID_REHAB_PUBLIC": "0"})
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = patch.object(directory.catalog, "DEFAULT_DIRECTORY", self.batch.with_name("old"))
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = patch.object(directory, "SOURCES", {"administrator": self.batch})
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, records):
        self.batch.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "visibility": "private",
                    "professionals": records,
                }
            ),
            encoding="utf-8",
        )

    def test_quality_gate_and_duplicate_do_not_drop_valid_records(self):
        valid = record()
        malformed = record("malformed", company_tax_id="bad")
        wrong_zone = record("wrong-zone")
        wrong_zone["links"][0]["municipality"] = "28999"
        duplicate = record("duplicate", website="https://www.example.test/")
        self.write([valid, malformed, wrong_zone, duplicate])
        records, audit = directory.load_reviewed_directory(AREAS)
        self.assertEqual([item.id for item in records], ["fixture"])
        self.assertEqual(audit["administrator_submitted"], 4)
        self.assertEqual(audit["administrator_invalid"], 2)
        self.assertEqual(audit["administrator_duplicates"], 1)
        self.assertEqual(directory.directory_metrics(records)["contact_channel"], 1)
        self.assertEqual(directory.directory_metrics(records)["municipalities"]["service"], 0)

    def test_neighborhood_scope_requires_verified_hierarchy(self):
        local = record()
        local["links"].append(
            {
                "kind": "declared_service",
                "quality": "self_reported",
                "area_name": "Aluche",
                "source_url": SOURCE,
                "municipality": "28079",
                "district": "10",
                "neighborhood": "104",
            }
        )
        self.write([local])
        records, _ = directory.load_reviewed_directory(AREAS)
        matches = professionals_for_zone(
            records,
            kind="administrator",
            municipality="28079",
            district="10",
            neighborhood="104",
        )
        self.assertEqual([link.kind for link in matches[0].links], ["declared_service"])
        self.assertEqual(directory.directory_metrics(records)["neighborhoods"]["service"], 1)

    def test_public_guard_before_loading_either_batch(self):
        with (
            patch.dict(os.environ, {"MADRID_REHAB_PUBLIC": "1"}),
            patch.object(Path, "read_text", side_effect=AssertionError),
        ):
            self.assertEqual(directory.load_reviewed_directory(AREAS), ((), {}))

    def test_override_uses_only_explicit_directory(self):
        self.write([record()])
        with patch.dict(os.environ, {directory.catalog.DIRECTORY_ENV: str(self.batch)}):
            records, audit = directory.load_reviewed_directory({})
        self.assertEqual(len(records), 1)
        self.assertTrue(audit["override"])
