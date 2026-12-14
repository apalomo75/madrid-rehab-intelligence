"""Real Leaflet/Chromium interaction. No direct or bulk downloads of base tiles."""

import json
from pathlib import Path
from time import perf_counter
from collections import Counter
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect

out = Path("reports/session_75b/after")
out.mkdir(exist_ok=True, parents=True)
report = {}
calls = []
problems = []
base = []
with sync_playwright() as pw:
    b = pw.chromium.launch()
    p = b.new_page(viewport={"width": 1370, "height": 870})
    p.on("pageerror", lambda e: problems.append(str(e)))

    def on_response(r):
        if ":8000/" in r.url:
            calls.append(r.url)
            if not r.ok:
                problems.append(r.url)
        if "tile.openstreetmap.org" in r.url:
            base.append(r.status)

    p.on("response", on_response)

    def shot(key, action, zoom=None):
        i = len(calls)
        start = perf_counter()
        action()
        if zoom is not None:
            p.wait_for_selector(f'#map[data-zoom="{zoom}"]')
        p.wait_for_function(
            """()=>document.querySelector('.energy img.leaflet-tile-loaded') && document.querySelector('#map').getAttribute('aria-busy')==='false' && !document.querySelector('.notice')"""
        )
        p.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
        elapsed = round(1000 * (perf_counter() - start))
        p.wait_for_function(
            '()=>[...document.querySelectorAll(".context img")].every(i=>i.complete)', timeout=20000
        )
        p.wait_for_timeout(170)
        stats = p.evaluate(
            """()=>({zoom:document.querySelector('#map').dataset.zoom,shown:document.querySelector('.results h3 span')?.innerText,heap_MB:performance.memory.usedJSHeapSize/1048576,tiles:document.querySelectorAll('.energy img.leaflet-tile-loaded').length,base:document.querySelectorAll('.context img.leaflet-tile-loaded').length,selected:!!document.querySelector('.pin')})"""
        )
        assert stats["tiles"] and stats["base"], stats
        requests = calls[i:]
        report[key] = dict(
            stats,
            elapsed_ms=elapsed,
            api=len(requests),
            duplicates=len(requests) - len(set(requests)),
        )
        print(key, report[key], flush=True)
        p.screenshot(path=out / (key + ".png"))

    def change(code):
        p.locator("select").first.select_option(code)
        expect(p.locator(".summary")).to_contain_text(
            {"28065": "Getafe", "28074": "Leganés", "28079": "Madrid"}[code]
        )
        p.wait_for_timeout(160)

    def search(q, ref):
        p.locator("input").fill(q)
        p.locator(".row").filter(has_text=ref).first.click()
        expect(p.locator(".detail")).to_contain_text(ref)
        expect(p.locator(".pin")).to_be_visible()
        expect(p.locator(".detail .source").first).to_be_visible()

    def zoomout():
        p.locator(".leaflet-control-zoom-out").click()

    def pan():
        box = p.locator("#map").bounding_box()
        x = box["x"] + box["width"] * 0.52
        y = box["y"] + box["height"] * 0.43
        p.mouse.move(x, y)
        p.mouse.down()
        p.mouse.move(x - 125, y - 55, steps=6)
        p.wait_for_timeout(90)
        p.mouse.up()

    def close():
        p.locator(".back").click()

    def rapid():
        for i in range(3):
            pan()
        p.wait_for_timeout(190)

    def start_map():
        p.goto("http://127.0.0.1:3000", wait_until="networkidle")
        p.get_by_text("Explorar el mapa", exact=True).click()

    for code in ("28079", "28065", "28074"):
        shot(
            code + "_18",
            start_map if code == "28079" else lambda: change(code),
            18,
        )
        for z in (17, 16, 15):
            shot(code + "_" + str(z), zoomout, z)
        if code == "28079":

            def municipal():
                p.locator(".municipal").click()
                p.wait_for_selector(".density")

            shot("municipal", municipal)
            ref = "0353229VK4705C"
            shot("casto", lambda: search("Calle de Casto Plasencia 13", ref), 18)
            expect(p.locator(".detail h2")).to_contain_text("Casto Plasencia 13")
            p.locator("details summary").click()
            expect(p.locator(".detail .source").first).not_to_be_visible()
            p.locator("details summary").click()
            p.locator("nav button").last.click()
            expect(p.get_by_role("dialog")).to_be_visible()
            p.locator(".close").click()
            pin = p.locator(".pin").bounding_box()
            close()
            expect(p.locator(".row").first).to_contain_text(ref)
            p.mouse.click(pin["x"] + 9, pin["y"] + 9)
            expect(p.locator(".detail")).to_contain_text(ref)
            shot("rapid", rapid, 18)
            expect(p.locator(".detail")).to_contain_text(ref)
            close()
            p.locator("input").fill("")
            p.get_by_label("Filtrar por letra").select_option("E")
            expect(p.locator(".row .badge").first).to_have_text("E")
            p.get_by_label("Filtrar por letra").select_option("")
        if code == "28074":
            ref = "1522402VK3612S"
            shot("leganes_large", lambda: search(ref, ref))
            assert int(report["leganes_large"]["zoom"]) <= 17
            expect(p.locator(".detail")).to_contain_text("Sin dirección postal confirmada")
            close()
            p.set_viewport_size({"width": 390, "height": 844})
            shot("mobile", lambda: change("28079"), 18)
            shot("mobile_selected", lambda: search("Casto Plasencia 13", "0353229VK4705C"))
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
            close()
            shot("mobile_pan", rapid)
    assert not problems, problems
    (out.parent / "browser.json").write_text(
        json.dumps(
            dict(
                browser=b.version,
                scenarios=report,
                errors=problems,
                base=Counter(base),
                routes=Counter(urlparse(u).path.split("/")[1] for u in calls),
            ),
            indent=2,
        )
    )
    b.close()
