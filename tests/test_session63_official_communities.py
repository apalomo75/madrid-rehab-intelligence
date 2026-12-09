"""Tests for parsing and non-duplicating Fuenlabrada source rows."""

import sqlite3
import unittest

from madrid_rehab.session63_official_communities import (
    integrate_community_references,
    integrate_source_observations,
    parse_fuenlabrada_2025_accessibility,
)


def sample_pdf_text() -> str:
    rows = ["RELACIÓN DEFINITIVA DE BENEFICIARIOS E IMPORTE POR"]
    for order in range(1, 35):
        rows.extend(
            [
                str(order),
                "01/01/2025",
                f"12345{order:02d}A H80596885 C.P. CALLE {order}, 1 Favorable 1.a 1.000,00 € 500,00 €",
            ]
        )
    rows.extend(
        [
            "PRESUPUESTO TOTAL SUBVENCIÓN",
            "RELACIÓN DEFINITIVA DE EXCLUIDOS Y MOTIVOS DE",
            "1",
            "01/01/2025 15:28:41",
            "7654321A H79550190 C.P. CALLE FRANCIA, 36 Desfavorable 1.A.04",
            "MOTIVO DE EXCLUSIÓN",
        ]
    )
    return "\n".join(rows)


class Session63OfficialCommunitiesTests(unittest.TestCase):
    def test_extracts_34_awards_and_one_excluded_reference(self) -> None:
        records = parse_fuenlabrada_2025_accessibility(sample_pdf_text(), "a" * 64)
        self.assertEqual(len(records), 35)
        self.assertEqual(
            sum(r["record_type"] == "community_grant_observation" for r in records), 34
        )
        self.assertEqual(
            sum(r["record_type"] == "community_application_reference" for r in records), 1
        )
        self.assertEqual(records[0]["amount_cents"], 50_000)
        self.assertEqual(records[-1]["administrative_state"], "final_excluded_application")

    def test_source_rows_do_not_recreate_existing_grants(self) -> None:
        records = parse_fuenlabrada_2025_accessibility(sample_pdf_text(), "b" * 64)
        db = sqlite3.connect(":memory:")
        db.execute(
            "CREATE TABLE grant_observation(source TEXT,source_id TEXT,record_type TEXT,grant_id TEXT,call_id TEXT,nif TEXT,amount_cents INTEGER,state TEXT,amount_kind TEXT)"
        )
        db.execute(
            "INSERT INTO grant_observation VALUES(?,?,?,?,?,?,?,?,?)",
            (
                "fuenlabrada_accessibility_2025_award",
                "existing",
                "grant",
                "existing-grant",
                "Ayudas accesibilidad arquitectónica en edificios residenciales 2025, Programa 1",
                "H80596885",
                50_000,
                "granted",
                "grant",
            ),
        )
        first = integrate_source_observations(db, records)
        second = integrate_source_observations(db, records)
        self.assertEqual(first["awards_matched_to_existing_canonical_observation"], 34)
        self.assertEqual(first["new_canonical_awards"], 0)
        self.assertEqual(second["award_source_observations_inserted"], 0)
        self.assertEqual(
            db.execute("SELECT count(*) FROM session63_grant_source_observation").fetchone()[0], 35
        )
        db.close()

    def test_no_nif_community_references_are_retained_separately_and_idempotently(self) -> None:
        db = sqlite3.connect(":memory:")
        db.execute("CREATE TABLE community(nif TEXT PRIMARY KEY, name TEXT NOT NULL)")
        records = [
            {
                "record_id": "leganes2006:001",
                "name": "C.P. EJEMPLO",
                "nif_h": None,
                "address_text_as_published": "CALLE EJEMPLO 1",
                "municipality": "Leganés",
                "administrative_state": "award_explicitly_approved_in_plenary_minutes",
                "source_url": "https://example.org/minutes.pdf",
                "evidence_level": "A_official_municipal_plenary_minutes",
            },
            {
                "record_id": "leganes2006:002",
                "name": None,
                "nif_h": "H79756797",
                "address_text_as_published": "CALLE EJEMPLO 2",
                "municipality": "Leganés",
                "administrative_state": "award_explicitly_approved_in_plenary_minutes",
                "source_url": "https://example.org/minutes.pdf",
                "evidence_level": "A_official_municipal_plenary_minutes",
            },
        ]
        first = integrate_community_references(db, records)
        second = integrate_community_references(db, records)
        self.assertEqual(first["inserted_reference_rows"], 2)
        self.assertEqual(first["new_canonical_h_communities"], 1)
        self.assertEqual(second["inserted_reference_rows"], 0)
        self.assertEqual(
            db.execute("SELECT count(*) FROM session63_community_reference").fetchone()[0],
            2,
        )
        self.assertEqual(db.execute("SELECT count(*) FROM community").fetchone()[0], 1)
        db.close()

    def test_invalid_published_h_nif_is_retained_but_not_canonicalized(self) -> None:
        db = sqlite3.connect(":memory:")
        db.execute("CREATE TABLE community(nif TEXT PRIMARY KEY, name TEXT NOT NULL)")
        result = integrate_community_references(
            db,
            [
                {
                    "record_id": "invalid-h-1",
                    "name": "C.P. Referencia",
                    "nif_h": "H78862534",
                    "address_text_as_published": "Calle de ejemplo 1",
                    "municipality": "Aranjuez",
                    "administrative_state": "approved_beneficiary_list",
                    "source_url": "https://example.org/official.pdf",
                    "evidence_level": "A",
                }
            ],
        )
        reference = db.execute(
            "SELECT nif_h,identity_status FROM session63_community_reference"
        ).fetchone()
        self.assertEqual(result["invalid_h_references"], 1)
        self.assertEqual(reference, (None, "invalid_published_h_nif"))
        self.assertEqual(db.execute("SELECT count(*) FROM community").fetchone()[0], 0)
        db.close()


if __name__ == "__main__":
    unittest.main()
