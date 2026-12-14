"""Generate a standalone, allowlisted public projection from the approved S29 snapshot."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sqlite3

import pandas as pd
import pyarrow.parquet as pq
from pyproj import Transformer
import shapely

from .energy_scope import memberships
from .postal_keys import normalize, portal_key

ROOT = Path("data/deployment/madrid_rehab_v1_02")
PIN = "a4270358e0be2a1cb46296390c83c339f56f8108b3c1a18087545e7094f25d31"
NAMES = {
    "28079": "Madrid",
    "28005": "Alcalá de Henares",
    "28007": "Alcorcón",
    "28065": "Getafe",
    "28074": "Leganés",
    "28092": "Móstoles",
}
VERSION = "75.1"
SOURCES = [
    dict(
        name="Dirección General del Catastro · INSPIRE",
        license="Licencia INSPIRE · integración independiente, sin valor oficial",
        url="https://www.catastro.hacienda.gob.es/webinspire/documentos/Licencia.pdf",
    ),
    dict(
        name="Ayuntamiento de Madrid · 213605 y 200075",
        license="CC BY 4.0",
        url="https://datos.madrid.es/dataset/213605-0-callejero-oficial-madrid",
    ),
    dict(
        name="Comunidad de Madrid · CEEE",
        license="CC BY 4.0",
        url="https://datos.comunidad.madrid/dataset/registro_certificados_eficiencia_energetica",
    ),
]
SCHEMA = """
pragma application_id=7501;
pragma user_version=1;
create table metadata(info text);
create table city(code text primary key,name text,search text);
create table parcel(id text primary key,code text references city,lon real,lat real,shape text,total integer,whole integer,grade text,observed text);
create table address(id text references parcel,label text,search text,primary key(id,label)) without rowid;
create virtual table geo using rtree(row_id,west,east,south,north);
"""


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def energy(path, code):
    prefix = f"data/processed/energy/session_13_final_03/municipalities/{code}/"
    cert = pd.read_parquet(
        path(prefix + "certificates.parquet"),
        columns=[
            "certificate_id",
            "edif_tipo",
            "identity_status",
            "date_after_capture",
            "observation_date",
            "consumption_rating",
            "schema_suspect",
        ],
    )
    links = pd.read_parquet(
        path(prefix + "links.parquet"), columns=["certificate_id", "link_level", "parcel_ref14"]
    )
    pairs = memberships(cert.loc[cert.schema_suspect.eq(False)], links)
    counts = pairs.groupby("parcel_ref14").size().to_dict()
    whole = pairs[pairs.scope_group.eq("whole_building")].merge(cert, on="certificate_id")
    complete = whole.groupby("parcel_ref14").size().to_dict()
    latest = whole[
        whole.observation_date.eq(whole.groupby("parcel_ref14").observation_date.transform("max"))
    ]
    unique = latest[~latest.parcel_ref14.duplicated(keep=False)]
    grades = {
        r.parcel_ref14: (r.consumption_rating, r.observation_date.date().isoformat())
        for r in unique.itertuples()
        if str(r.consumption_rating) in list("ABCDEFG")
    }
    return counts, complete, grades


def build(out):
    if sha(ROOT / "manifest.json") != PIN:
        raise ValueError("Versión S29 inesperada")
    manifest = json.loads((ROOT / "manifest.json").read_text())
    inputs = {}

    def path(key):
        file = ROOT / key
        if sha(file) != manifest["files"][key]["sha256"]:
            raise ValueError(key)
        inputs[key] = manifest["files"][key]["sha256"]
        return file

    path("attribution.json")
    out.mkdir(parents=True, exist_ok=False)
    source = sqlite3.connect(
        path("catalogue/catalogue.sqlite").resolve().as_uri() + "?mode=ro&immutable=1", uri=True
    )
    target = out / "public.sqlite"
    db = sqlite3.connect(target)
    db.execute("pragma foreign_keys=on")
    db.executescript(SCHEMA)
    transform = Transformer.from_crs(25830, 4326, always_xy=True)
    seen = set()
    for code, name in NAMES.items():
        db.execute("insert into city values(?,?,?)", (code, name, normalize(name)))
        counts, complete, grades = energy(path, code)
        eligible = {
            r[0]
            for r in source.execute(
                "select parcel_ref14 from parcels where municipality_code=? and public_visible=1 and (construction=1 or energy=1)",
                (code,),
            )
        }
        key = (
            "data/processed/session_2/parcels_audited.parquet"
            if code == "28079"
            else f"data/processed/cadastre/session_12_2_partial_validated_01/{code}/cp.parquet"
        )
        for batch in pq.ParquetFile(path(key)).iter_batches(
            batch_size=8000, columns=["parcel_ref14", "geometry_wkt", "geometry_crs"]
        ):
            rows = [
                r
                for r in batch.to_pylist()
                if r["parcel_ref14"] in eligible and r["geometry_crs"] == "EPSG:25830"
            ]
            if not rows:
                continue
            geom = shapely.from_wkt([r["geometry_wkt"] for r in rows])
            geom = shapely.transform(
                shapely.simplify(geom, 0.5), transform.transform, interleaved=False
            )
            for r, g, p, shape in zip(
                rows, geom, shapely.point_on_surface(geom), shapely.to_geojson(geom), strict=True
            ):
                ref = r["parcel_ref14"]
                if (
                    not re.fullmatch("[A-Z0-9]{14}", ref)
                    or g.is_empty
                    or not g.is_valid
                    or g.geom_type not in ("Polygon", "MultiPolygon")
                ):
                    continue
                grade, day = grades.get(ref, (None, None))
                db.execute(
                    "insert into parcel values(?,?,?,?,?,?,?,?,?)",
                    (
                        ref,
                        code,
                        p.x,
                        p.y,
                        shape,
                        counts.get(ref, 0),
                        complete.get(ref, 0),
                        grade,
                        day,
                    ),
                )
                seen.add(ref)
        print(
            name,
            len(eligible),
            db.execute("select count(*) from parcel where code=?", (code,)).fetchone()[0],
            flush=True,
        )
    for label, refs in source.execute(
        """select original,public_refs from addresses where municipality='28079' and status='confirmed' and public_visible=1 and access_type='PORTAL'"""
    ):
        ids = json.loads(refs)
        if len(ids) != 1 or ids[0] not in seen:
            continue
        try:
            k = portal_key("28079", label)
        except ValueError:
            continue
        db.execute(
            "insert or ignore into address values(?,?,?)", (ids[0], label, f"{k[1]} {k[2]}{k[3]}")
        )
    source.close()
    db.executescript("""
 insert into geo select rowid,lon,lon,lat,lat from parcel;
 create index by_city on parcel(code,id);
 create index by_grade on parcel(code,grade,id);
 create index by_name on address(search,id);
 analyze;
 """)
    info = dict(version=VERSION, date="2026-12-14", sources=SOURCES)
    db.execute("insert into metadata values(?)", (json.dumps(info, ensure_ascii=False),))
    db.commit()
    if (
        db.execute("pragma integrity_check").fetchall() != [("ok",)]
        or db.execute("pragma foreign_key_check").fetchone()
    ):
        raise ValueError("integridad")
    totals = dict(db.execute("select code,count(*) from parcel group by code"))
    n = db.execute("select count(*) from address").fetchone()[0]
    db.close()
    (out / "manifest.json").write_text(
        json.dumps(
            dict(**info, inputs=inputs, base=PIN, sha256=sha(target), parcels=totals, addresses=n),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("data/public/s75"))
    build(parser.parse_args().output)
