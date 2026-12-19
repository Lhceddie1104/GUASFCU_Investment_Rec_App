"""Start the built double-click app and use it the way a new CIO would. Run by GitHub Actions.

    python test/check_desktop_build.py "dist/path/to/the app"
"""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests

ROOT = Path(__file__).parent.parent
URL = "http://127.0.0.1:52741"


def wait_until_ready():
    """The first start can be slow, because the computer checks the new app."""
    for _ in range(90):
        try:
            return requests.get(URL, timeout=30)
        except requests.ConnectionError:
            time.sleep(1)
    raise SystemExit("The app did not start.")


def post(path, files, **data):
    """Upload files from the repo and return the page."""
    response = requests.post(URL + path, data=data, files=[
        (name, (Path(file).name, Path(file).read_bytes())) for name, file in files])
    assert response.status_code == 200, response.text
    return response.text


def main(executable):
    """Set up, run a month, add a CD, and check that a second double-click doesn't start a second copy."""
    home = Path(tempfile.mkdtemp())
    environment = {**os.environ, "HOME": str(home), "USERPROFILE": str(home)}
    running = subprocess.Popen([executable], env=environment)
    try:
        assert "First, add the GL account map" in wait_until_ready().text
        assert "March 2026" in requests.get(URL + "/sample").text
        print("The home page takes", requests.get(URL).elapsed.total_seconds(), "seconds.")

        account_map = json.loads((ROOT / "config" / "gl_accounts.example.json").read_text())
        del account_map["example"]
        given = home / "given.json"
        given.write_text(json.dumps(account_map))
        assert "Saved the GL account map" in post("/account-map", [("account_map", given)])

        sample = ROOT / "sample_data"
        page = post("/reconcile", [("report", sample / "sample_report.pdf"),
                                   *(("gl_exports", path) for path in (sample / "gl_exports").glob("*.xlsx"))])
        assert "43 of 43 report checks pass" in page
        assert page.count("base64,") == 2  # both Excel files

        post("/cds", [], cusip="00000EEE5", name="Elm Bank", principal="210500", interest="220500")
        saved = home / "GUASFCU Investment Rec" / "gl_accounts.json"
        assert "00000EEE5" in json.loads(saved.read_text())["cds"]

        assert requests.get(URL, headers={"Host": "example.com"}).status_code == 400
        assert subprocess.run([executable], env=environment, timeout=60).returncode == 0  # the second double-click
        assert running.poll() is None  # the first copy is still running
    finally:
        running.kill()
    print("The built app works.")


if __name__ == "__main__":
    main(sys.argv[1])
