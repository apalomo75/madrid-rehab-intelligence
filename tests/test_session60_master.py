import csv
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from madrid_rehab.session60_master import integrate_professional_dirs
from madrid_rehab.session60_open_grants import _iso_date, extract_records


class Session60MasterTests(unittest.TestCase):
    def test_spanish_date_formats(self):
        self.assertEqual(_iso_date("14/02/2018", 2018), "2018-02-14")
        self.assertEqual(_iso_date("03-abr-17", 2017), "2017-04-03")
        self.assertIsNone(_iso_date("03-abr-18", 2017))

    def test_open_grants_keeps_only_valid_community_rehabilitation_awards(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            header = [
                "N_Identificacion_fiscal",
                "Beneficiario",
                "Titulo_convocatoria",
                "Importe_Concedido",
                "Fecha_Concesión",
            ]
            rows_2017 = [
                [
                    "H79664850",
                    "COMUNIDAD DE PROPIETARIOS CALLE EXAMPLE 1",
                    "SUB-2017 ACCESIB. CONSERV. Y EFIC. ENERG. EDIF. USO RESIDEN. VIV.",
                    "1.234,56",
                    "14-feb-17",
                ],
                [
                    "12345678Z",
                    "PERSONA FISICA",
                    "SUB-2017 ACCESIB. CONSERV. Y EFIC. ENERG.",
                    "20,00",
                    "14-feb-17",
                ],
                [
                    "H79664850",
                    "COMUNIDAD DE PROPIETARIOS CALLE EXAMPLE 2",
                    "AYUDA SOCIAL VIVIENDA",
                    "20,00",
                    "14-feb-17",
                ],
            ]
            rows_2018 = [
                [
                    "H79664850",
                    "COMUNIDAD DE PROPIETARIOS CALLE EXAMPLE 1",
                    "SUB-2017 ACCESIB. CONSERV. Y EFIC. ENERG. EDIF. USO RESIDEN. VIV.",
                    "1.234,56",
                    "14/02/2018",
                ]
            ]
            for filename, rows in (
                ("300349-4-subvenciones-csv.csv", rows_2017),
                ("300349-13-subvenciones-csv.csv", rows_2018),
            ):
                with (raw / filename).open("w", encoding="utf-8-sig", newline="") as handle:
                    writer = csv.writer(handle, delimiter=";")
                    writer.writerow(header)
                    writer.writerows(rows)
            records, metrics = extract_records(raw, "2026-12-02")
            self.assertEqual(len(records), 2)
            self.assertEqual({row["beneficiary_nif"] for row in records}, {"H79664850"})
            self.assertEqual(records[0]["amount_cents"], 123456)
            self.assertEqual({r["grant_date"] for r in records}, {"2017-02-14", "2018-02-14"})
            self.assertEqual(metrics["invalid_nif"], 0)

    def test_professional_import_preserves_incomplete_contactable_record_and_dedupe(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dbpath = root / "master.sqlite"
            db = sqlite3.connect(dbpath)
            db.executescript("""
              CREATE TABLE professional(id TEXT PRIMARY KEY,role TEXT,company_tax_id TEXT,website TEXT);
              CREATE TABLE administrator_desk(desk_id TEXT PRIMARY KEY,tax_id TEXT,website TEXT);
              CREATE TABLE session59_entity_observation(observation_id TEXT,tax_id TEXT,website TEXT,entity_type TEXT);
              INSERT INTO professional VALUES('old','administrator',NULL,'https://same.example');
            """)
            db.commit()
            db.close()
            folder = root / "acquisition" / "administrators"
            folder.mkdir(parents=True)
            (folder / "records.json").write_text(
                json.dumps(
                    {
                        "records": [
                            {
                                "record_id": "new",
                                "name": "New Office",
                                "website": "https://new.example",
                                "phone": "910000000",
                                "evidence_level": "B",
                            },
                            {
                                "record_id": "old",
                                "name": "Existing Office",
                                "website": "https://same.example",
                                "phone": "910000001",
                                "evidence_level": "A",
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )
            stats = integrate_professional_dirs(dbpath, [folder])
            self.assertEqual(stats["new_unique"], 1)
            self.assertEqual(stats["enriched"], 1)
            self.assertEqual(stats["contactable"], 2)
            db = sqlite3.connect(dbpath)
            row = db.execute(
                "SELECT display_name,evidence_level,duplicate_status FROM session60_professional_observation WHERE website_domain='new.example'"
            ).fetchone()
            self.assertEqual(row, ("New Office", "B", "new_observation"))
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            db.close()


if __name__ == "__main__":
    unittest.main()
