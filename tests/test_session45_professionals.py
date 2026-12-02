import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from madrid_rehab.session45_professionals import load_directory, professionals_for_zone

SOURCE = "https://example.test/contact"


def office_link():
    return dict(
        kind="office",
        area_name="Madrid",
        source_url=SOURCE,
        quality="self_reported",
        municipality="28079",
    )


def data(*links):
    return dict(
        schema_version=1,
        visibility="private",
        professionals=[
            dict(
                id="fixture",
                kind="administrator",
                name="Synthetic office",
                website=SOURCE,
                source_url=SOURCE,
                verified_on="2026-11-30",
                services=["Sample"],
                links=links,
            )
        ],
    )


class ProfessionalDirectoryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "sample.json"
        public_mode = patch.dict("os.environ", {"MADRID_REHAB_PUBLIC": "0"})
        public_mode.start()
        self.addCleanup(public_mode.stop)

    def test_public_guard_runs_before_reading_private_file(self):
        with patch.object(Path, "read_text", side_effect=AssertionError):
            self.assertEqual(load_directory(path=self.path, public=True), ())
            with patch.dict("os.environ", {"MADRID_REHAB_PUBLIC": "1"}):
                self.assertEqual(load_directory(path=self.path), ())

    def test_missing_local_file_is_empty(self):
        self.assertEqual(load_directory(path=self.path), ())

    def test_office_and_explicit_service_keep_distinct_scopes(self):
        local = {
            **office_link(),
            "kind": "declared_service",
            "area_name": "Aluche",
            "district": "10",
            "neighborhood": "104",
        }
        self.path.write_text(json.dumps(data(office_link(), local)), encoding="utf-8")
        records = load_directory(path=self.path)
        municipality = professionals_for_zone(records, kind="administrator", municipality="28079")
        self.assertEqual(
            [link.kind for link in municipality[0].links], ["office", "declared_service"]
        )
        self.assertEqual(len(municipality), 1)
        aluche = professionals_for_zone(
            records, kind="administrator", municipality="28079", district="10", neighborhood="104"
        )
        self.assertEqual([link.kind for link in aluche[0].links], ["declared_service"])
        self.assertEqual(
            professionals_for_zone(
                records,
                kind="administrator",
                municipality="28079",
                district="10",
                neighborhood="105",
            ),
            (),
        )
        self.assertEqual(professionals_for_zone(records, kind="contractor"), ())

    def test_rejects_non_documentary_management_claim(self):
        claim = {**office_link(), "kind": "managed_community"}
        self.path.write_text(json.dumps(data(claim)), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "requires documentary evidence"):
            load_directory(path=self.path)

    def test_rejects_repeated_identity(self):
        payload = data(office_link())
        payload["professionals"] *= 2
        self.path.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            load_directory(path=self.path)
