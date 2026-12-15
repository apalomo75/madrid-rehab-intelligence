"""Public projection only. Never resolves private catalogue paths or sidecars."""

from .spatial import Spatial
import hashlib
import json
from contextlib import closing
from functools import lru_cache
import os
from pathlib import Path
import sqlite3
import re

from madrid_rehab.postal_keys import normalize, street_key, portal_key


def files():
    root = Path(os.environ.get("MRI_PUBLIC_DIR", "data/public/s75b")).resolve()
    paths = [root / name for name in ("public.sqlite", "manifest.json")]
    if any(p.is_symlink() for p in paths) or "private" in root.parts:
        raise ValueError("Catálogo no admitido")
    return paths


FIELDS = """p.id,p.code,p.lon,p.lat,p.total,p.whole,p.grade,p.observed,
 (select min(label) from address where id=p.id) as address"""


class Catalog:
    def __init__(self):
        path, manifest = files()
        meta = json.loads(manifest.read_text())
        pin = os.getenv("MRI_PUBLIC_SHA256")
        if os.getenv("MRI_ENV") == "production" and not pin:
            raise ValueError("Falta huella")
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != (pin or meta["sha256"]):
                raise ValueError("Huella incorrecta")
        self.uri = path.as_uri() + "?mode=ro&immutable=1"
        if self.rows("pragma application_id")[0]["application_id"] != 7501:
            raise ValueError("Esquema incorrecto")
        self.info = json.loads(self.rows("select info from metadata")[0]["info"])
        self.info["revision"] = (pin or meta["sha256"])[:16]
        if self.info["version"] not in {"75.2", "75.3"}:
            raise ValueError("Versión incompatible")

        self.map = Spatial(self)
        self.codes = frozenset(r["code"] for r in self.cities(""))

    def rows(self, sql, params=()):
        with closing(sqlite3.connect(self.uri, uri=True)) as db:
            db.row_factory = sqlite3.Row
            db.execute("pragma query_only=on")
            db.execute("pragma trusted_schema=off")
            return [dict(r) for r in db.execute(sql, params)]

    def energy_certificates(self, ref):
        if self.info["version"] == "75.2":
            return None
        return self.rows(
            "select scope,grade,observed from energy_certificate where parcel_id=? order by position",
            (ref,),
        )

    def cities(self, q):
        key = normalize(q)
        return self.rows(
            "select code,name from city where instr(search,?) or instr(code,?) order by name",
            (key, key),
        )

    @lru_cache(maxsize=8)
    def stats(self, code):
        rows = self.rows(
            """select code,count(*) as parcels,sum(total>0) as energy,sum(whole>0) as whole,
  sum(grade is not null) as rated,sum(total) as links,avg(lat) as lat,avg(lon) as lon
  from parcel where code=? group by code""",
            (code,),
        )

        if rows:
            bounds = self.rows(
                """select min(west) w,min(south) s,max(east) e,max(north) n
            from geo g join parcel p on p.rowid=g.row_id where p.code=?""",
                (code,),
            )[0]
            rows[0]["bounds"] = list(bounds.values())
        return rows

    def search(self, code, q, limit, offset):
        key = street_key(q)
        if len(key) < 2:
            return []
        if re.fullmatch(r"[0-9]{2}[0-9A-Z]{0,12}|[A-Z0-9]{14}", key):
            return self.rows(
                f"select {FIELDS},null as match from parcel p where p.code=? and p.id>=? and p.id<? order by p.id limit ? offset ?",
                (code, key, key + "~", limit, offset),
            )
        if code != "28079":
            return []
        condition = "instr(a.search,?)>0"
        try:
            k = portal_key(code, q)
            key = f"{k[1]} {k[2]}{k[3]}"
            condition = "substr(a.search,-length(?))=?"
            args = [key, key]
        except ValueError:
            args = [key]
        # Search the address index first, then resolve only the requested page.
        return self.rows(
            f"""with matches as materialized (
    select id,label,search from address a where {condition}
    order by a.search,a.id,label limit ? offset ?
   ) select {FIELDS},a.label as match from matches a join parcel p on a.id=p.id
   where p.code=? order by a.search,a.id,a.label""",
            [*args, limit, offset, code],
        )

    def by_ids(self, ids, shape=False):
        if not ids:
            return []
        marks = ",".join("?" for _ in ids)
        extra = ",p.shape" if shape else ""
        return self.rows(
            f"select {FIELDS}{extra} from parcel p where p.id in ({marks}) order by p.id", ids
        )

    def parcels(self, code, grade, box, limit, offset):
        if box:
            ids = self.map.window(code, grade, tuple(box))
            rows = self.by_ids(ids[offset : offset + limit], True)
            for row in rows:
                row["shape"] = json.loads(row["shape"])
            return rows
        sql = f"select {FIELDS} from parcel p where p.code=?"
        args = [code]
        if grade:
            sql += " and p.grade=?"
            args.append(grade)
        return self.rows(sql + " order by p.id limit ? offset ?", [*args, limit, offset])

    def detail(self, ref):
        return self.by_ids([ref])
