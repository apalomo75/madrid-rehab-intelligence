import os
import unittest
from unittest.mock import patch

import pandas as pd

from madrid_rehab.session45_potential import (
    Observation,
    _building_counts,
    calculate_potential,
    load_observations,
)


class Session45PotentialTests(unittest.TestCase):
    def test_partial_inputs_keep_absence_and_run_sensitivity_bounds(self):
        observed = Observation(residential=100, dated=90, pre_1980=45, historical_cases=3)
        result = calculate_potential(observed, years=(2027, 2028))
        self.assertIsNone(result.score)
        self.assertAlmostEqual(result.coverage, 0.50)
        self.assertEqual(
            result.components,
            {"funding": None, "need": 50, "history": 30, "ecosystem": None},
        )
        self.assertEqual(result.sensitivity_bounds["baseline"], (21, 71))
        self.assertEqual(result.sensitivity_bounds["need_heavy"], (26, 66))
        self.assertIsNone(result.sensitivity["need_heavy"])

    def test_years_and_multi_year_evidence(self):
        observed = Observation(residential=100, dated=90, pre_1980=45, historical_cases=3)
        annual_only = {2027: 100}
        annual = calculate_potential(observed, years=(2027,), funding=annual_only, ecosystem=20)
        self.assertEqual(annual.score, 63)
        self.assertEqual(annual.sensitivity["funding_heavy"], 68)
        self.assertEqual(annual.sensitivity_bounds["baseline"], (63, 63))
        combined = calculate_potential(
            observed, years=(2027, 2028), funding=annual_only, ecosystem=20
        )
        self.assertIsNone(combined.score)
        combined = calculate_potential(
            observed, years=(2027, 2028), funding={2027: 100, 2028: 50}, ecosystem=20
        )
        self.assertEqual(combined.score, 53)

    def test_units_do_not_bias_normalization_by_size(self):
        small = Observation(residential=100, dated=90, pre_1980=45, historical_cases=3)
        large = Observation(residential=1000, dated=900, pre_1980=450, historical_cases=30)
        conditions = {"years": (2028,), "funding": {2028: 60}, "ecosystem": 60}
        self.assertEqual(
            calculate_potential(small, **conditions), calculate_potential(large, **conditions)
        )

    def test_coverage_gate_and_documented_zero(self):
        observed = Observation(residential=30, dated=29, pre_1980=5, historical_cases=0)
        result = calculate_potential(observed, years=(2028,))
        self.assertIsNone(result.components["need"])
        self.assertEqual(result.components["history"], 0)
        self.assertEqual(result.coverage, 0.20)
        self.assertIsNone(Observation(historical_cases=1).historical_rate)
        with self.assertRaises(ValueError):
            calculate_potential(observed, years=(2029,))
        with self.assertRaises(ValueError):
            calculate_potential(observed, years=(2028,), funding={2028: 101})

    def test_cadastral_objects_are_counted_once_and_retained_at_municipal_level(self):
        frame = pd.DataFrame(
            {
                "building_id": ["b1", "b2", "b3"],
                "use": ["1_residential", "1_residential", "3_industrial"],
                "begin": ["1970-01-01T00:00:00", None, "1960-01-01T00:00:00"],
                "district_code": ["01", None, "01"],
                "neighborhood_code": ["011", None, "011"],
            }
        )
        rows = _building_counts(frame, "28079")
        self.assertEqual(rows["municipality:28079"]["residential"], 2)
        self.assertEqual(rows["district:01"]["residential"], 1)
        self.assertEqual(rows["neighborhood:011"]["pre_1980"], 1)
        self.assertEqual(rows["municipality:28079"]["dated"], 1)
        with self.assertRaises(ValueError):
            _building_counts(pd.concat([frame, frame]), "28079")

    def test_public_loader_exits_before_reading_any_sources(self):
        with (
            patch.dict(os.environ, {"MADRID_REHAB_PUBLIC": "1"}),
            patch(
                "madrid_rehab.session45_potential._load_observations",
                side_effect=AssertionError("unexpected private source read"),
            ),
        ):
            self.assertFalse(load_observations())
