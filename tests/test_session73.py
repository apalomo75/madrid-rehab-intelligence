import os
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from madrid_rehab import session73_restore as restore
from madrid_rehab.s71_web_data import Catalog, enabled
from madrid_rehab.session73_campaigns import project


class Session73Tests(unittest.TestCase):
    def test_public_flag_overrides_archive_opt_in(self):
        with patch.dict(os.environ, {"MADRID_REHAB_S71": "1", "MADRID_REHAB_PUBLIC": "1"}):
            self.assertFalse(enabled())

    def test_actual_s71_bounded_portal_queries(self):
        catalog = Catalog()
        if not catalog.path.exists():
            self.skipTest("S71 private fixture absent")
        self.assertTrue(catalog.ready())
        self.assertEqual(catalog.coverage()[1]["exact_source_bridge"], 24723)
        self.assertEqual(catalog.portals("28079", "%")[0], [])
        rows, _ = catalog.portals("28079")
        self.assertEqual(len(rows), 500)
        known = rows[0]
        self.assertTrue(catalog.portals("28079", known["identifier"])[0])
        events, _ = catalog.events("28079", f"{known['namespace']}:{known['identifier']}")
        self.assertTrue(events)
        with catalog.connect() as db, self.assertRaisesRegex(sqlite3.OperationalError, "readonly"):
            db.execute("CREATE TABLE forbidden(x)")

    def test_corporate_projection_excludes_reserved_and_never_exports_address(self):
        row = dict(
            entity_id="test",
            entity_type="administrator",
            possible_duplicate=False,
            tax_values=1,
            legal_names=1,
            phone=True,
            email=True,
            website=True,
            address_known=False,
            municipality="Madrid",
            family="administrators",
            address="private example",
            case_id="private example",
        )
        approved = dict(
            url="https://datos.madrid.es/portal/example",
            published_name="Empresa Sintética SL",
            municipality="Madrid",
            terms="CC BY 4.0",
        )
        self.assertIsNone(project(row, approved, {"test"}))
        group, result = project(row, approved, set())
        self.assertEqual(group, "location")
        self.assertNotIn("address", result)
        self.assertNotIn("case_id", result)

    def test_numbered_archive_round_trip(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "backup.sqlite"
            source.write_bytes(bytes(range(256)) * 3)
            manifest = root / "s72.json"
            manifest.write_text(
                restore.json.dumps(
                    {
                        "sqlite_backup": {
                            "path": str(source),
                            "status": "verified",
                            "kind": "sqlite_backup",
                            "sha256": restore.digest(source),
                            "bytes": source.stat().st_size,
                        },
                        "dependencies": [],
                    }
                )
            )
            output = root / "result"
            with patch.object(restore, "MANIFEST", manifest):
                restore.build(output, 100)
            result = restore.verify(output)
            self.assertEqual(result["files_verified"], 1)
            self.assertGreater(result["volumes_verified"], 1)


if __name__ == "__main__":
    unittest.main()
