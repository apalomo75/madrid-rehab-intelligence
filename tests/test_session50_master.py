import unittest

from madrid_rehab import session50_master


class Session50ValidationTests(unittest.TestCase):
    def test_community_rows_require_valid_unique_h_nif_and_source_ids(self):
        rows = [
            {
                "nif": "H12345674",
                "source_row_id": "row-1",
                "expediente_id": "exp-1",
                "application_id": "app-1",
                "amount_cents": 100,
                "address": "Calle 1",
                "municipality": "Madrid",
                "source_url": "https://example.test/source.pdf",
            }
        ]
        metrics = session50_master._validate_community_rows(rows, set())
        self.assertEqual(metrics["unique_h_nifs"], 1)
        self.assertEqual(metrics["new_community_nifs"], 1)
        with self.assertRaises(ValueError):
            session50_master._validate_community_rows(rows + rows, set())

    def test_administrator_candidates_require_known_source_ids(self):
        payload = {
            "schema_version": "1.0",
            "records": [{"candidate_id": "candidate-1", "source_local_id": "local-1", "status": "candidate"}],
        }
        metrics = session50_master._validate_admin_payload(payload, {"local-1"})
        self.assertEqual(metrics["candidate_rows_pending"], 1)
        with self.assertRaises(ValueError):
            session50_master._validate_admin_payload(payload, set())

    def test_rehabilitator_rows_need_https_site_and_evidence(self):
        payload = {
            "schema_version": "1.0",
            "companies": [
                {"source_id": "candidate-1", "official_site": "https://example.test", "evidence": [{"url": "https://example.test/evidence"}]}
            ],
        }
        metrics = session50_master._validate_rehabilitator_payload(payload, set())
        self.assertEqual(metrics["confirmed_new_entities"], 0)
        payload["companies"][0]["official_site"] = "http://example.test"
        with self.assertRaises(ValueError):
            session50_master._validate_rehabilitator_payload(payload, set())


if __name__ == "__main__":
    unittest.main()
