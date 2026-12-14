"""Compare the public snapshot to source polygons, municipal limits and S75 windows."""

import json
import sqlite3
import math
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import numpy as np
import pyarrow.parquet as pq
from pyproj import Transformer
import shapely as sh
from madrid_rehab.session75 import ROOT, NAMES
from api.catalog import Catalog

cat = Catalog()

OUT = Path("reports/session_75b")
OUT.mkdir(exist_ok=True, parents=True)
db = sqlite3.connect("file:data/public/s75/public.sqlite?mode=ro&immutable=1", uri=True)
borders = {
    r["municipality_code"]: sh.from_wkt(r["geometry_wkt"])
    for r in pq.read_table(
        "data/processed/territory/session_12_1_final_01/municipality_boundaries.parquet"
    ).to_pylist()
}
centers = {
    "28079": (40.424, -3.702),
    "28005": (40.482, -3.366),
    "28007": (40.346, -3.828),
    "28065": (40.306, -3.731),
    "28074": (40.327, -3.765),
    "28092": (40.323, -3.865),
}
project = Transformer.from_crs(4326, 25830, always_xy=True).transform


def window(code, z):
    # Use the actual S75 browser extent when available, including Leaflet pixel rounding.
    record = OUT / "before/requests.json"
    if record.is_file():
        requests = [parse_qs(urlparse(u).query) for u in json.loads(record.read_text())]
        captured = [r["bbox"][0] for r in requests if r.get("code") == [code]]
        if len(captured) >= 4:
            return list(map(float, captured[18 - z].split(",")))
    lat, lon = centers[code]
    s = 256 * 2**z
    x = round((lon + 180) / 360 * s)
    y = round((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * s)

    def latitude(v):
        return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * v / s))))

    return [
        (x - 486) * 360 / s - 180,
        latitude(y + 398),
        (x + 487) * 360 / s - 180,
        latitude(y - 398),
    ]


report = {}
cases = {}
for code, name in NAMES.items():
    ids, shapes, x, y = zip(
        *db.execute("select id,shape,lon,lat from parcel where code=? order by id", (code,))
    )
    geom = sh.from_geojson(np.asarray(shapes, dtype=object))
    points = sh.points(x, y)
    metric = sh.transform(geom, project, interleaved=False)
    mp = sh.transform(points, project, interleaved=False)
    key = (
        "data/processed/session_2/parcels_audited.parquet"
        if code == "28079"
        else f"data/processed/cadastre/session_12_2_partial_validated_01/{code}/cp.parquet"
    )
    source = pq.read_table(ROOT / key, columns=["parcel_ref14", "geometry_wkt", "geometry_crs"])
    assert source["geometry_crs"].unique().to_pylist() == ["EPSG:25830"]
    orig = dict(zip(source[0].to_pylist(), source[1].to_pylist()))
    raw = sh.from_wkt(np.asarray([orig[k] for k in ids], dtype=object))
    simplified = sh.simplify(raw, 0.5)
    delta = sh.hausdorff_distance(simplified, metric)
    ratio = sh.area(metric) / sh.area(raw)
    boundary = borders[code]
    sh.prepare(boundary)
    outside = ~sh.covers(boundary, mp)
    new = cat.rows("select id,shape,lon,lat from parcel where code=? order by id", (code,))
    assert [r["id"] for r in new] == list(ids)
    after = sh.from_geojson(np.asarray([r["shape"] for r in new], dtype=object))
    new_points = sh.points([[r["lon"], r["lat"]] for r in new])
    inside = sh.covers(raw, sh.transform(new_points, project, interleaved=False))
    assert inside.all() and sh.is_valid(after).all() and sh.covers(after, new_points).all()
    del new
    windows = {}
    for z in range(15, 19):
        bounds = window(code, z)
        box = sh.box(*bounds)
        visible = sh.intersects(geom, box)
        selected = np.flatnonzero(sh.intersects(points, box))
        truth = np.asarray(ids)[sh.intersects(after, box)].tolist()
        queried = cat.map.window(code, None, tuple(bounds))
        assert list(queried) == truth, (code, z, len(queried), len(truth))
        windows[z] = dict(
            after_intersections=len(truth),
            after_returned=len(queried),
            bounds=bounds,
            intersections=int(visible.sum()),
            point_matches=len(selected),
            old_drawn=min(400, len(selected)),
            omitted_border=int(visible.sum()) - len(selected),
            omitted_limit=max(len(selected) - 400, 0),
        )
    for ref in ("0353229VK4705C", "1522402VK3612S"):
        if ref not in ids:
            continue
        i = ids.index(ref)
        cases[ref] = dict(
            code=code,
            bounds=geom[i].bounds,
            point=[x[i], y[i]],
            centroid=list(geom[i].centroid.coords)[0],
            centroid_inside=geom[i].covers(geom[i].centroid),
            marker_inside_original=raw[i].covers(mp[i]),
            area_original_m2=raw[i].area,
            addresses=[r[0] for r in db.execute("select label from address where id=?", (ref,))],
        )
        if code == "28079":
            street = next(
                Path("data/processed/administrative_events/session_10_final_01").glob(
                    "213605-4*parquet"
                )
            )
            (portal,) = pq.read_table(
                street,
                filters=[
                    ("VIA_NOMBRE", "=", "CASTO PLASENCIA"),
                    ("NUMERO", "=", "13"),
                    ("TIPO_NDP", "=", "PORTAL"),
                ],
            ).to_pylist()
            point = sh.Point(
                *[float(portal[k].replace(",", ".")) for k in ("UTMX_ETRS", "UTMY_ETRS")]
            )
            cases[ref].update(
                ndp=portal["COD_NDP"],
                portal_to_original_m=point.distance(raw[i]),
                portal_to_marker_m=point.distance(mp[i]),
            )
    report[code] = dict(
        name=name,
        parcels=len(ids),
        valid_after=int(sh.is_valid(after).sum()),
        markers_inside_original_after=int(inside.sum()),
        valid=int(sh.is_valid(geom).sum()),
        bounds=sh.total_bounds(geom).tolist(),
        marker_outside=int((~sh.covers(geom, points)).sum()),
        marker_outside_original=int((~sh.covers(raw, mp)).sum()),
        outside_boundary=int(outside.sum()),
        outside_examples=np.asarray(ids)[outside][:10].tolist(),
        max_boundary_distance_m=float(sh.distance(mp[outside], boundary).max(initial=0)),
        max_reprojection_error_m=float(delta.max()),
        area_change_over_5pct=int((abs(ratio - 1) > 0.05).sum()),
        occupied_km_cells=len(set(zip(sh.get_x(mp) // 1000, sh.get_y(mp) // 1000))),
        windows=windows,
    )
    print(code, len(ids), outside.sum(), delta.max(), flush=True)
(OUT / "coverage.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
(OUT / "selection.json").write_text(json.dumps(cases, indent=2))
