import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

from madrid_rehab import session53_prospection as s53


class Session53ProspectionTests(unittest.TestCase):
    def test_pilar_uses_official_neighborhood_code_084(self):
        self.assertEqual(s53.AREA_BY_CODE["084"], ("neighborhood:084", "Pilar"))
        self.assertNotIn("062", s53.AREA_BY_CODE)

    def test_community_crosswalk_has_no_cuatro_caminos_in_pilar(self):
        rows = s53.collect_communities(s53.S51_DB, s53.BOUNDARIES)
        pilar = [r for r in rows if r["area_id"] == "neighborhood:084"]
        self.assertEqual(len(pilar), 0)
        by_area = {}
        for row in rows:
            by_area[row["area_id"]] = by_area.get(row["area_id"], 0) + 1
        self.assertEqual(by_area["neighborhood:164"], 31)
        self.assertEqual(by_area["neighborhood:104"], 29)
        self.assertEqual(sum(by_area.values()), 80)

    def test_new_integrated_records_and_sqlite_integrity(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            copy = Path(temp_dir) / "master.sqlite"
            shutil.copy2(s53.S51_DB, copy)
            communities = s53.collect_communities(s53.S51_DB, s53.BOUNDARIES)
            s53.create_session_tables(copy)
            s53._integrate_agent_results(copy)
            s53._integrate_communities(copy, communities)
            s53._integrate_admin_entities(copy)
            s53._integrate_projects(copy)
            metrics = s53._metrics(s53.S51_DB, copy, communities, [])
            self.assertEqual(
                metrics["new_administrator_entities_with_verified_business_identity"], 9
            )
            self.assertEqual(
                metrics["new_administrator_entities_with_zone_relation_not_pending"], 7
            )
            self.assertEqual(metrics["new_administrator_businesses_with_zone_link_pending"], 2)
            self.assertEqual(metrics["new_rehabilitator_entities"], 3)
            self.assertEqual(metrics["unique_community_nifs"], 80)
            self.assertEqual(metrics["unique_BDNS_grants_with_community_and_parcel_link"], 18)
            con = sqlite3.connect(copy)
            self.assertEqual(con.execute("PRAGMA quick_check").fetchone()[0], "ok")
            self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(
                con.execute(
                    "SELECT count(*) FROM administrator_desk WHERE desk_id LIKE 'desk:s53-administrator:%'"
                ).fetchone()[0],
                9,
            )
            self.assertEqual(
                con.execute(
                    "SELECT count(*) FROM relation WHERE type LIKE '%administrator%community%'"
                ).fetchone()[0],
                0,
            )
            self.assertEqual(
                con.execute(
                    "SELECT count(*) FROM session53_prospect WHERE entity_type='community' AND area_id='neighborhood:084'"
                ).fetchone()[0],
                0,
            )
            con.close()


if __name__ == "__main__":
    unittest.main()
