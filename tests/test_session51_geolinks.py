import unittest

from madrid_rehab import session51_geolinks


class Session51GeographicCandidateTests(unittest.TestCase):
    def test_exact_address_key_ignores_only_case_accents_and_separator_punctuation(self):
        left = session51_geolinks._parse_key("28079", "CALLE JUAN MONTALVO, 24")
        right = session51_geolinks._parse_key("28079", "Calle Juan Montalvo 24")
        self.assertEqual(left, right)

    def test_address_key_preserves_municipality_and_number(self):
        original = session51_geolinks._parse_key("28079", "CALLE JUAN MONTALVO, 24")
        other_municipality = session51_geolinks._parse_key("28065", "CALLE JUAN MONTALVO, 24")
        other_number = session51_geolinks._parse_key("28079", "CALLE JUAN MONTALVO, 26")
        self.assertNotEqual(original, other_municipality)
        self.assertNotEqual(original, other_number)

    def test_address_key_requires_an_official_municipality_code(self):
        self.assertIsNone(session51_geolinks._parse_key(None, "CALLE JUAN MONTALVO, 24"))


if __name__ == "__main__":
    unittest.main()
