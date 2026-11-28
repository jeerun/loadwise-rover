"""Local-only operator console for recorded and freshly executed host experiments."""

import argparse
import csv
import hashlib
from html import escape
import io
import json
import os
from pathlib import Path
import platform
import re
import secrets
import subprocess
import sys
import threading
import zipfile
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.parameters import PROFILES, SPEC, parameters
from operator_ui import chicane_launch, gazebo_records, native_launch, rack_records, robot_records, rollover_records, takeover_records, target_records

STATIC = Path(__file__).with_name("static")
RESULTS = ROOT / "results"
POLICIES = ("adaptive", "conservative", "nominal")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def checked_child(folder, name):
    path = (folder / name).resolve()
    if not path.is_relative_to(folder.resolve()) or not path.is_file():
        raise ValueError("Requested evidence file is unavailable.")
    return path


def controller(name):
    return ROOT / "build" / (name + (".exe" if os.name == "nt" else ""))


def catalog():
    records = gazebo_records.groups(RESULTS)
    for filename, kind in (("route.json", "route"), ("campaign.json", "campaign"),
                           ("integration.json", "runtime")):
        for path in sorted(RESULTS.rglob(filename)):
            # Only direct experiment evidence. References to files must also stay inside it.
            if not path.resolve().is_relative_to(RESULTS.resolve()):
                continue
            key = path.parent.relative_to(RESULTS).as_posix()
            if key == "." or key.startswith(".") or key in records:
                continue
            entry = {"id": key, "kind": kind, "archive": key in {"starter_run", "starter_replay"}}
            try:
                manifest = read_json(path)
            except (OSError, ValueError):
                continue
            if not isinstance(manifest, dict):
                continue
            if kind == "campaign" and not (
                    isinstance(manifest.get("scenario_ids"), list) and isinstance(manifest.get("runs"), list)):
                continue
            if kind == "route":
                entry.update(profile=manifest.get("profile"), scenario=manifest.get("case"), engine="planar")
            if kind == "runtime":
                if not all(k in manifest for k in ("profile", "policy", "mode", "checks", "events",
                                                   "run_id", "rejected_commands", "trace")):
                    continue
                proof = target_records.plant_proof(RESULTS, path.parent, manifest)
                if proof:
                    entry.update(target_proof=proof, label=f"QNX {proof['release']} · LW1 {proof['trial']} · {key}")
            records[key] = entry
    return records


def load_record(key):
    entry = catalog().get(key)
    if not entry:
        raise ValueError("Select an available experiment.")
    path = RESULTS / key
    if entry["kind"] == "route":
        if entry.get("engine") in ("gazebo", "udp"):
            path = RESULTS
            manifest = gazebo_records.manifest(RESULTS, entry)
        else:
            manifest = read_json(checked_child(path, "route.json"))
        cases = [manifest["profile"]]
        metrics = {cases[0]: manifest["policies"]}
        reduction = None
    elif entry["kind"] == "runtime":
        manifest = read_json(checked_child(path, "integration.json"))
        cases = [manifest["profile"]]
        metrics = {cases[0]: [{"policy": manifest["policy"], "trace": manifest["trace"]}]}
        reduction = None
        entry.update(events=manifest["events"], checks=manifest["checks"],
                     rejected=manifest["rejected_commands"], runtime_mode=manifest["mode"],
                     scenario=manifest.get("scenario"), run_id=manifest["run_id"],
                     host_platform=manifest.get("host_platform"), clearance_m=manifest.get("final_clearance_m"),
                     completed=manifest.get("completed"))
        if entry.get("target_proof", {}).get("trial") == "dock":
            entry["windows_reference"] = target_records.matched_windows_dock(RESULTS, manifest)
    else:
        manifest = read_json(checked_child(path, "campaign.json"))
        cases = manifest["scenario_ids"]
        metrics = {case: [r for r in manifest["runs"] if r["scenario_id"] == case] for case in cases}
        reduction = manifest.get("reduction")
    return path, dict(entry, cases=cases, metrics=metrics, reduction=reduction,
                      parameters=manifest.get("parameters"), model=manifest.get("model"),
                      seed=manifest.get("seed"), dt_s=manifest.get("dt_s"))


def load_trace(key, case, policy):
    path, record = load_record(key)
    if case not in record["cases"] or policy not in POLICIES:
        raise ValueError("Unknown scenario or policy.")
    row = next(r for r in record["metrics"][case] if r.get("mode", r.get("policy")) == policy)
    name = row.get("trace_csv", row.get("trace"))
    if not name:
        return []
    with checked_child(path, name.replace("\\", "/")).open(encoding="utf-8", newline="") as f:
        samples = list(csv.DictReader(f))
    if record["kind"] == "runtime":
        for sample in samples:
            sample.update(time_s=float(sample["sim_ms"]) / 1000, requested_speed_mps=sample["target_mps"])
    return samples


def matched_loads(key):
    path, record = load_record(key)
    if record["kind"] != "route":
        return []
    if record.get("engine") in ("gazebo", "udp"):
        matches = {}
        for item in gazebo_records.groups(RESULTS).values():
            if item["family"] != record["family"]:
                continue
            if record.get("native_members") and Path(item["id"]).parent != Path(record["id"]).parent:
                continue
            manifest = gazebo_records.manifest(RESULTS, item)
            p = manifest["parameters"]
            if (p["mass_kg"], p["payload_mass_kg"]) == (record["parameters"]["mass_kg"], record["parameters"]["payload_mass_kg"]):
                matches[item["profile"]] = {"profile": item["profile"], "com_m": p["com_m"],
                                            "policies": manifest["policies"], "record": item["id"]}
        selected = record["profile"]
        matches[selected] = {"profile": selected, "com_m": record["parameters"]["com_m"],
                             "policies": record["metrics"][selected], "record": key}
        return [matches[p] for p in PROFILES if p in matches]
    reference = read_json(path / "route.json")
    required = ("case", "schema", "route", "dt_s", "delay_s", "model", "source_sha256",
                "binary_sha256", "host", "python", "seed")
    if any(field not in reference for field in required):
        return []
    matches = {}
    for item in catalog().values():
        if item["kind"] != "route" or item.get("engine") in ("gazebo", "udp"):
            continue
        candidate = read_json(checked_child(RESULTS / item["id"], "route.json"))
        if (all(candidate.get(k) == reference[k] for k in required)
                and candidate["parameters"]["mass_kg"] == reference["parameters"]["mass_kg"]
                and candidate["parameters"]["payload_mass_kg"] == reference["parameters"]["payload_mass_kg"]):
            matches[candidate["profile"]] = {
                "profile": candidate["profile"], "com_m": candidate["parameters"]["com_m"],
                "policies": candidate["policies"], "record": item["id"]}
    matches[reference["profile"]] = {"profile": reference["profile"], "com_m": reference["parameters"]["com_m"],
                                     "policies": reference["policies"], "record": key}
    return [matches[p] for p in PROFILES if p in matches]


def evidence_zip(key):
    path, record = load_record(key)
    names = {"operator.json", "report.md"}
    if record.get("engine") in ("gazebo", "udp"):
        names = set()
        for folder in record["members"].values():
            names.update(folder+"/"+name for name in ("mission.json", "trace.csv", "world.sdf", "packets.csv.gz"))
            names.add((Path(folder).parent/"operator.json").as_posix())
            if record.get("producer_label") == "External Windows / host-poll":
                names.add(folder + "/external_launch.json")
        for policy, proof in record.get("native_members", {}).items():
            names.add(record["members"][policy] + "/native.json")
            names.add(proof["receipt"])
    elif record["kind"] == "campaign":
        names.update(("campaign.json", "scenarios.json", "reduction.json", "reduced_scenario.json",
                      "traces/reduced_failure.csv", "provenance.json"))
    elif record["kind"] == "runtime":
        names.add("integration.json")
    else:
        names.add("route.json")
    for metrics in record["metrics"].values():
        for row in metrics:
            name = row.get("trace_csv", row.get("trace"))
            if name:
                names.add(name.replace("\\", "/"))
    bundle = io.BytesIO()
    with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(names):
            if (path / name).is_file():
                member = record["target_proof"]["trial"] + "/" + name if record.get("target_proof") else name
                z.write(checked_child(path, name), arcname=member)
        if record.get("target_proof"):
            z.write(checked_child(RESULTS, record["target_proof"]["receipt"]), arcname="proof.json")
    return bundle.getvalue()


def seed_and_count(data):
    seed, cases = data.get("seed"), data.get("cases")
    if type(seed) is not int or not 0 <= seed <= 2**32 - 1 or type(cases) is not int or not 0 <= cases <= 100:
        raise ValueError("Use an integer seed from 0 to 4294967295 and 0–100 additional cases.")
    return seed, cases


def git_output(args):
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                              check=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def execute(data, gazebo_runtime=None, native_owner=None):
    action = data.get("action")
    parent = None
    key = f"operator/{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}_{uuid4().hex[:8]}"
    output = (RESULTS / key).relative_to(ROOT)
    if action == "chicane_pair":
        return chicane_launch.launch(ROOT, RESULTS, key, gazebo_runtime, controller("route_governor"))
    if action == "native":
        return native_launch.run(ROOT, RESULTS, ROOT / output, gazebo_runtime, native_owner, data)
    if action in ("rollover_search", "rollover_replay"):
        parent = data.get("record") if action == "rollover_replay" else None
        if action == "rollover_replay" and not parent:
            raise ValueError("Select a recorded search.")
        rollover_records.run(ROOT, RESULTS, output, gazebo_runtime, parent, checked_child)
        return {"record": key}
    if action in ("gazebo", "udp"):
        profile, step = data.get("profile"), data.get("step")
        network = action == "udp"
        if not gazebo_runtime or not controller("route_governord" if network else "route_governor").is_file():
            raise ValueError("Install the Gazebo environment and build the host route governor.")
        scenario = data.get("scenario", "ordinary")
        if (profile not in PROFILES or step not in (0.001, 0.002) or network and step != 0.002
                or scenario not in (("ordinary", "producer-loss") if network else ("ordinary",))):
            raise ValueError("Choose a declared payload and supported physics step.")
        gazebo_records.run_triplet(ROOT, ROOT / output, profile, step, gazebo_runtime, network, scenario)
        expected = {f"{key}/{p}" for p in (("adaptive",) if scenario == "producer-loss" else POLICIES)}
        group = next((r for r in gazebo_records.groups(RESULTS).values()
                      if set(r["members"].values()) == expected), None)
        if group is None:
            raise ValueError(f"Saved Gazebo records under results/{key}. Their provenance differs across policies.")
        return {"record": group["id"]}
    if action == "route":
        profile = data.get("profile")
        if profile not in PROFILES:
            raise ValueError("Select a declared payload profile.")
        case = data.get("scenario", "ordinary")
        if case not in ("ordinary", "late_stop"):
            raise ValueError("Select an available route scenario.")
        executable = controller("route_governor")
        args = ["sim/run_route.py", "--profile", profile, "--case", case, "--out", output.as_posix()]
        source_paths = [ROOT / p for p in ("sim/profiles.json", "sim/parameters.py",
                                           "sim/run_route.py", "src/route_governor.cpp", "include/guardianlab/route_control.hpp")]
    elif action == "supervise":
        executable = controller("governord")
        args = ["runtime/integration.py", "--out", output.as_posix(), "--binary",
                executable.relative_to(ROOT).as_posix()]
        source_paths = [ROOT / p for p in ("runtime/integration.py", "runtime/governord.cpp",
                                           "runtime/protocol.hpp", "runtime/session.hpp", "include/guardianlab/governor.hpp",
                                           "src/governor.cpp")]
    elif action in ("search", "replay", "replay_all"):
        executable = controller("governor_cli")
        args = ["bench/run_campaign.py", "--controller", executable.relative_to(ROOT).as_posix(),
                "--output", output.as_posix()]
        if action == "search":
            seed, cases = seed_and_count(data)
            args.extend(["--seed", str(seed), "--cases", str(cases)])
        else:
            parent = data.get("record")
            path, record = load_record(parent)
            if record["kind"] != "campaign":
                raise ValueError("Select a 1-D campaign to replay.")
            name = "reduced_scenario.json" if action == "replay" else "scenarios.json"
            replay = checked_child(path, name)
            args.extend(["--replay", replay.relative_to(ROOT).as_posix(), "--dt", str(record["dt_s"]),
                         "--seed", str(record["seed"]), "--no-reduce"])
        source_paths = [ROOT / p for p in ("bench/run_campaign.py", "src/governor.cpp", "src/governor_cli.cpp",
                                           "include/guardianlab/governor.hpp")]
    else:
        raise ValueError("Unknown experiment action.")
    if not executable.is_file():
        raise ValueError(f"Build {executable.name} using the project setup instructions first.")
    (ROOT / output.parent).mkdir(exist_ok=True, parents=True)
    metadata = {"action": action, "parent_record": parent, "started_utc": datetime.now(timezone.utc).isoformat(),
                "command": ["python", *args], "environment": platform.platform(),
                "python": platform.python_version(), "git_revision": git_output(["rev-parse", "HEAD"]),
                "git_source_status": git_output(["status", "--porcelain", "--",
                                                 *(p.relative_to(ROOT).as_posix() for p in source_paths)]),
                "source_sha256": {p.relative_to(ROOT).as_posix(): sha256(p) for p in source_paths if p.is_file()},
                "controller_sha256": sha256(executable)}
    result = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=600)
    metadata.update(exit_code=result.returncode, finished_utc=datetime.now(timezone.utc).isoformat())
    (ROOT / output).mkdir(exist_ok=True)
    (ROOT / output / "operator.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    # A completed runtime trial can return nonzero on a failed acceptance check.
    # Keep that trace available so the operator can inspect each failing condition.
    if result.returncode and not (action == "supervise" and (ROOT / output / "integration.json").is_file()):
        raise ValueError(f"Experiment failed ({key}). {(result.stderr or result.stdout)[-1500:]}")
    return {"record": key}


class Console(ThreadingHTTPServer):
    def __init__(self, address, pixi=None, pixi_manifest=None, native_owner=None):
        self.scout_lock = threading.Lock()
        self.scout_server = None
        self.scout_thread = None
        self.floor_server = self.floor_thread = None
        self.closing = False
        super().__init__(address, Handler)
        self.token = secrets.token_urlsafe(24)
        self.busy = threading.Lock()
        self.gazebo = gazebo_records.find_runtime(pixi, pixi_manifest)
        self.native_owner = native_owner

    def scout_url(self, factory=False):
        with self.scout_lock:
            if self.closing:
                raise RuntimeError("The mission console is closing.")
            viewport = self.floor_server if factory else self.scout_server
            if viewport is None:
                if self.gazebo is None:
                    raise RuntimeError("Install the locked Gazebo Harmonic environment described in docs/SETUP.md, then restart the mission console.")
                from operator_ui.scout_live_server import Handler as ScoutHandler, LiveSession
                session = LiveSession(self.gazebo, ROOT / "build/console-scout", "factory" if factory else "workbench")
                viewport = ScoutViewport(("127.0.0.1", 0), ScoutHandler)
                viewport.session = session
                thread = threading.Thread(target=viewport.serve_forever, name="scout-viewport", daemon=True)
                try:
                    session.begin(session.mode, paused=True)
                    thread.start()
                except (OSError, RuntimeError):
                    viewport.server_close()
                    with session.lock:
                        session.stop_locked()
                    raise
                if factory:
                    self.floor_server, self.floor_thread = viewport, thread
                else:
                    self.scout_server, self.scout_thread = viewport, thread
            return f"http://127.0.0.1:{viewport.server_port}/"

    def server_close(self):
        with self.scout_lock:
            self.closing = True
            active = [(self.scout_server,self.scout_thread),(self.floor_server,self.floor_thread)]
            self.scout_server = self.scout_thread = None
            self.floor_server = self.floor_thread = None
        try:
            for viewport, thread in active:
                if viewport is None:
                    continue
                viewport.shutdown()
                thread.join()
                viewport.server_close()
                with viewport.session.lock:
                    viewport.session.stop_locked()
        finally:
            super().server_close()


class ScoutViewport(ThreadingHTTPServer):
    # Drain in-flight run commands before stopping this console's physics worker.
    daemon_threads = False


# Evidence folders whose recorded films the loopback pages play (submission/index.html and LoadWise-Rover.html).
FILM_FOLDERS = ("results/endurance-review/", "results/lift-height-review/", "results/replay-cameras/")


def recorded_film(path):
    """Return the recorded MP4 that a loopback page requests as /results/..., or None."""
    if not (path.startswith("/results/") and path.endswith(".mp4")) or "\\" in path or "%" in path:
        return None
    relative = path[1:]
    if ".." in relative.split("/") or not relative.startswith(FILM_FOLDERS):
        return None
    film = (ROOT / relative).resolve()
    return film if film.is_file() and film.is_relative_to(RESULTS.resolve()) else None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format_string, *args):
        pass

    def reply(self, body, content_type="application/json", status=200, filename=None,
              csp="default-src 'self'; object-src 'none'; frame-ancestors 'none'"):
        if content_type == "application/json":
            body = json.dumps(body, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", csp)
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        port = self.server.server_port
        return self.headers.get("Host") in {f"127.0.0.1:{port}", f"localhost:{port}"}

    def do_GET(self):
        if not self.allowed():
            return self.reply({"error": "Use the local console address."}, status=403)
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        try:
            if url.path in ("/scout-live", "/scout-floor"):
                if self.headers.get("Sec-Fetch-Site") == "cross-site" or "prefetch" in self.headers.get("Sec-Purpose", ""):
                    return self.reply({"error": "Open the live scout from the local mission console."}, status=403)
                try:
                    location = self.server.scout_url(factory=url.path == "/scout-floor")
                except (OSError, RuntimeError, ValueError) as error:
                    body = ("<!doctype html><html lang='en'><title>Live scout unavailable</title>"
                            "<main><h1>Live scout unavailable</h1><p>" + escape(str(error)) + "</p>"
                            "<p><a href='/factory-replay'>Explore the recorded 3D factory</a> · <a href='/scout'>Replay the recorded scout</a> · "
                            "<a href='/'>Return to the mission console</a></p></main></html>")
                    return self.reply(body.encode(), "text/html; charset=utf-8", status=503)
                self.send_response(HTTPStatus.SEE_OTHER)
                self.send_header("Location", location)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            recorded_pages = {"/endurance": "index.html", "/LoadWise-Rover.html": "LoadWise-Rover.html",
                              "/forklift": "Forklift-Replay.html", "/crossing": "Aisle-Crossing.html",
                              "/blind-corner": "Blind-Corner.html", "/timing": "Crossing-Timing.html",
                              "/terrain": "Floor-Trials.html", "/suspension": "Suspension-Lab.html",
                              "/downhill": "Downhill-Drive.html", "/grades": "Grade-Drive.html",
                              "/chicane": "Chicane-Challenge.html", "/drive": "Drive-3D.html",
                              "/factory-replay": "Scout-Factory.html", "/simulation-desk": "Simulation-Desk.html", "/scout": "Scout-Transfer.html"}
            # Local files link to siblings. Serve the same allowlist when opened over loopback.
            for name in (*recorded_pages.values(), "Takeover-Replay.html", "Rack-Decision.html"):
                recorded_pages["/" + name] = name
            if url.path in recorded_pages:
                name = recorded_pages[url.path]
                directory = ROOT / "submission"
                if name == "Simulation-Desk.html" and "record" in query:
                    directory = chicane_launch.completed(RESULTS, query["record"][0])
                return self.reply((directory / name).read_bytes(),
                                  "text/html; charset=utf-8",
                                  csp="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                                      "img-src data:; media-src data: 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'" +
                                      ("; connect-src 'self'" if name == "Simulation-Desk.html" else ""))
            film = recorded_film(url.path)
            if film:
                # index.html and LoadWise-Rover.html play their recorded films from results/ (../results/... on disk).
                return self.reply(film.read_bytes(), "video/mp4")
            rack_files = {"/rack": ("rack.html", "text/html; charset=utf-8"),
                          "/rack.css": ("rack.css", "text/css"),
                          "/rack.js": ("rack.js", "text/javascript"),
                          "/rack_budget.js": ("rack_budget.js", "text/javascript")}
            if url.path in rack_files:
                name, mime = rack_files[url.path]
                return self.reply((STATIC / name).read_bytes(), mime)
            if url.path == "/api/rack":
                return self.reply(rack_records.rack_data(RESULTS))
            if url.path in ("/", "/app.js", "/style.css", "/console.css", "/yard-reference.jpg", "/crossing-reference.png", "/rollover", "/rollover.js", "/target", "/target.js",
                            "/robot", "/robot.js", "/robot_scene.js", "/robot.css", "/takeover", "/takeover.js", "/takeover.css"):
                files = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript"),
                         "/rollover": ("rollover.html", "text/html; charset=utf-8"),
                         "/rollover.js": ("rollover.js", "text/javascript"),
                         "/target": ("target.html", "text/html; charset=utf-8"),
                         "/target.js": ("target.js", "text/javascript"),
                         "/robot": ("robot.html", "text/html; charset=utf-8"),
                         "/robot.js": ("robot.js", "text/javascript"),
                         "/robot_scene.js": ("robot_scene.js", "text/javascript"),
                         "/robot.css": ("robot.css", "text/css"),
                         "/takeover": ("takeover.html", "text/html; charset=utf-8"),
                         "/takeover.js": ("takeover.js", "text/javascript"),
                         "/takeover.css": ("takeover.css", "text/css"),
                         "/style.css": ("style.css", "text/css"), "/console.css": ("console.css", "text/css"),
                         "/crossing-reference.png": ("crossing-reference.png", "image/png"),
                         "/yard-reference.jpg": ("yard-reference.jpg", "image/jpeg")}
                name, mime = files[url.path]
                return self.reply((STATIC / name).read_bytes(), mime)
            if url.path == "/api/catalog":
                return self.reply({"records": list(catalog().values()), "token": self.server.token,
                                   "native_ready": bool(self.server.gazebo and self.server.native_owner),
                                   "profile_parameters": {p: parameters(p) for p in PROFILES},
                                   "profile_geometry": {key: SPEC[key] for key in
                                       ("base", "payload", "profiles", "wheel_radius_m", "contact_half_width_m")},
                                   "gazebo_ready": self.server.gazebo is not None and controller("route_governor").is_file(),
                                   "udp_ready": self.server.gazebo is not None and controller("route_governord").is_file(),
                                   "supervisor_ready": controller("governord").is_file(),
                                   "route_ready": controller("route_governor").is_file(),
                                   "campaign_ready": controller("governor_cli").is_file()})
            key = query.get("record", [""])[0]
            if url.path == "/api/chicane-export":
                directory = chicane_launch.completed(RESULTS, key)
                return self.reply(chicane_launch.evidence(directory), "application/zip",
                                  filename="Gazebo-pair-" + directory.name + ".zip")
            if url.path == "/api/takeover":
                return self.reply(takeover_records.manifest(RESULTS))
            if url.path == "/api/takeover-pair":
                path, _ = takeover_records.pair_record(RESULTS)
                return self.reply(path.read_bytes(),"application/octet-stream",filename="pair.json")
            if url.path == "/api/takeover-sensitivity":
                path = takeover_records.checked(RESULTS,RESULTS/"takeover"/"sensitivity_1ms"/"sensitivity.json")
                return self.reply(path.read_bytes(),"application/octet-stream",filename="sensitivity.json")
            if url.path == "/api/robot-records":
                return self.reply(robot_records.catalog(RESULTS))
            if url.path == "/api/robot-scene":
                return self.reply(robot_records.scene(RESULTS,key))
            if url.path in ("/api/robot-poses","/api/takeover-poses"):
                if url.path == "/api/takeover-poses":
                    path = takeover_records.pose_file(RESULTS,query.get("side",[""])[0])
                else:
                    folder, _, _ = robot_records.metadata(RESULTS,key)
                    path = folder/"poses.json.gz"
                data = path.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type","application/json")
                self.send_header("Content-Encoding","gzip")
                self.send_header("Content-Length",str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            if url.path == "/api/target-sessions":
                return self.reply(target_records.session_cards(RESULTS))
            if url.path == "/api/rollovers":
                return self.reply({"records": list(rollover_records.catalog(RESULTS)),
                                   "token": self.server.token, "ready": self.server.gazebo is not None})
            if url.path == "/api/rollover":
                return self.reply(rollover_records.read(RESULTS, key)[1])
            if url.path == "/api/rollover_trace":
                return self.reply(rollover_records.trace(RESULTS, key, query.get("trial", [""])[0], checked_child))
            if url.path == "/api/export_rollover":
                name = re.sub(r"[^a-zA-Z0-9_-]", "_", key)
                return self.reply(rollover_records.export(RESULTS, key, checked_child), "application/zip", filename=f"{name}.zip")
            if url.path == "/api/record":
                return self.reply(load_record(key)[1])
            if url.path == "/api/matched":
                return self.reply(matched_loads(key))
            if url.path == "/api/trace":
                return self.reply(load_trace(key, query.get("case", [""])[0], query.get("policy", [""])[0]))
            if url.path == "/api/reduction":
                path, _ = load_record(key)
                return self.reply(read_json(checked_child(path, "reduction.json")))
            if url.path == "/api/export":
                name = re.sub(r"[^a-zA-Z0-9_-]", "_", key)
                return self.reply(evidence_zip(key), "application/zip", filename=f"{name}.zip")
            return self.reply({"error": "Page unavailable."}, status=404)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            # A browser can navigate away while the server is verifying a large archive.
            return
        except (OSError, ValueError, KeyError, StopIteration) as err:
            return self.reply({"error": str(err) or "Invalid evidence record."}, status=400)

    def do_POST(self):
        if not self.allowed() or self.headers.get("X-Console-Token") != self.server.token:
            return self.reply({"error": "Open the local console and retry."}, status=403)
        if urlsplit(self.path).path != "/api/run":
            return self.reply({"error": "Unknown action."}, status=404)
        if not self.server.busy.acquire(blocking=False):
            return self.reply({"error": "Another experiment is running."}, status=409)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096:
                raise ValueError("Experiment request is too large or empty.")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("Experiment request must be a JSON object.")
            return self.reply(execute(data, self.server.gazebo, self.server.native_owner))
        except (OSError, ValueError, subprocess.SubprocessError) as err:
            return self.reply({"error": str(err)}, status=HTTPStatus.BAD_REQUEST)
        finally:
            self.server.busy.release()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=8765, type=int)
    parser.add_argument("--pixi", type=Path, help="Installed pixi executable")
    parser.add_argument("--pixi-manifest", type=Path, help="Manifest for an installed Gazebo environment")
    parser.add_argument("--native-config", type=Path, help="Private target-owner JSON for one verified guest")
    args = parser.parse_args()
    try:
        owner = native_launch.owner_args(ROOT, RESULTS, args.native_config) if args.native_config else None
    except ValueError as error:
        parser.error(str(error))
    with Console(("127.0.0.1", args.port), args.pixi, args.pixi_manifest, owner) as server:
        print(f"LoadWise Rover console at http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == "__main__":
    main()
