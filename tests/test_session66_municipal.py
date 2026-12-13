"""Regression tests for the municipal and CODICE publication adapters."""

import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

from madrid_rehab.session66_municipal import ecu_mailbox, extract_contracts
from madrid_rehab.session66_placsp import extract_entry


class MunicipalContractsTests(unittest.TestCase):
    def test_registration_and_modification_remain_separate(self):
        csv_body = (
            "N. DE EXPEDIENTE;N. DE REGISTRO DE CONTRATO;N. REGISTRO INCIDENCIA;"
            "OBJETO DEL CONTRATO;ADJUDICATARIO;TIPO DE CONTRATO;FECHA INSCRIPCION\n"
            "300/2024/00001;2024000001;2025000001;Sustitución del ascensor;"
            "(A28011153) Empresa de ejemplo;Obras;02/02/2025\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "dataset.csv"
            path.write_text(csv_body, encoding="utf-8")
            old = {("300/2024/00001", "2024000001")}
            seen = set()
            resource = {"name": "example", "url": "https://datos.madrid.es/example"}
            _, historical = extract_contracts(path, resource, old, set(), seen)
            source, records = extract_contracts(
                path,
                {**resource, "description": "Contratos modificados inscritos"},
                old,
                set(),
                seen,
            )
        self.assertEqual(historical, [])
        self.assertEqual(source["examined"], 1)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["status"], "modificacion_contractual_inscrita")
        self.assertEqual(records[0]["role"], "auxiliary")
        self.assertEqual(records[0]["payload"]["incidence_register"], "2025000001")

    def test_ecu_functional_mailbox_filter(self):
        self.assertEqual(ecu_mailbox("nombre@example.es / info@example.es"), "info@example.es")
        self.assertEqual(ecu_mailbox("nombre@example.es"), "")


class PlacspTests(unittest.TestCase):
    def test_uses_realized_location_and_keeps_source_status(self):
        template = """<entry xmlns="http://www.w3.org/2005/Atom">
          <id>https://contrataciondelestado.es/prueba/123</id>
          <updated>2026-11-30T20:00:00+01:00</updated>
          <ContractFolderStatus>
            <ContractFolderID>12/2026</ContractFolderID>
            <ContractFolderStatusCode>PUB</ContractFolderStatusCode>
            <ProcurementProject>
              <Name>Rehabilitación de fachada del edificio</Name>
              <RealizedLocation><CountrySubentityCode>{code}</CountrySubentityCode></RealizedLocation>
            </ProcurementProject>
          </ContractFolderStatus>
        </entry>"""
        seen = set()
        madrid = ElementTree.fromstring(template.format(code="ES300"))
        elsewhere = ElementTree.fromstring(template.format(code="ES523"))
        self.assertIsNone(extract_entry(elsewhere, "feed.atom", seen))
        record = extract_entry(madrid, "feed.atom", seen)
        self.assertEqual(record["status"], "placsp_pub")
        self.assertEqual(record["municipality"], "Comunidad de Madrid")
        self.assertEqual(record["nif"], "")
        self.assertIsNone(extract_entry(madrid, "second.atom", seen))


if __name__ == "__main__":
    unittest.main()
