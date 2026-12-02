import sqlite3
import unittest

from madrid_rehab.session55b_admission import classify_record, ensure_schema, intake


class Session55BAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.execute("create table professional (id text, company_tax_id text, website text)")
        self.db.execute("create table community (nif text)")
        ensure_schema(self.db)

    def tearDown(self):
        self.db.close()

    def test_admin_name_and_phone_is_contact_usable(self):
        row = {"entity_type": "administrator", "name": "Fincas Ejemplo", "phone": "910000000", "source_url": "https://example.org/contacto"}
        self.assertEqual(classify_record(row)[0], "B")
        self.assertEqual(intake(self.db, row)["level"], "B")

    def test_rehab_web_and_specialty_without_tax_id_is_usable(self):
        row = {"entity_type": "rehabilitator", "name": "Rehab Ejemplo", "website": "https://rehab.example", "specialty": "fachadas", "source_url": "https://rehab.example/servicios"}
        self.assertEqual(classify_record(row)[0], "B")

    def test_community_without_nif_is_prospect_not_canonical_community(self):
        row = {"entity_type": "community", "name": "Comunidad Calle Uno 1", "address": "Calle Uno 1", "source_url": "https://example.org/expediente"}
        result = intake(self.db, row)
        self.assertEqual(result["level"], "C")
        self.assertEqual(self.db.execute("select count(*) from session55b_prospect where entity_type='community'").fetchone()[0], 1)
        self.assertEqual(self.db.execute("select count(*) from community").fetchone()[0], 0)

    def test_official_aid_without_parcel_is_retained_and_stage_preserved(self):
        row = {"entity_type": "aid", "source_id": "case-1", "program": "accessibility", "state": "awarded", "amount_cents": 100000, "municipality": "Madrid", "source_url": "https://example.org/award"}
        result = intake(self.db, row)
        saved = self.db.execute("select state,parcel_id from session55b_aid_observation").fetchone()
        self.assertEqual(result["action"], "retained_aid_observation")
        self.assertEqual(saved, ("awarded", None))

    def test_no_contact_does_not_make_verified_professional(self):
        row = {"entity_type": "administrator", "name": "Despacho Pendiente", "municipality": "Getafe", "source_url": "https://directory.example/entry"}
        result = intake(self.db, row)
        self.assertEqual(result["level"], "C")
        self.assertEqual(self.db.execute("select count(*) from professional").fetchone()[0], 0)
        self.assertEqual(self.db.execute("select admission_level from session55b_prospect").fetchone()[0], "C")

    def test_duplicate_source_does_not_inflate_prospect_count(self):
        row = {"entity_type": "administrator", "source_id": "same-id", "name": "Fincas Únicas", "phone": "910000000", "source_url": "https://example.org"}
        first = intake(self.db, row)
        second = intake(self.db, row)
        self.assertNotEqual(first["action"], "duplicate_source_record_not_counted")
        self.assertEqual(second["action"], "duplicate_source_record_not_counted")
        self.assertEqual(self.db.execute("select count(*) from session55b_prospect").fetchone()[0], 1)

    def test_award_payment_and_work_completion_are_distinct(self):
        cases = (("awarded", "awarded"), ("paid", "paid"), ("completed", "completed"))
        for i, (state, expected) in enumerate(cases):
            row = {"entity_type": "aid", "source_id": f"aid-{i}", "state": state, "source_url": f"https://example.org/{i}"}
            intake(self.db, row)
            actual = self.db.execute("select state from session55b_aid_observation where source_id=?", (f"aid-{i}",)).fetchone()[0]
            self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
