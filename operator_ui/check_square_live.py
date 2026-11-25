"""Commission and independently verify the optional loopback QNX routing path."""
import argparse
from copy import deepcopy
import hashlib
import http.client
import json
import math
from pathlib import Path
import threading
import time

from gazebo_bridge.check_square_dispatch import Survey, require
from gazebo_bridge.mixed_floor import write
from gazebo_bridge.mixed_floor_world import ROOT, read, sha
from operator_ui.square_live import Controller, server
from runtime.square_dispatch import OUTPUT, SITE
from scripts.provenance import source_sha256

FOLDER = ROOT/"results/endurance-v2/square-dispatch-live"
OUTPUT_FILE = FOLDER/"receipt.json"
HDR = "results/endurance-review/factory-square/drive-plates/square-drive.hdr"
SOURCES = ("operator_ui/square_live.py", "runtime/square_dispatch.cpp")
TRIALS = (
    ("direct", True, [], 0, "ADMITTED"),
    ("alternate", False, [], 0, "ADMITTED"),
    ("isolated", False, ["shipping_east"], 0, "DOOR_CLOSED"),
    ("expired", True, [], 750, "STALE_INPUT"),
)


def request(port, verb, path, body=None, token=None, origin=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    hdr = {"Origin": origin or f"http://127.0.0.1:{port}"}
    if token:
        hdr["X-LoadWise-Session"] = token
    raw = None
    if body is not None:
        raw = json.dumps(body).encode("utf-8")
        hdr["Content-Type"] = "application/json"
    try:
        conn.request(verb, path, body=raw, headers=hdr)
        response = conn.getresponse()
        value = response.read()
        return response.status, json.loads(value) if value else None
    finally:
        conn.close()


def probe_environment(port):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request("GET","/"+HDR)
        response=conn.getresponse()
        raw=response.read()
        return dict(file=HDR,http=response.status,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
    finally:
        conn.close()


def collect(owner, out):
    require(not out.exists(), "A fresh receipt path is required")
    control = Controller()
    with server(control, 0) as http:
        control.connect(owner)
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            port = http.server_port
            code, ready = request(port, "GET", "/api/square/status")
            token = ready.pop("session_token")
            require(code == 200 and ready["ready"], "No actual guest process")
            cases = []
            for label, gate, closed, age, expected in TRIALS:
                body = dict(site_sha256=ready["site_sha256"], vehicle="carrier", origin_station="dispatch",
                            destination="shipping", door_open=gate, closed_edges=closed,
                            observed_at_ms=time.time_ns()//1_000_000-age)
                code, decision = request(port, "POST", "/api/square/route", body, token)
                require(code == 200 and decision["reason"] == expected, f"Unexpected outcome for {label}")
                cases.append(dict(name=label, http=code, submitted=body, result=decision))
            protected = {}
            for label, request_body, csrf, origin in (
                ("foreign_origin", body, token, "https://example.invalid"),
                ("missing_session", body, None, None),
                ("wrong_survey", dict(body, site_sha256="1"*64), token, None),
            ):
                code, data = request(port, "POST", "/api/square/route", request_body, csrf, origin)
                protected[label] = [code, data["reason"]]
            code, data = request(port,"GET","/build/square-dispatch-qnx/build.json")
            protected["private_path"] = [code, data["reason"]]
            media=probe_environment(port)
            require(control.seq == len(cases), "Rejected HTTP request reached native")
            # Terminate only this bridge's authenticated SSH transport. The VM is left running.
            control.proc.terminate()
            control.proc.wait(timeout=4)
            _, disconnected = request(port, "GET", "/api/square/status")
            disconnected.pop("session_token")
            body["observed_at_ms"] = time.time_ns()//1_000_000
            denial, refusal = request(port, "POST", "/api/square/route", body, token)
            record = dict(schema="loadwise-square-live-http/1", transport="IPv4 loopback HTTP to verified QNX over SSH",
                          status=ready, cases=cases, rejected=protected, drive_environment=media,
                          disconnect=dict(status=disconnected, http=denial, response=refusal, sequence=control.seq),
                          sources_sha256_lf={k:source_sha256(ROOT/k) for k in SOURCES})
            verify(record)
            out.parent.mkdir(parents=True, exist_ok=True)
            write(out, record)
        finally:
            http.shutdown()
            thread.join(timeout=3)
            control.close()


def verify(data):
    require(data["schema"]=="loadwise-square-live-http/1" and
            data["sources_sha256_lf"]=={k:source_sha256(ROOT/k) for k in SOURCES}, "Wrong producer")
    require(data.get("drive_environment")==dict(file=HDR,http=200,bytes=(ROOT/HDR).stat().st_size,sha256=sha(ROOT/HDR)),
            "Local driving environment differs from the registered probe")
    frozen = read(OUTPUT/"native.json")
    ready = data["status"]
    rid = ready["run_id"]
    require(rid.startswith("square-live-") and rid != frozen["run_id"] and ready["ready"] and
            ready["guest_identity"] == frozen["guest_identity"] and ready["reason"] == "READY" and
            ready["guest_elf_sha256"] == frozen["guest_elf_sha256"] and ready["site_sha256"] == sha(SITE) and
            ready["mode"]=="LIVE_QNX" and "session_token" not in ready, "Bad source registration")
    survey = Survey(read(SITE))
    require(len(data["cases"]) == len(TRIALS), "Incomplete live request witness")
    for seq, (sample, (name, gate, closed, _, expected)) in enumerate(zip(data["cases"], TRIALS, strict=True), 1):
        r = sample["result"]
        submitted = sample["submitted"]
        require(sample["name"] == name and sample["http"] == 200 and
                r["run_id"] == rid and r["mode"]=="LIVE_QNX" and r["seq"] == seq and
                r["guest_elf_sha256"] == ready["guest_elf_sha256"] and r["site_sha256"] == sha(SITE) and
                r["guest_identity"] == ready["guest_identity"] and r["reason"] == expected, "Wrong live decision")
        require(all(submitted[k] == r[k] for k in ("vehicle","origin_station","destination","door_open","closed_edges","site_sha256"))
                and r["door_open"] is gate and r["closed_edges"]==closed and r["vehicle"]=="carrier"
                and r["origin_station"]=="dispatch" and r["destination"]=="shipping", "Wrong actuator inputs")
        origin = survey.stations["dispatch"]["node"]
        mask = "".join("1" if e in closed else "0" for e in sorted(survey.edges))
        inputs = f"LWSQ1 {rid} {sha(SITE)} {seq} carrier {origin} shipping {int(gate)} {r['input_age_ms']} {mask}"
        require(inputs == r["request"], "Underlying request differs from HTTP input")
        pkt = r["reply"].split()
        tag = "ADMIT" if expected=="ADMITTED" else "HOLD"
        require(pkt[:6] == ["LWSQ1","C",rid,str(seq),tag,expected] and r["decision"] == tag and
                len(pkt[9:-1])==int(pkt[8]) and pkt[9:-1] == r["waypoints"] and int(pkt[-1])==r["guest_decision_ns"]
                and 0 <= r["guest_decision_ns"] <= r["host_roundtrip_ns"], "Underlying reply differs from HTTP output")
        reg = dict(r, origin=origin)
        require(survey.reason(reg)==expected and r["xy_m"]==[survey.points[k] for k in pkt[9:-1]], "Invalid physical registration")
        if tag == "ADMIT":
            edges, length, margin = survey.path(reg, pkt[9:-1])
            require(r["input_age_ms"]+r["host_roundtrip_ns"]/1e6 <= 250, "Grant arrived too late")
        else:
            edges, length, margin = [], 0, 0
            require(not r["waypoints"], "Hold claimed a route")
        require(r["edge_ids"]==edges and math.isclose(length,float(pkt[6]),abs_tol=1e-8)
                and math.isclose(margin,float(pkt[7]),abs_tol=1e-8) and
                r["distance_m"]==float(pkt[6]) and r["min_clearance_m"]==float(pkt[7]), "Wrong measured route")
    denial = data["disconnect"]
    require(denial["status"]==dict(ready, ready=False, reason="QNX_UNAVAILABLE") and denial["http"]==503 and
            denial["response"]=={"ready":False,"reason":"QNX_UNAVAILABLE"} and denial["sequence"]==len(TRIALS),
            "Disconnected endpoint claimed a fresh route")
    require(data["rejected"]==dict(foreign_origin=[403,"SAME_ORIGIN_REQUIRED"],missing_session=[403,"SESSION_REQUIRED"],
                                   wrong_survey=[409,"WRONG_SURVEY"],private_path=[404,"NOT_FOUND"]), "Wrong local boundary")


def negatives(record):
    for key, value in (("distance_m",0.),("seq",8),("input_age_ms",1000),("waypoints",["ship"]),("run_id","archived")):
        changed=deepcopy(record)
        changed["cases"][0]["result"][key]=value
        try:
            verify(changed)
        except ValueError:
            continue
        raise ValueError("Accepted modified "+key)
    return 5


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check",nargs="?",type=Path,const=OUTPUT_FILE,metavar="FILE",
                      help="Verify a saved receipt (defaults to the original presenter session)")
    mode.add_argument("--record",type=Path)
    p.add_argument("--owner-config",type=Path)
    p.add_argument("--negative",action="store_true")
    a=p.parse_args()
    if a.record:
        if not a.owner_config:p.error("Recording requires the private operator configuration")
        collect(a.owner_config,a.record)
    record=read(a.record or a.check)
    verify(record)
    print(record["status"]["run_id"], "4 guest replies; aperture, closure, expiry and real transport loss verified;",
          negatives(record) if a.negative else 0,"mutations rejected")
