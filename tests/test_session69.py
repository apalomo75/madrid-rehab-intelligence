import sqlite3
import unittest

from madrid_rehab.session69 import SCHEMA, documentary_row, geolocation, professional_row, selector


class Session69Tests(unittest.TestCase):
    def test_programme_row_does_not_promote_a_payment(self):
        row = {
            "fuente": "https://datos.madrid.es/expediente",
            "fase": "pago",
            "expediente": "exp-1",
            "municipio": "Madrid",
            "codigo_ine": "28079",
            "fecha": "2026-11-02",
        }
        resource = {"route": ["01_Expedientes_estado_observado.csv"]}
        data, _ = documentary_row(row, resource)
        self.assertEqual(data["status"], "pago")
        self.assertNotIn("canonical_grant_id", data["payload"])
        proposal, _ = documentary_row(
            row | {"fase": "propuesta_sin_concesion_acreditada"}, resource
        )
        self.assertEqual(proposal["status"], "propuesta")

    def test_separates_project_role_from_office(self):
        row = {
            "organizacion": "Entidad Prueba",
            "fuente_contacto": "https://empresa.example/contacto",
            "web_contacto": "https://empresa.example/",
            "municipio": "Madrid",
            "direccion_literal": "Calle Prueba 1",
            "tipo_relacion": "obra_o_proyecto_identificado",
            "telefono": "612123123",
        }
        record, _ = professional_row(row, "rehabilitator")
        self.assertEqual(record["office_municipality"], "")
        self.assertEqual(record["office_address"], "")
        self.assertEqual(record["phone"], "")

    def test_exact_geo_identity_separate_from_coordinate_validity(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript(SCHEMA)
        fields = {
            "portal_id": "AD:28.005.1.1.123",
            "codigo_ine": "28005",
            "x_25830": "465000",
            "y_25830": "4490000",
        }
        code, status = geolocation(db, fields, "sha", "1", {}, {"28.005.1.1.123"})
        self.assertEqual(status, "exact_identifier_in_compared_snapshot")
        self.assertNotEqual(code, "")
        self.assertEqual(
            geolocation(db, fields | {"x_25830": "NaN"}, "sha", "2", {}, set())[1],
            "projected_coordinates_outside_expected_extent",
        )
        self.assertEqual(db.execute("SELECT count(*) FROM s69_location").fetchone()[0], 1)

    def test_derived_no_reimportar_view_has_no_semantic_adapter(self):
        row = {"route": ["04_GEOLOCALIZACION_NO_REIMPORTAR_HECHOS", "04_Vista_NO_REIMPORTAR.csv"]}
        self.assertEqual(selector(row), "")
