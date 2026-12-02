import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from madrid_rehab.session61_master import (
    integrate_community_and_awards,
    integrate_professional_records,
)


def make_professional_db(path: Path) -> None:
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE professional(id TEXT, role TEXT, name TEXT, legal_name TEXT,
            company_tax_id TEXT, address TEXT, postal_code TEXT, phone TEXT,
            email TEXT, website TEXT, services_json TEXT);
        CREATE TABLE administrator_desk(desk_id TEXT, tax_id TEXT, website TEXT, display_name TEXT);
    """)
    db.commit()
    db.close()


class FlexibleAdmissionTests(unittest.TestCase):
    def test_name_and_municipality_without_contact_are_retained(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path = root / "master.sqlite"
            make_professional_db(db_path)
            folder = root / "batch"
            folder.mkdir()
            (folder / "records.json").write_text(json.dumps({"records": [{
                "record_id": "name-only-1", "name": "Fincas Ejemplo S.L.",
                "entity_type": "administrator_desk", "municipality": "Getafe",
                "evidence_level": "C", "source_url": "https://source.example/list",
                "reuse_scope": "private review"
            }]}), encoding="utf-8")
            result = integrate_professional_records(db_path, [folder], "2026-12-02")
            self.assertEqual(result["stored"], 1)
            db = sqlite3.connect(db_path)
            row = db.execute("SELECT display_name,office_municipality,admission_status,phone,email,website FROM session61_professional_observation").fetchone()
            self.assertEqual(row, ("Fincas Ejemplo S.L.", "Getafe", "identified_without_contact", None, None, None))
            db.close()

    def test_rehabilitation_web_without_tax_id_is_retained_and_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path = root / "master.sqlite"
            make_professional_db(db_path)
            folder = root / "rehabilitators"
            folder.mkdir()
            (folder / "records.json").write_text(json.dumps({"records": [{
                "source_record_id": "rehab-1", "name": "Obras Ejemplo",
                "entity_class": "rehabilitation_contractor_candidate", "website": "https://obras.example",
                "specialties_declared": ["fachadas"], "evidence_level": "C",
                "source_urls": ["https://obras.example/servicios"]
            }]}), encoding="utf-8")
            first = integrate_professional_records(db_path, [folder], "2026-12-02")
            second = integrate_professional_records(db_path, [folder], "2026-12-02")
            self.assertEqual(first["stored"], 1)
            self.assertEqual(second["stored"], 0)
            db = sqlite3.connect(db_path)
            row = db.execute("SELECT entity_type,website,admission_status FROM session61_professional_observation").fetchone()
            self.assertEqual(row, ("rehabilitator", "https://obras.example", "contact_usable"))
            db.close()

    def test_official_award_without_address_or_parcel_is_retained(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path = root / "master.sqlite"
            db = sqlite3.connect(db_path)
            db.execute("CREATE TABLE community(nif TEXT PRIMARY KEY, name TEXT NOT NULL)")
            db.commit()
            db.close()
            rows = root / "rows.json"
            rows.write_text(json.dumps({"records": [{
                "record_id": "award-without-parcel", "nif": "H79723185",
                "community_name": None, "address": None,
                "municipality": "Rivas-Vaciamadrid", "program": "ARRUR residencial",
                "source_url": "https://source.example/resolution.pdf", "checked_on": "2026-12-02",
                "reuse_scope": "private review", "administrative_state": "beneficiary_list_approved",
                "approved_subsidy_eur": 1000, "payment_status": "not_confirmed",
                "works_status": "not_confirmed"
            }]}), encoding="utf-8")
            result = integrate_community_and_awards(db_path, rows)
            self.assertEqual(result["references"], 1)
            self.assertEqual(result["awards_approved"], 1)
            db = sqlite3.connect(db_path)
            row = db.execute("SELECT address,administrative_state FROM session61_award_observation").fetchone()
            self.assertEqual(row, (None, "approved_beneficiary_list_not_payment"))
            db.close()

    def test_level_d_channel_is_preserved_but_not_called_usable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path = root / "master.sqlite"
            make_professional_db(db_path)
            folder = root / "historical"
            folder.mkdir()
            (folder / "records.json").write_text(json.dumps({"records": [{
                "record_id": "old-ad-1", "name": "Fincas Antigua",
                "entity_type": "administrator_desk", "phone": "910000000",
                "evidence_level": "D", "source_url": "https://source.example/2021-ad"
            }]}), encoding="utf-8")
            integrate_professional_records(db_path, [folder], "2026-12-02")
            db = sqlite3.connect(db_path)
            row = db.execute("SELECT phone,admission_status,evidence_level FROM session61_professional_observation").fetchone()
            self.assertEqual(row, ("910000000", "contact_unverified", "D"))
            db.close()


if __name__ == "__main__":
    unittest.main()
