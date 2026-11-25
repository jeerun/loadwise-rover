"""Check each isolated Shipping F camera against its stock, native motion and same-shutter depth."""
import argparse
from array import array
from dataclasses import dataclass
import gzip
import hashlib
from itertools import product
import json
import math
from pathlib import Path
import sys
from uuid import UUID
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"results/endurance-review/pallet-rack"
RAW=ROOT/"results/endurance-v2/shipping-pallet-matrix"
VIEWS=("entry","carry","placed")
DEPTH_TOL_M=.035


def read(p):
    return json.loads(p.read_bytes())


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def need(test,message):
    if not test:raise ValueError(message)


def xyz(n):
    return tuple(float(v) for v in n.findtext("pose","0 0 0 0 0 0").split()[:3])


def stock_layout(slot):
    """Take all neighbours from this archived SDF, independent of the USD appearance builder."""
    directory=RAW/slot
    tr=read(directory/"trial.json")
    need(tr["slot"]==slot and tr["world_sha256"]==sha(directory/"world.sdf") and
         tr["files"]["poses.json.gz"]==sha(directory/"poses.json.gz"),"Invalid physical source "+slot)
    world=ET.parse(directory/"world.sdf").getroot().find("world")
    stocks={}
    for name in ("donor","adjacent_rack"):
        model=world.find(f"model[@name='{name}']")
        link=model.find("link")
        base=[a+b for a,b in zip(xyz(model),xyz(link),strict=True)]
        shapes={c.get("name"):c for c in link.findall("collision")}
        for key,node in shapes.items():
            if not key.startswith("stock_"):continue
            tag=key.removeprefix("stock_")
            deck=shapes["pallet_"+tag+"_deck"]
            runner=shapes["pallet_"+tag+"_runner_center"]
            height=float(runner.findtext("geometry/box/size").split()[2])
            center=tuple(a+b for a,b in zip(base,xyz(node),strict=True))
            pallet=(base[0]+xyz(deck)[0],base[1]+xyz(deck)[1],base[2]+xyz(runner)[2]-height/2)
            size=tuple(map(float,node.findtext("geometry/box/size").split()))
            stocks[tag.replace("_","-")]=(center,pallet,size)
    box=world.find("model[@name='selected_carton']")
    pal=world.find("model[@name='pallet']")
    size=tuple(map(float,box.findtext("link/collision/geometry/box/size").split()))
    stocks[slot]=(xyz(box),xyz(pal),size)
    need(len(stocks)==30,"Physical stock body count")
    receiver=world.find("model[@name='receiver']")
    stream=json.loads(gzip.decompress((directory/"poses.json.gz").read_bytes()))
    need(stream["run_id"]==tr["run_id"],"Foreign pose stream "+slot)
    return tr,stocks,xyz(receiver),stream["frames"]


def stage_check(slot,rec,stocks,receiver_xyz,frames):
    isolation=rec.get("stage_isolation",{})
    need(isolation.get("slots_in_process")==[slot] and isolation.get("slot")==slot and
         isinstance(isolation.get("process_pid"),int) and isolation["process_pid"]>0,
         "An acquisition must render one address per fresh process: "+slot)
    need(isolation["carton_link_count"]==isolation["pallet_link_count"]==30 and
         math.dist(isolation["receiver_world_xyz_m"],receiver_xyz)<.0001,"USD stock or receiver inventory "+slot)
    positions=isolation["stock_positions"]
    need(set(positions)==set(VIEWS),"Missing shutter transform inventory "+slot)
    for view,observed in positions.items():
        n=rec["photos"][view]["seq"]
        frozen=frames[n-1]
        need(frozen["seq"]==n and set(observed)==set(stocks),"Incomplete shutter/address association "+slot)
        for id_,(center,pallet,_) in stocks.items():
            if id_==slot:
                center=frozen["poses"]["selected_carton"][0][:3]
                pallet=frozen["poses"]["pallet"][0][:3]
            actual=observed[id_]
            need(math.dist(actual["carton_world_xyz_m"],center)<.0001 and
                 math.dist(actual["pallet_world_xyz_m"],pallet)<.0001,
                 f"Foreign carton or pallet moved on {slot}/{view}: {id_}")
    need(type(isolation["process_start_utc_ns"]) is int and isolation["process_start_utc_ns"]>0 and
         UUID(isolation["process_instance"]).version==4,"Unidentified isolated stage process")
    return isolation["process_pid"],isolation["process_start_utc_ns"],isolation["process_instance"]


@dataclass
class Lens:
    eye: list
    rows: list
    clip: list
    focal: float
    width: int
    height: int

    def project(self,point):
        v=[sum(p*self.clip[i][j] for i,p in enumerate((*point,1))) for j in (0,1,3)]
        if v[2]<=0:return None
        return ((.5+v[0]/v[2]/2)*self.width,(.5-v[1]/v[2]/2)*self.height)

    def ray(self,x,y):
        h=((x+.5)/self.width-.5)*36/self.focal
        v=(.5-(y+.5)/self.height)*20.25/self.focal
        return tuple(h*self.rows[0][i]+v*self.rows[1][i]-self.rows[2][i] for i in range(3))


def face_depth(lens,ray,lo,hi):
    """Nearest camera-plane depth, excluding a 15 mm margin near carton edges."""
    near,far=-math.inf,math.inf
    face=None
    for i,(a,b,q,eye) in enumerate(zip(lo,hi,ray,lens.eye,strict=True)):
        if abs(q)<1e-10:
            if not a<eye<b:return None
            continue
        a,b=sorted(((a-eye)/q,(b-eye)/q))
        if a>near:near,face=a,i
        far=min(far,b)
    if near<0 or near>=far:return None
    if any(not lo[i]+.015<lens.eye[i]+near*ray[i]<hi[i]-.015 for i in range(3) if i!=face):return None
    return near


def sample_rays(lens,center,size):
    lo=tuple(c-d/2 for c,d in zip(center,size,strict=True))
    hi=tuple(c+d/2 for c,d in zip(center,size,strict=True))
    points=[lens.project(p) for p in product(*zip(lo,hi,strict=True))]
    if not all(points):return
    xs,ys=zip(*points,strict=True)
    # A fixed source-pixel lattice keeps nearest/farthest bays comparable and portable.
    for y in range(max(2,math.floor(min(ys))),min(lens.height-2,math.ceil(max(ys))),5):
        for x in range(max(2,math.floor(min(xs))),min(lens.width-2,math.ceil(max(xs))),5):
            z=face_depth(lens,lens.ray(x,y),lo,hi)
            if z is not None:yield x,y,z


def probe(lens,depth,center,size):
    counts={"rays":0,"face":0,"behind":0,"occluded":0}
    for x,y,z in sample_rays(lens,center,size):
        measured=depth[y*lens.width+x]*.001
        if measured<=0:continue
        counts["rays"]+=1
        if abs(measured-z)<=DEPTH_TOL_M:counts["face"]+=1
        elif measured>z+.10:counts["behind"]+=1
        elif measured<z-DEPTH_TOL_M:counts["occluded"]+=1
    return counts


def raster(file):
    depth=array("H");depth.frombytes(gzip.decompress(file.read_bytes()))
    if sys.byteorder!="little":depth.byteswap()
    return depth


def audit_slot(root,slot,challenge=None):
    tr,stocks,receiver,frames=stock_layout(slot)
    directory=root/"slots"/slot
    rec=read(directory/"camera.json")
    need(rec["slot"]==slot and rec["run_id"]==tr["run_id"] and rec["world_sha256"]==tr["world_sha256"] and
         rec["poses_sha256"]==tr["files"]["poses.json.gz"],"Foreign camera source "+slot)
    if challenge=="foreign_sku":
        neighbor=next(id_ for id_ in stocks if id_!=slot)
        rec["stage_isolation"]["stock_positions"]["entry"][neighbor]["carton_world_xyz_m"][1]-=1.882
    pid,start,instance=stage_check(slot,rec,stocks,receiver,frames)
    optics=rec["lens"]
    eye=optics["camera_matrix_world"][3][:3]
    need(math.dist(eye,rec["eye_m"])<1e-6 and abs(optics["focal_mm"]-rec["focal_mm"])<1e-6,"Misregistered optical pose "+slot)
    positions={}
    for id_,(center,_,size) in stocks.items():
        # Ten real horizontal approaches across the two banks, with three levels per approach.
        lane=id_.replace(id_.split("-")[2]+"-","")
        if "-L1-" in id_:
            positions[lane]=((center[0],tr["registration"]["receiver_xy_m"][1],.336+.110+size[2]/2),size)
    need(len(positions)==10,"Unexpected receiving lanes")
    selected_lane=slot.replace(slot.split("-")[2]+"-","")
    evidence={}
    for view in VIEWS:
        photo=rec["photos"][view];w,h=photo["dimensions"]
        need((w,h)==(1600,900) and photo["file"]==view+".jpg" and sha(directory/photo["file"])==photo["sha256"],
             "Replaced RGB shutter "+slot+"/"+view)
        depthfile=directory/photo["depth_file"]
        need(depthfile.name==view+"-depth.u16.gz" and depthfile.parent==directory and sha(depthfile)==photo["depth_sha256"],
             "Replaced depth shutter "+slot+"/"+view)
        depth=raster(depthfile)
        need(len(depth)==w*h,"Wrong depth raster")
        lens=Lens(eye,optics["camera_matrix_world"],optics["world_to_clip"],rec["focal_mm"],w,h)
        if challenge=="extra_deposit" and view=="entry":
            # Insert only the real, final carton surface at this receiver into the entry sample.
            # The correct carton at the source and all original USD transform readbacks remain present.
            later=raster(directory/rec["photos"]["placed"]["depth_file"])
            for x,y,z in sample_rays(lens,*positions[selected_lane]):
                i=y*w+x
                if abs(later[i]*.001-z)<=DEPTH_TOL_M:depth[i]=later[i]
        parcel=frames[photo["seq"]-1]["poses"]["selected_carton"][0]
        # The free carton is nearly axis-aligned at these shutters; reject a rotated one before projecting its box.
        need(max(abs(x) for x in parcel[3:6])<.002,"Use an oriented ray intersection for this shutter")
        visible=probe(lens,depth,parcel[:3],stocks[slot][2])
        need(visible["face"]>=20 and visible["face"]>=.12*visible["rays"],
             f"Selected carton has insufficient image-space surface evidence at {slot}/{view}: {visible}")
        lanes={}
        for lane,(center,size) in positions.items():
            observed=probe(lens,depth,center,size)
            lanes[lane]=observed
            if lane==selected_lane and view=="placed":
                need(observed["face"]>=30 and observed["face"]>=.25*observed["rays"],
                     f"Receiver does not contain the recorded carton at {slot}: {observed}")
            else:
                need(observed["face"]<14 or observed["face"]<.18*observed["rays"],
                     f"Unexpected deposited carton at {slot}/{view} in lane {lane}: {observed}")
                if lane==selected_lane and view=="entry":
                    need(observed["behind"]>=30 and observed["behind"]>=.20*observed["rays"],
                         f"Entry does not expose empty receiving volume at {slot}: {observed}")
        evidence[view]=dict(seq=photo["seq"],rgb_sha256=photo["sha256"],depth_sha256=photo["depth_sha256"],
                            selected_surface=visible,receiver_lanes=lanes)
    return dict(slot=slot,run_id=tr["run_id"],camera_sha256=sha(directory/"camera.json"),pid=pid,
                process_start_utc_ns=start,process_instance=instance,shutters=evidence)


def report(root):
    slots=read(RAW/"plan.json")["conditions"]
    cases={slot:audit_slot(root,slot) for slot in slots}
    identities={(c["pid"],c["process_start_utc_ns"]) for c in cases.values()}
    need(len(identities)==len({c["process_instance"] for c in cases.values()})==len(cases)==30,
         "Multiple stock addresses were photographed in a shared process")
    rejected=[]
    for challenge,reason in (("foreign_sku","Foreign carton or pallet moved"),("extra_deposit","Unexpected deposited carton")):
        try:audit_slot(root,"F-N1-L1-B3",challenge)
        except ValueError as error:
            need(reason in str(error),"Unrelated negative control failure: "+str(error))
            rejected.append(challenge)
        else:raise ValueError("Failed to reject "+challenge)
    return dict(schema="loadwise-isolated-pallet-shutters/1",addresses=30,shutters=90,
                depth_match_tolerance_m=DEPTH_TOL_M,independent_capture_processes=len(identities),
                rejected_controls=rejected,cases=cases)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=OUT)
    action=parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--slot");action.add_argument("--write",action="store_true");action.add_argument("--check",action="store_true")
    args=parser.parse_args()
    if args.slot:
        print(json.dumps(audit_slot(args.root,args.slot),indent=2))
    else:
        result=report(args.root);out=args.root/"isolation.json"
        if args.write:out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
        else:need(read(out)==result,"Stored independent shutter check differs")
        print("PASS 30 independent stages, 90 matched RGB/depth shutters and 5,400 surveyed stock transforms")
