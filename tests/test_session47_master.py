import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from madrid_rehab import session47_master as master

NIF = "H00000000"  # Synthetic checksum fixture, never sent to any service.
URL = "https://example.test/official"


def sample(**edits):
    return {
        "source": "official",
        "source_id": "case",
        "nif": NIF,
        "call_id": "1234",
        "amount_cents": 4200,
        "granted_on": "2023-10-01",
        "state": "granted",
        **edits,
    }


class MasterTests(unittest.TestCase):
    def setUp(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript(master.SCHEMA)
        self.master = master.Master(db, {"municipality:28079": {}})

    def test_exact_award_requires_agreement_and_unique_official_signature(self):
        db = self.master
        nif = db.community(NIF, "Community fixture")
        self.assertEqual(nif, NIF)
        db.grant(
            "bdns",
            "one",
            "bdns:one",
            "1234",
            nif,
            4200,
            "2023-10-01",
            "granted",
            URL,
            "2023-12-01",
            {},
            "approved_grant",
        )
        self.assertEqual(
            master._official_crosswalk(db, [sample()]), {("official", "case"): "bdns:one"}
        )
        self.assertEqual(master._official_crosswalk(db, [sample(granted_on="2023-09-30")]), {})
        self.assertEqual(master._official_crosswalk(db, [sample(), sample(source_id="other")]), {})
        self.assertEqual(db.scalar("SELECT count(*) FROM review_candidate"), 2)

    def test_equal_unknown_address_text_does_not_merge_and_parcel_requires_municipality(self):
        db = self.master
        for item in ("case_one", "case_two"):
            receipt = db.observe("annex", item, "community", NIF, URL, "2023-01-01", {})
            db.location(receipt, URL, "2023-01-01", "Some street 12", "28000", None, None, nif=NIF)
        self.assertEqual(db.scalar("SELECT count(*) FROM property"), 2)
        with self.assertRaisesRegex(ValueError, "parcel"):
            db.location(
                receipt,
                URL,
                "2023-01-01",
                "Some street 12",
                "28000",
                None,
                "A" * 14,
                nif=NIF,
            )

    def test_distinct_observations_keep_approved_and_reviewed_amounts(self):
        db = self.master
        nif = db.community(NIF, "Community fixture")
        for source, amount, kind in (
            ("official", 4100, "reviewed_municipal_grant"),
            ("bdns", 4200, "approved_grant"),
        ):
            db.grant(
                source,
                "award",
                "bdns:one",
                "1234",
                nif,
                amount,
                "2023-10-01",
                "granted",
                URL,
                "2023-12-01",
                {},
                kind,
            )
        self.assertEqual(db.scalar("SELECT count(*) FROM grant_event"), 1)
        self.assertEqual(db.scalar("SELECT count(DISTINCT amount_cents) FROM grant_observation"), 2)

    def test_public_and_existing_output_rejected_before_private_reads(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "db"
            report = Path(tmp) / "report"
            with (
                patch.dict(os.environ, {"MADRID_REHAB_PUBLIC": "1"}),
                patch.object(master, "_geography", side_effect=AssertionError),
            ):
                with self.assertRaises(ValueError):
                    master.build(output, report)
            output.touch()
            with patch.dict(os.environ, {"MADRID_REHAB_PUBLIC": "0"}):
                with self.assertRaises(FileExistsError):
                    master.build(output, report)
