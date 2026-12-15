"""Public, bounded catalogue API."""

from contextlib import asynccontextmanager
import os
import logging
from time import monotonic
from threading import BoundedSemaphore, Lock
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import FastAPI, Query, Path, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, Response

from .catalog import Catalog


@asynccontextmanager
async def startup(app):
    app.state.catalog = Catalog()
    yield


production = os.environ.get("MRI_ENV") == "production"
app = FastAPI(
    openapi_url=None if production else "/openapi.json",
    title="Madrid Rehab · catálogo público",
    version="1.0",
    lifespan=startup,
)
origins = os.environ.get("MRI_ORIGINS", "http://127.0.0.1:3000,http://localhost:3000").split(",")
for origin in origins:
    u = urlsplit(origin)
    if (
        not u.hostname
        or "*" in origin
        or u.path
        or u.username is not None
        or u.query
        or u.fragment
        or origin != f"{u.scheme}://{u.netloc}"
        or u.scheme not in ("http", "https")
        or (os.getenv("MRI_ENV") == "production" and u.scheme != "https")
    ):
        raise RuntimeError("Origen inválido")
# Global ceiling per worker. Per-client limits belong at the trusted HTTPS edge.
slots = BoundedSemaphore(12)
heavy = BoundedSemaphore(2)
rate_lock = Lock()
tokens = 180.0
last = monotonic()


def admit():
    global tokens, last
    with rate_lock:
        now = monotonic()
        tokens = min(180.0, tokens + (now - last) * 60)
        last = now
        if tokens < 1:
            return False
        tokens -= 1
        return True


@app.middleware("http")
async def protect(request, call_next):
    if not production:
        return await call_next(request)
    path = request.url.path
    if len(request.scope["query_string"]) > 1024:
        return Response(status_code=414)
    if path != "/health" and (not admit() or not slots.acquire(False)):
        return Response(status_code=429, headers={"Retry-After": "1"})
    expensive = path in ("/map/view", "/parcels")
    try:
        if expensive and not heavy.acquire(False):
            return Response(status_code=429, headers={"Retry-After": "1"})
        try:
            response = await call_next(request)
        finally:
            if expensive:
                heavy.release()
    except Exception as exc:
        logging.getLogger("uvicorn.error").error("API failure %s", type(exc).__name__)
        response = JSONResponse({"detail": "Servicio no disponible"}, 503)
    finally:
        if path != "/health":
            slots.release()
    response.headers["X-Content-Type-Options"] = "nosniff"
    if not path.startswith("/map/tiles/"):
        response.headers["Cache-Control"] = "no-store"
    return response


app.add_middleware(GZipMiddleware, minimum_size=1200)
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET"])


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse({"detail": "Parámetros inválidos"}, 422)


@app.exception_handler(Exception)
async def unavailable(request, exc):
    return JSONResponse({"detail": "Servicio no disponible"}, 503)


Code = Annotated[str, Query(pattern=r"^28[0-9]{3}$")]
Ref = Annotated[str, Path(pattern=r"^[A-Z0-9]{14}$")]
Offset = Annotated[int, Query(ge=0, le=200000)]


def city(code):
    c = app.state.catalog
    if code not in c.codes:
        raise HTTPException(404, "Municipio fuera de cobertura")
    return c


def item(ref):
    rows = app.state.catalog.detail(ref)
    if not rows:
        raise HTTPException(404, "Parcela fuera de cobertura")
    return rows[0]


def page(rows, limit, offset):
    return {"items": rows[:limit], "next": offset + limit if len(rows) > limit else None}


@app.get("/health")
def health():
    return {"status": "ok", **app.state.catalog.info}


@app.get("/municipalities")
def municipalities(q: str = Query("", max_length=60)):
    return app.state.catalog.cities(q)


@app.get("/stats")
def stats(code: Code):
    return city(code).stats(code)[0]


@app.get("/search")
def search(
    code: Code,
    q: str = Query(min_length=2, max_length=100),
    limit: int = Query(10, ge=1, le=50),
    offset: Offset = 0,
):
    return page(city(code).search(code, q, limit + 1, offset), limit, offset)


@app.get("/parcels")
def parcels(
    code: Code,
    bbox: str | None = Query(None, max_length=120, description="Oeste,sur,este,norte en WGS84"),
    grade: str | None = Query(None, pattern="^[A-G]$"),
    limit: int = Query(30, ge=1, le=400),
    offset: Offset = 0,
):
    box = None
    if bbox is not None:
        try:
            w, s, e, n = map(float, bbox.split(","))
            if not (-180 <= w < e <= 180 and -90 <= s < n <= 90 and e - w <= 0.3 and n - s <= 0.3):
                raise ValueError
            box = (w, s, e, n)
        except ValueError:
            raise HTTPException(422, "Extensión inválida")
    return page(city(code).parcels(code, grade, box, limit + 1, offset), limit, offset)


@app.get("/parcels/{ref}")
def parcel(ref: Ref):
    return item(ref)


@app.get("/parcels/{ref}/energy")
def energy(ref: Ref):
    r = item(ref)
    result = {k: r[k] for k in ("id", "total", "whole", "grade", "observed")}
    detail = app.state.catalog.energy_certificates(ref)
    if detail is not None:
        result["certificates"] = detail
    return result


@app.get("/parcels/{ref}/evidence")
def evidence(ref: Ref):
    r = item(ref)
    sources = app.state.catalog.info["sources"]
    return (
        [sources[0]] + ([sources[1]] if r["address"] else []) + ([sources[2]] if r["total"] else [])
    )


Grade = Annotated[str | None, Query(pattern="^[A-G]$")]


@app.get("/map/view")
def view(code: Code, bbox: str = Query(max_length=120), grade: Grade = None, offset: Offset = 0):
    try:
        w, s, e, n = map(float, bbox.split(","))
        if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
            raise ValueError
    except ValueError:
        raise HTTPException(422, "Extensión inválida")
    c = city(code)
    ids = c.map.window(code, grade, (w, s, e, n))
    return dict(
        total=len(ids),
        items=c.by_ids(ids[offset : offset + 32]),
        next=offset + 32 if offset + 32 < len(ids) else None,
    )


@app.get("/map/tiles/{z}/{x}/{y}.png")
def tile(code: Code, z: int, x: int, y: int, grade: Grade = None):
    if not (9 <= z <= 20 and 0 <= x < 2**z and 0 <= y < 2**z):
        raise HTTPException(422, "Tesela inválida")
    png, count = city(code).map.tile(code, grade, z, x, y)
    return Response(
        png,
        media_type="image/png",
        headers={
            "Cache-Control": "public, max-age=3600",
            "X-Features": str(count),
            "Content-Encoding": "identity",
        },
    )


@app.get("/map/pick")
def pick(
    code: Code,
    lon: float = Query(ge=-180, le=180),
    lat: float = Query(ge=-90, le=90),
    grade: Grade = None,
):
    c = city(code)
    ids = c.map.hit(code, grade, lon, lat)
    return c.by_ids(ids[:20])


@app.get("/map/geometry/{ref}")
def geometry(ref: Ref, code: Code):
    rows = city(code).rows("select shape from parcel where id=? and code=?", (ref, code))
    if not rows:
        raise HTTPException(404, "Parcela fuera de cobertura")
    return Response(rows[0]["shape"], media_type="application/geo+json")
