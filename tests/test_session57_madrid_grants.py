import unittest

from madrid_rehab.session57_madrid_grants import _amount_cents, normalize_record


class Session57MadridGrantTests(unittest.TestCase):
    def test_amount_parser_handles_dot_and_comma_decimal_notation(self):
        self.assertEqual(_amount_cents("101551.73"), 10155173)
        self.assertEqual(_amount_cents("101.551,73"), 10155173)
        self.assertEqual(_amount_cents("101551,73"), 10155173)

    def test_only_publicable_community_rehabilita_rows_are_kept(self):
        row = {
            "publicable": "SI",
            "naturaleza_juridica_title": "PERSONA JURÍDICA ESPAÑOLA.COMUNIDADES PROPIETARIOS",
            "title": 'SUBVENC. "PLAN REHABILITA MADRID 2022"',
            "proyecto_subvencionado": "REHABILITA 2022 CL EJEMPLO 10",
            "importe": "12500.00",
            "fecha_adjudicacion": "2023-06-04",
            "id_subvencion": "123",
            "id_convocatoria": "456",
            "adjudicatario_id": "H12345678",
            "adjudicatario_title": "Comunidad de propietarios",
            "municipio_title": "Madrid",
        }
        normalized = normalize_record(row)
        self.assertIsNotNone(normalized)
        self.assertEqual(normalized["amount_cents"], 1250000)
        self.assertEqual(normalized["community_nif"], "H12345678")
        self.assertEqual(normalize_record({**row, "publicable": "NO"}), None)
        self.assertEqual(
            normalize_record({**row, "naturaleza_juridica_title": "PERSONA FÍSICA"}), None
        )


if __name__ == "__main__":
    unittest.main()
