"""Prueba visual de Inteligencia territorial en escritorio y móvil locales."""

import argparse
from io import BytesIO
from pathlib import Path

from PIL import Image
from playwright.sync_api import expect, sync_playwright


def choose_zone(page, name):
    page.locator(".st-key-territorial_zone").get_by_role("combobox").click()
    page.get_by_role("option", name=name, exact=True).click()


def check_view(page, count):
    expect(page.get_by_test_id("stMetricValue").first).to_have_text(count)
    expect(page.get_by_test_id("stApp")).to_have_attribute("data-test-script-state", "notRunning")
    main = page.get_by_test_id("stMain")
    assert main.evaluate("el => el.scrollWidth <= el.clientWidth + 2"), "Desbordamiento horizontal"
    chart = page.get_by_test_id("stVegaLiteChart").first
    expect(chart).to_be_visible()
    expect(page.get_by_test_id("stException")).to_have_count(0)


def check_polygon(page):
    chart = page.get_by_test_id("stVegaLiteChart").first
    plot_surface = chart.locator("svg.marks, canvas").first
    expect(plot_surface).to_be_visible()
    # The plot itself has to paint coloured shapes, beyond the small gradient legend.
    image = Image.open(BytesIO(plot_surface.screenshot(scale="css"))).convert("RGB")
    plot = image.crop((0, 0, image.width, round(image.height * 0.8)))
    coloured = sum(1 for r, g, b in plot.getdata() if b - r > 22 and g - r > 12 and r < 200)
    assert coloured > 600, f"El mapa no pintó polígonos ({coloured} píxeles)"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--url", default="http://127.0.0.1:8512")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=False)
    expect.set_options(timeout=25000)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=["--no-sandbox"])
        for width in (1440, 390):
            mobile = width < 500
            page = browser.new_page(
                viewport={"width": width, "height": 900}, is_mobile=mobile, has_touch=mobile
            )
            page.goto(args.url, wait_until="domcontentloaded")
            card = page.locator(".st-key-welcome_open_territorial button")
            expect(card).to_be_visible()
            if not mobile:
                page.screenshot(path=args.output_dir / "portada_es_1440.png", full_page=True)
            card.click()
            expect(
                page.get_by_role("heading", name="Inteligencia territorial", exact=True)
            ).to_be_visible()
            check_view(page, "1.977")
            check_polygon(page)
            for zone, count in (
                ("Aluche", "145"),
                ("Campamento", "33"),
                ("Orcasitas", "110"),
                ("Parla", "60"),
            ):
                choose_zone(page, zone)
                expect(page.locator(".st-key-territorial_zone")).to_contain_text(zone)
                check_view(page, count)
                if zone == "Aluche" and not mobile:
                    check_polygon(page)
                    page.screenshot(path=args.output_dir / "aluche_es_1440.png", full_page=True)
            check_polygon(page)
            page.screenshot(path=args.output_dir / f"parla_es_{width}.png", full_page=True)
            if not mobile:
                choose_zone(page, "Madrid")
                sidebar = page.get_by_test_id("stSidebar")
                sidebar.get_by_text("EN", exact=True).click()
                expect(
                    page.get_by_role("heading", name="Territorial Intelligence", exact=True)
                ).to_be_visible()
                check_view(page, "3,805")
                check_polygon(page)
                page.screenshot(path=args.output_dir / "madrid_en_1440.png", full_page=True)
            page.close()
        browser.close()


if __name__ == "__main__":
    main()
