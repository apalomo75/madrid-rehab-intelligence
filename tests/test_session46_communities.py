import os
import unittest
from unittest.mock import patch

from madrid_rehab import bdns
from madrid_rehab import session46_communities as source


def fixture_nif(seed):
    return next(nif for i in range(10) if bdns.normalize_nif(nif := f"H{seed:07d}{i}") is not None)


def annex_row(seed, postcode="28017"):
    content = (
        "                                           COMUNIDAD DE\n"
        f"  10-PRA1-{seed:05d}.0/2023  10/123456.9/23  {fixture_nif(seed)}  "
        f"  CALLE      EJEMPLO  25    {postcode}   NO\n"
        "                                           PROPIETARIOS       90.000,00\n"
    )
    return content


def grant(nif, key, *, call=source.CALL):
    return {
        "id_concesion": str(key),
        "nif_beneficiario": nif,
        "id_convocatoria": call,
        "importe": 9_000_000,
        "fecha_concesion": "2023-12-22",
    }


class SourceTests(unittest.TestCase):
    def test_selective_parse_and_published_address(self):
        text = annex_row(1) + annex_row(2).replace("COMUNIDAD DE", "SIN DENOMINACION")
        records, issues = source.parse_annex(text, "2026-12-01")
        (row,) = records
        self.assertEqual(row["direccion_tipo"], "actuacion")
        self.assertEqual(row["direccion_documentada"], "CALLE EJEMPLO 25")
        self.assertEqual(row["importe_centimos"], 9_000_000)
        self.assertEqual(issues, {"non_h_or_unvalidated_community": 1})
        self.assertNotIn("municipio", row)

    def test_transient_retries_access_denial_stops_and_resume_skips_complete_nifs(self):
        seeds, _ = source.parse_annex(annex_row(1) + annex_row(2) + annex_row(3), "2026-12-01")

        class Client:
            requests = 0

            def by_nif(self, nif):
                self.requests += 1
                answered.append(nif)
                if self.requests == 1:
                    raise bdns.BDNSError("error_red")
                if self.requests == 3:
                    raise bdns.BDNSError("http_429")
                yield []

        progress = {}
        answered = []
        client = Client()
        pause = []
        steps = list(
            source.capture({"records": seeds}, progress, client=client, sleep=pause.append)
        )
        first = answered[0]
        self.assertEqual(answered[:2], [first, first])
        self.assertEqual(len(steps), 2)
        self.assertEqual(pause, [4])
        self.assertEqual(progress["retries"], 1)
        self.assertEqual(progress["completed"][first]["grants"], [])
        self.assertEqual(progress["failures"][answered[-1]], {"http_429": 1})
        answered.clear()
        list(source.capture({"records": seeds}, progress, client=client))
        self.assertNotIn(first, answered)
        self.assertEqual(len(progress["completed"]), 3)

    def test_no_geography_from_postcode_and_suppress_small_cells(self):
        rows, _ = source.parse_annex(annex_row(1) + annex_row(2) + annex_row(3), "2026-12-01")
        progress = {
            "completed": {
                row["nif"]: {"grants": [grant(row["nif"], idx)]} for idx, row in enumerate(rows)
            },
        }
        ledger = []
        report = source.summarize(rows, progress, search=lambda *_: ([], 0), ledger=ledger)
        self.assertEqual(report["areas"][source.REGION]["linked_grants"], 3)
        self.assertEqual(len(ledger), 3)
        self.assertFalse(any(row["referencia_catastral"] for row in ledger))
        self.assertNotIn(source.MADRID, report["areas"])
        del progress["completed"][rows[0]["nif"]]
        partial = source.summarize(rows, progress, search=lambda *_: ([], 0))
        self.assertIsNone(partial["areas"][source.REGION]["linked_grants"])

    def test_exact_parcel_needs_complete_answer_and_single_access(self):
        rows, _ = source.parse_annex(annex_row(1), "2026-12-01")
        hit = {
            "number_key": "25",
            "complement_key": "",
            "status": "confirmed",
            "access_id": "test",
            "refs": '["1234567VK1234A"]',
        }
        row = rows[0]
        self.assertEqual(
            source._exact_madrid_address(row, lambda *_: ([hit], 1)), (True, "1234567VK1234A")
        )
        self.assertEqual(source._exact_madrid_address(row, lambda *_: ([hit], 2)), (False, None))
        self.assertEqual(
            source._exact_madrid_address(
                row,
                lambda *_: ([hit, {**hit, "access_id": "other"}], 2),
            ),
            (False, None),
        )
        self.assertEqual(
            source._exact_madrid_address(
                row,
                lambda *_: ([{**hit, "status": "unlinked"}], 1),
            ),
            (True, None),
        )

    def test_conflicting_grants_are_not_counted(self):
        one, two = fixture_nif(1), fixture_nif(2)
        rows = {
            "completed": {
                one: {"grants": [grant(one, 1)]},
                two: {"grants": [grant(two, 1)]},
            }
        }
        self.assertEqual(source.unique_grants(rows), ([], 1, 1))

    def test_public_loader_exits_before_any_read(self):
        with (
            patch.dict(os.environ, {"MADRID_REHAB_PUBLIC": "1"}),
            patch.object(source, "read_json") as read,
        ):
            self.assertEqual(source.load_summary(), {})
            read.assert_not_called()


if __name__ == "__main__":
    unittest.main()
