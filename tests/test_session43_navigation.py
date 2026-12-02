"""Verifica la integración de la pestaña privada con las rutas de producto."""

import os
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from madrid_rehab.navigation import ROUTES, TERRITORIAL

APP = "src/madrid_rehab/app.py"
SNAPSHOT = Path("data/processed/territorial_summary/session_43_01")


class Session43NavigationTests(unittest.TestCase):
    def app(self, **settings):
        env = patch.dict(
            os.environ,
            {
                "MADRID_REHAB_TERRITORIAL": "1",
                "MADRID_REHAB_TERRITORIAL_DIR": str(SNAPSHOT),
                "MADRID_REHAB_PUBLIC": "0",
                "MADRID_REHAB_PILOT": "0",
                "MADRID_REHAB_DEMO": "0",
                "MADRID_REHAB_DEV": "0",
                "MADRID_REHAB_OFFLINE": "1",
                "MADRID_REHAB_BUNDLE_DIR": "",
                **settings,
            },
        )
        env.start()
        self.addCleanup(env.stop)
        app = AppTest.from_file(APP, default_timeout=90).run()
        self.assertFalse(app.exception)
        return app

    def test_public_and_missing_snapshot_hide_route_and_card(self):
        for settings in (
            {"MADRID_REHAB_PUBLIC": "1"},
            {"MADRID_REHAB_TERRITORIAL_DIR": "/absent/session43"},
            {"MADRID_REHAB_TERRITORIAL": "0"},
        ):
            with self.subTest(settings=settings):
                app = self.app(**settings)
                self.assertEqual(app.radio(key="city_navigation").options, list(ROUTES))
                self.assertNotIn("welcome_open_territorial", {button.key for button in app.button})

    def test_local_card_routing_and_language(self):
        if not (SNAPSHOT / "manifest.json").is_file():
            self.skipTest("Snapshot territorial local ausente")
        app = self.app()
        self.assertEqual(app.radio(key="city_navigation").options, [*ROUTES, TERRITORIAL])
        app.button(key="welcome_open_territorial").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["city_navigation"], TERRITORIAL)
        self.assertEqual(app.title[0].value, TERRITORIAL)
        select = app.selectbox(key="territorial_municipality")
        self.assertEqual(len(select.options), 180)
        select.set_value("28079").run()
        self.assertEqual(len(app.selectbox(key="territorial_district").options), 22)
        app.selectbox(key="territorial_district").set_value("10").run()
        app.selectbox(key="territorial_neighborhood").set_value("105").run()
        app.selectbox(key="territorial_source").set_value("plan_rehabilita").run()
        app.selectbox(key="territorial_plan_year").set_value("2021").run()
        app.selectbox(key="territorial_horizon").set_value("2028").run()
        app.selectbox(key="territorial_section").set_value("funding").run()
        self.assertFalse(app.exception)
        self.assertTrue(any("no acredita un plazo" in x.value for x in app.caption))
        app.radio(key="language_selector").set_value("EN").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.title[0].value, "Territorial Intelligence")
        self.assertEqual(app.selectbox(key="territorial_neighborhood").value, "105")
        self.assertEqual(app.selectbox(key="territorial_plan_year").value, "2021")
        self.assertEqual(app.selectbox(key="territorial_horizon").value, "2028")
        app.selectbox(key="territorial_municipality").set_value("28106").run()
        self.assertEqual(app.selectbox(key="territorial_district").value, "all")
        self.assertEqual(app.selectbox(key="territorial_neighborhood").value, "all")
        for route in ROUTES:
            app.radio(key="city_navigation").set_value(route).run()
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state["city_navigation"], route)
