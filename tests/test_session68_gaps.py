import hashlib
import json
import sqlite3
import tempfile
import unittest
import zipfile
from contextlib import closing
from datetime import date
from pathlib import Path
from unittest.mock import patch

from madrid_rehab.acquisition.archive import inspect_zip
from madrid_rehab.acquisition.engine import integrate, verify
from madrid_rehab.gap_analysis.model import administrative, professionals, relations
from madrid_rehab.gap_analysis.workflow import campaign, compare_professionals, rankings
from madrid_rehab.session62_catalog import CatalogBuilder, ensure_schema
from madrid_rehab.session66_master import SCHEMA, digest

DAY = date(2026, 12, 9)
MUNI = [
    {"municipality_code": "28079", "name": "Madrid"},
    {"municipality_code": "28065", "name": "Getafe"},
]


class Session68Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.base = self.root / "base.sqlite"
        self.output = self.root / "output.sqlite"
        self.store = self.root / "store"
        with closing(sqlite3.connect(self.base)) as db, db:
            ensure_schema(db)
            db.executescript(SCHEMA)
            db.executescript("""
              CREATE TABLE community(nif TEXT PRIMARY KEY,name TEXT);
              CREATE TABLE grant_event(id TEXT PRIMARY KEY);
              CREATE TABLE observation(source,source_id,record_type,entity_id,url,checked_on,updated_on,reuse_scope,payload_json,
                PRIMARY KEY(source,source_id,record_type));
              CREATE TABLE grant_observation(source,source_id,record_type,grant_id,call_id,nif,amount_cents,granted_on,state,amount_kind,
                PRIMARY KEY(source,source_id));
              CREATE TABLE s65_territorial_key(key_id,namespace,scope,source_key);
              CREATE TABLE s65_observation(observation_id,resource_id,source_url,payload_json,payload_sha256);
              CREATE TABLE s65_community_reference(observation_id,community_nif,community_key,published_name,municipality,
                published_address,identity_status);
              CREATE TABLE s65_administrative_observation(observation_id,administrative_kind,municipality,municipality_code,event_date,
                published_state,program_or_label,case_id,published_address,fact_key);
            """)
            builder = CatalogBuilder(db)
            self.entity = builder.add(
                "test",
                "p",
                {
                    "display_name": "Prueba Madrid SL",
                    "tax_id": "B12345674",
                    "office_municipality": "Madrid",
                },
                forced_type="rehabilitator",
            )
            self.web_only = builder.add(
                "test",
                "web",
                {"display_name": "Prueba Portal SA", "website": "https://example.net"},
                forced_type="administrator",
            )

    def packet(self, filename, entries):
        path = self.root / filename
        approvals = {}
        with zipfile.ZipFile(path, "w") as archive:
            for index, (adapter, rows) in enumerate(entries):
                payload = "\n".join(map(json.dumps, rows)).encode() + b"\n"
                archive.writestr(f"{index}.jsonl", payload)
                if adapter:
                    approvals[hashlib.sha256(payload).hexdigest()] = {
                        "adapter": adapter,
                        "url": "https://datos.madrid.es/dataset/test",
                        "terms": "CC BY 4.0",
                        "published_or_retrieved_at": "2026-12-09",
                    }
        return inspect_zip(path, self.store), approvals

    def test_documentary_zip_and_replay(self):
        zip_data, approval = self.packet(
            "document.zip",
            [
                (
                    "communities_v1",
                    [
                        {
                            "kind": "community",
                            "key": "m1",
                            "status": "publicada",
                            "name": "Comunidad CL Prueba 1",
                            "nif": "H79475125",
                        },
                        {
                            "kind": "community",
                            "key": "m2",
                            "status": "publicada",
                            "name": "CDAD PROP CL PRUEBA 2",
                            "address": "CL PRUEBA 2",
                            "municipality": "Madrid",
                        },
                    ],
                ),
                (
                    "grants_v1",
                    [
                        {"kind": "grant", "key": "m:pay1", "status": "pago"},
                        {
                            "kind": "grant",
                            "key": "bdns:42",
                            "status": "concesion_publicada_snpsap",
                            "nif": "H79475125",
                            "date": "2026-08-01",
                            "payload": {
                                "published_concession_id": "42",
                                "published_concession_literal": "SB42",
                                "community_beneficiary": True,
                                "source_namespace": "bdns",
                                "call_id": "45",
                                "amount_cents": 12500,
                                "amount_kind": "grant_award",
                            },
                        },
                        {
                            "kind": "grant",
                            "key": "bdns:42",
                            "status": "concesion_publicada_snpsap",
                            "nif": "H79475125",
                            "date": "2026-08-01",
                            "payload": {"published_concession_id": "42", "amount_cents": 2},
                        },
                    ],
                ),
                (
                    "inspections_v1",
                    [
                        {
                            "kind": "inspection",
                            "key": "Madrid:2027:1",
                            "status": "obligacion_ite_publicada",
                            "municipality": "Madrid",
                            "payload": {"obligation_year": 2027},
                        },
                        {"kind": "inspection", "key": "bad", "status": "presumed_failure"},
                    ],
                ),
                (
                    "territory_v1",
                    [
                        {"kind": "ceee", "key": "10/012345.7/26", "status": "published"},
                        {
                            "kind": "rc14",
                            "key": "5814204VL3051S",
                            "status": "published",
                            "payload": {"ine": "28045"},
                        },
                    ],
                ),
                (None, [{"unknown": "preserved"}]),
            ],
        )
        before = digest(self.base)
        with patch("madrid_rehab.acquisition.documentary.historical_ndps", return_value=({}, {})):
            report = integrate(zip_data, self.store, self.base, self.output, approval)
        self.assertEqual(report["states"]["documentary_conflict"], 1)
        self.assertEqual(report["states"]["inspection_state_review"], 1)
        self.assertEqual(report["states"]["category_pending"], 1)
        self.assertEqual(report["status"], "partial")
        snapshot = digest(self.output)
        self.assertEqual(
            integrate(zip_data, self.store, self.base, self.output, approval)["replay_new_rows"], 0
        )
        self.assertEqual(digest(self.output), snapshot)
        self.assertEqual(digest(self.base), before)
        with closing(sqlite3.connect(self.output)) as db:
            self.assertEqual(db.execute("SELECT id FROM grant_event").fetchall(), [("bdns:42",)])
            self.assertEqual(db.execute("SELECT count(*) FROM community").fetchone()[0], 1)
            self.assertEqual(
                db.execute(
                    "SELECT count(*) FROM s66_community_reference WHERE nif IS NULL"
                ).fetchone()[0],
                1,
            )
            self.assertEqual(
                db.execute(
                    "SELECT count(*) FROM s66_relationship WHERE predicate LIKE '%building%'"
                ).fetchone()[0],
                0,
            )
            self.assertEqual(verify(db)["foreign_key_violations"], 0)

    def test_gap_resolved_only_by_evidence(self):
        package, approval = self.packet(
            "contact.zip",
            [
                (
                    "professionals_v1",
                    [
                        {
                            "display_name": "Prueba Madrid SL",
                            "role": "rehabilitator",
                            "tax_id": "B12345674",
                            "email": "oficina@example.org",
                        }
                    ],
                ),
                (
                    None,
                    [
                        {
                            "display_name": "Prueba Portal SA",
                            "role": "administrator",
                            "phone": "910000000",
                        }
                    ],
                ),
            ],
        )
        with closing(sqlite3.connect(self.base)) as db:
            db.row_factory = sqlite3.Row
            metrics = {r["entity_id"]: r for r in professionals(db, DAY)}
            self.assertFalse(metrics[self.entity]["any_contact"])
            self.assertTrue(metrics[self.web_only]["website"])
            self.assertIn("municipality", metrics[self.web_only]["missing"])
        integrate(package, self.store, self.base, self.output, approval)
        result = compare_professionals(self.base, self.output, DAY)
        self.assertEqual(result["contact_gaps_resolved"], 1)
        statuses = {r["entity_id"]: r for r in result["tasks"]}
        self.assertEqual(statuses[self.web_only]["status"], "unchanged")
        self.assertIn("email", statuses[self.entity]["resolved_fields"])

    def test_same_document_resolution_requires_published_h(self):
        old = {
            "kind": "community",
            "key": "mad:1",
            "status": "publicada",
            "case_id": "MAD-68-1",
            "municipality": "Madrid",
            "address": "CL PRUEBA 3",
            "name": "CDAD PROP CL PRUEBA 3",
        }
        new = old | {"nif": "H79475125"}
        first, a = self.packet("old.zip", [("communities_v1", [old])])
        second, b = self.packet("new.zip", [("communities_v1", [new])])
        with patch("madrid_rehab.acquisition.documentary.historical_ndps", return_value=({}, {})):
            integrate(first, self.store, self.base, self.output, a)
            integrate(second, self.store, self.base, self.output, b)
        with closing(sqlite3.connect(self.output)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM community").fetchone()[0], 1)
            self.assertEqual(
                db.execute("""SELECT count(*) FROM s66_relationship
                WHERE predicate='community_reference_resolution' AND evidence='verified'""").fetchone()[
                    0
                ],
                1,
            )

    def test_explicit_research_status_and_empty_safe_campaign(self):
        with closing(sqlite3.connect(self.base)) as db:
            db.row_factory = sqlite3.Row
            coverage, _ = administrative(
                db,
                MUNI,
                [
                    {
                        "family": "grants",
                        "municipality_code": "28079",
                        "coverage": "investigada_sin_resultados_pertinentes",
                    }
                ],
            )
            by_code = {r["municipality_code"]: r["coverage"] for r in coverage["grants"]["rows"]}
            self.assertEqual(
                by_code,
                {
                    "28065": "cobertura_no_determinada",
                    "28079": "investigada_sin_resultados_pertinentes",
                },
            )
            result = campaign(db, {}, "communities_without_nif", self.root / "empty", DAY)
            self.assertEqual(result["targets"], 0)
            self.assertTrue(Path(result["path"]).is_file())

    def test_historical_candidate_keeps_candidate_status(self):
        with closing(sqlite3.connect(self.base)) as db, db:
            db.row_factory = sqlite3.Row
            db.executescript("""
                CREATE TABLE s65_documentary_relationship(observation_id,relation_type,evidence_level,object_label,relation_status);
                INSERT INTO s65_observation VALUES('id',NULL,'https://datos.madrid.es/','','');
                INSERT INTO s65_documentary_relationship VALUES('id','community_property','D','literal','candidate_same_address_only');
            """)
            self.assertEqual(relations(db)[0]["evidence"], "candidate")

    def test_unknown_volume_is_not_invented(self):
        data = {
            "summary": {"professionals": {}, "territorial_totals": {}},
            "professional": [],
            "coverage": {},
            "community": [],
            "territory": [],
            "sources": [
                {
                    "hint": "review",
                    "occurrences": None,
                    "family": "source",
                    "state": "unknown",
                    "url": "",
                }
            ],
        }
        values = rankings(
            data,
            {
                "weights": {
                    "utility": 30,
                    "volume": 25,
                    "evidence": 20,
                    "ease": 15,
                    "automation": 10,
                },
                "volume_cap": 1000,
            },
        )
        self.assertIsNone(values[0]["affected"])
        self.assertIn("volume", values[0]["unknown_factors"])
