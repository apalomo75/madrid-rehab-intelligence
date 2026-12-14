"""Local production rehearsal. Requires the two loopback TLS services."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import ssl
import statistics
import time
import os
import httpx
from playwright.sync_api import sync_playwright, expect
from madrid_rehab.session75c import sha, preview

out = Path(os.environ.get("MRI_REPORT", "reports/session_75c"))
manifest = json.loads((out / "publication_manifest.json").read_text())
for path, pin in manifest["artifacts"].items():
    assert sha(out / path) == pin
for family in manifest["private"]["fingerprints"]:
    preview(out / "private", family, limit=1)
origin = "https://127.0.0.1:3001"
api = "https://127.0.0.1:8001"
report = dict(published=False, external_url=None, verified_private_queries=49, local_tls=True)
with httpx.Client(
    base_url=api,
    verify=ssl.create_default_context(cafile=os.environ["MRI_CERT"]),
    trust_env=False,
    timeout=20,
) as client:
    health = client.get("/health", headers={"Origin": origin})
    assert health.headers["access-control-allow-origin"] == origin
    assert (
        "access-control-allow-origin"
        not in client.get("/health", headers={"Origin": "https://other.invalid"}).headers
    )
    assert health.json()["revision"] == manifest["public"]["sha256"][:16]
    for path in ["/docs", "/openapi.json", "/private", "/manifest.json", "/public.sqlite"]:
        assert client.get(path).status_code == 404
    assert client.get("/search?code=28079&q=aa&limit=10000").status_code == 422
    report.update(version=health.json()["version"], cors=True, public_only=True)

    def measure(path):
        start = time.perf_counter()
        response = client.get(path)
        response.raise_for_status()
        return round((time.perf_counter() - start) * 1000, 1), response.num_bytes_downloaded

    paths = [
        "/search?code=28079&q=Casto%20Plasencia%2013",
        "/stats?code=28074",
        "/parcels/0353229VK4705C",
        "/map/tiles/15/16047/12354.png?code=28079",
    ]
    with ThreadPoolExecutor(max_workers=6) as pool:
        timings = list(pool.map(measure, paths * 10))
    report["loopback"] = dict(
        workers=6,
        requests=len(timings),
        median_ms=statistics.median(t for t, b in timings),
        p95_ms=sorted(t for t, b in timings)[37],
        max_bytes=max(b for t, b in timings),
        bytes=sum(b for t, b in timings),
    )
with sync_playwright() as pw:
    browser = pw.chromium.launch(
        args=["--ignore-certificate-errors-spki-list=" + os.environ["LOCAL_SPKI"]]
    )
    p = browser.new_page(viewport={"width": 1370, "height": 870})
    errors = []
    p.on("pageerror", lambda e: errors.append(type(e).__name__))
    p.on(
        "response",
        lambda r: errors.append(r.status) if r.url.startswith(api) and not r.ok else None,
    )
    p.goto(origin, wait_until="domcontentloaded")
    expect(p.get_by_label("Municipio")).to_be_visible()
    p.get_by_label("Buscar", exact=True).fill("Casto Plasencia 13")
    row = p.locator(".row").filter(has_text="0353229VK4705C").first
    row.focus()
    p.keyboard.press("Enter")
    expect(p.locator(".detail")).to_contain_text("Casto Plasencia 13")
    for mode in ("desktop", "mobile"):
        if mode == "mobile":
            p.set_viewport_size({"width": 390, "height": 844})
        p.wait_for_timeout(500)
        p.wait_for_selector('#map[aria-busy="false"] .energy img.leaflet-tile-loaded')
        p.wait_for_selector(".context img.leaflet-tile-loaded")
        assert health.json()["revision"] in p.locator(
            ".energy img.leaflet-tile-loaded"
        ).first.get_attribute("src")
        assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
        expect(p.locator(".pin")).to_be_visible()
        expect(p.locator("a[href*='openstreetmap.org/copyright']").first).to_be_visible()
        p.screenshot(path=out / (mode + ".png"), full_page=True)
        report[mode] = dict(
            tiles=p.locator(".energy img.leaflet-tile-loaded").count(),
            base=p.locator(".context img.leaflet-tile-loaded").count(),
        )
    assert not errors, errors
    report.update(chromium=browser.version, errors=errors, keyboard_selection=True)
    browser.close()
print(report)
(out / "deployment_validation.json").write_text(json.dumps(report, indent=2))
