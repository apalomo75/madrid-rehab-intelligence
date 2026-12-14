"""Upgrade only the public geometry/index. Never reopen a private catalogue."""

import argparse
from pathlib import Path
import json
import sqlite3
import shutil
import numpy as np
import pyarrow.parquet as pq
from pyproj import Transformer
import shapely as sh
from .session75 import ROOT, NAMES, sha, PIN

BASE = Path("data/public/s75")
TARGET = Path("data/public/s75b")
EXPECTED = "02b79b3c58a0e5fdcb403ac150e978c8b3e97bbb66a85168aca84d06453a27d6"


def source_key(code):
    return (
        "data/processed/session_2/parcels_audited.parquet"
        if code == "28079"
        else f"data/processed/cadastre/session_12_2_partial_validated_01/{code}/cp.parquet"
    )


def build(out):
    src = BASE / "public.sqlite"
    if sha(src) != EXPECTED or sha(ROOT / "manifest.json") != PIN:
        raise ValueError("Origen inesperado")
    meta = json.loads((BASE / "manifest.json").read_text())
    inputs = json.loads((ROOT / "manifest.json").read_text())["files"]
    out.mkdir(parents=True, exist_ok=False)
    path = out / "public.sqlite"
    shutil.copyfile(src, path)
    db = sqlite3.connect(path)
    db.execute("delete from geo")
    forward = Transformer.from_crs(25830, 4326, always_xy=True).transform
    inverse = Transformer.from_crs(4326, 25830, always_xy=True).transform
    changes = {}
    for code in NAMES:
        key = source_key(code)
        if sha(ROOT / key) != inputs[key]["sha256"]:
            raise ValueError(key)
        catalog = {
            ref: (rid, lon, lat, shape)
            for rid, ref, lon, lat, shape in db.execute(
                "select rowid,id,lon,lat,shape from parcel where code=?", (code,)
            )
        }
        for batch in pq.ParquetFile(ROOT / key).iter_batches(
            batch_size=4000, columns=["parcel_ref14", "geometry_wkt", "geometry_crs"]
        ):
            rows = [
                (r["parcel_ref14"], r["geometry_wkt"], *catalog.pop(r["parcel_ref14"]))
                for r in batch.to_pylist()
                if r["parcel_ref14"] in catalog and r["geometry_crs"] == "EPSG:25830"
            ]
            if not rows:
                continue
            ids, wkt, rids, x, y, geo = zip(*rows)
            original = sh.from_wkt(np.array(wkt, dtype=object))
            displayed = sh.from_geojson(np.array(geo, dtype=object))
            points = sh.points(x, y)
            metric = sh.transform(displayed, inverse, interleaved=False)
            outside = ~sh.covers(original, sh.transform(points, inverse, interleaved=False))
            ratio = sh.area(metric) / sh.area(original)
            for i in np.flatnonzero(outside | (abs(ratio - 1) > 0.05)):
                g = sh.transform(original[i], forward, interleaved=False)
                if not g.is_valid:
                    raise ValueError(ids[i])
                p = g.representative_point() if outside[i] else points[i]
                if not g.covers(p):
                    raise ValueError(ids[i])
                changes[ids[i]] = dict(
                    marker_changed=bool(outside[i]), previous_area_ratio=float(ratio[i])
                )
                displayed[i] = g
                db.execute(
                    "update parcel set shape=?,lon=?,lat=? where id=?",
                    (sh.to_geojson(g), p.x, p.y, ids[i]),
                )
            db.executemany(
                "insert into geo values(?,?,?,?,?)",
                ((rid, w, e, s, n) for rid, (w, s, e, n) in zip(rids, sh.bounds(displayed))),
            )
        if catalog:
            raise ValueError(code)
    info = json.loads(db.execute("select info from metadata").fetchone()[0])
    info.update(version="75.2")
    db.execute("update metadata set info=?", (json.dumps(info, ensure_ascii=False),))
    db.commit()
    if (
        db.execute("pragma integrity_check").fetchall() != [("ok",)]
        or db.execute("pragma foreign_key_check").fetchone()
    ):
        raise ValueError("integridad")
    db.close()
    meta.update(
        version="75.2", sha256=sha(path), parent=EXPECTED, index="polygon_bounds", restored=changes
    )
    (out / "manifest.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print(meta["sha256"], len(changes))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=TARGET)
    build(parser.parse_args().output)
