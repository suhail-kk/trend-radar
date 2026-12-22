"""Optional real Chrome checks. Run: python -m tests.check_browser.

Uses websockets (already a google-genai dependency), no frontend packages.
Fixtures and Chrome profile live in temporary directories; real data is untouched.
"""

from datetime import date, timedelta
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import base64
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
from urllib.request import urlopen

from websockets.sync.client import connect

from scripts.generate_challenge import ROOT
from tests.fixtures import stored_challenge


CHECKS = r"""
(async () => {
  const $ = id => document.getElementById(id);
  const assert = (condition, label) => {if (!condition) throw new Error(label);};
  const choose = (id, value) => {$(id).value = value; $(id).dispatchEvent(new Event('change'));};
  const search = value => {$('search').value = value; $('search').dispatchEvent(new Event('input'));};
  assert($('total').textContent === '12', 'challenge total');
  assert($('archive-list').querySelectorAll('button').length === 10, '10 per page');
  assert($('challenge-number').textContent === 'NO. 012', 'latest selected');
  assert($('solution').hidden, 'solution hidden initially');
  assert([...document.querySelectorAll('#hints details')].every(x => !x.open), 'hints closed');
  assert(!document.querySelector('#challenge-title img') && !window.injection, 'safe text rendering');
  $('show-solution').click(); assert(!$('solution').hidden, 'solution reveal');
  $('show-solution').click(); assert($('solution').hidden, 'solution hide');
  $('hints').querySelector('details').open = true;
  $('previous-challenge').click();
  assert($('challenge-number').textContent === 'NO. 011', 'previous challenge');
  assert($('solution').hidden && !$('hints').querySelector('details').open, 'reveal reset');
  $('next-challenge').click(); assert($('next-challenge').disabled, 'next boundary');
  $('page-next').click(); assert($('archive-list').querySelectorAll('button').length === 2, 'last page');
  $('page-previous').click();
  choose('filter-difficulty', 'Easy'); assert($('archive-list').querySelectorAll('button').length === 4, 'difficulty filter');
  choose('filter-difficulty', ''); choose('filter-topic', 'Strings');
  assert($('archive-list').querySelectorAll('button').length === 6, 'topic filter');
  choose('filter-topic', ''); search('Practice Run 02');
  assert($('archive-list').querySelectorAll('button').length === 1, 'search');
  $('archive-list').querySelector('button').click();
  assert($('challenge-number').textContent === 'NO. 002', 'archive selection');
  search(''); $('mark-solved').click();
  assert($('solved').textContent === '1' && $('streak').textContent === '1', 'solved and actual streak');
  assert(JSON.parse(localStorage.getItem('daily-dsa.progress.v1'))['dsa-0002'], 'completion stored');
  choose('filter-status', 'solved'); assert($('archive-list').querySelectorAll('button').length === 1, 'solved filter');
  choose('filter-status', 'unsolved'); assert($('archive-count').textContent === '11 challenges', 'unsolved filter');
  choose('filter-status', ''); choose('sort', 'oldest');
  $('archive-list').querySelector('button').click();
  assert($('previous-challenge').disabled, 'oldest boundary');
  $('back-latest').click(); assert($('challenge-number').textContent === 'NO. 012', 'back to latest');
  const theme = document.documentElement.dataset.theme;
  $('theme-toggle').click(); assert(document.documentElement.dataset.theme !== theme, 'theme toggle');
  assert(localStorage.getItem('daily-dsa.theme.v1') === document.documentElement.dataset.theme, 'theme stored');
  const helpers = await import('/app.js');
  const now = new Date(2026, 11, 22, 12);
  const at = day => new Date(2026, 11, day, 12).toISOString();
  assert(helpers.learningStreak({a:at(22),b:at(21),c:at(20)}, now) === 3, 'consecutive streak');
  assert(helpers.learningStreak({a:at(21),b:at(20)}, now) === 2, 'yesterday grace');
  assert(helpers.learningStreak({a:at(20)}, now) === 0, 'broken streak');
  assert(helpers.learningStreak({a:at(22),b:at(22)}, now) === 1, 'same-day completions count once');
  const stats = helpers.progressStats([{id:'a'},{id:'b'}], {a:at(22),ghost:at(21)}, now);
  assert(stats.solved === 1 && stats.remaining === 1 && stats.percentage === 50 && stats.streak === 1, 'progress ignores unknown ids');
  return 'PASS: filters, search, pagination, navigation, hidden content, safe text, progress, streaks, theme';
})()
"""


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def main():
    chrome = os.environ.get("CHROME_BIN") or shutil.which("google-chrome") or "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    if not Path(chrome).exists():
        raise SystemExit("Set CHROME_BIN to a Chrome executable to run browser checks.")
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        site = root / "site"
        (site / "data").mkdir(parents=True)
        for name in ("index.html", "styles.css", "app.js"):
            shutil.copy(ROOT / name, site / name)
        records = []
        for number in range(1, 13):
            record = stored_challenge(number, (date(2026, 11, 1) + timedelta(days=number - 1)).isoformat()).model_dump(mode="json")
            record.update(title=f"Practice Run {number:02d}", slug=f"practice-run-{number}", difficulty=("Easy", "Medium", "Hard")[(number - 1) % 3], topic="Arrays" if number % 2 else "Strings")
            records.append(record)
        records[-1]["title"] = "Latest <img src=x onerror=window.injection=true>"
        archive = site / "data/challenges.json"
        archive.write_text(json.dumps(records))
        server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(site)))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        profile = root / "profile"
        browser = subprocess.Popen([chrome, "--headless=new", "--no-first-run", "--no-default-browser-check", "--disable-background-networking", "--remote-debugging-port=0", f"--user-data-dir={profile}", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 15
            port_file = profile / "DevToolsActivePort"
            while not port_file.exists() and time.monotonic() < deadline:
                time.sleep(.1)
            port = port_file.read_text().splitlines()[0]
            with urlopen(f"http://127.0.0.1:{port}/json/list") as response:
                pages = json.load(response)
            address = next(item["webSocketDebuggerUrl"] for item in pages if item["type"] == "page")
            with connect(address, open_timeout=5) as socket:
                sequence = 0

                def call(method, params=None):
                    nonlocal sequence
                    sequence += 1
                    socket.send(json.dumps({"id": sequence, "method": method, "params": params or {}}))
                    while True:
                        response = json.loads(socket.recv(timeout=20))
                        if response.get("id") == sequence:
                            if "error" in response:
                                raise AssertionError(response["error"])
                            return response.get("result", {})

                def evaluate(expression):
                    result = call("Runtime.evaluate", {"expression": expression, "returnByValue": True, "awaitPromise": True})
                    if "exceptionDetails" in result:
                        raise AssertionError(result["exceptionDetails"])
                    return result.get("result", {}).get("value")

                def navigate():
                    call("Page.navigate", {"url": f"http://127.0.0.1:{server.server_port}/"})
                    for _ in range(100):
                        if evaluate("document.getElementById('total')?.textContent === '12'"):
                            return
                        time.sleep(.05)
                    raise AssertionError("Viewer did not load")

                def wait_for(expression):
                    for _ in range(100):
                        if evaluate(expression):
                            return
                        time.sleep(.05)
                    raise AssertionError(f"Browser condition failed: {expression}")

                call("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 1000, "deviceScaleFactor": 1, "mobile": False})
                navigate()
                if os.environ.get("SCREENSHOT_DIR"):
                    output = Path(os.environ["SCREENSHOT_DIR"])
                    output.mkdir(parents=True, exist_ok=True)
                    image = call("Page.captureScreenshot", {"format": "png"})
                    (output / "daily-dsa-desktop.png").write_bytes(base64.b64decode(image["data"]))
                print(evaluate(CHECKS))
                navigate()
                assert evaluate("document.getElementById('solved').textContent === '1'"), "progress persistence after reload"
                call("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True})
                assert evaluate("document.documentElement.scrollWidth <= innerWidth"), "mobile horizontal overflow"
                assert evaluate("getComputedStyle(document.getElementById('archive')).display !== 'none'"), "mobile archive visible"
                if os.environ.get("SCREENSHOT_DIR"):
                    image = call("Page.captureScreenshot", {"format": "png"})
                    (Path(os.environ["SCREENSHOT_DIR"]) / "daily-dsa-mobile.png").write_bytes(base64.b64decode(image["data"]))
                print("PASS: reload persistence and mobile layout")
                archive.write_text("[]")
                call("Page.reload", {"ignoreCache": True})
                wait_for("document.getElementById('challenge').hidden && document.getElementById('load-state').textContent.includes('No challenges yet')")
                archive.write_text("{invalid")
                call("Page.reload", {"ignoreCache": True})
                wait_for("!document.getElementById('retry').hidden && document.getElementById('load-state').textContent.includes(\"Couldn't load\")")
                print("PASS: empty and error states")
        finally:
            browser.terminate()
            browser.wait(timeout=10)
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    main()
