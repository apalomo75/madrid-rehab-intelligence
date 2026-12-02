"""Focused tests for private S58 commercial query surfaces."""

from __future__ import annotations

import sqlite3
import unittest

from madrid_rehab.session58_commercial_queries import list_community_references, list_professionals
from madrid_rehab.session58_master import _schema


class Session58CommercialQueryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.execute("CREATE TABLE community(nif TEXT PRIMARY KEY, name TEXT NOT NULL)")
        self.db.execute("CREATE TABLE property(id TEXT PRIMARY KEY,label TEXT,municipality TEXT,cadastral_reference TEXT)")
        self.db.execute("CREATE TABLE relation(type TEXT,from_id TEXT,to_id TEXT,quality TEXT,source TEXT,source_id TEXT,record_type TEXT,url TEXT,checked_on TEXT,occurred_on TEXT)")
        _schema(self.db)
        self.db.execute("""CREATE TABLE session57_professional_observation(
          observation_id TEXT,entity_type TEXT,display_name TEXT,legal_name TEXT,tax_id TEXT,phone TEXT,email TEXT,
          website TEXT,office_address TEXT,office_municipality TEXT,evidence_level TEXT,admission_status TEXT,
          source_name TEXT,source_id TEXT,source_url TEXT,checked_on TEXT,territorial_json TEXT,specialties_json TEXT,
          payload_json TEXT,canonical_match INTEGER,duplicate_of TEXT)""")
        self.db.execute(
            """INSERT INTO session58_acquisition_observation (
            observation_id,entity_type,display_name,phone,municipality,evidence_level,admission_status,
            source_name,source_record_id,territorial_json,specialties_json,payload_json
            ) VALUES ('s58:1','administrator','Fincas Getafe','910000000','Getafe','B','contact_usable',
            'open_source','row-1','[]','[]','{}')"""
        )
        self.db.execute(
            """INSERT INTO session58_acquisition_observation (
            observation_id,entity_type,display_name,address,municipality,evidence_level,admission_status,
            source_name,source_record_id,territorial_json,specialties_json,payload_json
            ) VALUES ('s58:2','community_reference','Comunidad calle A 1','Calle A 1','Getafe','C','prospect_pending_enrichment',
            'official_award_list','case-1','[]','[]','{}')"""
        )
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()

    def test_partial_contact_is_filterable_by_exact_municipality(self) -> None:
        records = list_professionals(self.db, role="administrator", municipality="Getafe",
                                     include_canonical=False)
        self.assertEqual(len(records), 1)
        self.assertTrue(records[0]["contact_available"])
        self.assertEqual(records[0]["status"], "contact_usable")

    def test_unknown_location_stays_available_without_location_filter(self) -> None:
        self.db.execute("UPDATE session58_acquisition_observation SET municipality=NULL WHERE observation_id='s58:1'")
        self.db.commit()
        self.assertEqual(len(list_professionals(self.db, role="administrator", include_canonical=False)), 1)
        self.assertEqual(len(list_professionals(self.db, role="administrator", municipality="Getafe",
                                                include_canonical=False)), 0)

    def test_community_without_nif_is_queryable_and_not_counted_as_nif_h(self) -> None:
        records = list_community_references(self.db)
        self.assertEqual(len(records), 1)
        self.assertIsNone(records[0]["nif"])
        self.assertEqual(self.db.execute("SELECT count(*) FROM community").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
