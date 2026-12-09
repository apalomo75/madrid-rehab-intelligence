"""Regression tests for S65 admission and documentary reconciliation."""

import sqlite3
import unittest
from contextlib import closing

from madrid_rehab.bdns import normalize_nif
from madrid_rehab.session65_administrative import (
    SCHEMA,
    action_matches,
    award_match,
    checked_amount,
    checked_date,
    classify,
    community_ref_key,
    reference_community,
)


class AdministrativeTests(unittest.TestCase):
    def test_budget_and_administrative_stages_stay_separate(self):
        self.assertEqual(
            classify("", "primera_fase_autorizada", "Planificacion_Madrid_2027.csv"),
            "budget_proposal_or_phase",
        )
        self.assertEqual(classify("ayudas", "exclusion_definitiva", "f"), "aid_observation")
        self.assertEqual(classify("concesiones_agregadas", "", "f"), "aid_aggregate")
        self.assertEqual(
            classify("concesion_demanial_no_subvencion", "demanial", "f"), "license_or_demanial_act"
        )
        self.assertEqual(classify("ite_obligacion", "historica", "f"), "inspection_or_obligation")

    def test_dates_and_amounts_reject_ambiguous_values(self):
        self.assertEqual(checked_date("2024-02-29"), "2024-02-29")
        self.assertIsNone(checked_date("2026"))
        self.assertIsNone(checked_date("2023-02-29"))
        self.assertEqual(checked_amount("1.234,56 €"), 123456)
        self.assertEqual(checked_amount("1234.56"), 123456)
        self.assertIsNone(checked_amount("1.2.34,56"))
        self.assertIsNone(checked_amount("~2500"))
        self.assertIsNone(checked_amount("-250.00"))

    def test_exact_documentary_overlap_requires_document_and_reference(self):
        url = "https://datos.madrid.es/dataset/documento"
        index = {("reference", url, "abc 23"): {("observation", "baseline:0001")}}
        self.assertEqual(
            action_matches(index, {"expediente": "ABC/23"}, f"{url}#page=5", None, ""),
            [("observation", "baseline:0001", "same_document_and_reference")],
        )
        self.assertEqual(action_matches(index, {"expediente": "ABC/23"}, url + "2", None, ""), [])
        self.assertEqual(action_matches(index, {}, url, None, "Calle Mayor 10"), [])

    def test_award_reference_does_not_promote_a_candidate(self):
        coordinates = ("H00000000", 100, "2023-04-04")
        indexes = ({"23": {"bdns:23"}}, {coordinates: {"bdns:24"}}, {})
        self.assertEqual(
            award_match(indexes, "SB23", "", "", "", None, ""),
            (None, "unreconciled_source_observation"),
        )
        self.assertEqual(
            award_match(indexes, "SB23", "", "", *coordinates),
            ("bdns:24", "unique_h_amount_date_candidate_s64"),
        )
        self.assertEqual(award_match(indexes, "23", "", "", *coordinates), (None, "ambiguous_s64"))

    def test_community_admission_preserves_indeterminate_references(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(
                "CREATE TABLE s65_observation(observation_id TEXT PRIMARY KEY);"
                "CREATE TABLE community(nif TEXT PRIMARY KEY, name TEXT NOT NULL);"
            )
            db.executescript(SCHEMA)
            identifier = "H00000000"
            self.assertEqual(normalize_nif(identifier), identifier)
            self.assertEqual(
                reference_community(db, "a", identifier, identifier, "", "", "", False),
                ("valid_h_document_unverified", None),
            )
            self.assertEqual(db.execute("SELECT count(*) FROM community").fetchone()[0], 0)
            self.assertEqual(
                reference_community(db, "b", identifier, identifier, "", "", "", True),
                ("valid_h_sourced", None),
            )
            self.assertEqual(db.execute("SELECT count(*) FROM community").fetchone()[0], 1)
        self.assertIsNone(community_ref_key("Comunidad de propietarios", "Madrid", ""))
        self.assertIsNotNone(community_ref_key("Comunidad de propietarios", "Madrid", "Mayor 10"))


if __name__ == "__main__":
    unittest.main()
