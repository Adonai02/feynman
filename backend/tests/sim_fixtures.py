"""Small HTML documents for the simulation tests."""

META = (
    '<script type="application/json" id="feynman-meta">'
    '{"title": "Heuristic explorer", "prediction_prompt": "How many nodes will A* expand with h=0?",'
    ' "what_to_notice": "h=0 makes A* behave like Dijkstra.", "events": {"set_h": "learner picked a heuristic"}}'
    "</script>"
)

GOOD_HTML = f"""<!doctype html>
<html><head><meta charset="utf-8"><style>
:root {{ --bg: #fff; --fg: #111; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg: #111; --fg: #eee; }} }}
body {{ background: var(--bg); color: var(--fg); font-family: sans-serif; }}
</style></head><body>
<svg id="grid" width="200" height="120"><rect width="200" height="120" fill="none" stroke="currentColor"/></svg>
<p>Nodes expanded: <span id="n">0</span></p>
<label>h scale <input id="h" type="range" min="0" max="10" value="1"></label>
<button id="go">Run</button>
{META}
<script>
const n = document.getElementById('n');
document.getElementById('go').addEventListener('click', () => {{
  n.textContent = '34';
  parent.postMessage({{feynman: 'event', name: 'set_h', data: {{h: 'manhattan', expanded: 34}}}}, '*');
}});
parent.postMessage({{feynman: 'ready'}}, '*');
</script></body></html>"""

THROWS_ON_LOAD = GOOD_HTML.replace(
    "parent.postMessage({feynman: 'ready'}, '*');", "parent.postMessage({feynman: 'ready'}, '*'); undefinedFunction();"
)
THROWS_ON_CLICK = GOOD_HTML.replace("n.textContent = '34';", "nope.nothing(); n.textContent = '34';")
NEVER_READY = GOOD_HTML.replace("parent.postMessage({feynman: 'ready'}, '*');", "")
NO_CONTROLS = GOOD_HTML.replace('<button id="go">Run</button>', "").replace(
    '<label>h scale <input id="h" type="range" min="0" max="10" value="1"></label>', ""
).replace("document.getElementById('go').addEventListener('click', () => {", "(() => {").replace(
    "}});\nparent", "});\nparent"
)
EXTERNAL_SCRIPT = GOOD_HTML.replace("<body>", '<body><script src="https://cdn.example.com/lib.js"></script>')
NO_META = GOOD_HTML.replace(META, "")
