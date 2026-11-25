"""Locate the printed carton ticket independently in three decoded Shipping F movie frames."""
import argparse
import csv
import gzip
import hashlib
import json
import math
import shutil
import statistics
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OPTICS = ROOT / "results/endurance-review/shipping-pick"
NATIVE = ROOT / "results/endurance-v2/shipping-pick/native"
ART = ROOT / "operator_ui/static/fleet_carton_finish.js"
RECEIPT = OPTICS / "label-track.json"
# The ticket is unrotated in bay 1. Its four edges are specified in atlas pixels.
TICKET = ((236, 61), (476, 61), (476, 195), (236, 195))
SEARCH_RADIUS = 12
MIN_CONTRAST = 10
MAX_EDGE = 3
MAX_CENTER = 3


def require(value, why):
    if not value:
        raise ValueError(why)


def read(path):
    return json.loads(path.read_bytes())


def digest(path, lf=False):
    raw = path.read_bytes()
    return hashlib.sha256(raw.replace(b"\r\n", b"\n") if lf else raw).hexdigest()


def dot(a, b):
    return sum(v * w for v, w in zip(a, b, strict=True))


def unit(a):
    length = math.sqrt(dot(a, a))
    return [v / length for v in a]


def cross(a, b):
    x, y, z = a
    i, j, k = b
    return [y*k-z*j, z*i-x*k, x*j-y*i]


def registered_corners(link, extent, lens, width, height):
    """Pinhole projection in decoded raster pixel-center coordinates."""
    eye = lens["eye_m"]
    forward = unit([a-e for a, e in zip(lens["aim_m"], eye, strict=True)])
    right = unit(cross(forward, [0, 0, 1]))
    up = cross(right, forward)
    focal = width * lens["focal_mm"] / lens["horizontal_aperture_mm"]
    xsize, ysize, zsize = extent
    pos, rot, w = link[:3], link[3:6], link[6]
    corners = []
    for u, v in TICKET:
        # Original print mesh maps tile texels 1..511 and 1..255 to the front face.
        local = [xsize*((u-1)/510-.5), -ysize/2-.002, zsize*(.5-(v-1)/254)]
        t = [2*p for p in cross(rot, local)]
        twist = cross(rot, t)
        delta = [p + q + w*r + s - e for p,q,r,s,e in zip(pos,local,t,twist,eye,strict=True)]
        depth = dot(delta, forward)
        require(depth > 0, "Print face behind the lens")
        corners.append([width/2-.5 + focal*dot(delta,right)/depth,
                        height/2-.5 - focal*dot(delta,up)/depth])
    return corners


def center(points):
    return [sum(v[axis] for v in points)/len(points) for axis in (0, 1)]


def decode(ffmpeg, path, indices, size):
    expression = "+".join(f"eq(n,{i})" for i in indices)
    raw = subprocess.check_output([ffmpeg, "-v","error","-i",str(path),"-an","-sn","-map","0:v:0",
                                   "-vf",f"select='{expression}'","-fps_mode","passthrough",
                                   "-pix_fmt","rgb24","-f","rawvideo","pipe:1"])
    length = size[0] * size[1] * 3
    require(len(raw) == len(indices)*length, "Unexpected number or size of decoded frames")
    return [memoryview(raw)[i*length:(i+1)*length] for i in range(len(indices))]


def green(rgb, width, x, y):
    """Bilinear green-channel sampling is independent of the light's overall colour."""
    u, v = math.floor(x), math.floor(y)
    fx, fy = x-u, y-v
    require(0 <= u < width-1 and 0 <= v < len(rgb)//(3*width)-1, "Print outside visible frame")
    n = (v*width+u)*3+1
    return (1-fy)*((1-fx)*rgb[n]+fx*rgb[n+3]) + fy*((1-fx)*rgb[n+3*width]+fx*rgb[n+3*width+3])


def edge_line(a, b, inside):
    nx, ny = unit([a[1]-b[1], b[0]-a[0]])
    if nx*(inside[0]-a[0])+ny*(inside[1]-a[1]) < 0:
        nx, ny = -nx, -ny
    return [nx, ny, nx*a[0]+ny*a[1]]


def find_edge(rgb, width, a, b, inside):
    nx, ny, intercept = edge_line(a, b, inside)
    # A near-edge median tolerates lettering and small shadows. Search outside
    # the allowed error so a failed registration cannot simply hit the threshold.
    spans = [(a[0]+(b[0]-a[0])*i/50, a[1]+(b[1]-a[1])*i/50) for i in range(5, 46)]

    def contrast(offset, radius):
        return statistics.median(green(rgb,width,x+nx*(offset+radius),y+ny*(offset+radius)) -
                                 green(rgb,width,x+nx*(offset-radius),y+ny*(offset-radius)) for x,y in spans)

    offset = max((i / 4 for i in range(-4*SEARCH_RADIUS,4*SEARCH_RADIUS+1)),
                 key=lambda d: contrast(d, 1))
    return [nx, ny, intercept+offset], offset, contrast(offset, 2.5)


def intersect(first, second):
    a,b,c = first
    d,e,f = second
    det = a*e-b*d
    require(abs(det) > 1e-3, "Degenerate printed face")
    return [(c*e-b*f)/det, (a*f-c*d)/det]


def tracking_inputs():
    camera, trial = read(OPTICS/"camera.json"), read(NATIVE/"trial.json")
    plan = read(NATIVE.parent/"plan.json")
    frames = json.loads(gzip.decompress((NATIVE/"poses.json.gz").read_bytes()))["frames"]
    traces = list(csv.DictReader((NATIVE/"trace.csv").read_text().splitlines()))
    film = camera["film"]
    require(camera["run_id"] == trial["run_id"] and trial["files"]["poses.json.gz"] == digest(NATIVE/"poses.json.gz")
            and trial["files"]["trace.csv"] == digest(NATIVE/"trace.csv") and trial["slot"]==plan["slot"]
            and camera["slot"]==plan["slot"]=="F-N1-L1-B1" and camera["optical_physics_steps"]==0
            and film["sha256"]==digest(OPTICS/film["file"]), "Movie, location or physical record changed")
    stock = read(ROOT/"results/endurance-review/factory-square/shipping-stock-optics/camera.json")
    require(stock["source_sha256_lf"]["operator_ui/static/fleet_carton_finish.js"]==digest(ART, True)
            and stock["stock_export_sha256"]==camera["stock_sha256"], "Unexpected stock artwork")
    source = ART.read_text()
    require(all(s in source for s in ("ink.fillRect(236,61,240,134);", "const front = y0-.002;",
                                     "ink.rotate((item.bay%3-1)*.008);")), "Revise artwork projection")
    keys = [r[0] for r in film["source_samples"]]
    indices = [0, keys.index(camera["still"]["seq"]), len(keys)-1]
    targets = []
    for i in indices:
        seq, time_s, _ = film["source_samples"][i]
        frame, row = frames[seq-1], traces[seq-1]
        require(frame["seq"]==seq==int(row["seq"]) and frame["time_s"]==time_s==float(row["time_s"]),
                "Mixed optical and physical clocks")
        corners = registered_corners(frame["poses"]["selected_carton"][0],plan["carton_size_m"],
                                     camera["lens"],*film["dimensions"])
        targets.append((dict(index=i, seq=seq, time_s=time_s, phase=row["phase"]), corners))
    require([meta["phase"] for meta,_ in targets]==["CHECK","RETRACT","PLACED"], "Unexpected selected phases")
    identity = dict(schema="loadwise-shipping-pick-label/1",run_id=trial["run_id"],slot=plan["slot"],
                    camera_sha256=digest(OPTICS/"camera.json"),film_sha256=film["sha256"],
                    poses_sha256=trial["files"]["poses.json.gz"],trace_sha256=trial["files"]["trace.csv"],
                    artwork_sha256_lf=digest(ART,True),checker_sha256_lf=digest(Path(__file__),True),
                    edge_order=["top","right","bottom","left"],
                    criteria=dict(search_radius_px=SEARCH_RADIUS,minimum_green_contrast=MIN_CONTRAST,
                                  max_edge_error_px=MAX_EDGE,max_center_error_px=MAX_CENTER,
                                  min_displacement_px=30,max_displacement_error_px=6))
    return identity, targets, film


def validate(report, identity, targets):
    require(all(report[k]==v for k,v in identity.items()) and len(report["frames"])==3, "Film identity differs")
    for frame, (meta,corners) in zip(report["frames"],targets,strict=True):
        require(all(frame[k]==v for k,v in meta.items()) and frame["projected_center_px"]==center(corners),
                "Projected print or sample changed")
        offsets, contrasts = frame["edge_offsets_px"], frame["edge_green_contrast"]
        require(len(offsets)==len(contrasts)==4 and min(contrasts)>=MIN_CONTRAST, "Printed paper edge not visible")
        require(frame["max_edge_error_px"]==max(map(abs,offsets))<=MAX_EDGE, "Printed edge displaced")
        lines = [edge_line(corners[i],corners[(i+1)%4],center(corners)) for i in range(4)]
        for line, offset in zip(lines,offsets,strict=True):
            line[2] += offset
        fitted = center([intersect(lines[i-1],lines[i]) for i in range(4)])
        require(fitted==frame["measured_center_px"],"Edge fit no longer gives the saved center")
        error = math.dist(fitted, frame["projected_center_px"])
        require(error==frame["center_error_px"] and error<=MAX_CENTER, "Printed center displaced")
    for prev,cur in zip(report["frames"],report["frames"][1:]):
        measured = [b-a for a,b in zip(prev["measured_center_px"],cur["measured_center_px"])]
        expected = [b-a for a,b in zip(prev["projected_center_px"],cur["projected_center_px"])]
        require(math.hypot(*measured)>30 and math.dist(measured,expected)<=6,
                "Decoded paper label does not follow the physical carton")


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--check",action="store_true",help="verify the saved registration and receipt")
    args.add_argument("--ffmpeg",help="FFmpeg executable for a fresh decode")
    config = args.parse_args()
    identity, targets, film = tracking_inputs()
    if config.check:
        report = read(RECEIPT)
    else:
        executable = config.ffmpeg or shutil.which("ffmpeg")
        require(executable, "Pass --ffmpeg with a working FFmpeg executable")
        images = decode(executable,OPTICS/film["file"],[meta["index"] for meta,_ in targets],film["dimensions"])
        results = []
        for rgb, (meta,corners) in zip(images, targets, strict=True):
            expected = center(corners)
            edges = [find_edge(rgb,film["dimensions"][0],corners[i],corners[(i+1)%4],expected) for i in range(4)]
            measured = center([intersect(edges[i-1][0],edges[i][0]) for i in range(4)])
            offsets = [e[1] for e in edges]
            results.append(dict(**meta,projected_center_px=expected,measured_center_px=measured,
                                edge_offsets_px=offsets,edge_green_contrast=[e[2] for e in edges],
                                max_edge_error_px=max(map(abs, offsets)),center_error_px=math.dist(measured,expected)))
        version = subprocess.check_output([executable,"-version"],text=True).splitlines()[0]
        report = dict(**identity,decoder=version,frames=results)
    for frame in report["frames"]:
        print(f"frame {frame['index']:3} / {frame['phase']}: center {frame['center_error_px']:.3f} px, "
              f"edges {frame['edge_offsets_px']}, minimum contrast {min(frame['edge_green_contrast']):.1f}")
    validate(report,identity,targets)
    if not config.check:
        RECEIPT.write_bytes((json.dumps(report,indent=2,allow_nan=False)+"\n").encode())


if __name__ == "__main__":
    main()
