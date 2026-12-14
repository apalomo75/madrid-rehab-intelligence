"""Measure serial local HTTP calls with connection reuse, including body transfer."""

from pathlib import Path
import json
from statistics import median
import time

import httpx

routes = {
    "municipios": "/municipalities",
    "estadisticas": "/stats?code=28079",
    "direccion": "/search?code=28079&q=Calle%20Mayor%201",
    "lista": "/parcels?code=28079&limit=30",
    "mapa": "/parcels?code=28079&bbox=-3.704608,40.422375,-3.699389,40.425626&limit=400",
    "energia": "/parcels/0343302VK4704C/energy",
    "evidencias": "/parcels/0343302VK4704C/evidence",
}
out = {}
with httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False) as client:
    for label, path in routes.items():
        values = []
        for _ in range(21):
            start = time.perf_counter()
            res = client.get(path)
            res.raise_for_status()
            values.append((time.perf_counter() - start) * 1000)
        first = values.pop(0)
        out[label] = dict(
            path=path,
            n=len(values),
            first_ms=round(first, 2),
            median_ms=round(median(values), 2),
            p95_ms=round(sorted(values)[18], 2),
            bytes=res.num_bytes_downloaded,
        )
        print(label, out[label]["median_ms"], out[label]["p95_ms"])
p = Path("reports/session_75/benchmark.json")
p.parent.mkdir(parents=True, exist_ok=True)
p.write_text(json.dumps(out, indent=2))
