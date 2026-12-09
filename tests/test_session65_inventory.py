"""Regression tests for private archive staging safeguards."""

import io
import stat
import unittest
from pathlib import PurePosixPath
from zipfile import ZipFile, ZipInfo

from madrid_rehab.session65_inventory import inspect_archive, profile_file


class ArchiveInventoryTests(unittest.TestCase):
    def inspect(self, members):
        buffer = io.BytesIO()
        with ZipFile(buffer, "w") as archive:
            for name, payload in members:
                archive.writestr(name, payload)
        rows = []
        payloads = {}
        with ZipFile(buffer) as archive:
            inspect_archive(archive, "fixture.zip", PurePosixPath(), rows, payloads)
        return rows, payloads

    def test_rejects_traversal_absolute_and_case_insensitive_duplicates(self):
        for names in (
            ["nested/../../outside.csv"],
            ["/absolute.csv"],
            ["nested\\outside.csv"],
            ["nested/Result.csv", "nested/result.csv"],
        ):
            with self.subTest(names=names), self.assertRaises(ValueError):
                self.inspect([(name, b"") for name in names])

    def test_rejects_symlink_before_staging(self):
        member = ZipInfo("linked.csv")
        member.create_system = 3
        member.external_attr = (stat.S_IFLNK | 0o777) << 16
        with self.assertRaises(ValueError):
            self.inspect([(member, b"somewhere.csv")])

    def test_nested_zip_and_sql_are_catalogued_as_data(self):
        nested = io.BytesIO()
        with ZipFile(nested, "w") as archive:
            archive.writestr("read.sql", "SELECT 1;")
        rows, payloads = self.inspect([("Lotes/external.zip", nested.getvalue())])
        self.assertEqual(len(rows), 2)
        self.assertTrue(rows[1]["script_or_executable"])
        self.assertEqual(payloads[PurePosixPath("external/read.sql")], b"SELECT 1;")

    def test_profiles_multiline_csv_with_logical_record_count(self):
        data = b'\xef\xbb\xbfmunicipio;id\n"Alcala\nde Henares";123\nMadrid;123\n'
        profile = profile_file(PurePosixPath("data.csv"), data)[0]
        self.assertEqual(profile["records"], 2)
        self.assertIn('"repeated_rows": 1', profile["key_profile"])
