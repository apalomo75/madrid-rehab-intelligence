"""Public RTree queries and bounded XYZ raster tiles. Coordinates are always lon, lat."""

from functools import lru_cache
import io
from threading import Lock, BoundedSemaphore
import math
import numpy as np
from PIL import Image, ImageDraw
import shapely as sh

COLORS = {
    "A": "#137557",
    "B": "#49a573",
    "C": "#90b85b",
    "D": "#dcb947",
    "E": "#ea9940",
    "F": "#dc7040",
    "G": "#c44942",
    "linked": "#8cc6be",
    "none": "#d2deda",
}


def tile_bounds(z, x, y):
    n = 2**z

    def lat(t):
        return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * t / n))))

    return x * 360 / n - 180, lat(y + 1), (x + 1) * 360 / n - 180, lat(y)


def project(points):
    return np.column_stack(
        (points[:, 0] / 360 + 0.5, 0.5 - np.arcsinh(np.tan(np.deg2rad(points[:, 1]))) / (2 * np.pi))
    )


def color(row):
    return COLORS[row["grade"] or ("linked" if row["total"] else "none")]


def geometry(rows):
    return sh.from_geojson(np.asarray([r["shape"] for r in rows], dtype=object))


class Spatial:
    def __init__(self, db):
        self.db = db
        self.overview_lock = Lock()
        self.render_slots = BoundedSemaphore(2)
        self.tile = lru_cache(maxsize=384)(self._tile)
        self.window = lru_cache(maxsize=8)(self._window)
        self.overviews = lru_cache(maxsize=6)(self._overview)

    def candidates(self, code, grade, bounds, fields):
        w, s, e, n = bounds
        query = f"""select {fields} from geo g cross join parcel p on p.rowid=g.row_id
   where g.east>=? and g.west<=? and g.north>=? and g.south<=? and p.code=?"""
        args = [w, e, s, n, code]
        if grade:
            query += " and p.grade=?"
            args.append(grade)
        return self.db.rows(query, args)

    def _window(self, code, grade, bounds):
        # A point inside the window proves intersection. Resolve the remaining edges exactly.
        w, s, e, n = bounds
        rows = self.candidates(code, grade, bounds, "p.id,p.lon,p.lat")
        ids = []
        edges = []
        for r in rows:
            (ids if w <= r["lon"] <= e and s <= r["lat"] <= n else edges).append(r["id"])
        for i in range(0, len(edges), 400):
            page = self.db.by_ids(edges[i : i + 400], shape=True)
            mask = sh.intersects(geometry(page), sh.box(*bounds))
            ids.extend(r["id"] for r, inside in zip(page, mask) if inside)
        return tuple(sorted(ids))

    def hit(self, code, grade, x, y):
        rows = self.candidates(code, grade, (x, y, x, y), "p.id,p.shape")
        hits = [r["id"] for r in rows if sh.from_geojson(r["shape"]).covers(sh.Point(x, y))]
        return sorted(hits)

    def _overview(self, code):
        rows = self.db.rows("select lon,lat,grade from parcel where code=?", (code,))
        return project(np.array([(r["lon"], r["lat"]) for r in rows])), np.array(
            [r["grade"] or "" for r in rows]
        )

    def density(self, code, grade, z, x, y):
        with self.overview_lock:
            positions, grades = self.overviews(code)
        n = 2**z
        good = (
            (positions[:, 0] >= x / n)
            & (positions[:, 0] < (x + 1) / n)
            & (positions[:, 1] >= y / n)
            & (positions[:, 1] < (y + 1) / n)
        )
        if grade:
            good &= grades == grade
        cells = np.floor((positions[good] * n - [x, y]) * 32).astype(int)
        return np.bincount(cells[:, 1] * 32 + cells[:, 0], minlength=1024).reshape(32, 32)

    def _tile(self, code, grade, z, x, y):
        with self.render_slots:
            return self._render(code, grade, z, x, y)

    def _render(self, code, grade, z, x, y):
        if z <= 14:
            grid = self.density(code, grade, z, x, y)
            count = int(grid.sum())
            image = Image.new("RGBA", (256, 256))
            draw = ImageDraw.Draw(image)
            for j, i in np.argwhere(grid):
                value = grid[j, i]
                shade = (
                    "#9ccdc4"
                    if value <= 3
                    else "#419e93"
                    if value <= 15
                    else "#126861"
                    if value <= 60
                    else "#083d48"
                )
                draw.rectangle((8 * i, 8 * j, 8 * i + 7, 8 * j + 7), fill=shade)
        else:
            bounds = tile_bounds(z, x, y)
            rows = self.candidates(code, grade, bounds, "p.id,p.shape,p.total,p.grade")
            rows.sort(key=lambda r: r["id"])
            geom = geometry(rows)
            mask = sh.intersects(geom, sh.box(*bounds))
            count = int(mask.sum())
            image = Image.new("RGBA", (512, 512))
            if count:
                polygons, index = sh.get_parts(geom[mask], return_index=True)
                data = np.asarray(rows, dtype=object)[mask]
                rings, owners = sh.get_rings(polygons, return_index=True)
                coords = np.rint((project(sh.get_coordinates(rings)) * 2**z - [x, y]) * 512).astype(
                    int
                )
                offsets = np.cumsum(sh.get_num_coordinates(rings))
                # Keep holes transparent without erasing any parcel already drawn underneath.
                draw = ImageDraw.Draw(image)
                start = 0
                offset = np.zeros(2, dtype=int)
                for i, owner in enumerate(owners):
                    stop = offsets[i]
                    pts = coords[start:stop]
                    start = stop
                    first = i == 0 or owners[i - 1] != owner
                    last = i + 1 == len(owners) or owners[i + 1] != owner
                    if first:
                        fill = color(data[index[owner]])
                        if not last:
                            offset = pts.min(axis=0).clip(0, 511)
                            size = pts.max(axis=0).clip(0, 511) - offset + 1
                            part = Image.new("RGBA", tuple(size))
                            draw = ImageDraw.Draw(part)
                    if not (first and last):
                        pts = pts - offset
                    draw.polygon(
                        pts.flatten().tolist(),
                        fill=fill if first else (0, 0, 0, 0),
                        outline="#ffffff" if z >= 17 else None,
                        width=2 if z >= 18 else 1,
                    )
                    if last and not first:
                        image.alpha_composite(part, dest=tuple(offset))
                        draw = ImageDraw.Draw(image)
            image = image.resize((256, 256), Image.Resampling.LANCZOS)
        # 256 px and a bounded palette cap both transfer and cache size.
        if z > 14 and count:
            image = image.quantize(
                colors=128, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE
            )
        out = io.BytesIO()
        image.save(out, format="PNG", compress_level=2)
        return out.getvalue(), count
