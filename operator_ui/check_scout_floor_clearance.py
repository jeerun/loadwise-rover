"""Compare a recorded Scout's lowest presentation-mesh vertex with its physical floor clearance."""
import argparse
import gzip
import json
import math
from collections import defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge import industrial_linear_hop as hop
from gazebo_bridge.industrial_push_off import ground_gaps, shapes

ART = hop.DEST / "production-mechanism.json.gz"
SOURCE = hop.DEST / "active-1ms"
RECEIPT = hop.DEST / "production-clearance.json"
TOLERANCE_MM = .1


def link_vertices(art):
    points = defaultdict(set)
    for part in art["instances"]:
        matrix = part["matrix"]
        geometry = art["geometry"][part["geometry"]]["positions"]
        for x, y, z in zip(geometry[::3], geometry[1::3], geometry[2::3], strict=True):
            point = tuple(matrix[k]*x + matrix[4+k]*y + matrix[8+k]*z + matrix[12+k] for k in range(3))
            if not all(map(math.isfinite, point)):
                raise ValueError("Non-finite presentation vertex")
            points[part["link"]].add(point)
    return points


def from_pose(points, pose):
    _, _, height, x, y, z, w = pose
    if abs(x*x + y*y + z*z + w*w - 1) > 1e-7:
        raise ValueError("The recorded rotation is not a unit quaternion")
    # Third row of the source xyzw quaternion's rotation matrix.
    a, b, c = 2*(x*z - w*y), 2*(y*z + w*x), 1 - 2*(x*x + y*y)
    return height + min(a*px + b*py + c*pz for px, py, pz in points)


def inspect():
    art = json.loads(gzip.decompress(ART.read_bytes()))
    source = json.loads((SOURCE/"receipt.json").read_bytes())
    if art["model_id"] != source["model"] or art["run_id"] != source["run_id"]:
        raise ValueError("Presentation geometry and recording identity disagree")
    for key, name in (("source_world_sha256","world.sdf"), ("source_poses_sha256","frames.ndjson.gz"),
                      ("source_geometry_sha256","geometry.json"), ("source_receipt_sha256","receipt.json")):
        digest = hop.files.sha(SOURCE/name)
        if art[key] != digest or (name != "receipt.json" and digest != source["recorded_sha256"][name]):
            raise ValueError("Incorrect source file: " + name)
    solids = shapes((SOURCE/"world.sdf").read_bytes())
    local = link_vertices(art)
    rows = []
    for seq, frame in enumerate(hop.files.load_rows(SOURCE/"frames.ndjson.gz"), 1):
        poses = dict(zip(frame["links"], frame["poses"], strict=True))
        if frame["seq"] != seq or frame["session_id"] != art["run_id"] or set(local) != set(poses)-{"floor"}:
            raise ValueError("Pose ordering, run ID or moving links differ")
        lowest = min(from_pose(points, poses[link]) for link, points in local.items())
        collider = min(ground_gaps(poses, solids).values())
        if abs(collider - frame["telemetry"]["minimum_collider_z_m"]) > 1e-8:
            raise ValueError("Collision surfaces disagree with physics telemetry")
        rows.append(dict(seq=seq, time_s=frame["time_s"], lowest_mesh_mm=round(lowest*1000, 7),
                         lowest_collider_mm=round(collider*1000, 7),
                         difference_mm=round(abs(lowest-collider)*1000, 7)))
    if len(rows) != source["poses"] or len(rows) != 150:
        raise ValueError("Expected the complete six-second trajectory at 25 Hz")
    worst = max(rows, key=lambda row: row["difference_mm"])
    if worst["difference_mm"] > TOLERANCE_MM:
        raise ValueError("Presentation geometry exceeds the 0.1 mm floor-gap tolerance")
    photographed = json.loads((hop.DEST/"apex-camera.json").read_bytes())
    photo = rows[photographed["seq"]-1]
    if photographed["run_id"] != art["run_id"] or photographed["time_s"] != photo["time_s"]:
        raise ValueError("The industrial photograph is linked to a different observed state")
    return dict(schema="loadwise-scout-optical-floor-clearance/1", model=art["model_id"], run_id=art["run_id"],
                mode="Recorded Gazebo host reference", mechanism_sha256=hop.files.sha(ART),
                source_world_sha256=art["source_world_sha256"], source_poses_sha256=art["source_poses_sha256"],
                source_receipt_sha256=art["source_receipt_sha256"], pose_count=len(rows),
                sampling="All recorded frames from 0.04 to 6.00 s at 25 Hz; deterministic, no sampling seed.",
                criterion="Per frame, the lowest presentation vertex and lowest physical collision surface must agree within tolerance.",
                scope="Vertical floor clearance only. Internal, lateral and inter-link clearances are outside this check.",
                tolerance_mm=TOLERANCE_MM, instances=len(art["instances"]), moving_links=len(local),
                unique_link_local_vertices=sum(map(len, local.values())), worst_frame=worst, photograph_frame=photo)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true",help="Check the committed evidence summary without writing")
    args=parser.parse_args()
    report=inspect()
    if args.check:
        if json.loads(RECEIPT.read_bytes()) != report:
            raise ValueError("The committed production-clearance summary differs")
    else:
        hop.files.write(RECEIPT, report)
    print(json.dumps(report))
