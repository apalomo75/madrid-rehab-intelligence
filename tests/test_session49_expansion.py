import json
import hashlib
import sqlite3
import tempfile
import unittest

from madrid_rehab import session49_expansion as s49


class Session49ExpansionTests(unittest.TestCase):
    def test_verified_nif_union_and_queue(self):
        rows, asc, official = s49._source_nifs()
        self.assertEqual(len({row["nif"] for row in rows}), 344)
        self.assertEqual(len(official), 1303)
        self.assertEqual(len(asc & official), 44)
        self.assertEqual(len(asc | official), 1603)

        queue = s49._nif_queue(asc, official, {"H00000000"}, {"H00000001"})
        excluded = {"H00000000", "H00000001"}
        priority = sorted(asc - excluded)
        secondary = sorted(official - asc - excluded)
        self.assertEqual(queue, priority + secondary)

    def test_checkpoint_retains_s47_and_only_verified_s49_nifs(self):
        s47_checkpoint = s49.s47_bdns.ROOT / "checkpoint.json"
        before = hashlib.sha256(s47_checkpoint.read_bytes()).hexdigest()
        _, progress, asc, official = s49._ensure_checkpoint()
        after = hashlib.sha256(s47_checkpoint.read_bytes()).hexdigest()
        attempted = set(progress["attempted_nifs"])
        self.assertEqual(before, after)
        self.assertTrue(set(progress["completed"]) <= attempted)
        self.assertTrue(attempted <= asc | official)
        self.assertEqual(len(set(progress["attempted_nifs"])), len(progress["attempted_nifs"]))
        self.assertFalse(progress.get("session49_stop"))

    def test_relevance_is_explained_and_temporal(self):
        relevant = s49._relevance(
            {
                "programa": "Ayudas a la rehabilitación energética de edificios",
                "fecha_concesion": "2025-03-01",
            }
        )
        self.assertEqual(relevant[0], "residential_rehabilitation_relevant")
        self.assertEqual(relevant[2], "historical_award_before_2027")
        future = s49._relevance({"programa": "Otro programa", "fecha_concesion": "2027-01-01"})
        self.assertEqual(future[2], "award_date_2027_or_later")
        self.assertEqual(future[0], "not_classified_as_residential_rehabilitation")

    def test_open_activity_rows_remain_review_candidates(self):
        db = sqlite3.connect(":memory:")
        db.executescript(
            """
            CREATE TABLE professional(id TEXT, role TEXT, name TEXT);
            CREATE TABLE observation(
              source TEXT, source_id TEXT, record_type TEXT, entity_id TEXT,
              url TEXT, checked_on TEXT, updated_on TEXT, reuse_scope TEXT,
              payload_json TEXT, PRIMARY KEY(source, source_id, record_type)
            );
            CREATE TABLE relation(
              type TEXT, from_id TEXT, to_id TEXT, quality TEXT,
              source TEXT, source_id TEXT, record_type TEXT, url TEXT,
              checked_on TEXT, occurred_on TEXT
            );
            INSERT INTO professional VALUES ('admin:old', 'administrator', 'Administración de Fincas Ejemplo');
            """
        )
        payload = {
            "schema_version": 1,
            "resource_id": "200085-5-censo-locales",
            "license": "CC BY 4.0",
            "checked_on": "2026-12-01",
            "queries": [
                {
                    "total": 3,
                    "url": "https://datos.madrid.es/api/3/action/datastore_search?q=ADMINISTRACION",
                    "records": [
                        {
                            "id_local": "1",
                            "id_situacion_local": "1",
                            "rotulo": "ADMINISTRACION DE FINCAS EJEMPLO",
                            "clase_vial_acceso": "CALLE",
                            "desc_vial_acceso": "MAYOR",
                            "num_acceso": "1",
                            "id_distrito_local": "1",
                            "desc_distrito_local": "CENTRO",
                            "id_barrio_local": "101",
                            "desc_barrio_local": "PALACIO",
                            "desc_epigrafe": "ACTIVIDADES INMOBILIARIAS",
                            "fx_carga": "30/11/2026",
                        },
                        {
                            "id_local": "1",
                            "id_situacion_local": "1",
                            "rotulo": "ADMINISTRACION DE FINCAS EJEMPLO",
                            "clase_vial_acceso": "CALLE",
                            "desc_vial_acceso": "MAYOR",
                            "num_acceso": "1",
                            "id_distrito_local": "1",
                            "desc_distrito_local": "CENTRO",
                            "id_barrio_local": "101",
                            "desc_barrio_local": "PALACIO",
                            "desc_epigrafe": "ACTIVIDADES JURIDICAS",
                            "fx_carga": "30/11/2026",
                        },
                        {
                            "id_local": "2",
                            "id_situacion_local": "4",
                            "rotulo": "ADMINISTRACION DE FINCAS CERRADA",
                            "clase_vial_acceso": "CALLE",
                            "desc_vial_acceso": "ALCALA",
                            "num_acceso": "2",
                            "id_distrito_local": "1",
                            "desc_distrito_local": "CENTRO",
                            "id_barrio_local": "101",
                            "desc_barrio_local": "PALACIO",
                            "desc_epigrafe": "SERVICIOS",
                            "fx_carga": "30/11/2026",
                        },
                    ],
                }
            ],
        }
        result = s49._import_admin_candidates(db, payload)
        self.assertEqual(result["raw_activity_rows"], 3)
        self.assertEqual(result["unique_local_ids_in_query_results"], 2)
        self.assertEqual(result["active_admin_label_candidates"], 1)
        self.assertEqual(result["confirmed_administrators_added"], 0)
        self.assertEqual(result["weak_name_candidates"], 1)
        self.assertEqual(db.execute("SELECT count(*) FROM professional").fetchone()[0], 1)
        self.assertEqual(
            db.execute("SELECT count(*) FROM session49_admin_candidate").fetchone()[0], 1
        )
        self.assertEqual(db.execute("SELECT count(*) FROM observation").fetchone()[0], 1)
        self.assertEqual(
            db.execute("SELECT to_id FROM relation").fetchone()[0], "municipality:28079"
        )
        db.close()

    def test_contractor_import_retains_distinct_entity_and_evidence(self):
        source = sqlite3.connect(f"file:{s49.SOURCE_DB.resolve()}?mode=ro", uri=True)
        try:
            with tempfile.NamedTemporaryFile(suffix=".sqlite") as copy:
                dest = sqlite3.connect(copy.name)
                source.backup(dest)
                geography = s49.s47_master._geography()
                valid = {
                    key.split(":", 1)[1] for key in geography if key.startswith("municipality:")
                }
                payload = json.loads(s49.CONTRACTORS.read_text(encoding="utf-8"))
                result = s49._import_contractors(dest, payload, valid)
                self.assertEqual(result["new_unique"], 3)
                self.assertEqual(result["with_website"], 3)
                self.assertEqual(
                    dest.execute(
                        "SELECT count(*) FROM professional WHERE role='contractor'"
                    ).fetchone()[0],
                    42,
                )
                self.assertEqual(
                    dest.execute(
                        "SELECT count(*) FROM observation WHERE source='s49_anerr_first_party'"
                    ).fetchone()[0],
                    4,
                )
                self.assertEqual(
                    dest.execute(
                        "SELECT count(*) FROM relation WHERE type='professional_territory:declared_service' AND to_id='region:28' AND from_id IN (?, ?, ?)",
                        ("s49-ar-rehabilitacion-energetica", "s49-inacon", "s49-refordomus"),
                    ).fetchone()[0],
                    1,
                )
                self.assertEqual(dest.execute("PRAGMA quick_check").fetchone()[0], "ok")
                self.assertEqual(dest.execute("PRAGMA foreign_key_check").fetchall(), [])
                dest.close()
        finally:
            source.close()


if __name__ == "__main__":
    unittest.main()
