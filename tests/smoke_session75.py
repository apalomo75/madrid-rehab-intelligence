"""Existing internal viewer remains independent from the public web stack."""
import os
from unittest.mock import patch
from streamlit.testing.v1 import AppTest

with patch.dict(os.environ, MADRID_REHAB_OFFLINE="1", MADRID_REHAB_S71="1"):
    app = AppTest.from_file("src/madrid_rehab/app.py", default_timeout=120).run()
    if app.exception or app.error or not app.markdown:
        raise RuntimeError("Falló la carga inicial de Streamlit")
    print("Streamlit AppTest OK")
