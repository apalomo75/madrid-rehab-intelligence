import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from madrid_rehab import session47_official as official


class OfficialSourcesTests(unittest.TestCase):
    def test_locality_uses_folded_official_name(self):
        self.assertEqual(official.locality_key("Molar, El"), "el molar")
        self.assertEqual(official.locality_key("Rivas\u0002Vaciamadrid"), "rivas vaciamadrid")
        self.assertEqual(official.locality_key("Móstoles"), "mostoles")

    def test_xml_layout_uses_order_date_and_never_uses_postcode_for_municipality(self):
        nodes = [
            (26, 60, "10-ACV3-00001.1/2025"),
            (136, 60, "CALLE"),
            (183, 60, "PRUEBA"),
            (298, 60, "1"),
            (332, 60, "28001"),
            (369, 60, "LOCALIDAD DESCONOCIDA"),
            (501, 59, "02/05/2025"),
            (544, 59, "4.512,91"),
        ]
        content = (
            "<html><page>"
            + "".join(f'<word xMin="{x}" yMin="{y}">{word}</word>' for x, y, word in nodes)
            + "</page></html>"
        ).encode()
        with patch.object(official.subprocess, "run") as process:
            process.return_value.stdout = content
            communities, grants, counts = official.normalize_annex(
                Path("fixture.pdf"), 2025, "2026-12-01", {"madrid": "28079"}
            )
        self.assertEqual(communities, [])
        self.assertEqual(counts["grants"], 1)
        self.assertEqual(grants[0]["amount_cents"], 451291)
        self.assertEqual(grants[0]["granted_on"], "2025-12-16")
        self.assertEqual(grants[0]["address"], "CALLE PRUEBA 1")
        self.assertIsNone(grants[0]["municipality_code"])
        self.assertIsNone(grants[0]["nif"])

    def test_city_excludes_nonpublic_and_keeps_municipality_as_publisher_only(self):
        raw = {
            "id": "200",
            "id_convocatoria": "566922",
            "linea_financiacion_id": "08",
            "publicable": "SI",
            "naturaleza_juridica_title": "PERSONA JURÍDICA ESPAÑOLA.COMUNIDADES PROPIETARIOS",
            "adjudicatario_id": "H00000000",
            "adjudicatario_title": "Fixture community",
            "importe": "250.00",
            "fecha_adjudicacion": "2023-01-01",
            "id_subvencion": "220",
        }
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "fixture.csv"
            with path.open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=raw.keys(), delimiter=";")
                writer.writeheader()
                writer.writerows([raw, {**raw, "id": "201", "publicable": "NO"}])
            communities, grants, counts = official.normalize_city(path, "2026-12-01")
        self.assertEqual(counts["not_publicable"], 1)
        self.assertEqual(len(grants), 1)
        self.assertEqual(len(communities), 1)
        self.assertEqual(grants[0]["publisher_municipality_code"], "28079")
        self.assertIsNone(grants[0]["municipality_code"])
        self.assertIsNone(grants[0]["address"])


if __name__ == "__main__":
    unittest.main()
