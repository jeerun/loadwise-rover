"""Rebuild tire/fixture contact witnesses and dispatch acceptance from saved Gazebo records."""
import argparse
import base64
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.check_balance_scout import corner_bounds
from gazebo_bridge.crossing_contacts import decode
from scripts.evidence_compare import check_record
from scripts.recorded_source import source_matches
from scripts.provenance import source_sha256
from sim.scout_floor_course import course_world

BASE = ROOT/"results/scout-floor-course"
DISPATCH = ROOT/"results/balance-scout/dispatch-plan.json"
RUNS = ("flat-2ms", "flat-1ms", "obstacles-2ms", "obstacles-2ms-repeat", "obstacles-1ms")


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def require(condition, text):
    if not condition:
        raise ValueError(text)


def check_geometry(folder, step, obstacles, registered):
    raw = (folder/"world.sdf").read_bytes()
    require(raw == course_world(step, obstacles), "Unexpected world bytes")
    world = ET.fromstring(raw).find("world")
    if not obstacles:
        return
    f = registered["fixtures"]
    cable = world.find("model[@name='floor_cable']/link/collision")
    cyl = cable.find("geometry/cylinder")
    xyzrpy = list(map(float, cable.findtext("pose").split()))
    require(math.isclose(abs(xyzrpy[3]), math.pi/2) and xyzrpy[0] == f["cable"]["x_m"]
            and xyzrpy[1:3] == [0., 0.] and float(cyl.findtext("radius")) == f["cable"]["radius_m"]
            and float(cyl.findtext("length")) == f["cable"]["span_y_m"], "Cable dimensions or axis")
    slope = world.find("model[@name='floor_ramp']/link")
    vertices = f["ramp"]["top_vertices_xz_m"]
    for i, name in enumerate(("up", "down")):
        part = slope.find(f"collision[@name='{name}']")
        x, y, z, roll, pitch, yaw = map(float, part.findtext("pose").split())
        length, width, depth = map(float, part.findtext("geometry/box/size").split())
        require(y == roll == yaw == 0. and width == f["ramp"]["span_y_m"] and
                depth == f["ramp"]["plate_thickness_m"], "Ramp orientation or dimensions")
        for sign, expected in zip((-1, 1), vertices[i:i+2]):
            edge = (x+sign*length*math.cos(pitch)/2+depth*math.sin(pitch)/2,
                    z-sign*length*math.sin(pitch)/2+depth*math.cos(pitch)/2)
            require(math.dist(edge, expected)<1e-12, "Ramp edge height or position mismatch")
    for name in ("floor_cable", "floor_ramp"):
        link = world.find(f"model[@name='{name}']/link")
        require({s.findtext("contact/collision") for s in link.findall("sensor")} ==
                {x.get("name") for x in link.findall("collision")}, "Missing terrain sensor")
        world.remove(world.find(f"model[@name='{name}']"))
    require(ET.tostring(world) == ET.tostring(ET.fromstring(course_world(step, False)).find("world")),
            "A canonical physical model changed")


def crossing(rows, threshold, sign):
    for a, b in zip(rows, rows[1:]):
        if sign*a["x_m"] < sign*threshold <= sign*b["x_m"]:
            f = (threshold-a["x_m"])/(b["x_m"]-a["x_m"])
            return a["time_s"]+f*(b["time_s"]-a["time_s"])
    return None


def contacts(folder, horizon):
    path = folder/"contact-packets.json.gz"
    if not path.exists():
        return None, {}, {}
    data = json.loads(gzip.decompress(path.read_bytes()))
    stats = Counter()
    terrain = defaultdict(list)
    for encoded in data:
        for hit in decode(base64.b64decode(encoded, validate=True)):
            t = hit["sim_s"]
            if hit["points"] <= 0 or not (0 <= t <= horizon+1e-9):
                continue
            a, b = hit["collision1"]["name"], hit["collision2"]["name"]
            if not a.startswith("balance_scout::"):
                a, b = b, a
            if not a.startswith("balance_scout::"):
                continue
            wheel = a in ("balance_scout::left::tire", "balance_scout::right::tire")
            if b.startswith("ground::") and wheel:
                stats["positive_wheel_floor"] += 1
            elif b.startswith(("north_wall::", "south_wall::", "rover::")):
                stats["carrier_or_wall"] += 1
            elif b.startswith(("floor_cable::", "floor_ramp::")):
                if wheel:
                    terrain[(b.split("::")[0], a.split("::")[1], b.split("::")[-1])].append(t)
                else:
                    stats["body_terrain"] += 1
    return len(data), stats, terrain


def evaluate(name, registered):
    folder = BASE/name
    mission = json.loads((folder/"mission.json").read_bytes())
    step, obstacles = mission["step_s"], name.startswith("obstacles")
    for k, value in mission["artifact_sha256"].items():
        require(sha(folder/k) == value, f"Artifact altered: {name}/{k}")
    for k, value in mission["source_sha256_lf"].items():
        require(source_matches(ROOT/k,value), "Producer altered: "+k)
    require(mission["plan_sha256"] == sha(DISPATCH), "Different dispatch law plan")
    check_geometry(folder, step, obstacles, registered)
    spec = json.loads(DISPATCH.read_bytes())
    a, g = spec["acceptance"], spec["geometry"]
    with (folder/"trace.csv").open(encoding="utf-8", newline="") as file:
        rows = [{k: float(v) if k!="phase" else v for k,v in r.items()} for r in csv.DictReader(file)]
    poses = json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()))["frames"]
    require(len(rows) == len(poses) == mission["samples"] == 2600, "Incomplete physical trace")
    margin, deck, phases = [], [], set()
    for index, (r, f) in enumerate(zip(rows, poses)):
        require(abs(r["time_s"]-(index+1)*.01)<1e-8 and r["time_s"]==f["time_s"], "Time axis")
        body, left, right = f["poses"]
        require(abs((left[0]+right[0])/2-r["x_m"])<1e-10, "Wheel X mismatch")
        tilt=math.degrees(math.asin(max(-1.,min(1.,2*(body[6]*body[4]-body[5]*body[3])))))
        require(abs(tilt-r["pitch_deg"])<1e-6, "Quaternion-pitch mismatch")
        lo, hi = corner_bounds(body, [0,0,g["com_above_axle_m"]], g["body_size_m"])
        radius = g["wheel_radius_m"]
        lo = [min(lo[i],left[i]-radius,right[i]-radius) for i in range(3)]
        hi = [max(hi[i],left[i]+radius,right[i]+radius) for i in range(3)]
        mother = [r["mother_"+k] for k in ("x","y","z","qx","qy","qz","qw")]
        low, high = corner_bounds(mother, (0,0,.19), (.64,.40,.14))
        if lo[0]<=high[0] and hi[0]>=low[0] and lo[1]<=high[1] and hi[1]>=low[1]:
            deck.append(low[2]-hi[2])
        if lo[0]<=1.70 and hi[0]>=1.10:
            margin.append(min(.16-hi[1],lo[1]+.16))
            phases.add(r["phase"])
    def window(key):
        begin, end = a[key+"_window_s"]
        return [r for r in rows if begin-1e-9 <= r["time_s"] <= end+1e-9]
    def rms(seq,key):
        return math.sqrt(sum(r[key]**2 for r in seq)/len(seq))
    station, final = window("station"),window("final")
    m = dict(recovery_rms_pitch_deg=rms(window("recovery"),"pitch_deg"),
             max_abs_pitch_deg=max(abs(r["pitch_deg"]) for r in rows),
             max_y_m=max(abs(r["y_m"]) for r in rows),
             station_max_error_m=max(abs(r["x_m"]-spec["trajectory"]["station_x_m"]) for r in station),
             final_max_abs_x_m=max(abs(r["x_m"]) for r in final),
             final_max_abs_speed_mps=max(abs(r["speed_mps"]) for r in final),
             final_rms_pitch_deg=rms(final,"pitch_deg"),terminal_x_m=rows[-1]["x_m"],
             forward_mps=max(r["speed_mps"] for r in rows), reverse_mps=min(r["speed_mps"] for r in rows),
             max_mother_planar_shift_m=max(math.hypot(r["mother_x"]-rows[0]["mother_x"],r["mother_y"]-rows[0]["mother_y"]) for r in rows),
             min_deck_gap_m=min(deck, default=None), min_corridor_margin_m=min(margin,default=None))
    count, stats, hits = contacts(folder, spec["horizon_s"])
    if count is not None:
        require(count == mission["contact_messages"] and sha(BASE/"plan.json") == mission["course_plan_sha256"], "Contact or geometry-plan receipt mismatch")
    checks = {key:m[key]<=a[key] for key in ("recovery_rms_pitch_deg","max_y_m","final_max_abs_x_m",
              "final_max_abs_speed_mps","final_rms_pitch_deg","max_mother_planar_shift_m")}
    checks.update(upright=m["max_abs_pitch_deg"]<a["fall_pitch_deg"], station=m["station_max_error_m"]<=a["station_max_abs_x_error_m"],
                  forward_reverse=min(m["forward_mps"],-m["reverse_mps"])>=a["required_forward_and_reverse_mps"],
                  passage={"outbound","return"}<=phases,
                  side=bool(margin) and min(margin)>=a["min_corridor_margin_m"],deck=bool(deck) and min(deck)>=a["min_deck_gap_m"],
                  wheel_floor=(stats["positive_wheel_floor"]>0 if count is not None else None),
                  carrier_wall=(stats["carrier_or_wall"]==0 if count is not None else None))
    trials = {}
    for leg, sign in (("outbound",1),("return",-1)):
        segment = [r for r in rows if r["phase"]==leg]
        for fixture, bounds in (("floor_cable",(.86,.90)),("floor_ramp",(1.81,2.21))):
            begin, end = (crossing(segment,x,sign) for x in (bounds if sign==1 else reversed(bounds)))
            named = {wheel+"/"+face: sorted(t for t in times if begin is not None and end is not None and begin<=t<=end)
                     for (model,wheel,face),times in hits.items() if model==fixture}
            witnesses = {k:{"positive_records":len(ts),"first_s":min(ts),"last_s":max(ts)} for k,ts in named.items() if ts}
            surfaces = ("jacket",) if fixture == "floor_cable" else ("up", "down")
            full_coverage = all(wheel+"/"+surface in witnesses for wheel in ("left", "right") for surface in surfaces)
            inside = [r for r in segment if begin is not None and end is not None and begin<=r["time_s"]<=end]
            trials[leg+"_"+fixture] = {"enter_s":begin,"exit_s":end,"axle_peak_z_m":max((r["axle_z_m"] for r in inside),default=None),
                                        "peak_abs_pitch_deg":max((abs(r["pitch_deg"]) for r in inside),default=None),
                                        "wheels":witnesses,"both_wheels_on_all_surfaces":full_coverage if obstacles and count is not None else None,
                                        "witnessed_traversal":bool(obstacles and begin is not None and end is not None and end>begin and witnesses) if count is not None else None}
    qualified = all(checks.values()) and (not obstacles or all(v["witnessed_traversal"] for v in trials.values()))
    return {"contact_messages":count,"checks":checks,"measurements":m,"crossings":trials,
            "wheel_floor_positive_records":stats.get("positive_wheel_floor",0) if count is not None else None,
            "body_terrain_positive_records":stats.get("body_terrain",0) if count is not None else None,
            "qualified_round_trip":qualified if count is not None else None}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write",action="store_true")
    args=parser.parse_args()
    plan=json.loads((BASE/"plan.json").read_bytes())
    runs={n:evaluate(n,plan) for n in RUNS}
    compare={}
    acceptance=json.loads(DISPATCH.read_bytes())["acceptance"]
    for kind, primary in (("obstacles","obstacles-2ms-repeat"),("flat","flat-2ms")):
        two,one=(runs[key]["measurements"] for key in (primary,kind+"-1ms"))
        pitch=abs(two["max_abs_pitch_deg"]-one["max_abs_pitch_deg"])
        dock=abs(two["terminal_x_m"]-one["terminal_x_m"])
        compare[kind]={"peak_pitch_difference_deg":pitch,"terminal_x_difference_m":dock,
                       "within_dispatch_step_limits":pitch<=acceptance["finer_step_max_peak_pitch_difference_deg"] and dock<=acceptance["finer_step_max_terminal_x_diff_m"]}
    result={"schema":"loadwise-scout-floor-audit/1","course_plan_sha256":sha(BASE/"plan.json"),"runs":runs,"step_sensitivity":compare}
    path=BASE/"audit.json"
    if args.write:
        path.write_bytes((json.dumps(result,indent=2,allow_nan=False)+"\n").encode())
    else:
        check_record(json.loads(path.read_bytes()),result)
    print({name:r["qualified_round_trip"] for name,r in runs.items()})

