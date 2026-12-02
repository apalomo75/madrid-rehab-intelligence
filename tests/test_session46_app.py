import os
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from madrid_rehab import session46_directory as directory
from madrid_rehab import territorial_view as view

SCRIPT = (
    "from madrid_rehab.territorial_view import render_territorial_intelligence\n"
    "render_territorial_intelligence()"
)


class AcquisitionAppTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"MADRID_REHAB_PUBLIC": "0", "MADRID_REHAB_OFFLINE": "1"})
        env.start()
        self.addCleanup(env.stop)
        override = os.environ.pop(directory.catalog.DIRECTORY_ENV, None)
        if override is not None:
            self.addCleanup(os.environ.__setitem__, directory.catalog.DIRECTORY_ENV, override)

    @unittest.skipUnless(view.territorial_ready(), "Local territorial snapshot missing")
    def test_acquired_directories_render_in_existing_area_profile(self):
        if not all(path.exists() for path in directory.SOURCES.values()):
            self.skipTest("Private acquired directory files unavailable")
        app = AppTest.from_string(SCRIPT, default_timeout=60).run()
        self.assertFalse(app.exception)
        app.selectbox(key="territorial_municipality").set_value("28007").run()
        app.selectbox(key="territorial_section").set_value("administrator").run()
        self.assertFalse(app.exception)
        self.assertTrue(any("Alcorcón" in label.value for label in app.markdown))
        self.assertTrue(any("entidades con evidencia" in caption.value for caption in app.caption))
        app.selectbox(key="territorial_municipality").set_value("28079").run()
        app.selectbox(key="territorial_district").set_value("12").run()
        app.selectbox(key="territorial_neighborhood").set_value("121").run()
        app.selectbox(key="territorial_section").set_value("contractor").run()
        self.assertFalse(app.exception)
        self.assertTrue(any("Renovamos Madrid" in label.value for label in app.markdown))
        self.assertEqual(len(app.get("arrow_vega_lite_chart")), 1)

    @unittest.skipUnless(view.territorial_ready(), "Local territorial snapshot missing")
    def test_community_aggregate_shares_existing_building_section(self):
        from madrid_rehab import session46_communities as communities

        if not Path(communities.ROOT, "summary.json").exists():
            self.skipTest("Private aggregate unavailable")
        app = AppTest.from_string(SCRIPT, default_timeout=60).run()
        app.selectbox(key="territorial_section").set_value("buildings").run()
        self.assertFalse(app.exception)
        self.assertIn("Comunidades y subvenciones BDNS", [x.label for x in app.expander])
        self.assertTrue(any("Comunidades identificadas" in item.value for item in app.markdown))
        self.assertTrue(
            any("Concesiones con actuación localizada" in x.value for x in app.markdown)
        )
