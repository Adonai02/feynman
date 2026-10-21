"""The real headless-browser check. Skipped when Chromium is not installed (uv run playwright install chromium)."""

import pytest

from feynman.sims.verify import VerifierUnavailable, verify_html

from .sim_fixtures import EXTERNAL_SCRIPT, GOOD_HTML, NEVER_READY, NO_CONTROLS, THROWS_ON_CLICK, THROWS_ON_LOAD


@pytest.fixture(scope="module", autouse=True)
def chromium():
    try:
        verify_html(GOOD_HTML)
    except VerifierUnavailable as e:
        pytest.skip(str(e))


def test_good_simulation_passes():
    assert verify_html(GOOD_HTML) == []


def test_error_while_running_is_reported():
    errors = verify_html(THROWS_ON_LOAD)
    assert any("undefinedFunction" in e for e in errors)


def test_error_only_after_interaction_is_reported():
    errors = verify_html(THROWS_ON_CLICK)
    assert errors[0].startswith("Errors appeared after interacting") and any("nope" in e for e in errors)


def test_missing_ready_message_is_reported():
    assert any("Never sent" in e for e in verify_html(NEVER_READY))


def test_page_without_controls_is_rejected():
    assert any("No controls" in e for e in verify_html(NO_CONTROLS))


def test_network_and_external_scripts_are_blocked():
    errors = verify_html(EXTERNAL_SCRIPT)
    assert any("cdn.example.com" in e for e in errors)
