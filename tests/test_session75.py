"""Public HTTP contracts, separation and real projection checks."""

from contextlib import closing

import json
from shapely.geometry import shape, box
from pathlib import Path
import os
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from api.main import app
from api.catalog import Catalog, files


class Isolation(unittest.TestCase):
    def test_private_root(self):
        with patch.dict(os.environ, MRI_PUBLIC_DIR="data/private/session_74"):
            with self.assertRaises(ValueError):
                files()

    def test_bad_pin(self):
        with patch.dict(os.environ, MRI_PUBLIC_SHA256="0" * 64):
            with self.assertRaises(ValueError):
                Catalog()

    @unittest.skipUnless(sys.platform == "linux", "Landlock Linux")
    def test_landlock(self):
        # Verify denial on a harmless repository file outside the public allowlist.
        subprocess.run(
            [
                sys.executable,
                "-B",
                "-c",
                """from api.serve import restrict
from api.catalog import Catalog
restrict()
assert Catalog().cities('Madrid')
try: open('AGENTS.md')
except PermissionError: pass
else: raise AssertionError('missing OS isolation')
""",
            ],
            check=True,
        )


@unittest.skipUnless(Path("data/public/s75b/public.sqlite").is_file(), "generar catálogo S75")
class PublicAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app).__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    def test_integrity(self):
        path, manifest = files()
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            self.assertEqual(db.execute("pragma integrity_check").fetchall(), [("ok",)])
            self.assertEqual(db.execute("pragma foreign_key_check").fetchall(), [])
            self.assertEqual(
                dict(db.execute("select code,count(*) from parcel group by code")),
                json.loads(manifest.read_text())["parcels"],
            )
            self.assertEqual(
                db.execute(
                    "select count(*) from parcel where whole>total or (grade is not null and whole=0)"
                ).fetchone()[0],
                0,
            )
            self.assertEqual(
                [x[1] for x in db.execute("pragma table_info(parcel)")],
                ["id", "code", "lon", "lat", "shape", "total", "whole", "grade", "observed"],
            )
            self.assertEqual(
                db.execute("select count(*) from address where label like '%@%'").fetchone()[0], 0
            )

    def test_stats(self):
        self.assertEqual(self.client.get("/health").json()["version"], "75.2")
        self.assertEqual(len(self.client.get("/municipalities").json()), 6)
        self.assertEqual(self.client.get("/municipalities?q=alcala").json()[0]["code"], "28005")
        self.assertEqual(self.client.get("/stats?code=28079").json()["parcels"], 113473)
        self.assertEqual(len(self.client.get("/openapi.json").json()["paths"]), 12)

    def test_search(self):
        def lookup(q):
            return self.client.get("/search", params={"code": "28079", "q": q}).json()["items"]

        a = lookup("Avenida de Cordoba 3 C")
        self.assertTrue(a)
        self.assertEqual(a, lookup("AV de Córdoba 3C"))
        self.assertTrue(all(r["match"].endswith("3 C") for r in a))
        self.assertEqual(lookup("' OR 1=1 --"), [])
        self.assertEqual(lookup(a[0]["id"])[0]["id"], a[0]["id"])
        self.assertEqual(self.client.get("/search?code=28065&q=Mayor").json()["items"], [])

    def test_pagination_and_grade(self):
        path = "/parcels?code=28079&bbox=-3.705,40.421,-3.699,40.426&limit=2&grade=E"
        a = self.client.get(path).json()
        b = self.client.get(path + "&offset=2").json()
        self.assertEqual(a["next"], 2)
        self.assertEqual(len({r["id"] for r in a["items"] + b["items"]}), 4)
        for r in a["items"]:
            self.assertTrue(shape(r["shape"]).intersects(box(-3.705, 40.421, -3.699, 40.426)))
            self.assertIn("shape", r)
            link = "/parcels/" + r["id"]
            self.assertEqual(self.client.get(link + "/energy").json()["grade"], "E")
            self.assertGreaterEqual(len(self.client.get(link + "/evidence").json()), 2)
            self.assertEqual(
                set(self.client.get(link).json()),
                {"id", "code", "lon", "lat", "whole", "total", "grade", "address", "observed"},
            )

    def test_rejections(self):
        for q in [
            "limit=401",
            "offset=-1",
            "bbox=NaN,1,2,3",
            "bbox=0,0,1,1",
            "grade=secret",
            "bbox=4,1,2,1",
        ]:
            r = self.client.get("/parcels?code=28079&" + q)
            self.assertEqual(r.status_code, 422)
            self.assertNotIn("secret", r.text)
        for path in ["/stats?code=28999", "/parcels/AAAAAAAAAAAAAA", "/private", "/manifest.json"]:
            self.assertEqual(self.client.get(path).status_code, 404)
        self.assertNotIn(
            "access-control-allow-origin",
            self.client.get("/health", headers={"Origin": "https://example.org"}).headers,
        )
