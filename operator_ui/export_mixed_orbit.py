"""Create the self-contained full-factory dispatch map and independently registered workcell replay."""
import argparse
import base64
import csv
import gzip
import itertools
import hashlib
import json
import math
import re
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from operator_ui.export_endurance import factory_hdr_loader
from operator_ui.dispatch_routes import choices
from operator_ui.workcell_records import workcells
from operator_ui.export_mixed_floor import projectable_shapes, ACTORS
from operator_ui.factory_plan import packing_layout

UI=ROOT/"operator_ui"
TRIAL=ROOT/"results/endurance-v2/mixed-floor"
STUDIO=ROOT/"results/endurance-review/mixed-floor"
OUT=ROOT/"submission/Mixed-Floor-3D.html"


def read(path):
    raw=path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix==".gz" else raw)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def b64(data):
    return base64.b64encode(data).decode("ascii")


def shelf_records():
    shelves={}
    for name in ("low","raised"):
        directory=ROOT/"results/endurance-v2/shelf"/name
        trial=read(directory/"trial.json");permit=read(directory/"receipt.json")
        if not trial["transfer_completed"] or digest((directory/"trace.csv").read_bytes())!=trial["files"]["trace.csv"]:
            raise ValueError("Shelf load transfer lost its source binding")
        with (directory/"trace.csv").open(newline="",encoding="utf-8") as src:
            samples=[[float(r[k]) for k in ("time_s","progress_m","case_z_m","shelf_z_m")]+
                     [r["reason"],r["receiver_contact"]=="True",r["retained"]=="True"] for r in csv.DictReader(src)]
        shelves[name]=dict(height_m=trial["shelf_top_m"],completed_s=trial["first_complete_s"],run=trial["run_id"],
                           case_height_m=float(ET.parse(directory/"world.sdf").findtext(".//model[@name='free_case']/link/collision/geometry/box/size").split()[2]),
                           binary=permit["guest_binary_sha256"],trace_sha256=trial["files"]["trace.csv"],samples=samples)
    return shelves


def catalogue():
    spec=read(UI/"mixed_dispatch.json")
    original=packing_layout(TRIAL.parent/"portal-fleet/layout.json")
    lo,seam,sy,ny=original["original_bounds_xy_m"]
    west,east,_,_=original["bounds_xy_m"]
    ext=spec["extension"]
    ext["bounds"]=[east,east+ext["length_m"],sy,ny]
    clearance=ext["envelopes"]
    ext["clear_service_width_m"]=round(ext["service_gap_m"]+2*clearance["service_side_center_offset_from_gap_m"]-clearance["service_side_size_m"][0],5)
    total=[lo,ext["bounds"][1],sy,ny]
    if west!=seam or ext["length_m"]<=0 or ext["entry_width_m"]<=0:
        raise ValueError("The transfer aisle must connect to the expansion")
    survey=read(ROOT/"results/factory-studio/layout.json.gz")
    anchors=survey["anchors"]
    current=set(survey["cameras"])
    boxes={}
    for name,g in survey["geometry"].items():
        v=g["positions"]
        boxes[name]=[(min(v[i::3]),max(v[i::3])) for i in range(3)]
    furniture=[]
    for instance in survey["instances"]:
        if set(instance["views"])!=current:continue
        mat=instance["matrix"]
        corners=[[sum(mat[4*j+i]*q[j] for j in range(3))+mat[12+i] for i in range(3)]
                 for q in itertools.product(*boxes[instance["geometry"]])]
        x,y,z=map(min,zip(*corners));X,Y,Z=map(max,zip(*corners))
        if Z>.12 and (X-x)*(Y-y)>.1 and (X-x)*(Y-y)<16 and z<2.5:
            furniture.append([round(x,2),round(y,2),round(X-x,2),round(Y-y,2)])
    for fixture in original["fixtures"]:
        x,y=fixture["center_xy_m"];width,depth=fixture["size_xy_m"]
        furniture.append([x-width/2,y-depth/2,width,depth])
    spec["footprints"]=furniture
    points=spec["nodes"]
    for name,(x,y) in points.items():
        if not lo<x<total[1] or not sy<y<ny:
            raise ValueError("Outside map: "+name)
    jobs=spec["stations"]
    for job in jobs.values():
        if job["from"] not in points:
            raise ValueError("Destination missing from aisle graph")
    for role in spec["roles"].values():
        if jobs[role["default"]]["kind"] not in role["station_types"]:
            raise ValueError("Incompatible default assignment")
    # Mark the surveyed parent fixtures independently of proposed approach gates.
    journal=read(TRIAL/"poses.json.gz")
    final=journal["frames"][-1]
    anchors.update(pallet=final["poses"]["pallet"][0][:3], deck=[*points["deck"],.060])
    for target in jobs.values():
        key=target["anchor"]
        target["pin"]=anchors[key] if key in anchors else [*points[key],.03]

    shapes=projectable_shapes(ET.parse(TRIAL/"world.sdf"),journal["link_order"])
    widths={}
    for key,role in spec["roles"].items():
        model=role["model"];frame=journal["frames"][0]["poses"][model]
        lo_y,hi_y=math.inf,-math.inf
        for shape in shapes[key]:
            px,py,pz,qx,qy,qz,qw=frame[shape["link"]]
            for x,y,z in shape["points"]:
                # World Y at the archived parked heading; collision envelope, metres.
                Y=py+2*(qx*qy+qw*qz)*x+(1-2*(qx*qx+qz*qz))*y+2*(qy*qz-qw*qx)*z
                lo_y=min(lo_y,Y);hi_y=max(hi_y,Y)
        widths[key]=round(hi_y-lo_y,4)
    spec["shelves"]=shelf_records()
    spec["routes"]={a:{j:choices(spec,a,j) for j in jobs} for a in spec["roles"]}
    spec.update(bounds=total,area_m2=round((total[1]-lo)*(ny-sy),2),widths=widths,layout_sha256=original["layout_sha256"])
    return spec,journal


def trace(folder, journal, mixed=False):
    with (folder/"trace.csv").open(newline="",encoding="utf-8") as stream:
        rows=list(csv.DictReader(stream))
    spine=[]
    for f,r in zip(journal["frames"],rows,strict=True):
        if int(r["tick"])!=f["tick"] or abs(float(r["time_s"])-f["time_s"])>1e-7:
            raise ValueError("Pose/command frame mismatch")
        reason=r["drive_reason" if mixed else "reason"]
        spine.append([round(float(r["nominal_mps"]),6),round(float(r["approved_mps"]),6),
                      round(float(r["forklift_speed_mps" if mixed else "speed_mps"]),6),reason])
    return spine


def service_run():
    folder=TRIAL.parent/"outbound-service"
    journal,control,trial,report=[read(folder/n) for n in ("poses.json.gz","native.json","trial.json","report.json")]
    if not journal["run_id"]==control["run_id"]==trial["run_id"]==report["run_id"] or trial["wheel_owner"]!="QNX":
        raise ValueError("Unregistered service recording")
    with (folder/"trace.csv").open(newline="",encoding="utf-8") as stream:
        rows={int(r["tick"]):r for r in csv.DictReader(stream)}
    samples=[]
    for f in journal["frames"]:
        r=rows[f["tick"]]
        if abs(float(r["time_s"])-f["time_s"])>1e-8:
            raise ValueError("Wheel command time differs from Scout replay time")
        samples.append([float(r[k]) for k in ("reference_mps","reference_m","progress_m","left_drive","right_drive")])
    return dict(poses=journal,trace=samples,arrived=report["status"]=="PASS",source=folder.relative_to(ROOT).as_posix(),
                sha256=digest((folder/"poses.json.gz").read_bytes()),native_sha256=digest((folder/"native.json").read_bytes()))


def destination_runs():
    base=TRIAL.parent/"outbound-dispatch"
    result={}
    master=read(base/"report.json")
    for station in ("outfeed","shipping"):
        options=[]
        candidates=[*(sorted((base/"attempts").glob(station+"-*"))),base/station]
        for path in candidates:
            journal=read(path/"poses.json.gz");native=read(path/"native.json");trial=read(path/"trial.json")
            if not journal["run_id"]==native["run_id"]==trial["run_id"] or native["guest_identity"]["system"]!="QNX":
                raise ValueError("Arrival has inconsistent guest or run identity")
            if set(journal["vehicles"])!={"transfer","standby_1","standby_2","standby_3"}:
                raise ValueError("Unexpected dispatch cohort")
            for vehicle in journal["vehicles"].values():
                if vehicle["profile"]!="low_centered":raise ValueError("Dispatch requires the matching carrier mesh")
            if path.parent==base and master["runs"][station]["run_id"]!=trial["run_id"]:
                raise ValueError("Unverified destination recording")
            options.append(dict(poses=journal,trace=trace(path,journal),arrived=trial["reached_pose_goal"],
                 source=path.relative_to(ROOT).as_posix(),sha256=digest((path/"poses.json.gz").read_bytes()),
                 native_sha256=digest((path/"native.json").read_bytes())))
        result[station]=options
    result["service"]=[service_run()]
    return result


def build():
    spec,journal=catalogue()
    trial=read(TRIAL/"trial.json")
    geom=(STUDIO/"orbit/scene.json.gz").read_bytes()
    mesh=json.loads(gzip.decompress(geom))
    if mesh["run"]!=trial["run_id"] or mesh["poses_sha256"]!=digest((TRIAL/"poses.json.gz").read_bytes()):
        raise ValueError("Optical geometry belongs to a different physical run")
    for path,expected in mesh["code"].items():
        if digest((ROOT/path).read_bytes().replace(b"\r\n",b"\n"))!=expected:
            raise ValueError("Rebake for changed optical source "+path)
    for path,expected in mesh["factory"]["source_files"].items():
        if digest((ROOT/path).read_bytes())!=expected:
            raise ValueError("Rebake for changed factory survey "+path)
    if read(TRIAL/"report.json")["status"]!="PASS":
        raise ValueError("Unverified physical trial")
    portraits={key:b64((STUDIO/"orbit"/(key+"-selector.jpg")).read_bytes()) for key in spec["roles"]}
    meta=dict(spec=spec,portraits=portraits,dispatch_sha256=digest((UI/"mixed_dispatch.json").read_bytes().replace(b"\r\n",b"\n")),run=trial["run_id"],mesh_sha256=digest(geom),poses_sha256=mesh["poses_sha256"],tick=mesh["tick"],
              trace=trace(TRIAL,journal,mixed=True),geometry_triangles=sum(m["triangles"] for m in mesh["meshes"]))
    vendor=UI/"vendor/three-r160"
    template=(UI/"static/mixed_orbit.html").read_text("utf-8")
    arrivals=gzip.compress(json.dumps(destination_runs(),separators=(",",":"),allow_nan=False).encode(),mtime=0)
    cells=gzip.compress(json.dumps(workcells(),separators=(",",":"),allow_nan=False).encode(),mtime=0)
    replacements=dict(ARRIVALS=b64(arrivals),META=json.dumps(meta,separators=(",",":")),MESH=b64(geom),POSES=b64((TRIAL/"poses.json.gz").read_bytes()),
                      HDR=b64((ROOT/"assets/factory-optics/machine_shop_01_1k.hdr").read_bytes()),
                      THREE=(vendor/"three.min.js").read_text("utf-8"),HDRLOADER=factory_hdr_loader(),
                      HALL=(UI/"static/outbound_hall.js").read_text("utf-8"),APP=(UI/"static/mixed_orbit.js").read_text("utf-8"),
                      CSS=(UI/"static/mixed_orbit.css").read_text("utf-8"))
    replacements.update(CELLS=b64(cells), ARM=(UI/"static/outbound_arm.js").read_text("utf-8"),
                        EQUIPMENT=(UI/"static/outbound_equipment.js").read_text("utf-8"))
    for key,value in replacements.items():
        marker="{{"+key+"}}"
        if template.count(marker)!=1:raise ValueError("Missing template field "+key)
        template=template.replace(marker,value)
    license_text=(vendor/"LICENSE").read_text("utf-8")
    return template.replace("</head>","<!-- Three.js MIT license\n"+license_text+"-->\n</head>").encode("utf-8")


def comparable(page):
    """Compare the exact contents of both generated gzip streams across zlib versions."""
    pattern=rb'(<script id="(?:arrivals|cells)Data" type="application/octet-stream">)([A-Za-z0-9+/=]+)(</script>)'
    def canonical(m):
        payload=gzip.decompress(base64.b64decode(m[2],validate=True))
        return m[1]+digest(payload).encode("ascii")+m[3]
    raw,count=re.subn(pattern,canonical,page)
    if count!=2:raise ValueError("Missing embedded records")
    return raw


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check",action="store_true")
    args=cli.parse_args();raw=build()
    if args.check:
        archived=OUT.read_bytes()
        if comparable(raw)!=comparable(archived):raise SystemExit("Stale offline factory map; rebuild with this exporter")
        raw=archived
    else:OUT.write_bytes(raw)
    print(f"{OUT.name} | {len(raw):,} bytes | {digest(raw)}")
