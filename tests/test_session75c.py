import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from api import main


class Beta(unittest.TestCase):
    def test_https_origin_required(self):
        env = dict(os.environ, MRI_ENV="production", MRI_ORIGINS="http://example.org")
        result = subprocess.run(
            [sys.executable, "-c", "import api.main"], env=env, capture_output=True
        )
        self.assertIn(b"Origen", result.stderr)

    def test_rate(self):
        with (
            patch.object(main, "tokens", 0),
            patch.object(main, "last", 5),
            patch.object(main, "monotonic", return_value=5),
        ):
            self.assertFalse(main.admit())

    @unittest.skipUnless(Path("data/public/s75b/public.sqlite").exists(), "S75B")
    def test_production_errors(self):
        from fastapi.testclient import TestClient

        with patch.object(main, "production", True), TestClient(main.app) as client:
            self.assertEqual(client.get("/health?x=" + "z" * 1025).status_code, 414)
            with patch.object(main, "admit", return_value=False):
                self.assertEqual(client.get("/municipalities").status_code, 429)
            with patch.object(
                main.app.state.catalog, "cities", side_effect=RuntimeError("secret_value")
            ):
                response = client.get("/municipalities")
                self.assertEqual(response.status_code, 503)
                self.assertNotIn("secret_value", response.text)
