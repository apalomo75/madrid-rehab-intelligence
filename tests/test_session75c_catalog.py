"""Private offline checks, skipped in the slim public runtime."""

from importlib.util import find_spec
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path("reports/session_75c")


@unittest.skipUnless(
    find_spec("pyarrow") and (ROOT / "publication_manifest.json").is_file(), "entorno de datos S75C"
)
class Offline(unittest.TestCase):
    def test_incremental(self):
        from madrid_rehab import session75c as module

        with tempfile.TemporaryDirectory() as tmp, module.connect(module.MASTER) as db:
            base = Path(tmp)
            for test in (False, True):
                index = base / str(test)
                index.mkdir()
                policy = base / "policy.csv"
                data = module.POLICY.read_text()
                policy.write_text(
                    data.replace("Comparar métricas reportadas", "Contrastar métricas reportadas")
                    if test
                    else data
                )
                with patch.object(module, "POLICY", policy):
                    rows, audit = module.private_catalog(db, index, ROOT / "private")
                self.assertEqual(len(rows), 49)
                self.assertEqual(audit["changed"], ["audit_indicator"] if test else [])
                self.assertEqual(sum(r["records"] for r in rows), 2378402)

    def test_deny(self):
        from madrid_rehab.session75c import preview, sha
        from madrid_rehab.session75c_release import verify

        with patch.dict("os.environ", {"MADRID_REHAB_PUBLIC": "1"}):
            with self.assertRaises(PermissionError):
                preview(ROOT / "private", "audit_indicator")
        with self.assertRaises(ValueError):
            verify(ROOT, "0" * 64)
        self.assertEqual(verify(ROOT, sha(ROOT / "publication_manifest.json")), ROOT / "beta")
