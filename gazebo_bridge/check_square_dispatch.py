"""Reconstruct every recorded square-factory path and hold from the survey and raw guest protocol."""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import gzip
import hashlib
import heapq
import json
import math
from pathlib import Path
import re

from gazebo_bridge.mixed_floor import write
from gazebo_bridge.mixed_floor_world import ROOT, read, sha
from runtime.check_scout_arm import PROOF
from runtime.square_dispatch import OUTPUT, SITE, header
from scripts.provenance import source_sha256


def require(condition, message):
    if not condition:
        raise ValueError(message)


class Survey:
    def __init__(self, site):
        self.stations = {s["id"]: s for s in site["stations"]}
        self.points = {n["id"]: n["xy_m"] for n in site["nodes"]}
        self.edges = {e["id"]: e for e in site["edges"]}
        self.pairs = {frozenset((e["a"], e["b"])): e for e in site["edges"]}
        self.vehicles = site["vehicles"]
        left, right, bottom, top = site["bounds_xy_m"]
        require(math.isclose(right-left, 36) and math.isclose(top-bottom, 36), "Incorrect survey bounds")
        require(all(left <= x <= right and bottom <= y <= top for x, y in self.points.values()),
                "Lane endpoint is outside the survey")
        require(len(self.pairs) == len(self.edges) and
                set(self.vehicles) == {"carrier", "forklift", "scout"}, "Duplicate edge or unknown vehicle")

    def network(self, request, *, allow_narrow=False, allow_gate=False, allow_closures=False):
        graph = defaultdict(list)
        envelope = self.vehicles[request["vehicle"]]
        for e in self.edges.values():
            lateral = (e["width_m"] - envelope["width_m"]) / 2
            if lateral < envelope["margin_m"] - 1e-10 and not allow_narrow:
                continue
            if e.get("gate") and not (request["door_open"] or allow_gate):
                continue
            if e["id"] in request["closed_edges"] and not allow_closures:
                continue
            a, b = e["a"], e["b"]
            length = math.dist(self.points[a], self.points[b])
            graph[a].append((b, length))
            graph[b].append((a, length))
        return graph

    def shortest(self, request, **options):
        graph = self.network(request, **options)
        target = self.stations[request["destination"]]["node"]
        queue = [(0., request["origin"])]
        visited = set()
        while queue:
            distance, node = heapq.heappop(queue)
            if node in visited:
                continue
            if node == target:
                return distance
            visited.add(node)
            for neighbor, length in graph[node]:
                if neighbor not in visited:
                    heapq.heappush(queue, (distance + length, neighbor))
        return math.inf

    def reason(self, request):
        if request["vehicle"] not in self.stations[request["destination"]]["vehicles"]:
            return "INCOMPATIBLE"
        if request["input_age_ms"] > 250:
            return "STALE_INPUT"
        if math.isfinite(self.shortest(request)):
            return "ADMITTED"
        for reason, options in (("INSUFFICIENT_WIDTH", {"allow_narrow": True}),
                                ("DOOR_CLOSED", {"allow_gate": True}),
                                ("AISLE_CLOSED", {"allow_closures": True})):
            if math.isfinite(self.shortest(request, **options)):
                return reason
        return "NO_CLEAR_ROUTE"

    def path(self, request, waypoints):
        station = self.stations[request["destination"]]
        require(len(waypoints) > 1 and waypoints[0] == request["origin"] and
                waypoints[-1] == station["node"] and len(set(waypoints)) == len(waypoints),
                "Disconnected endpoints or a repeated node")
        role = self.vehicles[request["vehicle"]]
        edges, margins = [], []
        graph = self.network(request)
        for a, b in zip(waypoints, waypoints[1:]):
            require(b in dict(graph[a]), f"Disallowed or missing lane {a}/{b}")
            e = self.pairs[frozenset((a, b))]
            edges.append(e["id"])
            margins.append((e["width_m"] - role["width_m"]) / 2)
        length = sum(math.dist(self.points[a], self.points[b]) for a, b in zip(waypoints, waypoints[1:]))
        require(math.isclose(length, self.shortest(request), abs_tol=1e-8), "Admitted path is not shortest")
        return edges, length, min(margins)


def cases(survey, rows, requests, run_id, digest):
    require(len(rows) == len(requests) and len({r["case"] for r in requests}) == len(rows),
            "Unmatched or duplicate cases")
    records = []
    prev_recv = 0
    for seq, (r, row) in enumerate(zip(requests, rows, strict=True), 1):
        origin, destination, vehicle = r["origin"], r["destination"], r["vehicle"]
        require(origin == survey.stations[r["origin_station"]]["node"] and destination in survey.stations and
                vehicle in survey.vehicles and set(r["closed_edges"]) <= survey.edges.keys(), "Unknown input")
        mask = "".join("1" if k in r["closed_edges"] else "0" for k in sorted(survey.edges))
        request = f"LWSQ1 {run_id} {digest} {seq} {vehicle} {origin} {destination} {int(r['door_open'])} {r['input_age_ms']} {mask}"
        require(row["case"] == r["case"] and row["request"] == request, "Request differs from registered inputs")
        reply = row["command"].split()
        require(len(reply) >= 10 and reply[:4] == ["LWSQ1", "C", run_id, str(seq)], "Wrong native session/sequence")
        required = survey.reason(r)
        decision = "ADMIT" if required == "ADMITTED" else "HOLD"
        require(reply[4:6] == [decision, required], "Native decision/reason disagrees with the independent graph")
        length, clearance = map(float, reply[6:8])
        path = reply[9:-1]
        require(len(path) == int(reply[8]) and math.isfinite(length) and math.isfinite(clearance), "Malformed path")
        edges = []
        if decision == "ADMIT":
            edges, measured, minimum = survey.path(r, path)
            require(math.isclose(length, measured, abs_tol=1e-8) and
                    math.isclose(clearance, minimum, abs_tol=1e-8), "Distance or side clearance differs")
        else:
            require(not path and length == 0 and clearance == 0, "Hold contains a route")
        ns = int(reply[-1])
        start, end = row["host_send_ns"], row["host_recv_ns"]
        require(0 < start < end and prev_recv <= start, "Nonmonotonic host clock")
        require(0 <= ns <= end-start, "Guest decision duration is outside host interval")
        prev_recv = end
        records.append(dict(**r, seq=seq, decision=decision, reason=required, waypoints=path, edge_ids=edges,
                            xy_m=[survey.points[k] for k in path], distance_m=length, min_clearance_m=clearance,
                            required_margin_m=survey.vehicles[vehicle]["margin_m"],
                            guest_decision_ns=ns, host_roundtrip_ns=end-start))
    return records


def audit(folder):
    native = read(folder/"native.json")
    site = folder/"site.json"
    digest = sha(site)
    rid = native["run_id"]
    build = native["build"]
    require(re.fullmatch("square-dispatch-[a-f0-9]{16}", rid) and native["mode"] == "QNX", "Incorrect mode or ID")
    require(digest == sha(SITE) == native["site_sha256"] == build["site_sha256"], "Survey hash mismatch")
    require(build["table_sha256"] == hashlib.sha256(header(site)).hexdigest() and build["target"] == "gcc_ntox86_64" and
            build["elf_sha256"] == native["guest_elf_sha256"] and
            re.fullmatch("[a-f0-9]{64}", build["elf_sha256"]), "Compiled register or deployed executable differs")
    ident = native["guest_identity"]
    require(ident == read(PROOF)["guest_identity"] and native["target_proof_sha256"] == sha(PROOF) and
            ident["system"] == "QNX" and ident["release"] == "8.0.0" and ident["processor"] == "x86_64", "Wrong guest")
    require(native["pid"] > 0 and native["channel"] > 0 and
            native["ready"] == f"LWSQ1 READY {rid} {digest} {native['pid']} {native['channel']}" and
            native["wrong_world_exit"] == 6 and native["policy_max_age_ms"] == 250, "Missing native startup proof")
    require(native["files"] == {k: sha(folder/k) for k in ("site.json", "requests.json", "wire.json.gz")},
            "Recorded file hashes differ")
    sources = ["runtime/square_dispatch.cpp", "runtime/square_dispatch.py", "gazebo_bridge/square_dispatch_cases.json"]
    require(native["source_sha256_lf"] == {k: source_sha256(ROOT/k) for k in sources} and
            native["source_sha256_lf"][sources[0]] == build["source_sha256_lf"], "Survey controller source differs")
    bookings = read(folder/"requests.json")
    requests = bookings["cases"]
    plan = read(ROOT/sources[2])
    survey = Survey(read(site))
    expected = {(vehicle, a, b, door) for vehicle in survey.vehicles for a in survey.stations
                for b in survey.stations if a != b for door in (False, True)}
    size = len(expected)
    require(len(requests) == size + len(plan["extra"]) and bookings["input_scope"] == plan["input_scope"] and
            {(r["vehicle"], r["origin_station"], r["destination"], r["door_open"]) for r in requests[:size]} == expected and
            all(not r["closed_edges"] and r["input_age_ms"] == 0 for r in requests[:size]) and
            requests[size:] == [dict(**r, origin=survey.stations[r["origin_station"]]["node"]) for r in plan["extra"]],
            "Incomplete matrix or unregistered scenario")
    rows = json.loads(gzip.decompress((folder/"wire.json.gz").read_bytes()))
    results = cases(survey, rows, requests, rid, digest)
    require(native["end"] == f"LWSQ1 END {rid} {len(results)}" and native["sample_count"] == len(results)
            and native["exit_code"] == 0, "Incomplete guest shutdown")
    for name, allowed in (("duplicate", 1), ("stale-survey", 0)):
        probe = native["rejected_probes"][name]
        first = rows[0]["request"]
        expected = first+"\n"+first if allowed else first.replace(digest, "1"*64)
        require(probe["input"] == expected and probe["exit"] == 3 and
                len(probe["output"]) == 1+allowed and
                probe["output"][0].startswith(f"LWSQ1 READY {rid} {digest} "), "Invalid denial probe")
        if allowed:
            require(probe["output"][1].split()[:-1] == rows[0]["command"].split()[:-1], "Duplicate admitted twice")
    return dict(schema="loadwise-square-dispatch-audit/1", status="PASS", run_id=rid, site_sha256=digest,
                native_sha256=sha(folder/"native.json"), wire_sha256=native["files"]["wire.json.gz"], mode="QNX",
                scope=bookings["input_scope"],
                geometry_scope="Planar centerline distance and straight-aisle side clearance. Swept turns, overhead clearance and vehicle motion require separate physical trials.",
                counts=dict(Counter(r["decision"] for r in results)), cases=results)


def negatives(folder, report):
    survey = Survey(read(folder/"site.json"))
    request = read(folder/"requests.json")["cases"][0]
    first = json.loads(gzip.decompress((folder/"wire.json.gz").read_bytes()))[0]
    reply = first["command"].split()
    edits = {"wrong_run": (2, "invalid"), "wrong_sequence": (3, "2"), "changed_policy": (4, "HOLD"),
             "forged_distance": (6, "0"), "forged_margin": (7, "1.089"), "altered_node": (9, "outbound")}
    for name, (index, bad) in edits.items():
        row = deepcopy(first)
        altered = reply.copy()
        altered[index] = bad
        row["command"] = " ".join(altered)
        try:
            cases(survey, [row], [request], report["run_id"], report["site_sha256"])
        except ValueError:
            continue
        raise ValueError("Accepted controlled corruption: "+name)
    return len(edits)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--write", action="store_true")
    operation.add_argument("--check", action="store_true")
    parser.add_argument("--negative", action="store_true")
    parser.add_argument("--dir", type=Path, default=OUTPUT)
    args = parser.parse_args()
    report = audit(args.dir)
    if args.write:
        write(args.dir/"report.json", report)
    else:
        require(read(args.dir/"report.json") == report, "Published route report differs")
    rejected = negatives(args.dir, report) if args.negative else 0
    print(report["run_id"], report["counts"], "PASS", rejected, "controlled mutations rejected")
