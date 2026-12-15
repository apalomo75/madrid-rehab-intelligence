"""Tests for the public certificate projection. No private inputs required."""

import sqlite3
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

import pandas as pd

from fastapi.testclient import TestClient

from api.main import app
from madrid_rehab import session75_certificates as candidate
from madrid_rehab.session75_certificates import SCHEMA, allowed_rows, validate_counts
from madrid_rehab.session75 import sha


class PublicCertificatesTests(unittest.TestCase):
    def setUp(self):
        self.cert = pd.DataFrame(
            [
                ("ID_A", "BloqueDeViviendaCompleto", "E", "2025-03-01", False, False),
                ("ID_B", "BloqueDeViviendaCompleto", "F", "2025-03-01", False, False),
                ("ID_C", "ViviendaIndividualEnBloque", "G", "2024-02-01", False, False),
                ("ID_D", "LocalUsoTerciario", "invalid", None, False, False),
                ("ID_E", "LocalUsoTerciario", "E", "2024-02-01", True, False),
                ("ID_F", "LocalUsoTerciario", "F", "2025-03-01", False, True),
                ("ID_G", "ViviendaIndividualEnBloque", "F", "2025-03-01", False, False),
            ],
            columns=[
                "certificate_id",
                "edif_tipo",
                "consumption_rating",
                "observation_date",
                "schema_suspect",
                "date_after_capture",
            ],
        )
        self.cert["identity_status"] = "unique_registration_content"
        self.cert["observation_date"] = pd.to_datetime(self.cert["observation_date"])
        self.links = pd.DataFrame(
            [("P1", key, "A") for key in ["ID_A", "ID_A", "ID_B", "ID_C", "ID_D", "ID_E", "ID_F"]]
            + [("P1", "ID_G", "B"), ("P2", "ID_G", "A")],
            columns=["parcel_ref14", "certificate_id", "link_level"],
        )

    def test_scope_and_letters_without_private_identifiers(self):
        self.assertEqual(
            list(allowed_rows(self.cert, self.links, {"P1"})),
            [
                ("P1", 1, "commercial_unit", None, None),
                ("P1", 2, "individual_unit", "G", "2024-02-01"),
                ("P1", 3, "whole_building", "E", "2025-03-01"),
                ("P1", 4, "whole_building", "F", "2025-03-01"),
            ],
        )

    def test_counts_must_reconcile(self):
        with sqlite3.connect(":memory:") as db:
            db.execute("create table parcel(id text primary key,total integer,whole integer)")
            db.execute("insert into parcel values ('P1',4,2)")
            db.execute(SCHEMA)
            db.executemany(
                "insert into energy_certificate values (?,?,?,?,?)",
                allowed_rows(self.cert, self.links, {"P1"}),
            )
            validate_counts(db)
            db.execute("delete from energy_certificate where position=1")
            with self.assertRaises(ValueError):
                validate_counts(db)

    def test_candidate_serves_real_parquet_through_public_api(self):
        ref = "1111111VK4711A"
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root / "base"
            base.mkdir()
            src = base / "public.sqlite"
            with sqlite3.connect(src) as db:
                db.executescript(
                    """
                    pragma application_id=7501;
                    create table city(code text,name text,search text);
                    insert into city values ('28079','Madrid','madrid');
                    create table metadata(info text);
                    insert into metadata values ('{"version":"75.2"}');
                    create table parcel(id text primary key,code text,lon real,lat real,
                                        total integer,whole integer,grade text,observed text);
                    create table address(id text,label text);
                    """
                )
                db.execute(
                    "insert into parcel values (?,?,?,?,?,?,?,?)",
                    (ref, "28079", -3.7, 40.4, 4, 2, None, None),
                )
            bundle = root / "bundle"
            rel = "data/processed/energy/session_13_final_03/municipalities/28079/"
            (bundle / rel).mkdir(parents=True)
            cp = rel + "certificates.parquet"
            lp = rel + "links.parquet"
            self.cert.to_parquet(bundle / cp)
            self.links.replace({"parcel_ref14": {"P1": ref}}).to_parquet(bundle / lp)
            manifest = bundle / "manifest.json"
            manifest.write_text(
                json.dumps({"files": {p: {"sha256": sha(bundle / p)} for p in (cp, lp)}})
            )
            out = root / "out"
            with patch.multiple(
                candidate, PARENT=sha(src), PIN=sha(manifest), NAMES={"28079": "Madrid"}
            ):
                candidate.build(base, bundle, out)
            with patch.dict("os.environ", {"MRI_PUBLIC_DIR": str(out)}), TestClient(app) as client:
                self.assertEqual(client.get("/health").json()["version"], "75.3")
                result = client.get("/parcels/" + ref + "/energy")
                self.assertEqual(result.status_code, 200)
                rows = result.json()["certificates"]
                self.assertEqual(len(rows), 4)
                self.assertEqual(set(rows[0]), {"scope", "grade", "observed"})
                self.assertEqual([r["grade"] for r in rows], [None, "G", "E", "F"])
