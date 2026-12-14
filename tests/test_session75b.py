"""Regression tests for the map against the real public projection."""

from io import BytesIO
import math
from pathlib import Path
import unittest
from fastapi.testclient import TestClient
from PIL import Image
import shapely as sh
import numpy as np
from api.main import app
from api.spatial import COLORS, project, tile_bounds


@unittest.skipUnless(Path("data/public/s75b/public.sqlite").is_file(), "generar catálogo S75B")
class MapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app).__enter__()
        cls.db = app.state.catalog

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    def test_view_and_border(self):
        box = (-3.7228631973266606, 40.41101269430034, -3.681106567382813, 40.4370180276586)
        rows = self.db.rows("select id,shape from parcel where code='28079'")
        geoms = sh.from_geojson(np.asarray([r["shape"] for r in rows], dtype=object))
        truth = {r["id"] for r, hit in zip(rows, sh.intersects(geoms, sh.box(*box))) if hit}
        self.assertGreater(len(truth), 8000)
        self.assertEqual(set(self.db.map.window("28079", None, box)), truth)
        result = self.client.get(
            "/map/view", params=dict(code="28079", bbox=",".join(map(str, box)))
        ).json()
        self.assertEqual(result["total"], len(truth))
        self.assertEqual(len(result["items"]), 32)
        edge = (-3.70547, 40.42444, -3.70535, 40.42467)
        self.assertIn("0353229VK4705C", self.db.map.window("28079", None, edge))
        self.assertNotIn("0353229VK4705C", self.db.map.window("28074", None, edge))

    def test_authoritative_pick(self):
        for ref, code, grade in [
            ("0353229VK4705C", "28079", "E"),
            ("1522402VK3612S", "28074", "D"),
        ]:
            row = self.db.detail(ref)[0]
            self.assertEqual(row["grade"], grade)
            g = self.client.get("/map/geometry/" + ref, params={"code": code})
            self.assertTrue(sh.from_geojson(g.text).covers(sh.Point(row["lon"], row["lat"])))
            self.assertIn(ref, self.db.map.hit(code, grade, row["lon"], row["lat"]))
            self.assertFalse(self.db.map.hit(code, "A", row["lon"], row["lat"]))
            self.assertTrue(row["whole"])
        self.assertIsNone(self.db.detail("1522402VK3612S")[0]["address"])
        self.assertEqual(
            self.db.detail("0353229VK4705C")[0]["address"], "CALLE DE CASTO PLASENCIA 13"
        )
        self.assertEqual(
            self.client.get("/map/geometry/0353229VK4705C?code=28074").status_code, 404
        )

    def test_density(self):
        z = 11
        for code in self.db.codes:
            w, s, e, n = self.db.stats(code)[0]["bounds"]
            (x0, y0), (x1, y1) = (project(np.array([[w, n], [e, s]])) * 2**z).astype(int)
            count = sum(
                self.db.map.density(code, None, z, x, y).sum()
                for x in range(x0, x1 + 1)
                for y in range(y0, y1 + 1)
            )
            self.assertEqual(count, self.db.stats(code)[0]["parcels"])

    def test_palette_and_filters(self):
        self.assertEqual(
            self.db.rows("select count(*) n from parcel where grade is not null and whole=0")[0][
                "n"
            ],
            0,
        )
        for grade in "ABCDEFG":
            p = self.db.rows(
                "select id,lon,lat from parcel where code='28079' and grade=? limit 1", (grade,)
            )[0]
            z = 18
            x, y = map(math.floor, project(np.array([[p["lon"], p["lat"]]]))[0] * 2**z)
            box = tile_bounds(z, x, y)
            ids = self.db.map.window("28079", grade, box)
            self.assertIn(p["id"], ids)
            self.assertEqual({r["grade"] for r in self.db.by_ids(ids)}, {grade})
            path = f"/map/tiles/{z}/{x}/{y}.png?code=28079&grade={grade}"
            res = self.client.get(path)
            self.assertEqual(int(res.headers["x-features"]), len(ids))
            self.assertLess(len(res.content), 300000)
            im = Image.open(BytesIO(res.content)).convert("RGBA")
            self.assertEqual(im.size, (256, 256))
            target = np.array(list(bytes.fromhex(COLORS[grade][1:])))
            self.assertTrue((abs(np.asarray(im)[:, :, :3] - target).max(axis=2) < 10).any())
            self.assertEqual(self.client.get(path).content, res.content)

    def test_limits(self):
        for url in (
            "/map/view?code=28079&bbox=nan,1,2,3",
            "/map/tiles/29/0/0.png?code=28079",
            "/map/tiles/12/-1/0.png?code=28079",
            "/map/pick?code=28079&lon=-3&lat=40&grade=X",
        ):
            self.assertEqual(self.client.get(url).status_code, 422)
        self.assertEqual(self.db.map.tile.cache_info().maxsize, 384)
