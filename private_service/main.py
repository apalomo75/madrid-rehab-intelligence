"""Private, single-process application. Run only on a separate HTTPS origin."""

import os
import re
import secrets
import time
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from jinja2 import Environment, PackageLoader, StrictUndefined

from .auth import Denied, Member, Supabase, Unavailable
from .catalog import LABELS, TOOLS, fold, projection

COOKIE = "__Host-mri"
TTL = 1800
VIEWS = Environment(
    loader=PackageLoader("private_service"), autoescape=True, undefined=StrictUndefined
)
FORMS = {"/acceso", "/recuperar", "/activar", "/restablecer"}
READ = frozenset({"owner", "reader"})
POLICY = {
    "/area": READ,
    "/api/session": READ,
    "/api/owner": frozenset({"owner"}),
    "/municipios": READ,
}


@dataclass(frozen=True)
class Session:
    token: str
    member: Member
    until: float


class Limits:
    """Bounded fixed windows for one worker. Supabase also applies its own limits."""

    def __init__(self):
        self.buckets = {}

    def allow(self, key, limit):
        now = time.monotonic()
        self.buckets = {k: v for k, v in self.buckets.items() if v[0] > now}
        if len(self.buckets) >= 2048 and key not in self.buckets:
            return False
        end, n = self.buckets.get(key, (now + 600, 0))
        if now >= end:
            end, n = now + 600, 0
        self.buckets[key] = (end, n + 1)
        return n < limit


async def fields(request):
    if request.headers.get("content-type", "").split(";")[0] != "application/x-www-form-urlencoded":
        raise Denied
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 4096:
            raise Denied
        raw.extend(chunk)
    try:
        pairs = parse_qsl(raw.decode(), max_num_fields=5, errors="strict", keep_blank_values=True)
    except ValueError:
        raise Denied from None
    if len(dict(pairs)) != len(pairs):
        raise Denied
    return dict(pairs)


def render(**context):
    return HTMLResponse(VIEWS.get_template("area.html").render(**context))


def create_app():
    env = os.environ
    if env.get("MRI_PRIVATE_ENABLED") != "1" or env.get("MADRID_REHAB_PUBLIC") == "1":
        raise RuntimeError("Servicio privado desactivado")
    provider = Supabase(env.get("MRI_AUTH_URL", ""), env.get("MRI_AUTH_KEY", ""))
    origin = env.get("MRI_PRIVATE_ORIGIN", "")
    return build(provider, origin, env.get("MRI_PRIVATE_PROJECTIONS"))


def build(provider, origin, directory=None):
    if not re.fullmatch(r"https://[a-z0-9.-]+(:[0-9]{1,5})?", origin) or urlsplit(
        origin
    ).hostname in {"madrid-rehab-intelligence.vercel.app", "madrid-rehab-api.onrender.com"}:
        raise ValueError("Configurar un origen HTTPS privado propio")
    towns = projection(directory, "municipalities")
    numbers = projection(directory, "figures")
    sessions = {}
    limits = Limits()
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, redirect_slashes=False)

    def back():
        response = RedirectResponse("/acceso", 303)
        response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="strict")
        return response

    def error(code):
        return JSONResponse(
            {
                "detail": {
                    401: "Sesión no válida",
                    403: "Acceso restringido",
                    429: "Demasiados intentos. Espera diez minutos.",
                    503: "Servicio temporalmente no disponible.",
                }[code]
            },
            code,
        )

    async def authorize(req, call_next):
        path = req.url.path
        if req.headers.get("host") != origin[8:] or req.url.scheme != "https":
            return error(403)
        if req.method != "GET" and (req.method != "POST" or req.headers.get("origin") != origin):
            return error(403)
        now = time.time()
        for key in [k for k, v in sessions.items() if v.until <= now]:
            del sessions[key]
        sid = req.cookies.get(COOKIE, "")
        if path in FORMS or (path == "/salir" and req.method == "POST"):
            return await call_next(req)
        roles = POLICY.get(path)
        if not roles:
            return error(403)
        session = sessions.get(sid)
        if not session:
            return error(401) if path.startswith("/api/") else back()
        try:
            current = await provider.member(session.token)
        except Denied:
            sessions.pop(sid, None)
            return error(401) if path.startswith("/api/") else back()
        if (
            current != session.member
            or sessions.get(sid) != session
            or session.until <= time.time()
        ):
            sessions.pop(sid, None)
            return error(401)
        if path == "/municipios" and (not current.municipalities or not towns):
            return error(403)
        if current.role not in roles:
            return error(403)
        req.state.session = session
        return await call_next(req)

    @app.middleware("http")
    async def protect(req, call_next):
        try:
            resp = await authorize(req, call_next)
        except Unavailable:
            resp = error(503)
        except Denied:
            resp = error(403)
        resp.headers.update(
            {
                "Cache-Control": "private, no-store",
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
                "X-Robots-Tag": "noindex, nofollow",
                "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            }
        )
        return resp

    async def access(request: Request):
        path = request.url.path

        def screen(message=""):
            return render(path=path, message=message)

        if request.method == "GET":
            return screen()
        ip = request.client.host if request.client else "unknown"
        if not limits.allow(("ip", ip), 25):
            return error(429)
        data = await fields(request)
        email = data.get("email", "").strip()
        password = data.get("password", "")
        if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            return screen("Comprueba el formato del correo.")
        if not limits.allow((path, email.casefold()), 3 if path == "/recuperar" else 6):
            return error(429)
        try:
            if path == "/recuperar":
                await provider.recover(email)
                return screen("Si la cuenta admite recuperación, recibirás un código por correo.")
            if not password or len(password) > 256:
                raise Denied
            if path != "/acceso":
                kind = "invite" if path == "/activar" else "recovery"
                await provider.set_password(kind, email, data.get("code", ""), password)
                return back()
            token, member = await provider.login(email, password)
        except Denied:
            return screen(
                "No hemos podido validar los datos. Comprueba tu correo y vuelve a intentarlo."
            )
        except Unavailable:
            return screen("No se puede contactar con el servicio de acceso. Inténtalo más tarde.")
        # One active browser per account. No refresh token is retained.
        now = time.time()
        until = min(member.expires, now + TTL)
        if until <= now + 1 or len(sessions) >= 16:
            await provider.logout(token)
            return error(503)
        for key in [
            k
            for k, v in sessions.items()
            if v.member.uid == member.uid or k == request.cookies.get(COOKIE)
        ]:
            del sessions[key]
        sid = secrets.token_urlsafe(32)
        sessions[sid] = Session(token, member, until)
        response = RedirectResponse("/area", 303)
        response.set_cookie(
            COOKIE, sid, secure=True, httponly=True, samesite="strict", max_age=int(until - now)
        )
        return response

    for path in FORMS:
        app.add_api_route(path, access, methods=["GET", "POST"])

    @app.post("/salir")
    async def logout(request: Request):
        session = sessions.pop(request.cookies.get(COOKIE, ""), None)
        if session:
            await provider.logout(session.token)
        return back()

    @app.get("/api/session")
    async def status(request: Request):
        session = request.state.session
        return {"role": session.member.role, "until": int(session.until)}

    @app.get("/api/owner")
    async def owner():
        return {"municipalities_enabled": bool(towns), "figures_enabled": bool(numbers)}

    @app.get("/area")
    @app.post("/municipios")
    async def workspace(request: Request):
        data = await fields(request) if request.method == "POST" else {}
        query = data.get("q", "").strip()[:100]
        member = request.state.session.member
        visible = towns if member.municipalities else None
        matches = [row for row in visible or [] if fold(query) in fold(row["name"])]
        selected = next((x for x in matches if x["code"] == data.get("code")), None)
        session = request.state.session
        return render(
            path="/area",
            tools=TOOLS,
            towns=visible,
            matches=matches,
            selected=selected,
            query=query,
            search=request.method == "POST",
            labels=LABELS,
            numbers=numbers if member.figures else None,
            owner=session.member.role == "owner",
            seconds=max(1, int(session.until - time.time())),
        )

    return app
