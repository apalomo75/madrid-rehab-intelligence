"""Validate the private territorial workspace in a local desktop and mobile browser."""

import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def choose(page, key, label):
    combo = page.locator(f".st-key-{key}").get_by_role("combobox")
    combo.click()
    option = page.get_by_role("option", name=label, exact=True)
    if not option.is_visible():
        combo.fill(label)
    option.click(timeout=10000)


def plot(page):
    chart = page.get_by_test_id("stVegaLiteChart")
    surface = chart.locator("svg.marks, canvas").first
    expect(surface).to_be_visible()
    expect(page.get_by_test_id("stException")).to_have_count(0)
    return surface


def wait_heading(page, name):
    expect(page.get_by_role("heading", name=name, exact=True)).to_be_visible()
    expect(page.get_by_test_id("stApp")).to_have_attribute("data-test-script-state", "notRunning")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--url", default="http://127.0.0.1:8512")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=False)
    expect.set_options(timeout=30000)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=["--no-sandbox"])
        for width in (1440, 390):
            mobile = width < 500
            page = browser.new_page(
                viewport={"width": width, "height": 900}, is_mobile=mobile, has_touch=mobile
            )
            page.goto(args.url, wait_until="domcontentloaded")
            page.locator(".st-key-welcome_open_territorial button").click(timeout=30000)
            wait_heading(page, "Comunidad de Madrid")
            surface = plot(page)
            expect(surface.locator(".role-mark path")).to_have_count(179)
            expect(page.get_by_text("El mapa regional PRTR usa", exact=False)).to_be_visible()
            main_area = page.get_by_test_id("stMain")
            assert main_area.evaluate("element => element.scrollWidth <= element.clientWidth + 2")
            if not mobile:
                assert surface.bounding_box()["width"] > 500
            if mobile:
                surface.scroll_into_view_if_needed()
            page.screenshot(path=args.output_dir / f"region_{width}.png")
            madrid = surface.locator('path[aria-label$="Territorio: Madrid"]')
            expect(madrid).to_have_count(1)
            madrid.scroll_into_view_if_needed()
            point = madrid.evaluate("""element => {
                const b = element.getBBox()
                for (let x = 1; x < 10; x++) {
                    for (let y = 1; y < 10; y++) {
                        const local = new DOMPoint(b.x + b.width*x/10, b.y + b.height*y/10)
                        if (element.isPointInFill(local)) {
                            const p = local.matrixTransform(element.getScreenCTM())
                            return [p.x, p.y]
                        }
                    }
                }
            }""")
            if mobile:
                page.touchscreen.tap(*point)
            else:
                page.mouse.click(*point)
            wait_heading(page, "Madrid")
            expect(plot(page).locator(".role-mark path")).to_have_count(21)
            page.get_by_role("button", name="Elegir zona", exact=True).click()
            choose(page, "territorial_district", "Latina")
            choose(page, "territorial_neighborhood", "Aluche")
            wait_heading(page, "Aluche")
            page.get_by_role("heading", name="Inteligencia territorial", exact=True).click()
            expect(page.locator(".st-key-territorial_district")).not_to_be_visible()
            choose(page, "territorial_horizon", "2028")
            choose(page, "territorial_section", "Financiación")
            expect(
                page.get_by_text("El catálogo no acredita un plazo", exact=False)
            ).to_be_visible()
            choose(page, "territorial_section", "Administradores")
            expect(page.get_by_text("Prieto Jimeno", exact=False).first).to_be_visible()
            choose(page, "territorial_section", "Rehabilitadores")
            expect(page.get_by_text("Grupo Ureka", exact=False).first).to_be_visible()
            choose(page, "territorial_section", "Edificios")
            expect(
                page.get_by_text("Objetos catastrales residenciales", exact=False)
            ).to_be_visible()
            expect(page.locator(".st-key-territorial_parcel_ref")).to_be_visible()
            choose(page, "territorial_section", "Potencial")
            page.get_by_text("¿Cómo calculamos el potencial?", exact=True).click()
            expect(page.get_by_text("Intervalos teóricos", exact=False)).to_be_visible()
            page.get_by_text("¿Cómo calculamos el potencial?", exact=True).click()
            assert main_area.evaluate("element => element.scrollWidth <= element.clientWidth + 2")
            page.screenshot(path=args.output_dir / f"aluche_{width}.png", full_page=True)
            page.close()
        browser.close()


if __name__ == "__main__":
    main()
