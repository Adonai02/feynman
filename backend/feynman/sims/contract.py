"""What a generated simulation must look like (FEYNMAN_DESIGN.md §9).

CONTRACT goes into the generation prompt; `static_errors` enforces the parts that need
no browser; `verify.verify_html` enforces the rest.
"""

import json
import re

MAX_BYTES = 80_000

# Same policy in production (api/routes/sims.py) and in the headless check, so a simulation
# that passes verification cannot depend on anything the learner's iframe will block.
CSP = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:"

CONTRACT = """\
Contract (an automated checker enforces all of it):
1. One complete HTML document: <!doctype html>, inline <style> and <script>. No external files, fonts, CDNs, images or network calls (all network is blocked; no eval). Under 80 KB.
2. Draw with inline SVG or <canvas>. It must work from 320 to 900 px wide and in light and dark themes: define colors as CSS variables with a `@media (prefers-color-scheme: dark)` override and give the body an explicit background.
3. Controls are real <button>, <input type="range"> or <select> elements, each labeled. Show the key quantity (for example "nodes expanded: 34") as live text next to the drawing. At least one control is required.
4. Include exactly one <script type="application/json" id="feynman-meta"> block holding {"title": str, "prediction_prompt": str, "what_to_notice": str, "events": {"event_name": "what it means"}}.
   - prediction_prompt: a question the learner answers BEFORE touching anything, about what will happen. One sentence, answerable in words.
   - what_to_notice: for the tutor, not shown to the learner: the 1-3 observations this simulation is built to reveal.
5. On load call parent.postMessage({feynman: "ready"}, "*"). After every meaningful user action call parent.postMessage({feynman: "event", name: <a declared event name>, data: {...small JSON...}}, "*"). Throttle continuous input (sliders, drags) to at most 4 events per second.
6. No uncaught errors and no console.error. The first render must already show something useful without any interaction."""

_META_RE = re.compile(
    r'<script[^>]*\bid=["\']feynman-meta["\'][^>]*>(.*?)</script>', re.DOTALL | re.IGNORECASE
)
_EXTERNAL_RE = re.compile(r'<(?:script|link|img|iframe)[^>]+\b(?:src|href)=["\']\s*(?:https?:)?//', re.IGNORECASE)


def extract_html(text: str) -> str | None:
    """The HTML document inside a model reply (fences and chatter stripped), or None."""
    lowered = text.lower()
    start = lowered.find("<!doctype")
    if start < 0:
        start = lowered.find("<html")
    end = lowered.rfind("</html>")
    if start < 0 or end < 0:
        return None
    return text[start : end + len("</html>")]


def parse_meta(html: str) -> tuple[dict | None, str | None]:
    """(meta, error). Error is a message the repair prompt can show the model."""
    blocks = _META_RE.findall(html)
    if len(blocks) != 1:
        return None, f'Expected exactly one <script type="application/json" id="feynman-meta"> block, found {len(blocks)}.'
    try:
        meta = json.loads(blocks[0])
    except json.JSONDecodeError as e:
        return None, f"feynman-meta is not valid JSON: {e}"
    if not isinstance(meta, dict):
        return None, "feynman-meta must be a JSON object."
    for key in ("title", "prediction_prompt", "what_to_notice"):
        if not isinstance(meta.get(key), str) or not meta[key].strip():
            return None, f"feynman-meta.{key} must be a non-empty string."
    events = meta.get("events")
    if not isinstance(events, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in events.items()):
        return None, "feynman-meta.events must be an object of event_name -> description."
    return meta, None


def static_errors(html: str) -> list[str]:
    errors = []
    if len(html.encode()) > MAX_BYTES:
        errors.append(f"File is {len(html.encode()) // 1000} KB; the limit is {MAX_BYTES // 1000} KB.")
    _, meta_error = parse_meta(html)
    if meta_error:
        errors.append(meta_error)
    if _EXTERNAL_RE.search(html):
        errors.append("References an external resource (src/href starting with http:// or //). Inline everything.")
    return errors
