"""Territorial grant aggregation regressions and local snapshot audit."""

import tempfile
import unittest
from pathlib import Path

import pandas as pd
import shapely as sh
from shapely.geometry import shape

from madrid_rehab import territorial_summary as territory


def fixture_territories():
    result = {}
    for level, code, district in [
        ("municipality", "28079", None),
        ("district", "10", "10"),
        ("neighborhood", "104", "10"),
        ("neighborhood", "105", "10"),
    ]:
        key = f"{level}:{code}"
        result[key] = {
            "territory_id": key,
            "territory_level": level,
            "territory_name": code,
            "district_code": district,
            "municipality_code": "28079",
        }
    return result


def fixture_facts():
    return pd.DataFrame(
        {
            "case_id": ["A", "A", "A", "B"],
            "parcel_ref14": ["p1", "p2", "p2", "p1"],
            "municipality_code": ["28079"] * 4,
            "district_code": ["10"] * 4,
            "neighborhood_code": ["104", "105", "105", "104"],
            "programme": ["P1"] * 4,
            "year": [None] * 4,
            "amount_cents": [222_022, 222_022, 222_022, 0],
            "updated": ["2026-07-20"] * 4,
        }
    )


def row_at(rows, key, source=None, kind="source_total", programme=None):
    return next(
        row
        for row in rows
        if row["territory_id"] == key
        and row["aggregation"] == kind
        and row["programme"] == programme
        and (source is None or row["source"] == source)
    )


class TestTerritorialSummary(unittest.TestCase):
    def test_deduplicated_amounts_distinguish_unknown_from_observed_zero(self):
        results = territory.aggregate(fixture_facts(), "prtr", fixture_territories())
        total = row_at(results, "municipality:28079")
        district = row_at(results, "district:10")
        aluche = row_at(results, "neighborhood:104")
        campamento = row_at(results, "neighborhood:105")
        for row in (total, district):
            self.assertEqual(row["confirmed_cases"], 2)
            self.assertEqual(row["confirmed_parcels"], 2)
            self.assertEqual(row["granted_amount_cents"], 222_022)
            self.assertEqual(row["amount_coverage"], 1.0)
        self.assertEqual(aluche["confirmed_cases"], 2)
        self.assertEqual(aluche["confirmed_parcels"], 1)
        self.assertEqual(aluche["granted_amount"], 0.0)
        self.assertEqual(aluche["amount_coverage"], 0.5)
        self.assertEqual(aluche["amount_withheld_multi_area_cases"], 1)
        self.assertEqual(campamento["confirmed_cases"], 1)
        self.assertIsNone(campamento["granted_amount"])
        self.assertEqual(campamento["amount_coverage"], 0.0)
        period = row_at(results, "district:10", kind="period", programme="P1")
        self.assertEqual(period["year_kind"], "unknown")
        self.assertIsNone(period["year"])
        no_p3 = row_at(results, "district:10", kind="programme_total", programme="P3")
        self.assertEqual(no_p3["confirmed_cases"], 0)
        self.assertIsNone(no_p3["granted_amount"])
        self.assertIsNone(no_p3["amount_coverage"])

    def test_unallocated_amount_with_location_uncertainty(self):
        facts = fixture_facts()
        facts.loc[1:2, "neighborhood_code"] = None
        rows = territory.aggregate(facts, "prtr", fixture_territories())
        self.assertEqual(row_at(rows, "district:10")["granted_amount_cents"], 222_022)
        self.assertEqual(row_at(rows, "neighborhood:104")["granted_amount_cents"], 0)

    def test_reject_conflicts_and_noninteger_cents(self):
        data = fixture_facts()
        data.loc[1, "amount_cents"] = 15
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            territory.aggregate(data, "prtr", fixture_territories())
        data = fixture_facts()
        data["amount_cents"] = data["amount_cents"].astype(float) + 0.25
        with self.assertRaisesRegex(ValueError, "cents"):
            territory.aggregate(data, "prtr", fixture_territories())

    def test_file_registration_is_fail_closed_and_invalidates_cache(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            self.assertFalse(territory.summary_ready(root))
            territory.write_json(root / "summary.json", {"rows": []})
            territory.write_json(root / "geometry.geojson", {"type": "FeatureCollection"})
            territory.write_json(
                root / "manifest.json",
                {
                    "schema_version": 1,
                    "files": {
                        name: {
                            "bytes": (root / name).stat().st_size,
                            "sha256": territory.digest(root / name),
                        }
                        for name in territory.OUTPUTS
                    },
                },
            )
            self.assertTrue(territory.summary_ready(root))
            self.assertEqual(territory.load_summary(root)[0], {"rows": []})
            territory.write_json(root / "summary.json", {"rows": [{}]})
            self.assertFalse(territory.summary_ready(root))
            with self.assertRaises(ValueError):
                territory.load_summary(root)

    def test_real_data_coverage_and_geography(self):
        if not territory.DEFAULT.exists():
            self.skipTest("Session 43 real local output unavailable")
        summary, geometry, manifest = territory.load_summary()
        self.assertEqual(manifest["territories"], 154)
        self.assertTrue(all(shape(f["geometry"]).is_valid for f in geometry["features"]))
        self.assertEqual(
            {item["properties"]["territory_id"] for item in geometry["features"]},
            {item["territory_id"] for item in summary["territories"]},
        )
        rows = summary["rows"]
        targets = [
            ("municipality:28079", "plan_rehabilita", 1977, 1919, 21_940_061_419),
            ("municipality:28079", "prtr", 3805, 3300, 12_632_867_363),
            ("municipality:28106", "prtr", 60, None, 202_207_666),
            ("neighborhood:104", "plan_rehabilita", 145, 145, 2_077_471_654),
            ("neighborhood:105", "prtr", 27, 23, 115_407_353),
            ("neighborhood:121", "prtr", 123, 102, 840_390_111),
        ]
        for key, source, cases, parcels, amount in targets:
            row = row_at(rows, key, source)
            self.assertEqual(
                (row["confirmed_cases"], row["confirmed_parcels"], row["granted_amount_cents"]),
                (cases, parcels, amount),
            )
        parla_rows = [r for r in rows if r["municipality_code"] == "28106"]
        self.assertTrue(all(r["territory_level"] == "municipality" for r in parla_rows))
        self.assertTrue(all(r["source"] == "prtr" for r in parla_rows))
        self.assertTrue(all(r["location_quality"] == "municipality_spatial_B" for r in parla_rows))
        self.assertEqual(sh.get_type_id(shape(geometry["features"][0]["geometry"])) in {3, 6}, True)
        self.assertTrue(all(r["year"] is None for r in rows if r["source"] == "prtr"))


if __name__ == "__main__":
    unittest.main()
