"""Checks on official evidence scope, status, horizon and amount reconciliation."""

from datetime import date
from unittest import TestCase

from madrid_rehab.session45_funding import (
    CATALOG,
    STATUS_LABELS,
    funding_for_area,
    funding_status_label,
)


class FundingCatalogTest(TestCase):
    def setUp(self):
        self.by_id = {program.identifier: program for program in CATALOG}

    def test_program_uniqueness_and_annual_amounts(self):
        self.assertEqual(len(self.by_id), len(CATALOG))
        for program in CATALOG:
            with self.subTest(program=program.identifier):
                self.assertIn(program.status, STATUS_LABELS)
                self.assertTrue(program.url.startswith("https://"))
                self.assertLessEqual(program.published_on or program.checked_on, program.checked_on)
                if program.annual_budget_eur:
                    self.assertEqual(
                        sum(amount for _, amount in program.annual_budget_eur),
                        program.budget_eur,
                    )
                    self.assertEqual(
                        tuple(year for year, _ in program.annual_budget_eur),
                        program.budget_years,
                    )
                self.assertTrue(
                    set(program.partial_municipality_codes).issubset(program.municipality_codes)
                )

    def test_horizon_union_and_open_window(self):
        grants_2027 = set(funding_for_area(2027))
        grants_2028 = set(funding_for_area(2028))
        self.assertEqual(set(funding_for_area(None)), grants_2027 | grants_2028)
        applications_2027 = {
            program.identifier for program in grants_2027 if program.accepts_applications(2027)
        }
        self.assertEqual(applications_2027, {"BDNS-940275"})
        self.assertFalse(any(program.accepts_applications(2028) for program in grants_2028))
        incident = self.by_id["BDNS-940275"]
        self.assertTrue(incident.accepts_applications(2027, date(2027, 1, 11)))
        self.assertFalse(incident.accepts_applications(2027, date(2027, 1, 12)))
        self.assertNotIn(self.by_id["LIRPF-DA50-3"], grants_2028)

    def test_municipal_and_submunicipal_context_does_not_allocate_budget(self):
        incident = self.by_id["BDNS-940275"]
        self.assertIn(incident, funding_for_area(2027, "28008"))
        self.assertIn(incident, funding_for_area(2027, "28054"))
        self.assertIn("28054", incident.partial_municipality_codes)
        self.assertNotIn(incident, funding_for_area(2027, "28079"))
        rehabilita = self.by_id["BDNS-908939"]
        self.assertIn(rehabilita, funding_for_area(2028, "28079", "10", "104"))
        self.assertNotIn(rehabilita, funding_for_area(2028, "28106"))
        transforma = self.by_id["BOCM-20260615-44"]
        self.assertIn(transforma, funding_for_area(2027, "28079", "10", "104"))
        self.assertNotIn(transforma, funding_for_area(2027, "28079", "10", "105"))
        self.assertNotIn(transforma, funding_for_area(2027, "28079", "01"))
        regional = self.by_id["CAM-PROYECTO-2027-REHABILITAR"]
        for code in ("28008", "28079", "28106"):
            self.assertIn(regional, funding_for_area(2027, code))
        self.assertEqual(regional.territory_scope, "regional")
        self.assertEqual(regional.municipality_codes, ())
        self.assertEqual(regional.budget_eur, 112_000_000)

    def test_labels_and_invalid_filters(self):
        self.assertEqual(funding_status_label("open", "en"), "Call open")
        self.assertNotEqual(
            self.by_id["BDNS-940275"].localized("description", "en"),
            self.by_id["BDNS-940275"].description,
        )
        with self.assertRaises(ValueError):
            funding_for_area(2026)
        with self.assertRaises(ValueError):
            funding_for_area(2027, district="10")
