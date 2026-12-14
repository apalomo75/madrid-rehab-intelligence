"""Public UI smoke test. Local mode substitutes only the two first-party origins."""

from collections import Counter
import argparse
import json
from pathlib import Path
from time import perf_counter
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect

SITE = "https://madrid-rehab-intelligence.vercel.app"
API = "https://madrid-rehab-api.onrender.com"
args = argparse.ArgumentParser()
args.add_argument("out", type=Path)
args.add_argument("--local", action="store_true")
opt = args.parse_args()
out = opt.out
out.mkdir(parents=True, exist_ok=False)
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    p = browser.new_page(viewport={"width": 1360, "height": 864})
    p.set_default_timeout(25000)
    metrics = Counter()
    active = set()
    errors = []

    def record(req):
        if req.url.startswith(API + "/map/tiles/"):
            active.add(req)
            metrics["max tiles"] = max(metrics["max tiles"], len(active))

    def response(r):
        if r.url.startswith(API):
            path = urlsplit(r.url).path.split("/")[:3]
            metrics[
                ("/".join(path[: 1 + (2 if path[1] == "map" else 1)])) + " " + str(r.status)
            ] += 1

    p.on("request", record)
    p.on("requestfinished", lambda r: active.discard(r))
    p.on("requestfailed", lambda r: active.discard(r))
    p.on("response", response)
    p.on("pageerror", lambda e: errors.append(str(e)[:80]))
    if opt.local:

        def local(route):
            url = route.request.url.replace(SITE, "http://127.0.0.1:3038").replace(
                API, "http://127.0.0.1:8036"
            )
            route.fulfill(response=p.request.get(url, headers={"Origin": SITE}))

        p.route(SITE + "/**", local)
        p.route(API + "/**", local)

    def shot(name):
        p.screenshot(path=out / (name + ".png"))

    def ready():
        p.locator(".energy .leaflet-tile-loaded").first.wait_for(timeout=60000)
        expect(p.locator("#map")).to_have_attribute("aria-busy", "false", timeout=60000)
        assert not p.locator('aside [role="alert"],.map-warning').count()

    def button(label):
        p.get_by_role("button", name=label, exact=True).click()

    def verify_tools():
        expect(p.locator(".modal h2")).to_have_text("Herramientas de análisis avanzado")
        expect(p.locator(".modal summary")).to_have_text(
            [
                "Mapa avanzado de rehabilitación",
                "Oportunidades de rehabilitación",
                "Obras e inspecciones",
                "Ayudas y subvenciones",
                "Empresas y profesionales",
                "Observatorio inmobiliario y energético",
                "Relaciones entre inmuebles y entidades",
                "El proyecto en cifras",
                "Fuentes y calidad de los datos",
            ]
        )
        contact = "apalomo75@gmail.com"
        expect(p.locator('a[href^="mailto:"]')).to_have_attribute("href", "mailto:" + contact)
        assert p.locator(".modal").inner_text().count(contact) == 1
        assert not p.locator(".modal details a, input[type=email]").count()

    try:
        p.goto(SITE, wait_until="networkidle")
        shot("bienvenida")
        button("Sobre el proyecto")
        assert p.locator('a[href^="https://github.com/"]').count() == 1
        button("← Volver a la portada")
        assert not p.locator("form,input").count()
        button("Área privada")
        verify_tools()
        button("← Volver a la portada")
        start = perf_counter()
        button("Explorar el mapa")
        p.locator(".row").first.wait_for(timeout=100000)
        metrics["first list ms"] = round(1000 * (perf_counter() - start))
        ready()
        shot("mapa")
        button("Cobertura")
        expect(p.locator(".compare")).to_have_count(6, timeout=60000)
        for option in ("energy", "whole", "rated"):
            p.locator(".indicator").select_option(option)
            assert all("%" in t for t in p.locator(".compare").all_inner_texts())
        p.locator(".indicator").scroll_into_view_if_needed()
        shot("energia")
        button("Cerrar")
        button("Fuentes")
        assert p.locator(".modal .source").count() >= 3
        button("Cerrar")
        button("Privada")
        verify_tools()
        for d in p.locator(".modal details").all():
            d.locator("summary").click()
            expect(d.locator("strong")).to_have_text("Acceso restringido.")
            d.locator("summary").click()
        p.locator(".modal summary").first.click()
        shot("privada")
        button("Cerrar")
        for code in ("28079", "28065", "28074"):
            if code != "28079":
                p.get_by_label("Municipio", exact=True).select_option(code)
            p.locator(".row").first.wait_for()
            ready()
            p.locator(".row").first.click()
            p.locator(".detail .source").first.wait_for()
            p.locator(".pin").first.wait_for()
            ready()
            shot(code)
            print(code, p.locator(".summary").inner_text())
            button("Volver a resultados")
        search = p.get_by_label("Buscar", exact=True)
        search.fill("1522402VK3612S")
        p.locator(".row", has_text="1522402VK3612S").first.click()
        expect(p.locator(".detail .badge")).to_have_text("D")
        p.get_by_label("Municipio", exact=True).select_option("28079")
        p.get_by_label("Filtrar por letra").select_option("E")
        p.locator(".row .badge", has_text="E").first.wait_for()
        search.fill("Mayor")
        button("Ver más resultados")
        p.locator(".row").nth(10).wait_for()
        search.fill("Casto Plasencia 13")
        p.locator(".row", has_text="0353229VK4705C").first.click()
        expect(p.locator(".detail .badge")).to_have_text("E")
        p.locator(".pin").first.wait_for()
        ready()
        shot("direccion")
        p.set_viewport_size({"width": 390, "height": 844})
        p.reload(wait_until="networkidle")
        expect(p.locator("h1")).to_be_visible()
        shot("movil-inicio")
        button("Explorar el mapa")
        p.locator(".row").first.wait_for()
        ready()
        assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
        shot("movil-mapa")
        button("Privada")
        p.locator(".modal summary").first.click()
        verify_tools()
        expect(p.locator(".modal details").first.locator("strong")).to_be_visible()
        assert p.locator(".modal").evaluate("e => e.scrollWidth <= e.clientWidth")
        shot("movil-privada")
        assert not errors, errors
        print("OK")
    finally:
        print(json.dumps(metrics))
        shot("ultimo")
        browser.close()
