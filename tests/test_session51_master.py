import unittest

from madrid_rehab.session51_master import _duplicate, _host, _norm


class Session51MasterTests(unittest.TestCase):
    def test_normalization_is_accent_and_punctuation_insensitive(self):
        self.assertEqual(_norm("Alcalá de Henares, S.L."), "alcala de henares s l")

    def test_website_host_is_normalized(self):
        self.assertEqual(_host("https://www.example.es/contacto"), "example.es")

    def test_strong_duplicate_keys_match(self):
        rows = [("firm-1", "Empresa Ejemplo", "Ejemplo SL", "B12345678", "https://ejemplo.es/")]
        self.assertEqual(
            _duplicate(rows, "Otra marca", "Otra Marca SL", "B12345678", "https://otra.es/"),
            "firm-1",
        )
        self.assertEqual(
            _duplicate(rows, "Empresa Ejemplo", None, None, "https://otra.es/"),
            "firm-1",
        )

    def test_weak_name_similarity_is_not_automatic_merge(self):
        rows = [("firm-1", "Rehabilita Madrid", None, None, "https://rehabilita-madrid.es/")]
        self.assertIsNone(_duplicate(rows, "Rehbilita", None, None, "https://rehbilita.es/"))


if __name__ == "__main__":
    unittest.main()
