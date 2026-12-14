"""Private boundary tests. Only provider HTTP replies are fixtures."""

import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from uuid import UUID

import httpx
from fastapi.testclient import TestClient

from private_service.auth import Supabase
from private_service.catalog import TOOLS, fold, municipalities, figures
from private_service.main import COOKIE, build, create_app

ORIGIN = "https://private.example.invalid"
EMAIL = "reader@example.invalid"
DIRECTORY = Path("data/processed/territory/session_12_1_final_01/municipalities.parquet")


class Boundary(unittest.TestCase):
    def setUp(self):
        self.row = {"uid": str(UUID(int=1)), "role": "reader", "expires": int(time.time()) + 3600}
        self.calls = []
        self.status = 200
        self.provider = Supabase(
            "https://test.supabase.co",
            "sb_publishable_test",
            transport=httpx.MockTransport(self.reply),
        )
        self.client = self.make_client()

    def make_client(self, directory=None):
        return TestClient(
            build(self.provider, ORIGIN, directory),
            base_url=ORIGIN,
            headers={"origin": ORIGIN},
            follow_redirects=False,
        )

    def reply(self, r):
        self.calls.append(r)
        self.assertEqual(r.headers["apikey"], "sb_publishable_test")
        path = r.url.path
        if path == "/auth/v1/token":
            self.assertEqual(r.url.params["grant_type"], "password")
            return httpx.Response(
                self.status, json={"access_token": "test-only-token", "refresh_token": "discard-me"}
            )
        if path == "/rest/v1/rpc/mri_access":
            self.assertEqual(r.headers["authorization"], "Bearer test-only-token")
            self.assertEqual(json.loads(r.content), {})
            return httpx.Response(self.status, content=json.dumps(self.row))
        if path == "/auth/v1/verify":
            return httpx.Response(self.status, json={"access_token": "reset-only"})
        if path == "/auth/v1/user":
            self.assertEqual(r.method, "PUT")
            self.assertEqual(r.headers["authorization"], "Bearer reset-only")
            return httpx.Response(200, json={})
        if path in ("/auth/v1/logout", "/auth/v1/recover"):
            return httpx.Response(204)
        raise AssertionError(path)

    def login(self):
        return self.client.post(
            "/acceso", data={"email": EMAIL, "password": "test input", "role": "owner"}
        )

    def test_inactive_factory(self):
        for env in ({}, {"MRI_PRIVATE_ENABLED": "1", "MADRID_REHAB_PUBLIC": "1"}):
            with patch.dict(os.environ, env, clear=True), self.assertRaises(RuntimeError):
                create_app()
        with (
            patch.dict(os.environ, {"MRI_PRIVATE_ENABLED": "1"}, clear=True),
            self.assertRaises(ValueError),
        ):
            create_app()

    def test_default_deny(self):
        for path in ("/api/session", "/api/owner"):
            self.assertEqual(
                self.client.get(
                    path, headers={"Authorization": "Bearer test-only-token"}
                ).status_code,
                401,
            )
        for path in (
            "/private",
            "/register",
            "/openapi.json",
            "/docs",
            "/files",
            "/figures.json",
            "/area/",
        ):
            self.assertEqual(self.client.get(path).status_code, 403)
        self.assertEqual(self.client.get("/area").headers["location"], "/acceso")
        self.assertEqual(self.client.post("/municipios").status_code, 303)
        self.assertFalse(self.calls)

    def test_invalid_login(self):
        self.status = 400
        r = self.login()
        self.assertIn("No hemos podido", r.text)
        self.assertNotIn(EMAIL, r.text)
        self.assertNotIn(COOKIE, self.client.cookies)
        self.status = 200
        self.row = None
        self.assertEqual(self.login().text, r.text)
        self.assertNotIn(COOKIE, self.client.cookies)

    def test_access_and_logout(self):
        res = self.login()
        self.assertEqual(res.status_code, 303)
        cookie = res.headers["set-cookie"]
        for flag in ("Secure", "HttpOnly", "SameSite=strict", "Path=/"):
            self.assertIn(flag, cookie)
        old = self.client.cookies[COOKIE]
        p = self.client.get("/area")
        self.assertEqual(p.status_code, 200)
        self.assertIn("no-store", p.headers["cache-control"])
        self.assertEqual(p.text.count("<summary>"), 9)
        self.assertEqual(
            [x["name"] for x in TOOLS],
            [v.split("</summary>")[0] for v in p.text.split("<summary>")[1:]],
        )
        for key in ("test-only-token", "discard-me", EMAIL, "master_session", old):
            self.assertNotIn(key, p.text)
        self.assertEqual(self.client.get("/api/session").json()["role"], "reader")
        self.assertEqual(self.client.get("/api/owner").status_code, 403)
        self.assertEqual(self.client.post("/salir").status_code, 303)
        self.assertEqual(self.calls[-1].url.params["scope"], "local")
        self.assertEqual(
            self.client.get("/api/session", headers={"cookie": COOKIE + "=" + old}).status_code, 401
        )

    def test_relogin_same_user_in_second_browser(self):
        self.login()
        original = self.client
        self.client = TestClient(
            original.app, base_url=ORIGIN, headers={"origin": ORIGIN}, follow_redirects=False
        )
        self.login()
        self.assertNotEqual(original.cookies[COOKIE], self.client.cookies[COOKIE])
        self.assertEqual(original.get("/api/session").status_code, 401)
        self.assertEqual(self.client.get("/api/session").status_code, 200)

    def test_owner_downgrade(self):
        self.row["role"] = "owner"
        self.login()
        self.assertEqual(
            self.client.get("/api/owner").json(),
            {"municipalities_enabled": False, "figures_enabled": False},
        )
        self.row["role"] = "reader"
        self.assertEqual(self.client.get("/api/owner").status_code, 401)
        self.row["role"] = "owner"
        self.assertEqual(self.client.get("/api/owner").status_code, 401)

    def test_revocation(self):
        self.login()
        self.row = None
        self.assertEqual(self.client.get("/api/session").status_code, 401)
        self.assertEqual(self.client.get("/area").status_code, 303)

    def test_invalid_role_or_expired_provider(self):
        self.row["role"] = "admin"
        self.login()
        self.assertNotIn(COOKIE, self.client.cookies)
        self.row["role"] = "reader"
        self.row["expires"] = int(time.time()) - 1
        self.login()
        self.assertNotIn(COOKIE, self.client.cookies)

    def test_local_expiry(self):
        self.login()
        with patch("time.time", return_value=time.time() + 1801):
            self.assertEqual(self.client.get("/api/session").status_code, 401)

    def test_provider_outage(self):
        self.login()
        self.status = 503
        r = self.client.get("/area")
        self.assertEqual(r.status_code, 503)
        self.assertNotIn("Herramientas", r.text)

    def test_abuse(self):
        self.status = 400
        for _ in range(6):
            self.login()
        self.assertEqual(self.login().status_code, 429)
        self.assertEqual(len(self.calls), 6)

    def test_origin_and_host(self):
        for headers in ({"Origin": "https://other.invalid"}, {"host": "other.invalid"}):
            self.assertEqual(self.client.post("/acceso", headers=headers).status_code, 403)
        self.assertFalse(self.calls)

    def test_invite_and_reset_do_not_open_session(self):
        self.client.post("/recuperar", data={"email": EMAIL})
        self.assertEqual(self.calls[-1].url.path, "/auth/v1/recover")
        for kind, path in (("invite", "/activar"), ("recovery", "/restablecer")):
            r = self.client.post(
                path, data={"email": EMAIL, "code": "000000", "password": "test input only"}
            )
            self.assertEqual(r.status_code, 303)
            self.assertEqual(json.loads(self.calls[-3].content)["type"], kind)
            self.assertEqual(self.calls[-1].url.params["scope"], "global")
            self.assertNotIn(COOKIE, self.client.cookies)
        self.status = 403
        self.assertEqual(
            self.client.post(
                "/restablecer",
                data={"email": EMAIL, "code": "000000", "password": "test input only"},
            ).status_code,
            200,
        )
        self.assertEqual(self.calls[-1].url.path, "/auth/v1/verify")

    def test_aggregate_access(self):
        with tempfile.TemporaryDirectory() as d:
            data = {
                "parcels": {
                    "count": 2,
                    "basis": "<script>test</script>",
                    "area": "Prueba",
                    "date": "2026-01-01",
                }
            }
            Path(d, "figures.json").write_text(json.dumps(data))
            self.client = self.make_client(d)
            self.assertNotIn("Prueba", self.client.get("/area").text)
            self.login()
            self.assertNotIn("Parcelas estudiadas", self.client.get("/area").text)
            self.assertEqual(self.client.post("/municipios", data={"q": "a"}).status_code, 403)
            self.row["figures"] = True
            self.login()
            page = self.client.get("/area").text
            self.assertIn("Parcelas estudiadas · 2", page)
            self.assertIn("Sin cifra revisada", page)
            self.assertNotIn("<script>", page)
            with self.assertRaises(ValueError):
                figures({"email": {}})

    @unittest.skipUnless(DIRECTORY.exists(), "Inventario municipal local no montado")
    def test_local_names(self):
        import pyarrow.parquet as pq

        rows = [
            {"code": r["municipality_code"], "name": r["name"]}
            for r in pq.read_table(DIRECTORY, columns=["municipality_code", "name"]).to_pylist()
        ]
        self.assertEqual(len(municipalities(rows)), 179)
        self.assertNotEqual(fold("ñ"), fold("n"))
        with self.assertRaises(ValueError):
            municipalities(rows[:-1])
        with tempfile.TemporaryDirectory() as d:
            Path(d, "municipalities.json").write_text(json.dumps(rows))
            self.client = self.make_client(d)
            self.login()
            self.assertNotIn("Leganés", self.client.get("/area").text)
            self.assertEqual(self.client.post("/municipios", data={"q": "a"}).status_code, 403)
            self.row["municipalities"] = True
            self.login()
            self.assertEqual(self.client.get("/area").text.count("<option"), 179)
            for q, name in (("alcala", "Alcalá de Henares"), ("LEGANES", "Leganés")):
                self.assertIn(name, self.client.post("/municipios", data={"q": q}).text)
            result = self.client.post("/municipios", data={"code": "28074"})
            self.assertIn("<h2>Leganés</h2>", result.text)
            self.assertIn("pendiente de comprobar", result.text)
