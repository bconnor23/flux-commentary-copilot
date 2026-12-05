"""Run the actual Streamlit app without a browser when Streamlit is installed."""
from pathlib import Path
import pytest

pytest.importorskip("streamlit", reason="Install project dependencies to run Streamlit UI checks")
from streamlit.testing.v1 import AppTest


def test_sample_app_and_period_validation():
    app = AppTest.from_file(str(Path(__file__).parents[1] / "app.py")).run(timeout=30)
    assert not app.exception
    assert app.metric[0].value == "$10.15m"
    assert app.metric[2].value == "7"
    app.sidebar.selectbox[1].select("2026-10").run()
    assert not app.exception
    assert "distinct" in app.error[0].value
