"""Recompute the native replay from the archived 50 Hz Gazebo and QNX streams.

No native guest or simulator runs here. Compare every on-screen load, signed
axle distance, projected center and wire reply with the corresponding tick.
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
from xml.etree import ElementTree

from operator_ui.rack_carrier_edition import FOOTPRINT, footprint_display
from scripts.check_reach_balance_release import PROOF, UNIT, read, require, sha
from scripts.check_reach_cargo import BASE, FILE, wheel_packets
from scripts.check_reach_projection import BANK, DONOR, bodies, get, inward
from scripts.check_reach_rest import NS, ORDER, at_tick
from scripts.check_reach_wheels import ORIGIN

FOLDER = PROOF / "footprint"
VISITS = {
    "desktop": ("chromium", 1440, 900, "direct", ("hold", "side", "low-side", "grant", "missing", "zero")),
    "phone": ("webkit", 390, 844, "direct", ("hold", "plan", "grant")),
    "narrow": ("webkit", 320, 480, "open", ("plan",)),
    "landscape": ("webkit", 844, 390, "open", ("plan",)),
    "retry": ("chromium", 1366, 768, "interrupt", ()),
    "laptop": ("chromium", 1280, 720, "open", ()),
    "tablet": ("webkit", 768, 1024, "open", ()),
    "flat": ("webkit", 568, 320, "open", ()),
    "compact": ("webkit", 320, 568, "open", ()),
}
SPOTS = (75, 76, 315, 485, 685, 686, 687, 730, 810, 884, 885, 886, 887, 888, 889, 890, 910, 961)


def transformed(pose, offset):
    """Rotate inertial offsets using an explicit rotation matrix."""
    x, y, z, w = pose[3:]
    require(abs(x*x+y*y+z*z+w*w-1) < 1e-7, "Non-unit quaternion")
    rows = ((1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)),
            (2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)),
            (2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)))
    return tuple(pose[i] + sum(a*b for a, b in zip(row, offset, strict=True)) for i, row in enumerate(rows))


def geometry(poses, order, links):
    truck = poses["rover"]
    weighted = [(kg, transformed(poses[group][i], offset)) for group, i, kg, offset in links]
    cg = [math.fsum(kg*p[axis] for kg, p in weighted)/100 for axis in range(3)]
    hubs = [truck[order.index("wheel_" + name)][:3] for name in ORDER]
    fl, fr, rl, rr = hubs
    margin = [inward(a, b, cg) for a, b in ((fr, fl), (rr, fr), (fl, rl), (rl, rr))]
    # Unit vectors in the measured front axle frame, facing up the plan.
    theta = math.atan2(fr[1]-fl[1], fr[0]-fl[0])
    c, s = math.cos(theta), math.sin(theta)

    def plan(point):
        x, y = [point[i] - (fl[i] + fr[i])/2 for i in (0, 1)]
        return 120+139*(c*x+s*y), 24+139*(s*x-c*y)

    base = truck[order.index("base")]
    nose = transformed(base, (1., 0., 0.))
    yaw = math.atan2(nose[1]-base[1], nose[0]-base[0])
    return dict(base=base[:2], yaw=yaw, cg=cg, hubs=hubs,
                plan=list(map(plan, [cg, *hubs])), margins=margin)


def expected():
    entry, = [row for row in read(FILE)["runs"] if row["case"] == "native-high"]
    folder = BASE / "native-high"
    trial = json.loads(get(folder / "trial.json", entry["trial_sha256"]))
    run = trial["run_id"]
    require(run == entry["run"] and trial["control_s"] == NS/1e9 and trial["mode"] == "QNX" and
            trial["world_sha256"] == trial["files"]["world.sdf"], "Unexpected QNX trial")
    plan = json.loads(get(BASE/"plan.json", trial["plan_sha256"]))
    donor = read(BANK / DONOR / "trial.json")
    require(donor["run_id"] == plan["donor_run"] == trial["donor_run"] and plan["donor_slot"] == UNIT,
            "Different source carton")

    def checked(name):
        return get(folder/name, trial["files"][name])

    config = json.loads(get(BANK/"plan.json", donor["plan_sha256"]))
    world = ElementTree.fromstring(checked("world.sdf")).find("world")
    track = json.loads(gzip.decompress(checked("poses.json.gz")))
    order = track["link_order"]
    carton = world.find("./model[@name='selected_carton']/link/collision")
    size = list(map(float, carton.findtext("geometry/box/size").split()))
    require(size == [.68, .79, .49] and not any(map(float, carton.findtext("pose").split())),
            "Expected the registered carton envelope in its own frame")
    links = bodies(world, order, trial["mass_readback_kg"], config)
    require(track["run_id"] == run and math.fsum(link[2] for link in links) == 100 and
            [float(n) for n in world.findtext("gravity").split()] == [0, 0, -config["gravity_mps2"]],
            "Unexpected recorded assembly")
    checked("contact-packets.json.gz")
    at = at_tick(wheel_packets(folder)[0])
    commands = json.loads(gzip.decompress(checked("wire.json.gz")))
    trace = list(csv.DictReader(io.StringIO(checked("trace.csv").decode("utf8"))))
    require(UNIT == DONOR and len(commands) == trial["samples"] == len(track["frames"]) == len(trace) and
            round((trial["stop_request_s"]+1.5)*1e9/NS) == 961 and plan["warmup_s"] == 1.5,
            "Different replay interval")
    rows = []
    for seq in range(75, 962):
        i, tick = seq-1, seq*NS
        frame, packet, row = track["frames"][i], commands[i], trace[i]
        wire = packet["command"]
        require(seq == frame["seq"] == packet["seq"] == int(row["seq"]) and
                tick == round(frame["time_s"]*1e9) == round(float(row["time_s"])*1e9) and
                wire.split()[:5] == ["LWLT1", "C", run, str(seq), row["reason"]] and
                float(wire.split()[5]) == float(row["approved_speed_mps"]), "Wrong command or timestamp")
        obs = at.get(tick, {})
        rows.append(dict(seq=seq, wire=wire, mast=float(row["mast_m"]),
                         box=frame["poses"]["selected_carton"][0],
                         speeds=[float(row[k]) for k in ("requested_speed_mps", "approved_speed_mps", "speed_mps")],
                         forces=[obs.get(k) for k in ORDER], **geometry(frame["poses"], order["rover"], links)))
    require(next(r["seq"] for r in rows if " ADMIT " in r["wire"]) == 686 and
            all(n > 0 for n in rows[0]["forces"]) and rows[888-75]["forces"].count(None) == 3 and
            0 in rows[889-75]["forces"], "Expected distinct hold, grant, missing and zero readings")
    return dict(run=run, trial=entry["trial_sha256"], rows=rows, size=size, spots=SPOTS)


def display(rows):
    """Rebuild the digest from raw files, including the order of the wheel and side labels."""
    def force(n):
        if n is None:
            return ["—", True]
        return ["<0.1" if 0 < n < .05 else f"{n:.1f}", False]

    shown = []
    for row in rows:
        n = row["seq"]
        shown.append([n, row["wire"], f"{n/50:.2f} s", f"{row['mast']:.3f} m",
                      [f"{s:.2f} m/s" for s in row["speeds"]], f"{row['cg'][2]:.3f} m",
                      [str(round(1000*d)) + " mm" for d in row["margins"]],
                      list(map(force, row["forces"]))])
    return hashlib.sha256(json.dumps(shown, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def verify(stage=None):
    visits = read(PROOF/"axles/manifest-check.json")
    manifest = visits["served_manifest_sha256"]
    require(visits["status"] == "PASS" and visits["staged_manifest_sha256"] == manifest and
            not visits["mismatches"] and visits["files"] == 403, "No matching manifest")
    source = expected()
    module = footprint_display()
    asset = dict(bytes=len(module), sha256=hashlib.sha256(module).hexdigest())
    require(0 < asset["bytes"] < 65536, "Oversize footprint")
    if stage:
        require(sha(stage/"manifest.json") == manifest and (stage/FOOTPRINT).read_bytes() == module and
                read(stage/"manifest.json")["files"][FOOTPRINT] == asset, "Different module or stage")
    for name, (engine, width, height, mode, images) in VISITS.items():
        note = read(FOLDER/name/"check.json")
        url = ORIGIN + "?relay=" + UNIT + "&view=" + ("compare" if mode == "open" else "qnx")
        require(note["schema"] == "reach-footprint/1" and note["root"] == ORIGIN and note["url"] == url and
                note["version"] and (note["engine"], note["width"], note["height"], note["mode"]) ==
                (engine, width, height, mode) and not note["errors"] and note["returned"] and
                note["run"] == source["run"] and note["trial"] == source["trial"], "Different browser or source")
        require(note["asset"] == asset and note["manifest"] == manifest and
                note["requests"] == [ORIGIN+FOOTPRINT]*(2 if mode == "interrupt" else 1),
                "Asset, retry or manifest mismatch")
        rows = source["rows"] if mode == "direct" else [source["rows"][n-75] for n in SPOTS]
        require(note["display"] == display(rows), "Displayed command, clock, geometry or loads changed")
        missing = sum(row["forces"].count(None) for row in rows)
        zeros = sum(row["forces"].count(0) for row in rows)
        require(note["instants"] == len(rows) and note["missing"] == missing and note["zeros"] == zeros and
                note["measured"] == len(rows)*4-missing and 0 <= note["max_error_px"] < .001 and
                note["angles"] == 3 and note["tracked"] == [75, 686, 820, 888, 961] and
                note["grant"] == 686 and note["lowered_mm"] == 523 and
                note["plan_scroll"] == 0, "Mismatched projection, readings or controls")
        for label in images:
            require(sha(FOLDER/name/(label+".jpg")) == note["images"][label], "Changed floor screenshot")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path)
    parser.add_argument("--expected", action="store_true")
    args = parser.parse_args()
    if args.expected:
        print(json.dumps(expected(), separators=(",", ":"), allow_nan=False))
    else:
        verify(args.stage)
        print(f"PASS {len(VISITS)} visits, 3 camera angles, all 887 QNX instants in both engines")
