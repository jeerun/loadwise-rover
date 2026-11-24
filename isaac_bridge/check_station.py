"""Check transfer-tool contact planes and presentation clearance against original Gazebo poses."""
import argparse
from collections import defaultdict
import gzip
import hashlib
from itertools import product
import json
import math
from pathlib import Path
from shutil import copyfile
from isaac_bridge.studio_atlas import ROOT,sha,verify
from operator_ui.export_sim_library import CASES,trial


def corners(b):
    return product(*[(b[i],b[i+3]) for i in range(3)])


def bounds(points):
    cols=tuple(zip(*points))
    return [min(c) for c in cols]+[max(c) for c in cols]


def union(boxes):
    return [min(b[k] for b in boxes) if k<3 else max(b[k] for b in boxes) for k in range(6)]


def matrix(q):
    x,y,z,w=q
    return ((1-2*(y*y+z*z),2*(x*y-w*z),2*(x*z+w*y)),
            (2*(x*y+w*z),1-2*(x*x+z*z),2*(y*z-w*x)),
            (2*(x*z-w*y),2*(y*z+w*x),1-2*(x*x+y*y)))


def local_bounds(box,world_from_mesh,pose):
    rotation=matrix(pose[3:])
    def transform(p):
        # Three stores matrices as column-major arrays.
        d=[sum(world_from_mesh[k*4+i]*p[k] for k in range(3))+world_from_mesh[12+i]-pose[i] for i in range(3)]
        return tuple(sum(rotation[j][i]*d[j] for j in range(3)) for i in range(3))
    return bounds(transform(p) for p in corners(box))


def rotate_bounds(box,pose):
    mid=[(box[k]+box[k+3])*.5 for k in range(3)]
    half=[(box[k+3]-box[k])*.5 for k in range(3)]
    r=matrix(pose[3:])
    xyz=[sum(row[k]*mid[k] for k in range(3))+pose[j] for j,row in enumerate(r)]
    e=[sum(abs(row[k])*half[k] for k in range(3)) for row in r]
    return [p-h for p,h in zip(xyz,e)]+[p+h for p,h in zip(xyz,e)]


def contains(a,b,tol=.000005):
    return all(a[i]-tol<=b[i] and b[i+3]<=a[i+3]+tol for i in range(3))


def gap(a,b):
    return max(max(b[i]-a[i+3],a[i]-b[i+3]) for i in range(3))


def run(frame_path):
    art,_=verify(frame_path)
    folder=ROOT/"results"/art["directory"]
    if (folder/"geometry.json").is_file():
        geometry=json.loads((folder/"geometry.json").read_bytes())
        raw=gzip.decompress((folder/"frames.ndjson.gz").read_bytes()).splitlines()
        frames=[json.loads(row) for row in raw]
    else:
        packed=json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()))
        frames=packed["frames"];link_names=packed.get("links",packed.get("link_order"))
        for frame in frames:
            frame["links"]=link_names
        shapes=trial(CASES[art["caseIndex"]])["shapes"]
        geometry={"links":[{"name":ln,"visuals":[{**s,"pose":s["chain"][-1]} for s in shapes if s["anchor"]==ln]} for ln in link_names]}
    physical=min(frames,key=lambda f:abs(f["time_s"]-art["time"]))
    links=physical["links"];idx={n:i for i,n in enumerate(links)}
    station=[n for n in links if n in ("source","receiver","shelf")]
    if not station:
        raise ValueError("No archived transfer fixture")
    mesh_boxes={}
    for key,g in art["geometry"].items():
        verts=g["position"]
        mesh_boxes[key]=bounds(zip(verts[0::3],verts[1::3],verts[2::3]))
    by_link=defaultdict(list)
    for item in art["instances"]:
        link=item["link"]
        if link not in idx:
            # The industrial environment is fixed world dressing. It does not take a rover pose.
            if link is None:
                continue
            raise ValueError(f"Unknown physical link: {link}")
        by_link[link].append(local_bounds(mesh_boxes[item["geometry"]],item["matrix"],physical["poses"][idx[link]]))
    zones=[];station_receipts={}
    for name in station:
        shapes=next(l["visuals"] for l in geometry["links"] if l["name"]==name)
        original={}
        for s in shapes:
            if s["type"]!="box" or max(abs(v) for v in s["pose"][3:6])>1e-7:
                raise ValueError("New fixture reference requires review")
            xyz=s["pose"][:3];dim=s["size"]
            original[s["name"]]=[xyz[i]-dim[i]/2 for i in range(3)]+[xyz[i]+dim[i]/2 for i in range(3)]
        src=original["support"]
        # The uppermost steel wear insert must have the full original XY footprint and top height.
        contact=[b for b in by_link[name] if all(abs(b[i]-src[i])<.000005 for i in (0,1,3,4,5)) and b[2]>=src[2]-.000005]
        if len(contact)!=1:
            raise ValueError(name+" contact face changed")
        expanded=[b for b in by_link[name] if not any(contains(v,b) for v in original.values())]
        if expanded:
            a=union(expanded)
            if a[1]<.10 or a[2]<-.11751 or a[4]>.252 or a[5]>0:
                raise ValueError(f"{name} dressing extends beyond its pedestal area: {a}")
            parts=[rotate_bounds(b,physical["poses"][idx[name]]) for b in expanded]
            zones.append((name,union(parts),parts))
        elif name!="shelf":
            raise ValueError("Missing modular pedestal")
        station_receipts[name]={"original_support_dimensions_m":[src[k+3]-src[k] for k in range(3)],
                                "support_plane_local_z_m":src[5],"render_meshes":len(by_link[name]),
                                "expanded_local_bounds_m":union(expanded) if expanded else None}
    nearest=(math.inf,None,None,None)
    other={k:union(v) for k,v in by_link.items() if k not in (*station,"floor")}
    comparisons=0
    for f in frames:
        for name in station:
            actual=f["poses"][idx[name]]
            start=frames[0]["poses"][idx[name]]
            distance=math.dist(actual[:3],start[:3])
            station_receipts[name]["max_pose_displacement_m"]=max(distance,station_receipts[name].get("max_pose_displacement_m",0))
            if station_receipts[name]["expanded_local_bounds_m"] and actual!=physical["poses"][idx[name]]:
                raise ValueError(f"Expected a fixed fixture {name}")
        for link,shape in other.items():
            box=rotate_bounds(shape,f["poses"][idx[link]])
            for name,z,parts in zones:
                distance=gap(box,z);comparisons+=1
                if distance<=0:
                    distance=min(gap(box,part) for part in parts)
                    comparisons+=len(parts)
                if distance<nearest[0]:
                    nearest=(distance,name,link,f["time_s"])
                if distance<=0:
                    raise ValueError(f"Expanded station and link bounds overlap: {link} at {f['time_s']} s; {name} {z} vs {box}")
    return {"source":art["directory"],"run":art["run"],"inputs":art["inputs"],"frames":len(frames),
            "source_page_sha256":art["source_page_sha256"],"evaluated_frame_sha256":sha(frame_path),
            "station":station_receipts,"aabb_tests":comparisons,
            "minimum_separating_axis_gap_m":None if not zones else nearest[0],
            "nearest":{"fixture":nearest[1],"other_link":nearest[2],"time_sim_s":nearest[3]} if zones else None}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--frames",type=Path);p.add_argument("--output",type=Path)
    p.add_argument("--compare",type=Path,nargs=2,metavar=("BEFORE","AFTER"),
                   help="Make a same-camera photographic comparison from two completed atlas directories using Pillow.")
    p.add_argument("--out-dir",type=Path)
    p.add_argument("--saved",type=Path,help="Check archived source files and the before/after photographic witness without a GPU.")
    a=p.parse_args()
    if a.compare:
        if not a.out_dir:
            p.error("--compare requires --out-dir")
        for case in (17,26):
            comparison(*a.compare,a.out_dir,case)
        return
    if a.saved:
        validate_saved(a.saved)
        return
    if not a.frames:
        p.error("Supply --frames to check physical clearance.")
    receipt={"schema":"loadwise-studio-transfer-clearance/1","method":"Conservative world-axis gaps at every archived pose; added pedestal region versus all recorded-link presentation bounds except floor and the fixtures themselves.",
             "scope":"Presentation inspection. Intermediate unobserved motion and new physical tests are outside this check.",
             "source_sha256_lf":hashlib.sha256((ROOT/"operator_ui/static/studio_station.js").read_bytes().replace(b"\r\n",b"\n")).hexdigest(),
             "trials":[run(a.frames/f"{i:02}.json") for i in range(23,30)]}
    receipt["passed"]=True
    if a.output:
        a.output.write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
    print("Verified",len(receipt["trials"]),"fixture trials,",sum(t["frames"] for t in receipt["trials"]),"raw poses,",
          sum(t["aabb_tests"] for t in receipt["trials"]),"expanded-envelope comparisons.")


def comparison(before,after,out,case):
    from PIL import Image, ImageDraw, ImageFont
    out.mkdir(parents=True,exist_ok=True)
    images=[];witnesses=[]
    for folder in (before,after):
        receipt=json.loads((folder/"atlas.json").read_bytes())
        shot=next(s for s in receipt["shots"] if s["index"]==case)
        if shot["sha256"]!=sha(folder/shot["file"]) or receipt["mode"]!="RECORDED REPLAY":
            raise ValueError("Invalid photographic source")
        with Image.open(folder/shot["file"]) as im:
            im.load()
            if im.size!=(1920,1080):
                raise ValueError("Unexpected photographic dimensions")
            images.append(im.convert("RGB"))
        witnesses.append(shot)
    old,new=witnesses
    is_station=case==26
    name="station" if is_station else "leveling"
    shared=("run","frame","time_sim_s","physical","inputs")
    optical=("camera","eye_m","target_m","vertical_fov_deg")
    compared=shared+optical if is_station else shared
    if any(old[k]!=new[k] for k in compared) or old["presentation_sha256"]==new["presentation_sha256"]:
        raise ValueError("Comparison requires one physical sample, identical optics and different presentation geometry")
    sheet=Image.new("RGB",(1800,870),"#182327");draw=ImageDraw.Draw(sheet)
    title=ImageFont.load_default(size=27);small=ImageFont.load_default(size=18)
    if is_station:
        crops=[(960,295,1820,800)]*2
        headings=("Original bench fixture","Modular transfer station")
        legends=(("Original post","Original cantilever","Measured support face"),
                 ("Bolted pedestal","Perforated gussets","Original support face"))
    else:
        crops=[(800,505,1380,860),(825,555,1425,930)]
        headings=("Original leveling rig","Recessed two-table rig")
        legends=(("Axle and deck","Road plates","Follow camera"),
                 ("Bearing seats and sliding rods","Supported road tables","Detail camera"))
    for j,(img,heading) in enumerate(zip(images,headings)):
        x=18+900*j
        draw.text((x,12),heading,font=title,fill="#f4f1e6")
        subtitle=("4 g handling  /  6.00 s" if is_station else "Active platforms  /  4.02 s")
        draw.text((x,51),subtitle+"  /  recorded simulation",font=small,fill="#c8d4d1")
        sheet.paste(img.resize((864,486),Image.Resampling.LANCZOS),(x,80))
        zoom=img.crop(crops[j])
        zoom.thumbnail((470,270),Image.Resampling.LANCZOS)
        sheet.paste(zoom,(x,582))
        for line,y in zip(legends[j],(635,678,721)):
            draw.text((x+488,y),line,font=small,fill="#e5e4d8")
    image=out/f"{name}-before-after.jpg";sheet.save(image,quality=92,subsampling=0)
    copyfile(before/old["file"],out/f"{name}-before.jpg")
    data={"schema":f"loadwise-{name}-photo/1","mode":"RECORDED REPLAY","case":case,
          "source":{k:new[k] for k in compared},"crop_xyxy":crops,
          "optics":{"before":{k:old[k] for k in optical},"after":{k:new[k] for k in optical}},
          "before":{"file":f"{name}-before.jpg","sha256":old["sha256"],"source_page_sha256":old["source_page_sha256"]},
          "after":{"file":new["file"],"sha256":new["sha256"],"source_page_sha256":new["source_page_sha256"]},
          "comparison_file":image.name,"comparison_sha256":sha(image)}
    (out/f"{name}-review.json").write_text(json.dumps(data,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")


def validate_saved(folder):
    from isaac_bridge.check_industrial import check, jpeg_size, read_json
    clearance=read_json(folder/"station-clearance.json")
    atlas=read_json(folder/"atlas.json")
    check(clearance["passed"] and len(clearance["trials"])==7,"Missing station gate")
    check(clearance["source_sha256_lf"]==hashlib.sha256(
        (ROOT/"operator_ui/static/studio_station.js").read_bytes().replace(b"\r\n",b"\n")).hexdigest(),"Changed fixture artwork")
    for i,t in enumerate(clearance["trials"],23):
        shot=atlas["shots"][i]
        check((t["source"],t["run"],t["inputs"],t["source_page_sha256"],t["evaluated_frame_sha256"])==
              (shot["directory"],shot["run"],shot["inputs"],shot["source_page_sha256"],shot["evaluated_frame_sha256"]),
              "Clearance check does not use release geometry")
        src=trial(CASES[i])
        check(src["raw_count"]==t["frames"] and src["inputs"]==t["inputs"],"Changed raw station observations")
        if i!=29:
            check(set(t["station"])=={"source","receiver"} and t["minimum_separating_axis_gap_m"]>0 and
                  t["aabb_tests"]>0,"Missing pedestal clearance")
        else:
            check(set(t["station"])=={"shelf"} and t["station"]["shelf"]["expanded_local_bounds_m"] is None,
                  "Unexpected expansion at small recorded shelf")
    for case,name in ((17,"leveling"),(26,"station")):
        photos=read_json(folder/f"{name}-review.json")
        shot=atlas["shots"][case]
        check(photos["case"]==case and all(shot[k]==v for k,v in photos["source"].items()),"Unmatched photographic comparison")
        check(all(shot[k]==v for k,v in photos["optics"]["after"].items()),"Changed capture optics")
        if case==26:
            check(photos["optics"]["before"]==photos["optics"]["after"],"Station comparison must share optics")
        else:
            check(photos["optics"]["before"]["camera"]=="follow" and photos["optics"]["after"]["camera"]=="detail",
                  "Incorrect suspension camera labels")
        for key,fn in (("before",f"{name}-before.jpg"),("after",f"{case:02}.jpg")):
            row=photos[key];buf=(folder/fn).read_bytes()
            check(row["file"]==fn and row["sha256"]==hashlib.sha256(buf).hexdigest() and jpeg_size(buf)==(1920,1080),
                  "Changed comparative photograph")
        check(photos["after"]["sha256"]==shot["sha256"] and photos["before"]["sha256"]!=shot["sha256"] and
              photos["after"]["source_page_sha256"]!=photos["before"]["source_page_sha256"],"Incorrect comparison sources")
        buf=(folder/f"{name}-before-after.jpg").read_bytes()
        check(photos["comparison_file"]==f"{name}-before-after.jpg" and photos["comparison_sha256"]==hashlib.sha256(buf).hexdigest()
              and jpeg_size(buf)==(1800,870),"Changed comparison sheet")
    print("Verified seven station source archives, four photographs and two matched-sample comparison sheets.")


if __name__=="__main__":
    main()
