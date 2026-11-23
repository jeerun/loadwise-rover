"""Exercise the mission console link, loopback redirect, reuse and physical worker cleanup."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from html.parser import HTMLParser
import json
from pathlib import Path
import sys
from threading import Thread
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.server import Console


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.targets.append(dict(attrs).get("href"))


@contextmanager
def serve(**kwargs):
    with Console(("127.0.0.1", 0), **kwargs) as console:
        thread = Thread(target=console.serve_forever)
        thread.start()
        try:
            yield console, f"http://127.0.0.1:{console.server_port}"
        finally:
            console.shutdown()
            thread.join()


def navigate(url):
    with urlopen(url, timeout=20) as page:
        return page.geturl(), page.read()


def main():
    with serve(pixi_manifest=ROOT/"build/absent-scout-smoke-manifest.toml") as (console, address):
        try:
            navigate(address+"/scout-live")
        except HTTPError as error:
            assert error.code == 503 and b"Replay the recorded scout" in error.read()
        else:
            raise AssertionError("Missing runtime must offer a replay")
        assert console.scout_server is None

    with serve() as (console, address):
        links = Links()
        links.feed(navigate(address)[1].decode())
        assert "/scout-live" in links.targets and "/scout" in links.targets
        assert console.scout_server is None
        with ThreadPoolExecutor(max_workers=2) as pool:
            pages = list(pool.map(navigate, [address+"/scout-live"]*2))
        viewport = pages[0][0]
        assert viewport.startswith("http://127.0.0.1:") and viewport != address+"/"
        assert pages[1] == pages[0] and b"Scout workbench" in pages[0][1]
        deadline = time.monotonic()+45
        while time.monotonic() < deadline:
            state = json.loads(navigate(viewport+"api/state")[1])
            if state["status"] == "paused":
                break
            if state["status"] == "error":
                raise RuntimeError(state.get("message", "Gazebo exited"))
            time.sleep(.1)
        assert state["status"] == "paused" and state["time_s"] < .05 and len(state["poses"]) == 14
        worker = console.scout_server.session.proc
        assert worker.poll() is None
    assert worker.poll() == 0
    try:
        navigate(viewport)
    except URLError:
        pass
    else:
        raise AssertionError("Viewport survived the owning console")
    print(json.dumps(dict(worker_exit_code=worker.returncode, run_id=state["run_id"],
                          initial_time_s=state["time_s"], links=len(state["poses"]), same_viewport=True,
                          missing_environment_status=503, closed_viewport=True)))


if __name__ == "__main__":
    main()
