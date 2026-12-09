"""Regression cases for scoped keys, observations and cautious identity admission."""

import sqlite3
import tempfile
import unittest
from pathlib import Path

from madrid_rehab.session62_catalog import ensure_schema
from madrid_rehab.session65_professionals import Identities, import_professionals
from madrid_rehab.session65_raw import SCHEMA, ingest_resource


class FusionIntakeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript(SCHEMA)
        ensure_schema(self.db)

    def test_distinct_portals_sharing_rc14_and_source_are_preserved(self):
        source = self.root / "Portales_AD_multivivienda.csv"
        source.write_text(
            "codigo_ine;rc14;id_direccion_INSPIRE;fuente_ad\n"
            "28005;9011625VK6891S;PORTAL1;https://example.org/ad\n"
            "28005;9011625VK6891S;PORTAL2;https://example.org/ad\n",
            encoding="utf-8",
        )
        for _ in range(2):
            ingest_resource(self.db, source, "lote", source.name)
        counts = dict(
            self.db.execute("SELECT namespace,count(*) FROM s65_territorial_key GROUP BY 1")
        )
        self.assertEqual(counts, {"INSPIRE_AD": 2, "RC14": 1})
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM s65_source_occurrence").fetchone()[0], 2
        )

    def test_names_without_contacts_and_repeated_lots(self):
        source = self.root / "Administradores.csv"
        source.write_text(
            "id_observacion;tipo;entidad;estado;fuente_url\n"
            "1;administrador;Despacho Bronce;oficina_publicada;https://example.org/1\n"
            "2;administrador;Administración de fincas;pista;https://example.org/2\n",
            encoding="utf-8",
        )
        for lot in ("a", "b"):
            ingest_resource(self.db, source, lot, source.name)
        for _ in range(2):
            import_professionals(self.db, self.root)
        self.assertEqual(self.db.execute("SELECT count(*) FROM commercial_entity").fetchone()[0], 1)
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM commercial_entity_contact").fetchone()[0], 0
        )
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM commercial_reference_pending").fetchone()[0], 2
        )
        self.assertEqual(list(self.db.execute("PRAGMA foreign_key_check")), [])

    def test_shared_website_candidate_without_automatic_merge(self):
        matcher = Identities()
        matcher.add(
            "existing", {"display_name": "Constructora Norte", "website": "https://norte.example/"}
        )
        record = {"display_name": "Elevación Sur", "website": "https://norte.example/contacto"}
        self.assertEqual(matcher.match(record), (None, "website_alias_review", {"existing"}))

    def test_two_matching_names_do_not_get_arbitrary_identity(self):
        matcher = Identities()
        for candidate in ("one", "two"):
            matcher.add(candidate, {"display_name": "Despacho Ejemplo"})
        self.assertEqual(
            matcher.match({"display_name": "Despacho Ejemplo"}),
            (None, "name_only_overlap", {"one", "two"}),
        )
