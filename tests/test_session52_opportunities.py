import json
import tempfile
import unittest
from pathlib import Path

from madrid_rehab.session52_opportunities import build_outputs


class Session52OpportunityTests(unittest.TestCase):
    def test_build_keeps_dimensions_separate_and_missing_data_null(self):
        need = {
            "checked_on": "2026-12-01",
            "coverage": {"municipality_codes_with_age": ["28079"]},
            "territorial_observations": [
                {
                    "territory_id": "neighborhood:001", "level": "neighborhood", "code": "001",
                    "name": "Test", "objects_pre_1980": 40, "objects_with_usable_year": 50,
                    "year_coverage_share": 1.0, "pre_1980_share_of_dated_residential_objects": 0.95,
                }
            ],
        }
        funding = {"checked_on": "2026-12-01", "programs": [{"id": "x", "name": "X", "sources": []}]}
        summary = {"rows": [{"territory_id": "neighborhood:001", "aggregation": "source_total", "source": "plan_rehabilita", "confirmed_cases": 5}]}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = build_outputs(need, funding, {}, summary, root / "reports", root / "private")
            self.assertEqual(result["territories"], 1)
            ranking = (root / "reports/territorial_ranking.csv").read_text(encoding="utf-8-sig")
            self.assertIn("not_calculated", ranking)
            saturation = (root / "reports/saturation_analysis.csv").read_text(encoding="utf-8-sig")
            self.assertIn("not_demonstrable", saturation)
            prospect = json.loads((root / "private/prospecting_priority_areas.json").read_text())
            self.assertEqual(prospect["areas"][0]["territory_id"], "neighborhood:001")


if __name__ == "__main__":
    unittest.main()
