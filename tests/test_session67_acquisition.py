import hashlib
import io
import json
import sqlite3
import tempfile
import unittest
import zipfile
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock

from madrid_rehab.acquisition.archive import Limits, inspect_zip
from madrid_rehab.acquisition.audit_botdot import representation_key
from madrid_rehab.acquisition.engine import estimate, inspect_profiles, integrate, verify
from madrid_rehab.acquisition.remote import SOURCE, remote
from madrid_rehab.session62_catalog import CatalogBuilder, ensure_schema
from madrid_rehab.session66_master import digest


class AcquisitionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.store = self.root / "store"

    def make_zip(self, name, files):
        path = self.root / name
        with zipfile.ZipFile(path, "w") as archive:
            for file, body in files.items():
                archive.writestr(file, body)
        return path

    def test_nested_inventory_deduplicates_content_and_caches(self):
        nested = io.BytesIO()
        with zipfile.ZipFile(nested, "w") as archive:
            archive.writestr("same.csv", "x\n1\n")
        package = self.make_zip(
            "example.zip", {"child.zip": nested.getvalue(), "same.csv": "x\n1\n"}
        )
        result = inspect_zip(package, self.store)
        self.assertEqual(result["resources"][1]["sha256"], result["resources"][2]["sha256"])
        self.assertEqual(inspect_zip(package, self.store), result)
        self.assertEqual(inspect_profiles(result, self.store)["resources"][1]["rows"], 1)

    def test_unsafe_members_and_expansion(self):
        package = self.make_zip("unsafe.zip", {"../escape": "data"})
        with self.assertRaisesRegex(ValueError, "Unsafe ZIP member"):
            inspect_zip(package, self.store)
        safe = self.make_zip("oversize.zip", {"file.txt": "ABCDE"})
        with self.assertRaisesRegex(ValueError, "expansion limit"):
            inspect_zip(safe, self.store, Limits(member=4))
        self.assertFalse((self.root / "escape").exists())

    def test_malformed_and_unknown_rows_are_accounted(self):
        package = self.make_zip("partial.zip", {"a.jsonl": '{"a":1}\n{bad\n', "b.pdf": "PDF"})
        data = inspect_profiles(inspect_zip(package, self.store), self.store)
        self.assertEqual(data["resources"][0]["readability"], {"readable": 1, "read_error": 1})
        self.assertEqual(data["resources"][1]["format"], "pdf")

    def test_integrates_enrichment_and_ambiguity_and_replays(self):
        base, output = self.root / "base.sqlite", self.root / "work.sqlite"
        with closing(sqlite3.connect(base)) as db, db:
            ensure_schema(db)
            db.execute("CREATE TABLE s65_observation(payload_sha256 TEXT)")
            CatalogBuilder(db).add(
                "historical",
                "001",
                {"display_name": "Gestión Jardines SL", "email": "oficina@example.org"},
                forced_type="administrator",
                level="C",
            )
        original = digest(base)
        content = (
            "display_name,role,email,identity_review\n"
            "Gestión Jardines SL,administrator,oficina@example.org,false\n"
            "Entidad pendiente SL,auxiliary,,true\n"
        ).encode()
        package = self.make_zip("people.zip", {"people.csv": content})
        data = inspect_zip(package, self.store)
        approved = {
            hashlib.sha256(content).hexdigest(): {
                "url": "https://example.org/source",
                "terms": "CC BY 4.0",
                "adapter": "professionals_v1",
            }
        }
        plan = estimate(data, self.store, base, approved)
        self.assertEqual(plan["estimates"], {"enriched": 1, "identity_review": 1})
        report = integrate(data, self.store, base, output, approved)
        self.assertEqual(report["states"], plan["estimates"])
        self.assertEqual(report["status"], "partial")
        before_replay = digest(output)
        self.assertEqual(integrate(data, self.store, base, output, approved)["replay_new_rows"], 0)
        self.assertEqual(digest(output), before_replay)
        self.assertEqual(digest(base), original)
        with closing(sqlite3.connect(output)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM commercial_entity").fetchone()[0], 1)
            self.assertEqual(verify(db)["integrity"], "ok")
        with self.assertRaisesRegex(ValueError, "independent"):
            integrate(data, self.store, base, base, approved)

    def test_refuses_arbitrary_existing_destination(self):
        base, output = self.root / "base.sqlite", self.root / "unexpected.sqlite"
        for path in (base, output):
            with closing(sqlite3.connect(path)) as db:
                db.execute("CREATE TABLE example(x)")
        snapshot = digest(output)
        package = self.make_zip("safe.zip", {"a.txt": "text"})
        with self.assertRaisesRegex(ValueError, "registered work"):
            integrate(inspect_zip(package, self.store), self.store, base, output, {})
        self.assertEqual(digest(output), snapshot)

    def test_check_does_not_download_and_keeps_validators(self):
        class Response(io.BytesIO):
            headers = {"ETag": "cached", "Last-Modified": "Wed, 09 Dec 2026 10:00:00 GMT"}

        opener = Mock(side_effect=lambda *a, **kw: Response(b"not read by HEAD"))
        first = remote(SOURCE, self.store, opener=opener)
        second = remote(SOURCE, self.store, opener=opener)
        self.assertEqual(first["status"], "unknown_no_prior_validator")
        self.assertEqual(second["status"], "unchanged")
        request = opener.call_args.args[0]
        self.assertEqual(request.method, "HEAD")
        self.assertEqual(request.get_header("If-none-match"), "cached")
        self.assertNotIn("download", json.loads((self.store / f"{SOURCE}.json").read_bytes()))

    def test_decimal_representation_is_exact_and_scoped(self):
        self.assertEqual(
            representation_key({"amount_eur": "1.0"}), representation_key({"amount_eur": 1})
        )
        self.assertNotEqual(representation_key({"number": "01"}), representation_key({"number": 1}))
        self.assertNotEqual(
            representation_key({"amount_eur": "1.001"}), representation_key({"amount_eur": 1})
        )
