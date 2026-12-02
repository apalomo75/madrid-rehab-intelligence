import json
import unittest
from datetime import date
from email.message import Message
from io import BytesIO
from unittest.mock import Mock
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from madrid_rehab.bdns import BDNSClient, BDNSError, normalize_nif
from madrid_rehab.territorial_pilot import (
    capture,
    communities,
    existing_audit,
    link_geography,
    normalize_grant,
    summarize,
)

# Identificador de fixture con dígitos cero. Las llamadas son siempre simuladas.
NIF = "H" + "0" * 8
SOURCE = "https://example.invalid/evidence"
STAMP = date(2026, 1, 1).isoformat()


def seed(**fields):
    return {
        "nif": NIF,
        "denominacion": "Comunidad de prueba",
        "tipo_entidad": "comunidad_propietarios",
        "fuente_identificacion": SOURCE,
        "fecha_consulta": STAMP,
        "condiciones_reutilizacion": "fixture",
        **fields,
    }


def award(**fields):
    return {
        "id": 1,
        "numeroConvocatoria": "2",
        "beneficiario": f"{NIF} Comunidad de prueba",
        "fechaConcesion": "2024-02-29",
        "importe": "12.35",
        **fields,
    }


def response(number, last, rows, total):
    payload = {"number": number, "last": last, "content": rows, "totalElements": total}
    result = BytesIO(json.dumps(payload).encode())
    result.headers = Message()
    result.headers["Content-Type"] = "application/json"
    return result


class TerritorialPilotTests(unittest.TestCase):
    def test_normalization_and_identification(self):
        self.assertEqual(normalize_nif(" es-h " + "0" * 8), NIF)
        self.assertIsNone(normalize_nif(NIF[:-1] + "1"))
        self.assertIsNone(normalize_nif(NIF[:-1] + "J"))
        self.assertEqual(
            communities([seed(), seed()])[0]["calidad_identificacion"], "comunidad_identificada"
        )
        self.assertEqual(len(communities([seed(), seed()])), 1)
        self.assertEqual(
            communities([seed(denominacion="")])[0]["calidad_identificacion"], "ambigua"
        )
        self.assertTrue(
            all(
                x["calidad_identificacion"] == "ambigua"
                for x in communities([seed(), seed(denominacion="Otra")])
            )
        )
        other = seed(nif="B" + "0" * 8, tipo_entidad="otra_entidad")
        self.assertEqual(communities([other])[0]["calidad_identificacion"], "otra_entidad")

    def test_pagination_and_duplicate(self):
        opener = Mock(
            side_effect=[response(0, False, [award()], 2), response(1, True, [award()], 2)]
        )
        sleep = Mock()
        client = BDNSClient(opener=opener, clock=lambda: 0, sleep=sleep)
        grants, queries, issues = capture(client, communities([seed()]), STAMP)
        self.assertEqual((len(grants), queries["completadas"], issues["id_repetido"]), (1, 1, 1))
        sleep.assert_called_once_with(2)
        for page, call in enumerate(opener.call_args_list):
            params = parse_qs(urlsplit(call.args[0].full_url).query)
            self.assertEqual(params["page"], [str(page)])
            self.assertEqual(params["nifCif"], [NIF])

    def test_error_hides_request_and_incomplete_batch_is_excluded(self):
        error = HTTPError(f"https://example.invalid/?nifCif={NIF}", 429, "limit", {}, None)
        opener = Mock(side_effect=[response(0, False, [award()], 2), error])
        client = BDNSClient(opener=opener, sleep=Mock())
        grants, queries, _ = capture(client, communities([seed()]), STAMP)
        self.assertEqual(grants, [])
        self.assertEqual(queries, {"http_429": 1})
        bad_page = BDNSClient(opener=Mock(return_value=response(0, True, [], 1)))
        with self.assertRaisesRegex(BDNSError, "^paginacion_inconsistente$"):
            list(bad_page.by_nif(NIF))

    def test_conflicting_duplicate_is_excluded(self):
        opener = Mock(return_value=response(0, True, [award(), award(importe=14)], 2))
        grants, _, issues = capture(BDNSClient(opener=opener), communities([seed()]), STAMP)
        self.assertFalse(grants)
        self.assertEqual(issues["ids_en_conflicto"], 1)

    def test_dates_amounts_and_beneficiary(self):
        g = normalize_grant(award(), NIF, STAMP)
        self.assertEqual(g.importe, 1235)
        for fields in (
            {"importe": "1.005"},
            {"importe": "NaN"},
            {"importe": -1},
            {"fechaConcesion": "2023-02-29"},
            {"beneficiario": "NO ACREDITADO"},
        ):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                normalize_grant(award(**fields), NIF, STAMP)

    def test_geography_evidence_levels(self):
        g = normalize_grant(award(direccion="Domicilio"), NIF, STAMP)
        evidence = {"id_concesion": "1", "fuente": SOURCE, "ambito": "actuacion"}
        self.assertEqual(g.direccion_actuacion, "")
        cases = [
            ("E", {"ambito": "fiscal", "direccion_actuacion": "Domicilio"}),
            ("E", {"id_concesion": "2", "municipio_actuacion": "Madrid"}),
            ("D", {"municipio_actuacion": "Madrid"}),
            ("C", {"codigo_postal_actuacion": "28001"}),
            (
                "B",
                {"direccion_actuacion": "Vial de prueba", "referencia_catastral": "0000000AA0000A"},
            ),
            ("A", {"parcela_confirmada": True, "referencia_catastral": "0000000AA0000A"}),
        ]
        for level, fields in cases:
            with self.subTest(level=level):
                self.assertEqual(
                    link_geography(g, evidence | fields).calidad_vinculo_geografico, level
                )
        scoped = link_geography(
            g,
            evidence
            | {
                "ambito": "convocatoria",
                "id_convocatoria": "2",
                "ambito_territorial": "ES300",
                "municipio_actuacion": "Madrid",
                "direccion_actuacion": "Domicilio",
            },
        )
        self.assertEqual(scoped.calidad_vinculo_geografico, "D")
        self.assertEqual((scoped.municipio_actuacion, scoped.direccion_actuacion), ("", ""))
        self.assertEqual(summarize([scoped])["ubicacion_actuacion_verificable_pct"], 0)
        self.assertEqual(summarize([])["ubicacion_actuacion_verificable_pct"], None)

    def test_real_snapshots_contract(self):
        from madrid_rehab.territorial_pilot import PLAN, PRTR

        if not (PLAN / "cases.parquet").is_file() or not (PRTR / "grants.parquet").is_file():
            self.skipTest("Snapshots locales ausentes")
        result = existing_audit([])
        self.assertGreater(result["plan_expedientes"], 0)
        self.assertGreater(result["prtr_expedientes"], 0)
        self.assertEqual(result["estado_reconciliacion"], "sin_clave_compartida")
