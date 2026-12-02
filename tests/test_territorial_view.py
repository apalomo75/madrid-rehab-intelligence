import os
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from madrid_rehab import session45_geography as geo
from madrid_rehab import territorial_view as view

SCRIPT = (
    "from madrid_rehab.territorial_view import render_territorial_intelligence\n"
    "render_territorial_intelligence()"
)


class TerritorialViewTests(unittest.TestCase):
    def test_snapshot_failure(self):
        with patch.object(view.territorial_summary, "load_summary", side_effect=ValueError):
            app = AppTest.from_string(SCRIPT).run()
        self.assertFalse(app.exception)
        self.assertTrue(app.warning)
        self.assertFalse(app.metric)

    def test_public_does_not_read_snapshot(self):
        with (
            patch.dict(os.environ, {"MADRID_REHAB_PUBLIC": "1"}),
            patch.object(view.territorial_summary, "load_summary") as read,
        ):
            app = AppTest.from_string(SCRIPT).run()
        self.assertFalse(app.exception)
        read.assert_not_called()

    def test_map_callback_restores_canonical_hierarchy(self):
        area = {
            "territory_level": "neighborhood",
            "district_code": "10",
            "municipality_code": "28079",
        }
        state = {"map": {"selection": {"territory_pick": [{"territory_id": "neighborhood:104"}]}}}
        with patch.object(view.st, "session_state", state):
            view._pick_map("map", {"neighborhood:104": area}, ["neighborhood:104"])
        self.assertEqual(
            tuple(state[view._state_key(key)] for key in view.AREA_KEYS), ("28079", "10", "104")
        )

    @unittest.skipUnless(view.territorial_ready(), "Local territorial snapshot missing")
    def test_regional_historical_reconciliation(self):
        territories, geometry, rows = geo.regional_layer()
        self.assertEqual(len(geometry), 179)
        self.assertEqual(len(territories), 180)
        totals = [row for row in rows if row["aggregation"] == "source_total"]
        regional = next(row for row in totals if row["territory_id"] == geo.REGION)
        municipalities = [row for row in totals if row["territory_id"] != geo.REGION]
        self.assertEqual(len(municipalities), 117)
        for key in ("confirmed_cases", "granted_amount_cents"):
            self.assertEqual(regional[key], sum((row[key] or 0) for row in municipalities))
        self.assertTrue(all(row["confirmed_parcels"] is None for row in municipalities))


if __name__ == "__main__":
    unittest.main()
