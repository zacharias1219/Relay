"""M5 exit test: every number on the results page exists in results.json.

Renders replay/index.html in headless Chromium and checks two things:

1. Every cell of the results tables shows exactly the results.json field it is
   bound to, and that field belongs to the row's policy and the column's metric.
2. Every other token containing a digit is a whole token somewhere in
   results.json. Skipped: figures (axis ticks are scale, not claims) and the
   live race counters (they interpolate, then settle on results.json values).

    python -m analysis.check_page [--config config.yaml]
"""

from __future__ import annotations

import argparse
import http.server
import json
import os
import re
import socketserver
import sys
import threading
from functools import partial

from relay.config import Config

TOKEN = re.compile(r"\S*\d\S*")
STRIP = "()[],;:.·'\"“”"


def _launch(p):
    """Playwright's bundled browser, or an existing Chromium via CHROMIUM_PATH."""
    import glob

    try:
        return p.chromium.launch()
    except Exception:
        cands = [os.environ.get("CHROMIUM_PATH", "")] + sorted(glob.glob("/opt/pw-browsers/chromium-*/chrome-linux64/chrome"))
        for c in cands:
            if c and os.path.exists(c):
                return p.chromium.launch(executable_path=c, args=["--headless", "--no-sandbox"])
        raise


BOUND_JS = """() => [...document.querySelectorAll('table[data-bound]')].flatMap(t => {
    const cols = [...t.querySelectorAll('thead th')].map(th => th.dataset.m || null);
    return [...t.querySelectorAll('tbody tr')].flatMap(tr => [...tr.children].flatMap((td, i) =>
        [...td.querySelectorAll('[data-k]')].map(e => ({k: e.dataset.k, text: e.textContent, row: tr.dataset.row, col: cols[i]}))));
})"""


def check_bound(cells: list[dict], results: dict) -> list[str]:
    """Cells whose text, row or column disagrees with the field they claim to show."""
    bad = []
    for c in cells:
        value, owner = results, None
        for key in c["k"].split("."):
            value = value[int(key)] if isinstance(value, list) else value[key]
            if isinstance(value, dict) and ("policy" in value or "id" in value):
                owner = value
        if c["text"] != str(value):
            bad.append(f"{c['k']}: page shows {c['text']!r}, results.json has {value!r}")
        elif c["row"] != owner.get("policy", owner.get("id")):
            bad.append(f"{c['k']}: shown in row {c['row']}")
        elif c["col"] != owner.get("metric") and c["col"] not in c["k"].split("."):
            bad.append(f"{c['k']}: shown under column {c['col']}")
    return bad


def page_text(root: str, results_rel: str) -> tuple[str, list[dict], list[str]]:
    from playwright.sync_api import sync_playwright

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a, **k):
            pass

    handler = partial(Quiet, directory=root)
    with socketserver.TCPServer(("127.0.0.1", 0), handler) as httpd:
        port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        with sync_playwright() as p:
            b = _launch(p)
            page = b.new_page()
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{port}/replay/index.html?results={results_rel}")
            page.wait_for_selector("#failures", timeout=15000)
            page.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")
            cells = page.evaluate(BOUND_JS)
            text = page.evaluate("""() => {
                const main = document.querySelector('main');
                main.querySelectorAll('[data-figure], [data-live], select, option, script, style').forEach(e => e.remove());
                return main.innerText;
            }""")
            b.close()
            httpd.shutdown()
    return text, cells, errors


def tokens(text: str) -> set[str]:
    out = set()
    for tok in TOKEN.findall(text):
        t = tok.strip(STRIP)
        if t.endswith(("'s", "\u2019s")):
            t = t[:-2]
        if any(c.isdigit() for c in t):
            out.add(t)
    return out


def check(text: str, results: dict) -> list[str]:
    """Tokens on the page that are not whole tokens somewhere in results.json.

    Whole tokens, not substrings: "0.0%" must not pass because "80.0%" exists.
    """
    flat: list[str] = []

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                flat.append(str(k))
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
        else:
            flat.append(str(x))

    walk(results)
    return sorted(tokens(text) - tokens("\n".join(flat)))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default=os.environ.get("RELAY_CONFIG", "config.yaml"))
    args = ap.parse_args(argv)
    cfg = Config.load(args.config)
    rj = cfg.path("results_json")
    results = json.loads(rj.read_text())
    root = str(cfg.root)
    rel = os.path.relpath(rj, cfg.root / "replay")
    text, cells, errors = page_text(root, rel)
    wrong = check_bound(cells, results)
    if not cells:
        wrong.append("no bound table cells found")
    missing = check(text, results)
    if errors:
        print("page errors:\n  " + "\n  ".join(errors))
    if wrong:
        print("FAIL: table cells that do not match their field:\n  " + "\n  ".join(wrong))
        return 1
    if missing:
        print(f"FAIL: {len(missing)} numbers on the page are not in {rj.name}:")
        for m in missing:
            print(f"  {m}")
        return 1
    if not errors:
        print(f"PASS: {len(cells)} table cells match their exact field; "
              f"all {len(tokens(text))} distinct numeric tokens on the page exist in {rj.name}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
