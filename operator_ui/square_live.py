"""Local workstation bridge to the registered QNX square-factory route service."""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
import math
import mimetypes
from pathlib import Path
import queue
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from urllib.parse import unquote, urlsplit

from gazebo_bridge.mixed_floor_world import ROOT, read, sha
from runtime.check_scout_arm import PROOF
from runtime.scout_qnx import Session, deploy
from runtime.square_dispatch import OUTPUT, SITE, header
from runtime.takeover_qnx import live_target

FIELDS = {"vehicle", "origin_station", "destination", "door_open", "closed_edges", "observed_at_ms", "site_sha256"}
PUBLIC_MEDIA = {".jpg", ".jpeg", ".png", ".mp4", ".srt", ".webp"}
TOKEN_HEADER = "X-LoadWise-Session"
NATIVE_TIMEOUT_S = 1.
ADMIT_EXPIRY_MS = 250


class Rejected(Exception):
    def __init__(self, status, reason):
        self.status, self.reason = status, reason
        super().__init__(reason)


def guest_program(target, binary, digest):
    """Reuse the exact verified upload if it survived the previous VM session."""
    stamp = binary.parent / "live-program.json"
    if stamp.exists():
        cached = read(stamp)
        remote = str(cached.get("program", ""))
        if cached.get("sha256") == digest and re.fullmatch(r"/tmp/scout-[0-9a-f]{16}/scout_balance", remote):
            with tempfile.TemporaryDirectory(prefix="lw-route-live-") as tmp:
                local = Path(tmp)/"admission"
                result = subprocess.run(["scp", "-q", "-B", *target.options, "-P", target.port,
                                         target.destination + ":" + remote, str(local)],
                                        capture_output=True, timeout=10)
                if result.returncode == 0 and sha(local) == digest:
                    return remote
    remote, observed = deploy(target, binary, digest)
    if observed != digest:
        raise ValueError("Unregistered executable")
    stamp.write_text(json.dumps({"program": remote, "sha256": digest}), encoding="ascii")
    return remote


def local_vm(address):
    guest = ipaddress.IPv4Address(address)
    if guest.is_loopback:
        return True
    if not guest.is_private:
        return False
    vbox = shutil.which("VBoxManage") or Path("C:/Program Files/Oracle/VirtualBox/VBoxManage.exe")
    interfaces = subprocess.run([str(vbox),"list","hostonlyifs"], check=True, capture_output=True,
                                text=True, timeout=5).stdout
    for block in re.split(r"\n\s*\n", interfaces):
        fields = dict(line.split(":",1) for line in block.splitlines() if ":" in line)
        if fields.get("IPAddress") and fields.get("NetworkMask"):
            local = fields["IPAddress"].strip()
            network = ipaddress.IPv4Network((local, fields["NetworkMask"].strip()), strict=False)
            if guest in network and str(guest) != local:
                return True
    return False


class Controller:
    def __init__(self):
        survey = SITE.read_bytes()
        self.digest = hashlib.sha256(survey).hexdigest()
        self.site = json.loads(survey)
        self.stations = {s["id"]: s["node"] for s in self.site["stations"]}
        self.nodes = {n["id"]: n["xy_m"] for n in self.site["nodes"]}
        self.edges = sorted(e["id"] for e in self.site["edges"])
        self.pairs = {frozenset((e["a"], e["b"])): e["id"] for e in self.site["edges"]}
        self.run_id = "square-live-" + secrets.token_hex(8)
        self.token = secrets.token_urlsafe(32)
        self.proc = self.session = None
        self.identity = {}
        self.elf = None
        self.seq = 0
        self.lock = threading.Lock()
        self.reason = "QNX_UNAVAILABLE"

    def connect(self, owner):
        # The HTTP process can only operate the project's configured local VM.
        if not local_vm(read(owner)["guest"]):
            raise ValueError("The configured SSH guest must be on loopback or a local VirtualBox host-only network")
        native = read(OUTPUT/"native.json")
        binary = ROOT/"build/square-dispatch-qnx/admission"
        digest = sha(binary)
        if not (self.digest == native["site_sha256"] == sha(OUTPUT/"site.json") and
                digest == native["guest_elf_sha256"] and
                hashlib.sha256(header(SITE)).hexdigest() == native["build"]["table_sha256"]):
            raise ValueError("The exact surveyed QNX build is required")
        target, _ = live_target(owner, PROOF)
        remote = guest_program(target, binary, digest)
        cmd = target.ssh("exec " + remote + " " + self.run_id + " " + self.digest)
        cmd[1:1] = ["-o", "ServerAliveInterval=1", "-o", "ServerAliveCountMax=2"]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.session = Session(self.proc, None)
        try:
            ready = self.session.receive().split()
            if (len(ready) != 6 or ready[:4] != ["LWSQ1", "READY", self.run_id, self.digest]
                    or int(ready[4]) <= 0 or int(ready[5]) <= 0):
                raise ValueError("Invalid QNX startup")
            self.identity = target.proof["guest_identity"]
            self.elf = digest
            self.reason = "READY"
        except Exception:
            self.close()
            raise

    def close(self):
        self.reason = "QNX_UNAVAILABLE"
        p = self.proc
        if p:
            if p.poll() is None:
                try:
                    p.stdin.close()
                    p.wait(timeout=1)
                except (OSError, subprocess.TimeoutExpired):
                    p.kill()
                    p.wait(timeout=3)
            if not p.stdin.closed:
                p.stdin.close()
            p.stdout.close()
        self.proc = None

    def status(self, include_token=False):
        ready = self.reason == "READY" and self.proc is not None and self.proc.poll() is None
        data = dict(ready=ready, mode="LIVE_QNX", site_sha256=self.digest, run_id=self.run_id,
                    guest_identity=self.identity, guest_elf_sha256=self.elf,
                    reason="READY" if ready else "QNX_UNAVAILABLE")
        if include_token:
            data["session_token"] = self.token
        return data

    def submit(self, body):
        if not isinstance(body, dict) or set(body) != FIELDS:
            raise Rejected(400, "INVALID_FIELDS")
        if body["site_sha256"] != self.digest:
            raise Rejected(409, "WRONG_SURVEY")
        vehicle, start, end = (body[k] for k in ("vehicle", "origin_station", "destination"))
        closed = body["closed_edges"]
        if not (all(isinstance(k, str) for k in (vehicle, start, end)) and vehicle in self.site["vehicles"]
                and start in self.stations and end in self.stations and start != end and
                type(body["door_open"]) is bool and isinstance(closed, list) and len(closed) <= len(self.edges) and
                all(isinstance(k, str) and k in self.edges for k in closed) and len(closed) == len(set(closed))
                and type(body["observed_at_ms"]) is int):
            raise Rejected(400, "INVALID_SELECTION")
        if not self.lock.acquire(blocking=False):
            raise Rejected(409, "REQUEST_IN_FLIGHT")
        try:
            if not self.status()["ready"] or self.seq >= 1000:
                raise Rejected(503, "QNX_UNAVAILABLE" if self.seq < 1000 else "SESSION_LIMIT")
            age = int(time.time()*1000) - body["observed_at_ms"]
            if age < -10 or age > 60000:
                raise Rejected(422, "TIMESTAMP_OUT_OF_RANGE")
            age = max(0, age)
            mask = "".join("1" if k in closed else "0" for k in self.edges)
            self.seq += 1
            request = (f"LWSQ1 {self.run_id} {self.digest} {self.seq} {vehicle} {self.stations[start]} {end} "
                       f"{int(body['door_open'])} {age} {mask}")
            begin = time.monotonic_ns()
            try:
                self.proc.stdin.write((request+"\n").encode("ascii"))
                self.proc.stdin.flush()
                raw = self.session.lines.get(timeout=NATIVE_TIMEOUT_S)
                elapsed = time.monotonic_ns() - begin
                record = self.decode(raw)
            except (OSError, queue.Empty, ValueError, KeyError, TypeError, OverflowError):
                self.close()
                raise Rejected(503, "QNX_UNAVAILABLE") from None
            if record["decision"] == "ADMIT" and age + elapsed/1e6 > ADMIT_EXPIRY_MS:
                raise Rejected(409, "REPLY_EXPIRED")
            return dict(**record, mode="LIVE_QNX", guest_identity=self.identity, run_id=self.run_id,
                        seq=self.seq, site_sha256=self.digest, guest_elf_sha256=self.elf, input_age_ms=age,
                        host_roundtrip_ns=elapsed, request=request, reply=raw, vehicle=vehicle, origin_station=start,
                        destination=end, door_open=body["door_open"], closed_edges=closed)
        finally:
            self.lock.release()

    def decode(self, raw):
        fields = (raw or "").split()
        if len(fields) < 10 or fields[:4] != ["LWSQ1","C",self.run_id,str(self.seq)]:
            raise ValueError("Missing native reply")
        decision, reason = fields[4:6]
        nodes = fields[9:-1]
        distance, clearance = map(float, fields[6:8])
        ns = int(fields[-1])
        if (len(nodes) != int(fields[8]) or not all(math.isfinite(v) and v >= 0 for v in (distance, clearance))
                or ns < 0 or decision not in ("ADMIT", "HOLD")
                or (decision == "ADMIT") != (len(nodes) >= 2 and reason == "ADMITTED")
                or (decision == "HOLD" and (nodes or distance or clearance))):
            raise ValueError("Invalid native reply")
        return dict(decision=decision, reason=reason, waypoints=nodes, xy_m=[self.nodes[k] for k in nodes],
                    edge_ids=[self.pairs[frozenset((a,b))] for a,b in zip(nodes,nodes[1:])],
                    distance_m=distance, min_clearance_m=clearance, guest_decision_ns=ns)


def public_file(url):
    path = unquote(urlsplit(url).path)
    if path == "/":
        photo = ROOT/"submission/Factory-Photographs.html"
        return photo if photo.is_file() else ROOT/"submission/Factory-Square.html"
    pieces = path.lstrip("/").split("/")
    if any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", k) or ".." in k for k in pieces):
        return None
    if len(pieces) == 1 or pieces[0] == "submission" and len(pieces) == 2:
        folder = ROOT/"submission"
        name = pieces[-1]
        if Path(name).suffix.lower() not in PUBLIC_MEDIA | {".html"}:
            return None
        file = folder/name
    elif pieces[:2] == ["results","endurance-review"] and len(pieces) > 3:
        folder = ROOT/"results/endurance-review"
        file = folder.joinpath(*pieces[2:])
        if (file.suffix.lower() not in PUBLIC_MEDIA
                and path != "/results/endurance-review/factory-square/drive-plates/square-drive.hdr"):
            return None
    else:
        return None
    return file if file.resolve().is_relative_to(folder.resolve()) and file.is_file() else None


class Handler(BaseHTTPRequestHandler):
    server_version = "LoadWise"
    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def local(self):
        port = self.server.server_address[1]
        return self.headers.get_all("Host", []) in ([f"127.0.0.1:{port}"], [f"localhost:{port}"])

    def headers_for(self, status, mime, length):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(length))
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","same-origin")
        self.send_header("Cache-Control","no-store")
        self.end_headers()

    def json(self, status, data):
        raw = json.dumps(data, separators=(",",":"), allow_nan=False).encode()
        self.headers_for(status, "application/json", len(raw))
        if self.command != "HEAD":
            self.wfile.write(raw)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self.local():
            return self.json(403, dict(ready=False, reason="LOCAL_HOST_REQUIRED"))
        if self.path == "/api/square/status":
            return self.json(200, self.server.controller.status(include_token=True))
        f = public_file(self.path)
        if f is None:
            return self.json(404, dict(reason="NOT_FOUND"))
        self.headers_for(200, mimetypes.guess_type(f)[0] or "application/octet-stream", f.stat().st_size)
        if self.command != "HEAD":
            with f.open("rb") as stream:
                shutil.copyfileobj(stream, self.wfile)

    def do_POST(self):
        if not self.local() or self.headers.get_all("Origin",[]) != ["http://"+self.headers["Host"]]:
            return self.json(403, dict(ready=False, reason="SAME_ORIGIN_REQUIRED"))
        if self.path != "/api/square/route":
            return self.json(404, dict(reason="NOT_FOUND"))
        token = self.headers.get(TOKEN_HEADER, "")
        if not secrets.compare_digest(token.encode(), self.server.controller.token.encode()):
            return self.json(403, dict(reason="SESSION_REQUIRED"))
        try:
            if self.headers.get_content_type() != "application/json" or self.headers.get("Transfer-Encoding"):
                raise Rejected(415, "JSON_REQUIRED")
            lengths = self.headers.get_all("Content-Length", [])
            if len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,4}", lengths[0]) or not 0 < int(lengths[0]) <= 4096:
                raise Rejected(400, "INVALID_LENGTH")
            body = json.loads(self.rfile.read(int(lengths[0])))
            self.json(200, self.server.controller.submit(body))
        except (ValueError, UnicodeError, RecursionError):
            self.json(400, dict(reason="INVALID_JSON"))
        except Rejected as e:
            self.json(e.status, dict(ready=False, reason=e.reason))


def server(controller, port):
    http = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    http.controller = controller
    return http


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--owner-config", type=Path, required=True)
    cli.add_argument("--port", type=int, default=8765)
    args = cli.parse_args()
    controller = Controller()
    with server(controller, args.port) as http:
        try:
            try:
                controller.connect(args.owner_config)
            except (KeyError, ValueError, OSError, subprocess.SubprocessError, RuntimeError):
                print("QNX unavailable. Check the VM, owner configuration and registered target build.",flush=True)
            print(f"Open http://127.0.0.1:{http.server_port}/Factory-Square.html",flush=True)
            http.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            controller.close()
