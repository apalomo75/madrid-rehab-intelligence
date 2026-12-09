"""Regression cases for official S65 source extracts."""

from __future__ import annotations

import csv
import io
import unittest
from datetime import date

from madrid_rehab.session65_cae_sources import parse
from madrid_rehab.session65_contract_sources import records as contract_records
from madrid_rehab.session65_municipal_sources import SOURCE_FIELDS, extract
from madrid_rehab.session65_sources import _madrid_items, _object_records


class SourceExtractionTests(unittest.TestCase):
    def test_borme_madrid_is_selected_at_item_level(self):
        item = {
            "titulo": "Madrid",
            "identificador": "BORME-A-2026-1-28",
            "url_xml": "https://www.boe.es/diario_borme/xml.php?id=BORME-A-2026-1-28",
        }
        sections = [{"codigo": "A", "item": [dict(item, titulo="Barcelona"), item]}]
        data = {"data": {"sumario": {"diario": {"seccion": sections}}}}
        self.assertEqual(list(_madrid_items(data)), [(item["identificador"], item["url_xml"])])

    def test_borme_carries_company_object_and_sheet_without_names_from_appointments(self):
        raw = """
        <documento><texto>
        <p class="articulo">1234 - EMPRESA DE EJEMPLO SL.</p>
        <p class="parrafo">Constitución. Objeto social: Administración de fincas.
        Domicilio: Madrid. Nombramientos: Persona que no se incorpora.
        Datos registrales: H M 123456.</p>
        </texto></documento>
        """.encode()
        rows = list(_object_records(raw, "D", "https://www.boe.es/fact", date(2026, 1, 2)))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["expediente_o_registro"], "M 123456")
        self.assertEqual(rows[0]["entidad"], "EMPRESA DE EJEMPLO SL")
        self.assertEqual(rows[0]["nivel_evidencia"], "C")
        self.assertNotIn("Nombramientos", str(rows))

    def test_cae_filtered_on_corporate_registration_and_provincial_address(self):
        raw = """
        <div id="sujetos-delegados"><h3>Sujetos Delegados</h3></div>
        <p>Última actualización del listado: 22/07/2026</p>
        <div data-cmp-hook-accordion="item" id="company">
          <span class="cmp-accordion__title">Ejemplo SA</span>
          <p><b>NIF:</b> A59846303</p>
          <p><b>Código de identificación:</b> SD-A59846303</p>
          <p><b>Dirección:</b> Calle de Ejemplo 1, 28049 Madrid (Madrid, España)</p>
          <p><b>Email:</b> persona@example.org</p>
        </div>
        <div data-cmp-hook-accordion="item" id="other">
          <span class="cmp-accordion__title">Ejemplo fuera SA</span>
          <p><b>NIF:</b> A59846303</p>
          <p><b>Código de identificación:</b> SD-A59846303</p>
          <p><b>Dirección:</b> Calle de Madrid 1, 08045 Barcelona (Barcelona, España)</p>
        </div>
        """.encode()
        rows, stats = parse(raw)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["rol"], "sujeto_delegado_cae")
        self.assertNotIn("persona@example.org", str(rows))
        self.assertEqual(stats["cards_with_corporate_registration"], 2)

    def test_framework_derived_contract_uses_its_own_scope_and_identifier(self):
        raw = (
            "OBJETO DEL CONTRATO;OBJETO CB/CESDA;TIPO DE CONTRATO;ADJUDICATARIO;"
            "N. DE CONTRATO DEL CB/CESDA;N. DE EXPEDIENTE CB/CESDA\n"
            "Rehabilitación de edificios;Compra de material de oficina;Obras;"
            "(B81173171) EJEMPLO SL;2024A;CASE-A\n"
            "Acuerdo marco genérico;Rehabilitación de edificios;Obras;"
            "(B81173171) EJEMPLO SL;2024B;CASE-B\n"
        ).encode()
        found, counts = contract_records(
            raw, {"name": "fixture", "url": "https://datos.madrid.es/fixture"}
        )
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["expediente_o_registro"], "CASE-B")
        self.assertEqual(counts["reviewed_topic_rows"], 1)

    def test_municipal_act_dedupes_exact_location_and_date_then_keeps_new_version(self):
        buffer = io.StringIO()
        prefix = "fecha - "
        fields = (*SOURCE_FIELDS, *(prefix + unit for unit in ("Año", "Mes", "Día")))
        writer = csv.DictWriter(buffer, fieldnames=fields, delimiter=";")
        writer.writeheader()
        row = dict(
            zip(
                fields,
                (
                    "350/2026/00012",
                    "Licencia urbanística residencial",
                    "CENTRO",
                    "Comunidad de Propietarios",
                    "CL",
                    "PRUEBA",
                    "15",
                    "123",
                    "2026",
                    "julio",
                    "8",
                ),
                strict=True,
            )
        )
        writer.writerow(row)
        writer.writerow({**row, "fecha - Día": "9"})
        writer.writerow({**row, "fecha - Día": "10", "PERSONA_INTERESADA": "Persona Física"})
        records, stats = extract(
            buffer.getvalue().encode(),
            "licencia_residencial",
            "otorgada",
            prefix,
            "https://datos.madrid.es/fixture",
            {("350/2026/00012", "123", "2026-07-08")},
            set(),
        )
        self.assertEqual([record["fecha_acto"] for record in records], ["2026-07-09"])
        self.assertEqual(stats["community_residential"], 2)
        self.assertEqual(stats["already_in_local_s10"], 1)


if __name__ == "__main__":
    unittest.main()
