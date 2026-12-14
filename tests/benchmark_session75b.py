"""Loopback HTTP benchmark. Requests only the local public API, never the basemap."""

import math
from pathlib import Path
import statistics
import json
import time
import httpx

out = Path("reports/session_75b")
out.mkdir(parents=True, exist_ok=True)
metrics = {}
with httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False, timeout=30) as client:

    def measure(label, paths):
        elapsed = []
        size = []
        count = []
        for path in paths:
            start = time.perf_counter()
            r = client.get(path)
            r.raise_for_status()
            elapsed.append(round(1000 * (time.perf_counter() - start), 2))
            size.append(r.num_bytes_downloaded)
            count.append(
                int(r.headers["x-features"]) if "x-features" in r.headers else r.json()["total"]
            )
        metrics[label] = dict(
            median_ms=statistics.median(elapsed),
            p95_ms=sorted(elapsed)[math.ceil(0.95 * len(paths)) - 1],
            median_bytes=statistics.median(size),
            max_bytes=max(size),
            features=count,
            times_ms=elapsed,
        )
        print(label, metrics[label]["median_ms"], metrics[label]["p95_ms"], max(size), flush=True)

    for z in [12, 15, 16, 18]:
        k = 2**z
        x = int((180 - 3.702) * k / 360)
        y = int(k * (1 - math.asinh(math.tan(math.radians(40.424))) / math.pi) / 2)
        paths = [
            f"/map/tiles/{z}/{x + i}/{y + j}.png?code=28079"
            for i in range(-2, 3)
            for j in range(-1, 3)
        ]
        measure(f"z{z}", paths)
        measure(f"z{z}_repeat", paths)
    v = json.loads((out / "coverage.json").read_text())
    for z in ["15", "16", "18"]:
        measure(
            "view" + z,
            [
                "/map/view?code="
                + code
                + "&bbox="
                + ",".join(map(str, row["windows"][z]["bounds"]))
                for code, row in v.items()
            ],
        )
(out / "benchmark.json").write_text(json.dumps(metrics, indent=2))
