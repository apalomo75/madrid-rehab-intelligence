import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from madrid_rehab import session47_bdns as s47


class CampaignTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.progress = {
            "attempted_nifs": ["prior"],
            "completed": {"prior": {"grants": [], "issues": {}}},
            "failures": {},
            "requests_total": 1,
        }
        self.annex = {"records": [{"nif": k} for k in ("prior", "one", "two")]}
        self.client = type("Client", (), {"requests": 0})()

    def test_checkpoint_counts_and_skips_prior(self):
        def capture(_annex, progress, *, client, limit, eligible_nifs):
            self.assertNotIn("prior", eligible_nifs)
            for nif in sorted(eligible_nifs)[:limit]:
                client.requests += 1
                progress["attempted_nifs"].append(nif)
                progress["completed"][nif] = {"grants": [], "issues": {}}
                yield progress

        with patch.object(s47.s46, "capture", side_effect=capture):
            s47.query(self.annex, self.progress, client=self.client, root=self.root, limit=2)
        self.assertEqual(self.progress["requests_total"], 3)
        self.assertEqual(len(self.progress["completed"]), 3)
        self.assertTrue((self.root / "checkpoint.json").is_file())

    def test_anomalous_response_does_not_count_and_stops(self):
        def capture(_annex, progress, *, client, limit, eligible_nifs):
            del limit, eligible_nifs
            client.requests += 1
            progress["attempted_nifs"].append("one")
            progress["completed"]["one"] = {
                "grants": [],
                "issues": {"fila_no_utilizable": 1},
            }
            yield progress
            self.fail("continued after anomaly")

        with patch.object(s47.s46, "capture", side_effect=capture) as mocked:
            s47.query(self.annex, self.progress, client=self.client, root=self.root, limit=2)
            s47.query(self.annex, self.progress, client=self.client, root=self.root, limit=2)
        self.assertEqual(mocked.call_count, 1)
        self.assertNotIn("one", self.progress["completed"])
        self.assertEqual(self.progress["session47_stop"], ["respuesta_con_incidencias"])
