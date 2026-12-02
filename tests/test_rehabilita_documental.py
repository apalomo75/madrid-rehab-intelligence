import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from madrid_rehab import rehabilita_documental as pilot
from madrid_rehab.territorial_pilot import Grant

NIF = "H" + "0" * 8
CASE = "000/2021/00000"
SOURCE = "https://sede.madrid.es/fixture.pdf"
REF = "0000000AA0000A"


def extract(date="16/06/2023", amount="10.123,45"):
    return {
        "9427": {
            "url": SOURCE,
            "lines": [
                f"L2@P1: {CASE} VIAL PRUEBA",
                "L3@P1: 1 PORTAL A",
                f"L4@P1: {NIF} COM. PROP. 12.123,45 € {amount} € {date} 24 meses",
            ],
        }
    }


def grant():
    return Grant(
        "1",
        pilot.PILOT,
        NIF,
        "Comunidad de prueba",
        "LOCAL / MADRID",
        "Plan 2021",
        "2023-06-16",
        1012345,
        "concedida_en_snpsap",
        pilot.SEARCH,
        "2026-11-30",
        "subvención",
        "1",
        ambito_territorial="ES300",
    )


def case():
    return {
        "case_id": CASE,
        "call": pilot.EDITIONS[pilot.PILOT],
        "SUB_AYTO_R_cents": 1012345,
        "SUB_AYTO_R_state": "observed",
        "source_record_sha256": "fixture",
        "identity_usable": True,
        "original_address": "CALLE VIAL PRUEBA 1 A",
    }


def location():
    return {
        "case_id": CASE,
        "matching_method": "exact_official_alias_number_qualifier",
        "postal_version_ids": '["1"]',
        "access_ids": '["access"]',
        "link_class": "A",
        "parcel_ref14": REF,
    }


def postal_row(**extra):
    return {
        "id": "1",
        "access_id": "access",
        "kind": "CALLE",
        "access_type": "PORTAL",
        "number_key": "1",
        "complement_key": "A",
        "status": "confirmed",
        "refs": json.dumps([REF]),
        **extra,
    }


class DocumentLinkTests(unittest.TestCase):
    def test_parse_wrapped_row_and_validation(self):
        (row,) = pilot.read_annexes(extract())
        self.assertEqual((row.importe, row.fecha_decreto), (1012345, "2023-06-16"))
        self.assertEqual(row.localizador, "L2@P1,L3@P1,L4@P1")
        for document in (extract(date="31/06/2023"), extract(amount="1,23,4")):
            with self.assertRaises(ValueError):
                pilot.read_annexes(document)

    def test_exact_document_postal_and_parcel(self):
        search = Mock(return_value=([postal_row()], 1))
        (row,) = pilot.reconcile(
            [grant()], pilot.read_annexes(extract()), [case()], [location()], search
        )
        search.assert_called_once_with("28079", "CALLE VIAL PRUEBA", "1", "A")
        self.assertEqual(row["calidad_documental"], "A")
        self.assertEqual(row["geografia"]["precision"], "parcela_confirmada")
        self.assertEqual(row["geografia"]["referencia_catastral"], REF)
        self.assertEqual(pilot.summarize([row])["importe_localizado_centimos_bdns"], 1012345)
        self.assertEqual(pilot.summarize([row])["duplicados_bdns_plan_confirmados"], 1)

    def test_portal_and_postal_identity_must_match(self):
        (row,) = pilot.read_annexes(extract())
        for postal_candidate in (
            postal_row(access_type="NUMERO"),
            postal_row(complement_key="B"),
            postal_row(id="otra-version"),
            postal_row(refs='["otra-parcela"]'),
        ):
            link = pilot.geography(
                row, case(), [location()], Mock(return_value=([postal_candidate], 1))
            )
            self.assertEqual(link["precision"], "direccion_actuacion")
            self.assertNotIn("referencia_catastral", link)

    def test_nonexact_matches_cannot_deduplicate_or_geolocate(self):
        search = Mock()
        base = grant()
        options = [
            ("B", replace(base, fecha_concesion="2023-06-17"), pilot.read_annexes(extract())),
            ("B", replace(base, importe=100), pilot.read_annexes(extract())),
            ("C", base, []),
            ("D", replace(base, id_convocatoria="123"), []),
        ]
        for level, bdns, documents in options:
            with self.subTest(level=level):
                (row,) = pilot.reconcile([bdns], documents, [case()], [location()], search)
                self.assertEqual(row["calidad_documental"], level)
                self.assertEqual(row["geografia"]["precision"], "ambito_convocatoria")
                self.assertFalse(row["duplicado_bdns_plan_confirmado"])
        search.assert_not_called()

    def test_competing_claims_and_conflicting_rows(self):
        documents = pilot.read_annexes(extract())
        competing = [grant(), replace(grant(), id_concesion="2")]
        rows = pilot.reconcile(competing, documents, [case()], [location()], Mock())
        self.assertEqual([row["calidad_documental"] for row in rows], ["B", "B"])
        conflicting = documents + [replace(documents[0], fecha_decreto="2023-06-17")]
        (row,) = pilot.reconcile([grant()], conflicting, [case()], [location()], Mock())
        self.assertEqual(row["calidad_documental"], "B")

    def test_real_offline_contract(self):
        annex = Path("data/raw/territorial_s41/capture_01/anexos_extractos.json")
        control = Path("data/processed/territorial_pilot/s41_control_s40_01")
        if not annex.is_file() or not (control / "concesiones.json").is_file():
            self.skipTest("Evidencia local S41 ausente")
        with tempfile.TemporaryDirectory() as root, patch.object(pilot, "ROOT", Path(root)):
            metrics = pilot.run(annex, "validation", control=control)
        self.assertEqual(metrics["pares_s40_edicion_importe"], 3)
        self.assertEqual(metrics["documentos_con_filas_revisadas"], 3)
        self.assertEqual(metrics["total_revisado"]["concesiones"], 7)
        self.assertEqual(metrics["total_revisado"]["nominal_total_centimos_bdns"], 54444967)
        self.assertEqual(
            metrics["cohorte_rehabilita_2021"]["calidad_documental"],
            {"A": 1, "B": 2, "C": 0, "D": 0},
        )
        self.assertEqual(metrics["total_revisado"]["parcelas_distintas_confirmadas"], 1)
        self.assertEqual(metrics["bdns_peticiones"], 0)
