"""Focused tests for the S64 private copy and incremental importer."""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from madrid_rehab.session62_catalog import ensure_schema
from madrid_rehab.session64_master import (
    copy_s63_to_s64,
    import_batch,
    import_award_observations,
    import_linked_enrichments,
)


class Session64MasterTests(unittest.TestCase):
    def test_copy_refuses_overwrite_and_preserves_catalog(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, destination = root / "source.sqlite", root / "copy.sqlite"
            db = sqlite3.connect(source)
            ensure_schema(db)
            db.close()
            copy_s63_to_s64(source, destination)
            with self.assertRaises(FileExistsError):
                copy_s63_to_s64(source, destination)
            check = sqlite3.connect(destination)
            self.assertEqual(check.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertIsNotNone(
                check.execute(
                    "SELECT 1 FROM sqlite_master WHERE name='commercial_entity'"
                ).fetchone()
            )
            check.close()

    def test_import_is_idempotent_and_keeps_incomplete_identity(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "catalog.sqlite"
            db = sqlite3.connect(path)
            ensure_schema(db)
            db.close()
            record = {
                "record_id": "test-1",
                "entity_name": "Administración Vecinal Ejemplo",
                "entity_type": "administrator",
                "evidence_level": "C",
                "office_municipality": "Getafe",
                "professional_phones": ["910000000"],
                "source_urls": ["https://example.org/ficha"],
                "checked_on": "2026-12-02",
            }
            first = import_batch(path, [record], "s64_test", "administrator")
            second = import_batch(path, [record], "s64_test", "administrator")
            self.assertEqual(first["catalog_counts"]["administrator_organizations"], 1)
            self.assertEqual(second["catalog_counts"]["administrator_organizations"], 1)
            check = sqlite3.connect(path)
            self.assertEqual(
                check.execute("SELECT count(*) FROM commercial_entity_source").fetchone()[0], 1
            )
            self.assertEqual(
                check.execute("SELECT count(*) FROM commercial_entity_contact").fetchone()[0], 1
            )
            check.close()

    def test_import_maps_singular_professional_contact_fields(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "catalog.sqlite"
            db = sqlite3.connect(path)
            ensure_schema(db)
            db.close()
            record = {
                "source_record_id": "test-singular-contact",
                "display_name": "Despacho con campos singulares",
                "entity_type": "administrator_desk_candidate",
                "admission_level": "B",
                "professional_phone": "910000001",
                "professional_email": "contacto@example.org",
                "source_url": "https://example.org/contacto",
                "checked_on": "2026-12-02",
            }
            import_batch(path, [record], "s64_test", "administrator")
            check = sqlite3.connect(path)
            self.assertEqual(
                check.execute(
                    "SELECT contact_type,contact_value FROM commercial_entity_contact ORDER BY contact_type"
                ).fetchall(),
                [("email", "contacto@example.org"), ("phone", "910000001")],
            )
            check.close()

    def test_explicit_enrichment_adds_office_without_duplicate(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "catalog.sqlite"
            db = sqlite3.connect(path)
            ensure_schema(db)
            entity_id = "existing-entity"
            db.execute(
                "INSERT INTO commercial_entity(entity_id,entity_type,display_name,evidence_level,canonical,identity_basis,first_source_table,first_source_id) VALUES(?,?,?,?,?,?,?,?)",
                (entity_id, "administrator", "Despacho existente", "B", 0, "test", "test", "base"),
            )
            db.commit()
            db.close()
            record = {
                "existing_entity_id": entity_id,
                "entity_name": "Despacho existente",
                "type": "office_location_enrichment",
                "office_address": "Calle 1",
                "office_municipality": "Getafe",
                "source_url": "https://example.org",
                "checked_on": "2026-12-02",
            }
            self.assertEqual(
                import_linked_enrichments(path, [record], "source")["offices_added"], 1
            )
            self.assertEqual(
                import_linked_enrichments(path, [record], "source")["offices_added"], 0
            )
            check = sqlite3.connect(path)
            self.assertEqual(
                check.execute("SELECT count(*) FROM commercial_entity").fetchone()[0], 1
            )
            self.assertEqual(
                check.execute("SELECT count(*) FROM commercial_entity_office").fetchone()[0], 1
            )
            check.close()

    def test_explicit_enrichment_accepts_new_service_areas_alias(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "catalog.sqlite"
            db = sqlite3.connect(path)
            ensure_schema(db)
            entity_id = "existing-entity"
            db.execute(
                "INSERT INTO commercial_entity(entity_id,entity_type,display_name,evidence_level,canonical,identity_basis,first_source_table,first_source_id) VALUES(?,?,?,?,?,?,?,?)",
                (entity_id, "administrator", "Despacho existente", "B", 0, "test", "test", "base"),
            )
            db.commit()
            db.close()
            record = {
                "record_id": "service-area-enrichment",
                "existing_entity_id": entity_id,
                "new_service_areas": ["Morata de Tajuña", "Loeches"],
                "source_url": "https://example.org/zonas",
                "checked_on": "2026-12-02",
            }
            self.assertEqual(
                import_linked_enrichments(path, [record], "source")["service_areas_added"], 2
            )
            self.assertEqual(
                import_linked_enrichments(path, [record], "source")["service_areas_added"], 0
            )
            check = sqlite3.connect(path)
            self.assertEqual(
                check.execute(
                    "SELECT area_label FROM commercial_entity_service_area ORDER BY area_label"
                ).fetchall(),
                [("Loeches",), ("Morata de Tajuña",)],
            )
            check.close()

    def test_explicit_enrichment_can_attach_to_rehabilitator(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "catalog.sqlite"
            db = sqlite3.connect(path)
            ensure_schema(db)
            entity_id = "existing-rehab"
            db.execute(
                "INSERT INTO commercial_entity(entity_id,entity_type,display_name,evidence_level,canonical,identity_basis,first_source_table,first_source_id) VALUES(?,?,?,?,?,?,?,?)",
                (
                    entity_id,
                    "rehabilitator",
                    "Rehabilitador existente",
                    "B",
                    0,
                    "test",
                    "test",
                    "base",
                ),
            )
            db.commit()
            db.close()
            record = {
                "record_id": "rehab-enrichment",
                "existing_entity_id": entity_id,
                "new_specialties": ["fachadas"],
                "source_url": "https://example.org/rehabilitacion",
                "checked_on": "2026-12-02",
            }
            self.assertEqual(
                import_linked_enrichments(path, [record], "source")["specialties_added"], 1
            )
            check = sqlite3.connect(path)
            self.assertEqual(
                check.execute("SELECT specialty FROM commercial_entity_specialty").fetchall(),
                [("fachadas",)],
            )
            check.close()

    def test_partial_award_observation_is_separate_and_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "catalog.sqlite"
            sqlite3.connect(path).close()
            row = {
                "record_id": "case-1-row-1",
                "record_type": "residential_rehabilitation_award",
                "program": "ARRUR example",
                "municipality_as_published": "Example municipality",
                "case_id": "ARRUR-01",
                "address_as_published": "ARRUR-01",
                "address_is_case_alias": True,
                "eligible_cost_eur": 1000.25,
                "approved_grant_eur": 250.5,
                "amount_eur": 250.5,
                "future_annuality_amount_eur": 100.25,
                "administrative_status": "approved_order",
                "payment_status": "not_confirmed",
                "works_completion_status": "not_confirmed",
                "source_url": "https://example.org/order.pdf",
                "evidence_level": "A",
            }
            self.assertEqual(import_award_observations(path, [row], "test")["new_observations"], 1)
            self.assertEqual(import_award_observations(path, [row], "test")["new_observations"], 0)
            db = sqlite3.connect(path)
            saved = db.execute(
                "SELECT eligible_cost_cents,approved_grant_cents,address_is_case_alias,payment_status,reported_amount_cents,future_annuality_amount_cents FROM session64_award_observation"
            ).fetchone()
            self.assertEqual(saved, (100025, 25050, 1, "not_confirmed", 25050, 10025))
            db.close()


if __name__ == "__main__":
    unittest.main()
