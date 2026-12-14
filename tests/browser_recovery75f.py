"""Simulate delayed startup and exhausted retries in Chromium without loading Render."""

from playwright.sync_api import sync_playwright, expect
from collections import Counter

site = "https://madrid-rehab-intelligence.vercel.app"
api = "https://madrid-rehab-api.onrender.com"
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={"width": 960, "height": 700})
    failures = Counter()
    first_tile = []

    def intercept(route):
        path = route.request.url
        if path.startswith(api + "/map/tiles/") and not first_tile:
            first_tile.append(path)
        key = "health" if path == api + "/health" else "tile" if path in first_tile else ""
        if key and failures[key] < (1 if key == "health" else 3):
            failures[key] += 1
            route.fulfill(
                status=503 if key == "health" else 429,
                headers={"Access-Control-Allow-Origin": site, "Retry-After": "1"},
            )
            return
        local = path.replace(site, "http://127.0.0.1:3038").replace(api, "http://127.0.0.1:8036")
        route.fulfill(response=page.request.get(local, headers={"Origin": site}))

    page.route(site + "/**", intercept)
    page.route(api + "/**", intercept)
    page.goto(site, wait_until="networkidle")
    page.get_by_text("Explorar el mapa", exact=True).click()
    expect(page.get_by_text("Conectando con el catálogo", exact=False)).to_be_visible()
    page.locator(".row").first.wait_for()
    page.get_by_text("Reintentar capa").click()
    expect(page.locator("#map")).to_have_attribute("aria-busy", "false", timeout=20000)
    expect(page.locator(".energy .leaflet-tile-loaded").first).to_be_visible()
    assert not page.locator('.map-warning,aside [role="alert"]').count()
    assert failures == {"health": 1, "tile": 3}
    print("OK", failures)
    browser.close()
