import json
import sqlite3
import unittest

from madrid_rehab.session56_commercial_queries import (
    list_aids,
    list_communities,
    list_professionals,
)


def make_db():
    db = sqlite3.connect(":memory:")
    db.executescript(
        """
        CREATE TABLE professional(id TEXT PRIMARY KEY, role TEXT, name TEXT, legal_name TEXT,
          company_tax_id TEXT, address TEXT, postal_code TEXT, phone TEXT, email TEXT,
          website TEXT, services_json TEXT);
        CREATE TABLE administrator_desk(desk_id TEXT PRIMARY KEY, source_professional_id TEXT,
          display_name TEXT, entity_form TEXT, legal_name TEXT, tax_id TEXT, website TEXT, checked_on TEXT);
        CREATE TABLE administrator_office(office_id TEXT PRIMARY KEY,address_key TEXT,address TEXT,
          postal_code TEXT,municipality_code TEXT,district_code TEXT,neighborhood_code TEXT,
          latitude REAL,longitude REAL,checked_on TEXT,source_url TEXT,census_local_id TEXT,location_quality TEXT);
        CREATE TABLE administrator_desk_office(desk_id TEXT,office_id TEXT,source_id TEXT,quality TEXT,
          source_url TEXT,checked_on TEXT,PRIMARY KEY(desk_id,office_id,source_id));
        CREATE TABLE administrator_service_area(area_id TEXT PRIMARY KEY,desk_id TEXT,scope TEXT,
          area_label TEXT,territory_code TEXT,quality TEXT,source_url TEXT,checked_on TEXT);
        CREATE TABLE relation(type TEXT,from_id TEXT,to_id TEXT,quality TEXT,source TEXT,source_id TEXT,
          record_type TEXT,url TEXT,checked_on TEXT,occurred_on TEXT);
        CREATE TABLE property(id TEXT PRIMARY KEY,kind TEXT,label TEXT,municipality TEXT,cadastral_reference TEXT);
        CREATE TABLE community(nif TEXT PRIMARY KEY,name TEXT);
        CREATE TABLE session55b_prospect(prospect_id TEXT PRIMARY KEY,entity_type TEXT,display_name TEXT,
          admission_level TEXT,status TEXT,canonical_id TEXT,source_id TEXT,source_url TEXT,checked_on TEXT,
          territorial_type TEXT,territorial_label TEXT,evidence_type TEXT,fields_missing_json TEXT,
          restriction TEXT,payload_json TEXT,UNIQUE(entity_type,source_id));
        CREATE TABLE session55b_aid_observation(observation_id TEXT PRIMARY KEY,source_id TEXT,program TEXT,
          state TEXT,beneficiary TEXT,beneficiary_id TEXT,amount_cents INTEGER,event_date TEXT,municipality TEXT,
          address TEXT,parcel_id TEXT,source_url TEXT,checked_on TEXT,duplicate_of TEXT,payload_json TEXT);
        CREATE TABLE grant_observation(source TEXT,source_id TEXT,record_type TEXT,grant_id TEXT,call_id TEXT,
          nif TEXT,amount_cents INTEGER,granted_on TEXT,state TEXT,amount_kind TEXT,
          PRIMARY KEY(source,source_id));
        CREATE TABLE session53_prospect(prospect_id TEXT PRIMARY KEY,entity_type TEXT,canonical_id TEXT,
          display_name TEXT,area_id TEXT,status TEXT,relationship_type TEXT,quality TEXT,source_url TEXT,
          checked_on TEXT,payload_json TEXT);
        CREATE TABLE session54_candidate(record_id TEXT PRIMARY KEY,entity_type TEXT,display_name TEXT,
          area_name TEXT,reason TEXT,evidence_url TEXT,checked_on TEXT,payload_json TEXT);
        """
    )
    db.execute(
        "INSERT INTO professional VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        ("admin-1", "administrator", "Oficina Canónica", None, None, "Calle 1", "28001",
         "910000001", None, "https://canon.example", '["comunidades"]'),
    )
    db.execute("INSERT INTO administrator_desk VALUES (?,?,?,?,?,?,?,?)",
               ("desk-1", "admin-1", "Oficina Canónica", "company", None, None, "https://canon.example", "2026-01-01"))
    db.execute("INSERT INTO administrator_service_area VALUES (?,?,?,?,?,?,?,?)",
               ("area-1", "desk-1", "municipality", "Getafe", "28065", "company_declared", "https://canon.example/areas", "2026-01-01"))
    db.execute(
        "INSERT INTO professional VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        ("rehab-1", "contractor", "Rehabilitador Canónico", None, None, None, None,
         None, None, "https://rehab-canon.example", '["fachadas"]'),
    )
    db.execute("INSERT INTO community VALUES (?,?)", ("H00000001", "Comunidad con NIF"))
    db.execute("INSERT INTO session55b_prospect VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               ("p-admin-phone", "administrator", "Fincas Teléfono", "B", "prospect", None,
                "src-admin-phone", "https://directory.example/fincas", "2026-01-02", "candidate",
                None, "directory profile", json.dumps(["address", "email"]), None,
                json.dumps({"phone": "910000002"})))
    db.execute("INSERT INTO session55b_prospect VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               ("p-admin-same-domain", "administrator", "Alias Canónico", "B", "prospect", None,
                "src-same-domain", "https://directory.example/alias", "2026-01-02", "candidate",
                "Getafe", "directory profile", "[]", None,
                json.dumps({"website": "https://www.canon.example/otra-pagina", "territorial_label": "Getafe"})))
    db.execute("INSERT INTO session55b_prospect VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               ("p-admin-same-name", "administrator", "Oficina Canónica", "C", "prospect", None,
                "src-same-name", "https://other.example", "2026-01-02", "office_candidate",
                "Usera", "directory profile", "[]", None, json.dumps({"website": "https://other.example"})))
    db.execute("INSERT INTO session55b_prospect VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               ("p-rehab-web", "rehabilitator", "Empresa Web", "B", "prospect", None,
                "src-rehab-web", "https://empresa.example/servicios", "2026-01-02", "service_declared",
                None, "first party", json.dumps(["email"]), "private analytical use only",
                json.dumps({"website": "https://empresa.example", "specialties": ["fachadas"]})))
    db.execute("INSERT INTO session55b_prospect VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               ("p-community-no-nif", "community", "Comunidad Calle 4", "C", "prospect", None,
                "src-community", "https://official.example/award.pdf", "2026-01-02", "documented_address",
                None, "official row", json.dumps(["nif", "parcel"]), None,
                json.dumps({"address_observed": "Calle 4"})))
    db.execute("INSERT INTO session55b_prospect VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               ("p-beneficiary-private", "beneficiary_reference", "Beneficiario", "D", "reference", None,
                "src-beneficiary", "https://official.example/private.pdf", "2026-01-02", None,
                None, "official row", "[]", "private analytical use; no redistribution licence", json.dumps({})))
    db.execute("INSERT INTO session55b_aid_observation VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               ("aid-1", "aid-src", "PRA", "listed_as_beneficiary", "Comunidad", "E0001", 100000,
                None, None, "Calle 5", None, "https://official.example/aid.pdf", "2026-01-02", None,
                json.dumps({"reuse_scope": "private analytical use only"})))
    db.execute("INSERT INTO grant_observation VALUES (?,?,?,?,?,?,?,?,?,?)",
               ("bdns_s54", "bdns-1", "grant", "bdns:1", "call-1", None, 100000, None,
                "concedida_en_snpsap", "approved_grant"))
    return db


class Session56CommercialQueriesTests(unittest.TestCase):
    def setUp(self):
        self.db = make_db()

    def tearDown(self):
        self.db.close()

    def test_name_and_phone_is_listed_without_other_fields_or_geocode(self):
        rows = list_professionals(self.db, role="administrator", level="B", contact_available=True)
        row = next(item for item in rows if item["entity_id"] == "p-admin-phone")
        self.assertEqual(row["phone"], "910000002")
        self.assertIsNone(row["address"])
        self.assertEqual(row["evidence_level"], "B")

    def test_name_and_website_works_without_email(self):
        rows = list_professionals(self.db, role="rehabilitator", level="B", contact_available=True)
        row = next(item for item in rows if item["entity_id"] == "p-rehab-web")
        self.assertEqual(row["website"], "https://empresa.example")
        self.assertIsNone(row["email"])
        self.assertEqual(row["specialties"], ["fachadas"])

    def test_candidates_are_not_reported_as_verified(self):
        verified = list_professionals(self.db, role="administrator", level="A")
        self.assertEqual([row["entity_id"] for row in verified], ["desk-1"])
        self.assertEqual(list_professionals(self.db, role="administrator", include_unresolved=False)[0]["evidence_level"], "A")

    def test_strong_domain_duplicate_merges_but_same_name_different_domain_does_not(self):
        rows = list_professionals(self.db, role="administrator")
        canonical_domain = [r for r in rows if r["website"] and "canon.example" in r["website"]]
        self.assertEqual(len(canonical_domain), 1)
        self.assertEqual(canonical_domain[0]["entity_id"], "desk-1")
        same_name_other_domain = [r for r in rows if r["name"] == "Oficina Canónica"]
        self.assertEqual(len(same_name_other_domain), 2)
        self.assertEqual({row["entity_id"] for row in same_name_other_domain}, {"desk-1", "p-admin-same-name"})
        self.assertIn("https://other.example", {row["website"] for row in same_name_other_domain})

    def test_neighborhood_filter_does_not_infer_from_missing_location(self):
        rows = list_professionals(self.db, role="administrator", neighborhood="Usera")
        self.assertEqual([row["entity_id"] for row in rows], ["p-admin-same-name"])
        rows = list_professionals(self.db, role="administrator", neighborhood="Aluche")
        self.assertEqual(rows, [])
        unfiltered = list_professionals(self.db, role="administrator")
        self.assertTrue(any(row["entity_id"] == "p-admin-phone" for row in unfiltered))

    def test_community_without_nif_is_queryable_but_unresolved_beneficiary_is_separate(self):
        community_rows = list_communities(self.db)
        self.assertEqual({row["entity_type"] for row in community_rows}, {"community"})
        no_nif = next(row for row in community_rows if row["name"] == "Comunidad Calle 4")
        self.assertIsNone(no_nif["nif"])
        all_refs = list_communities(self.db, include_unresolved=True)
        self.assertTrue(any(row["entity_type"] == "beneficiary_reference" for row in all_refs))

    def test_aid_without_parcel_is_queryable_and_state_filter_works(self):
        rows = list_aids(self.db, state="listed_as_beneficiary")
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["parcel_id"])
        self.assertEqual(rows[0]["address"], "Calle 5")
        self.assertEqual(rows[0]["entity_type"], "aid_observation")

    def test_aid_territorial_filter_excludes_unlocated_canonical_concessions(self):
        rows = list_aids(self.db, municipality="Madrid")
        self.assertEqual(rows, [])
        rows = list_aids(self.db, neighborhood="Aluche")
        self.assertEqual(rows, [])

    def test_aid_municipality_filter_uses_documented_s56_enrichment(self):
        self.db.execute("CREATE TABLE session56_aid_enrichment(target_id TEXT,checked_on TEXT,payload_json TEXT)")
        self.db.execute("INSERT INTO session56_aid_enrichment VALUES (?,?,?)",
                        ("aid-1", "2026-12-02", json.dumps({"municipality": "Getafe"})))
        rows = list_aids(self.db, municipality="Getafe")
        self.assertEqual([row["aid_id"] for row in rows], ["aid-1"])

    def test_public_safe_excludes_private_or_unlicensed_rows(self):
        profs = list_professionals(self.db, public_safe=True)
        self.assertFalse(any(row["entity_id"] == "p-rehab-web" for row in profs))
        communities = list_communities(self.db, include_unresolved=True, public_safe=True)
        self.assertFalse(any(row["community_id"] in {"p-community-no-nif", "p-beneficiary-private"} for row in communities))
        aids = list_aids(self.db, public_safe=True)
        self.assertFalse(any(row["entity_type"] == "aid_observation" for row in aids))


if __name__ == "__main__":
    unittest.main()
