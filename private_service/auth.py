"""Supabase Auth and PostgREST. No service key or client-provided bearer tokens."""

from dataclasses import dataclass
import re
import time
from uuid import UUID

import httpx


class Denied(Exception):
    pass


class Unavailable(Exception):
    pass


@dataclass(frozen=True)
class Member:
    uid: UUID
    role: str
    expires: int
    municipalities: bool
    figures: bool


class Supabase:
    def __init__(self, project, key, *, transport=None):
        if not re.fullmatch(r"https://[a-z0-9]+\.supabase\.co", project) or not re.fullmatch(
            r"sb_publishable_[A-Za-z0-9_-]+", key
        ):
            raise ValueError("Se requiere la URL del proyecto y su clave publicable")
        self.project = project
        self.key = key
        self.transport = transport

    async def call(self, path, body, token=None, method="POST"):
        headers = {"apikey": self.key}
        if token:
            headers["Authorization"] = "Bearer " + token
        try:
            async with httpx.AsyncClient(
                base_url=self.project,
                transport=self.transport,
                timeout=8,
                trust_env=False,
                follow_redirects=False,
            ) as client:
                response = await client.request(method, path, headers=headers, json=body)
            if response.status_code in (400, 401, 403, 422):
                raise Denied
            if not response.is_success:
                raise Unavailable
            return response.json() if response.content else None
        except (httpx.HTTPError, ValueError):
            raise Unavailable from None

    async def member(self, token):
        row = await self.call("/rest/v1/rpc/mri_access", {}, token)
        if row is None:
            raise Denied
        try:
            member = Member(
                UUID(row["uid"]),
                row["role"],
                int(row["expires"]),
                row.get("municipalities") is True,
                row.get("figures") is True,
            )
        except (TypeError, KeyError, ValueError, AttributeError):
            raise Unavailable from None
        if member.role not in ("owner", "reader") or member.expires <= time.time():
            raise Denied
        return member

    async def issue(self, path, fields):
        result = await self.call("/auth/v1/" + path, fields)
        if (
            not isinstance(result, dict)
            or not isinstance(result.get("access_token"), str)
            or not result["access_token"]
        ):
            raise Denied
        return result["access_token"]

    async def login(self, email, password):
        token = await self.issue("token?grant_type=password", dict(email=email, password=password))
        try:
            return token, await self.member(token)
        except (Denied, Unavailable):
            await self.logout(token)
            raise

    async def logout(self, token, scope="local"):
        try:
            await self.call("/auth/v1/logout?scope=" + scope, {}, token)
        except (Denied, Unavailable):
            return False
        return True

    async def recover(self, email):
        try:
            await self.call("/auth/v1/recover", {"email": email})
        except Denied:
            pass

    async def set_password(self, kind, email, code, password):
        if (
            kind not in ("invite", "recovery")
            or not re.fullmatch("[0-9]{6,10}", code)
            or len(password) < 12
        ):
            raise Denied
        token = await self.issue("verify", dict(type=kind, email=email, token=code))
        # An email code can change a password, never open the workspace.
        try:
            await self.call("/auth/v1/user", {"password": password}, token, "PUT")
        finally:
            await self.logout(token, "global")
