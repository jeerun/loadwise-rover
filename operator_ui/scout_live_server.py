"""Serve a local 3-D viewport backed by a new, independently paced Gazebo process."""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.gazebo_records import find_runtime
from sim.scout_place import make_world
from sim.scout_live_scene import STEP, scene_from_sdf
from sim.scout_factory import COURSES, factory_world, factory_scene

STATIC = ROOT / "operator_ui/static"
FILES = {"scout_live.html":"text/html", "scout_live.js":"text/javascript",
         "scout_live.css":"text/css", "scout_live_scene.js":"text/javascript",
         "scout_floor.html":"text/html","scout_floor.css":"text/css",
         "scout_floor_recording.js":"text/javascript",
         "scout_floor_art.js":"text/javascript","scout_floor.js":"text/javascript","scout_floor_scene.js":"text/javascript"}


class LiveSession:
    def __init__(self, runtime, output, world="workbench"):
        self.runtime=runtime
        self.output=output
        self.output.mkdir(parents=True,exist_ok=True)
        self.world = world
        self.floor = world == "factory"
        self.modes = COURSES if self.floor else ("both", "open")
        self.mode = self.modes[0]
        self.mass_g = 2
        self.scene, self.sdf = self.describe(self.mode)
        self.token=secrets.token_urlsafe(28)
        self.lock=threading.RLock()
        self.proc=None
        self.run_dir=None
        self.checked_world=False

    def describe(self, mode, mass_g=2):
        if self.floor:
            sdf = factory_world(mode,mass_g=mass_g)
            scene = factory_scene(mode,mass_g=mass_g)
            scene["scenarios"] = [*self.modes, "recovery"]
            return scene, sdf
        sdf = make_world(STEP)
        return scene_from_sdf(sdf), sdf

    def begin(self, mode, paused=False, mass_g=2):
        if mode not in self.modes:
            raise ValueError("Choose a supported simulation mode.")
        if type(mass_g) is not int or mass_g not in (2,4,8):
            raise ValueError("Select a 2, 4 or 8 g specimen.")
        with self.lock:
            scene, sdf = self.describe(mode,mass_g)
            self.stop_locked()
            run_dir=self.output/("session-"+secrets.token_hex(8))
            pixi,manifest=self.runtime
            worker = "scout_live"
            if self.floor:
                worker = {"handling": "scout_handling_live", "crossing": "scout_cross_live",
                          "straight": "scout_cross_live"}.get(mode, "scout_floor_live")
            cmd=[str(pixi),"run","--locked","--manifest-path",str(manifest),"python","-u",
                 f"gazebo_bridge/{worker}.py","--case",mode,"--out",str(run_dir)]
            if mode == "handling":
                cmd.extend(["--step", ".001", "--mass-g", str(mass_g)])
            if paused:
                cmd.append("--start-paused")
            with (self.output/(run_dir.name+".log")).open("wb") as log:
                proc=subprocess.Popen(cmd,cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT)
            self.proc=proc
            self.run_dir=run_dir
            self.scene, self.sdf, self.mass_g = scene, sdf, mass_g
            self.mode=mode
            self.checked_world=False

    def stop_locked(self):
        if self.proc is None or self.proc.poll() is not None:
            return
        deadline=time.monotonic()+12
        # The child owns creation of its exclusive output directory.
        while not self.run_dir.is_dir() and self.proc.poll() is None and time.monotonic()<deadline:
            time.sleep(.05)
        if self.run_dir.is_dir():
            (self.run_dir/"stop").touch()
        try:
            self.proc.wait(timeout=max(.1,deadline-time.monotonic()))
        except subprocess.TimeoutExpired:
            raise RuntimeError("Gazebo is still finishing the current world. Retry after its process exits.")

    def state(self):
        with self.lock:
            base=dict(status="starting",mode=self.mode,run_id=None,poses={},sim_step_s=self.scene["sim_step_s"],time_s=0.)
            if self.mode == "handling":
                base["payload_g"] = self.mass_g
            if self.run_dir is None:
                return base
            file=self.run_dir/"latest.json"
            code=self.proc.poll()
            if not file.is_file():
                if code is not None:
                    base.update(status="error",message=f"Gazebo exited with code {code}. See {self.run_dir.name}.log.")
                return base
            if not self.checked_world:
                digest=hashlib.sha256((self.run_dir/"world.sdf").read_bytes()).hexdigest()
                if digest!=self.scene["world_sha256"]:
                    raise RuntimeError("The physics world differs from the displayed geometry.")
                self.checked_world=True
            # Windows briefly locks a replaced file when another poller/producer opens it.
            for attempt in range(5):
                try:
                    data=json.loads(file.read_bytes())
                    break
                except PermissionError:
                    if attempt == 4:
                        raise
                    time.sleep(.008)
            if not data.get("poses") and data.get("status") == "error":
                base.update(status="error", run_id=data.get("session_id"),
                            message=data.get("error", "Gazebo stopped before the first observation."))
                return base
            poses=dict(zip(data["links"],data["poses"],strict=True))
            if set(poses)!={item["name"] for item in self.scene["links"]}:
                raise ValueError("Physics and viewport link names differ.")
            base.update(data.get("telemetry",{}))
            base.update(status=data["status"],sim_step_s=data["step_s"],run_id=data["session_id"],seq=data["seq"],time_s=data["time_s"],
                        horizon_s=data["horizon_s"],phase=data["phase"],poses=poses,world_sha256=self.scene["world_sha256"])
            if code is not None and base["status"] not in ("complete","stopped","error"):
                base.update(status="error",message=f"Gazebo exited with code {code}. The last observation is held.")
            if data.get("error"):
                base["message"]=str(data["error"])
            return base

    def control(self, action, payload):
        with self.lock:
            if action=="run":
                self.begin(payload.get("mode",self.mode),mass_g=payload.get("mass_g",2))
            elif action=="stop":
                self.stop_locked()
            elif action in ("pause","resume"):
                observed=self.state()["status"]
                if observed not in ("running","paused"):
                    raise ValueError("Start a physics run first.")
                marker=self.run_dir/"pause"
                if action=="pause":
                    marker.touch()
                else:
                    marker.unlink(missing_ok=True)
            else:
                raise ValueError("Unknown simulation command.")
            return {"accepted":True,"action":action}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_data(self, data, kind="application/json", status=200):
        if not isinstance(data,bytes):
            data=json.dumps(data,allow_nan=False,separators=(",",":")).encode()
        self.send_response(status)
        self.send_header("Content-Type",kind+"; charset=utf-8")
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):
            pass

    def valid_host(self):
        return self.headers.get("Host") in {f"127.0.0.1:{self.server.server_port}",f"localhost:{self.server.server_port}"}

    def do_GET(self):
        if not self.valid_host():
            return self.send_data({"error":"Use the loopback address."},status=403)
        sim=self.server.session
        route=urlsplit(self.path).path
        try:
            prefix = "/api/floor-" if sim.floor else "/api/"
            if route==prefix+"state":
                return self.send_data(sim.state())
            if route==prefix+"scene":
                return self.send_data({**sim.scene,"token":sim.token})
            if sim.floor and route=="/api/floor-recovery-recordings":
                from operator_ui.export_scout_floor import recovery_catalog
                return self.send_data(recovery_catalog())
            if route=="/world.sdf":
                return self.send_data(sim.sdf,"application/xml")
            file = route[1:]
            if route == "/" or (sim.floor and route == "/floor"):
                file = "scout_floor.html" if sim.floor else "scout_live.html"
            if file in FILES:
                return self.send_data((STATIC/file).read_bytes(),FILES[file])
            return self.send_data({"error":"Not found."},status=404)
        except (OSError, ValueError, RuntimeError) as error:
            return self.send_data({"status":"error","message":str(error)},status=503)

    def do_POST(self):
        sim=self.server.session
        if not self.valid_host() or not secrets.compare_digest(self.headers.get("X-LoadWise-Token",""),sim.token):
            return self.send_data({"error":"Refresh the local page to send a command."},status=403)
        try:
            length=int(self.headers.get("Content-Length","0"))
            if not 0<=length<=512:
                raise ValueError("Invalid command length.")
            payload=json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(payload,dict):
                raise ValueError("Expected a JSON object.")
            route=urlsplit(self.path).path
            prefix = "/api/floor-" if sim.floor else "/api/"
            if not route.startswith(prefix):
                return self.send_data({"error":"Not found."},status=404)
            return self.send_data(sim.control(route[len(prefix):],payload))
        except (ValueError, OSError, RuntimeError) as error:
            return self.send_data({"error":str(error)},status=409)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--world",choices=("factory","workbench"),default="workbench")
    p.add_argument("--port",type=int,default=0)
    p.add_argument("--open",action="store_true",help="Open the live viewport in your browser")
    p.add_argument("--pixi",type=Path)
    p.add_argument("--pixi-manifest",type=Path)
    p.add_argument("--output",type=Path,default=ROOT/"build/scout-live")
    p.add_argument("--address-file",type=Path,help="Write the chosen loopback URL for a launcher")
    args=p.parse_args()
    runtime=find_runtime(args.pixi,args.pixi_manifest)
    if not runtime:
        p.error("Install the locked Gazebo Harmonic environment in docs/SETUP.md.")
    session=LiveSession(runtime,args.output.resolve(),args.world)
    with ThreadingHTTPServer(("127.0.0.1",args.port),Handler) as server:
        server.session=session
        session.begin(session.mode,paused=True)
        origin=f"http://127.0.0.1:{server.server_port}"
        if args.address_file:
            args.address_file.parent.mkdir(parents=True,exist_ok=True)
            args.address_file.write_text(origin,encoding="ascii")
        print(origin,flush=True)
        if args.open:
            webbrowser.open(origin)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            with session.lock:
                session.stop_locked()


if __name__=="__main__":
    main()
