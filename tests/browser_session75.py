"""Integration with the running public API and Next production server."""

from pathlib import Path
from playwright.sync_api import sync_playwright, expect
import json
from urllib.parse import urlparse, parse_qs

out = Path("reports/session_75")
out.mkdir(exist_ok=True, parents=True)
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={"width": 1370, "height": 870})
    errors = []
    calls = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: calls.append(r.url) if ":8000/" in r.url and r.ok else None)
    page.goto("http://127.0.0.1:3000", wait_until="networkidle")
    page.get_by_text("Explorar el mapa", exact=True).click()
    page.wait_for_load_state("networkidle")
    page.screenshot(path=out / "map.png")
    expect(page.locator(".row").first).to_be_visible(timeout=12000)
    page.get_by_label("Filtrar por letra").select_option("E")
    expect(page.locator(".row .badge").first).to_have_text("E")
    page.get_by_label("Buscar", exact=True).fill("Calle Mayor 1")
    expect(page.locator(".row").first).to_contain_text("Mayor")
    page.locator(".row").first.click()
    expect(page.locator(".detail .source").first).to_be_visible()
    page.wait_for_timeout(350)
    page.screenshot(path=out / "detail.png")
    page.get_by_text("Volver a resultados").click()
    page.get_by_label("Municipio", exact=True).select_option("28065")
    expect(page.locator(".summary")).to_contain_text("13.335")
    expect(page.locator(".row").first).to_be_visible()
    page.get_by_role("button", name="Cobertura", exact=True).click()
    expect(page.get_by_role("dialog")).to_contain_text("Getafe")
    page.locator(".close").click()
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(750)
    page.screenshot(path=out / "mobile.png")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    paths = [urlparse(u) for u in calls]
    assert all("bbox" in parse_qs(u.query) for u in paths if u.path == "/parcels")
    assert any(u.path == "/search" for u in paths) and any(
        u.path.endswith("/evidence") for u in paths
    )
    (out / "browser.json").write_text(
        json.dumps(dict(browser=browser.version, requests=calls, errors=errors), indent=2)
    )
    print("OK", browser.version, len(calls))
    browser.close()
