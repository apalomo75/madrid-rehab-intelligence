import csv
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from madrid_rehab import session72_campaigns as campaigns
from madrid_rehab.acquisition.documentary import normalize
from madrid_rehab.acquisition.engine import approvals


class Session72Tests(unittest.TestCase):
    def test_public_pointer_does_not_export_private_query_or_identity(self):
        self.assertTrue(campaigns.public_pointer("https://www.bocm.es/publication"))
        for url in (
            "https://www.bocm.es/publication?id=private",
            "https://www.bocm.es@untrusted.example/publication",
            "http://www.bocm.es/publication",
            "https://www.bocm.es/publication#private",
        ):
            self.assertEqual(campaigns.public_pointer(url), "")

    def test_archive_roundtrip_and_closed_queue_has_no_export(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(campaigns, "OUT", Path(directory)):
                result = campaigns.write_package("D", [], 2, "communities_v1", ["nif"], 2)
                self.assertEqual(result["status"], "no_shareable_targets")
                with zipfile.ZipFile(Path(directory) / "D.zip") as archive:
                    self.assertIsNone(archive.testzip())
                    self.assertEqual(
                        list(csv.DictReader(archive.read("targets.csv").decode().splitlines())), []
                    )

    def test_territory_return_accepts_qualified_parcel(self):
        data = {
            "kind": "rc14",
            "key": "12345678901234",
            "status": "referencia_publicada",
            "payload": {"ine": "28079"},
        }
        row, state = normalize(
            data, {"adapter": "territory_v1", "url": "https://www.catastro.hacienda.gob.es/"}
        )
        self.assertEqual(state, "documentary_integrated")
        self.assertEqual(row["key"], "28079:12345678901234")
        self.assertEqual(approvals(None), {})
