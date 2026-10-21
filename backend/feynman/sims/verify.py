"""Headless-browser check of a generated simulation. Plain code, no LLM.

Loads the page under the same CSP the learner's iframe gets, with all other network
blocked, and requires: a "ready" message, no page or console errors, something on
screen, at least one control, and no new errors after poking the first controls.
"""

from feynman.sims.contract import CSP

ORIGIN = "http://sim.local/"
READY_TIMEOUT_MS = 5000
POLL_MS = 100
MAX_ERRORS = 5

# Top level, `parent` is the window itself, so the simulation's postMessage calls land here.
RECORDER = """
window.__feynman = [];
window.addEventListener('message', (e) => { if (e.data && e.data.feynman) window.__feynman.push(e.data); });
"""

READY = "() => window.__feynman.some((m) => m.feynman === 'ready')"

VISIBLE = """() => {
  const body = document.body;
  if (!body) return false;
  const shape = document.querySelector('svg, canvas');
  if (shape) { const r = shape.getBoundingClientRect(); if (r.width > 20 && r.height > 20) return true; }
  return body.innerText.trim().length > 20;
}"""

SET_RANGE = """(el) => {
  el.value = el.max || '100';
  el.dispatchEvent(new Event('input', {bubbles: true}));
  el.dispatchEvent(new Event('change', {bubbles: true}));
}"""

NEXT_OPTION = """(el) => {
  if (el.options.length > 1) el.selectedIndex = (el.selectedIndex + 1) % el.options.length;
  el.dispatchEvent(new Event('change', {bubbles: true}));
}"""


class VerifierUnavailable(RuntimeError):
    """The check itself could not run (no Chromium). Not the simulation's fault, so nothing is repaired."""


def verify_html(html: str) -> list[str]:
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise VerifierUnavailable("playwright is not installed (uv sync)") from e

    errors: list[str] = []

    def note(msg: str) -> None:
        msg = msg.strip()[:300]
        if msg and msg not in errors and len(errors) < MAX_ERRORS:
            errors.append(msg)

    try:
        with sync_playwright() as pw:
            try:
                browser = pw.chromium.launch()
            except PlaywrightError as e:
                raise VerifierUnavailable(f"Chromium could not start (uv run playwright install chromium): {e}") from e
            try:
                context = browser.new_context(viewport={"width": 480, "height": 420})

                def serve(route):
                    if route.request.url == ORIGIN:
                        route.fulfill(
                            status=200, body=html, headers={"Content-Type": "text/html", "Content-Security-Policy": CSP}
                        )
                    else:
                        route.abort()

                context.route("**/*", serve)
                page = context.new_page()
                page.add_init_script(RECORDER)
                page.on("pageerror", lambda e: note(f"Uncaught error: {e}"))
                page.on("console", lambda m: m.type == "error" and note(f"console.error: {m.text}"))
                page.on(
                    "requestfailed",
                    lambda r: r.url != ORIGIN and note(f"Tried to load {r.url[:120]} (network is blocked)"),
                )
                page.goto(ORIGIN, wait_until="load")

                # Not wait_for_function: it evals a string, which the page's CSP forbids.
                for _ in range(READY_TIMEOUT_MS // POLL_MS):
                    if page.evaluate(READY):
                        break
                    page.wait_for_timeout(POLL_MS)
                else:
                    note('Never sent parent.postMessage({feynman: "ready"}, "*") within 5 seconds of loading.')
                if not page.evaluate(VISIBLE):
                    note("Nothing visible on first render (no svg/canvas of useful size and almost no text).")
                if page.locator("button, input, select").count() == 0:
                    note("No controls: add at least one button, range input or select.")

                if not errors:
                    seen = len(errors)
                    _poke(page)
                    page.wait_for_timeout(300)
                    if len(errors) > seen:
                        errors.insert(0, "Errors appeared after interacting with the controls:")
            finally:
                browser.close()
    except VerifierUnavailable:
        raise
    except PlaywrightError as e:
        note(f"Browser error while checking: {e}")
    return errors


def _poke(page) -> None:
    """Use the first button, range and select once. Playwright errors here mean the control was unusable."""
    from playwright.sync_api import Error as PlaywrightError

    for selector, action in (
        ("button:not([disabled])", lambda loc: loc.click(timeout=2000)),
        ("input[type=range]", lambda loc: loc.evaluate(SET_RANGE)),
        ("select", lambda loc: loc.evaluate(NEXT_OPTION)),
    ):
        loc = page.locator(selector).first
        if loc.count():
            try:
                action(loc)
            except PlaywrightError:
                pass
