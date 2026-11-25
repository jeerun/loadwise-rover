"""Bake registered, open-deck double-shear bearings from the independent V2 link frames."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from operator_ui.bake_industrial_scout import matrix, mesh_from_faces, produced_boxes, radial, sha


def tapered_beam(dx,dz,r0,r1,thickness):
    """Octagonal cast member. Circular bosses receive the ends of the casting."""
    length=math.hypot(dx,dz);vx,vz=dx/length,dz/length
    rings=[]
    for t,r,k in ((.045,r0*.88,.86),(.115,r0,1.),(.33,r0*.76,.95),(.72,r1*.76,.91),(.91,r1,1.),(.96,r1*.90,.88)):
        h=thickness*.5*k
        rings.append([(t*dx+u*vz,y,t*dz-u*vx) for u,y in
                     ((-r,-.68*h),(-.83*r,-h),(.83*r,-h),(r,-.68*h),(r,.68*h),(.83*r,h),(-.83*r,h),(-r,.68*h))])
    faces=[list(reversed(rings[0])),rings[-1]]
    for a,b in zip(rings,rings[1:]):
        for i in range(8):faces.append([a[i],a[(i+1)%8],b[(i+1)%8],b[i]])
    return mesh_from_faces(faces)


def bake(folder):
    prior=ROOT/"results/scout-industrial-grip/mechanism.json.gz"
    data=json.loads(gzip.decompress(prior.read_bytes()))
    receipt=json.loads((folder/"receipt.json").read_bytes())
    geometry_file=folder/"geometry.json";source=json.loads(geometry_file.read_bytes())
    assert receipt["model"]=="scout-industrial-shoulder-v2" and receipt["mass_g"]==1000
    assert source["world_sha256"]==sha(folder/"world.sdf")==receipt["recorded_sha256"]["world.sdf"]
    assert sha(geometry_file)==receipt["recorded_sha256"]["geometry.json"]
    assert sha(folder/"frames.ndjson.gz")==receipt["recorded_sha256"]["frames.ndjson.gz"]
    physical={l["name"]:l["visuals"] for l in source["links"]}
    baseline=json.loads((ROOT/"results/scout-industrial-grip/native/motion/geometry.json").read_bytes())
    for link in baseline["links"]:
        if not link["name"].startswith("upper_"):assert link["visuals"]==physical[link["name"]]
    cut_parts={"Upper equipment plenum","Formed shoulder deck","Shoulder cover hardpoint","Foot fastener","Perimeter service joint"}
    data["instances"]=[i for i in data["instances"] if not i["link"].startswith("upper_") and i["part"] not in cut_parts]
    shapes=data["geometry"];materials=data["materials"];pins={}
    def item(link,name,geo,mat,center,scale=(1,1,1),axis="Y"):
        data["instances"].append(dict(link=link,part=name,geometry=geo,material=mat,matrix=matrix(*center,scale,axis)))
    def box(name,center,dims,mat,rounding,corner):
        g="deck_"+"_".join(str(v) for v in (*dims,rounding,corner))
        if g not in shapes:shapes[g]=produced_boxes(*dims,rounding,corner)
        item("body",name,g,mat,center)
    def boss(link,name,c,r,length,mat,hexagon=False):
        item(link,name,"servo_socket" if hexagon else "round_boss",mat,c,(r,length,r))
    def ring(link,name,c,r,rin,length,mat):
        key=f"turned_{r}_{rin}_{length}"
        if key not in shapes:
            h=length/2;lip=min(.0013,h*.45)
            shapes[key]=radial([(-h,rin),(-h,r-lip),(-h+lip,r),(h-lip,r),(h,r-lip),(h,rin),(-h,rin)],80)
        item(link,name,key,mat,c)
    materials["bearing_bronze"]=dict(name="Oiled tin bronze slide bush",color_srgb=[.57,.43,.26],roughness=.34,metalness=.78)
    materials["arm_cast"]=dict(name="Light grey ceramic industrial casting",color_srgb=[.78,.805,.782],roughness=.35,metalness=.31)
    box("Forward controller plenum",(.046,0,.267),(.279,.536,.149),"powder",.007,.026)
    box("Front removable sealed lid",(.046,0,.330),(.279,.525,.040),"service",.005,.019)
    box("Central hinge well",(-.139,0,.261),(.098,.270,.151),"powder",.004,.009)
    box("Rear access cover",(-.138,0,.335),(.100,.267,.030),"service",.003,.008)
    for sign,side in ((1,"l"),(-1,"r")):
        riser="riser_"+side;upper="upper_"+side
        br=physical[riser];up=physical[upper]
        assert [p["type"] for p in br]==["box","cylinder","cylinder"] and len(up)==2
        dx,_,dz=[2*v for v in br[0]["pose"][:3]]
        ux,_,uz=[2*v for v in up[0]["pose"][:3]]
        hubs=br[1:]
        assert all(h["radius"]==.027 and h["length"]==.012 and h["pose"][::2][:2]==[dx,dz] for h in hubs)
        assert up[1]["radius"]==.027 and up[1]["length"]==.052 and up[1]["pose"][:3]==[0.,0.,0.]
        ys=[h["pose"][1] for h in hubs]
        pinmat="deck_pin_"+side
        materials[pinmat]=dict(name="Turned bright axle end face "+side,color_srgb=[.77,.79,.77],roughness=.27,metalness=.84)
        box("Lateral sealed deck return",(-.139,sign*.253,.279),(.099,.032,.142),"service",.003,.006)
        box("Seamed aperture on central edge",(-.143,sign*.139,.341),(.087,.008,.010),"charcoal",.001,.003)
        box("Seamed aperture on outer edge",(-.143,sign*.235,.341),(.088,.007,.010),"charcoal",.001,.003)
        box("Access well forward lip",(-.094,sign*.19,.339),(.012,.105,.013),"charcoal",.002,.004)
        for n,d,thick,r0,r1,mat in ((riser,(dx,dz),.016,.030,.027,"service"),(upper,(ux,uz),.043,.034,.028,"arm_cast")):
            gx="V2cast"+n;shapes[gx]=tapered_beam(*d,r0,r1,thick)
            if n==upper:item(n,"Shortened shoulder casting",gx,mat,(0,0,0))
            else:
                for y in ys:item(n,"Forked yoke cheek",gx,mat,(0,y,0))
            data["joints"][n]=dict(axis=[0,1,0],origin_m=[0,0,0],distal_m=[*d[:1],0,d[1]])
        for y in ys:
            face=math.copysign(1,y)
            ring(riser,"Cast deck-pivot boss",(dx,y,dz),.034,.019,.013,"service")
            ring(riser,"Pressed bronze bushing",(dx,y+face*.0063,dz),.025,.0165,.0028,"bearing_bronze")
            ring(riser,"Outer dust wiper",(dx,y+face*.0075,dz),.021,.0163,.0026,"charcoal")
            ring(riser,"Cheek reinforcing bead",(dx,y-face*.0046,dz),.031,.0260,.0034,"powder")
            ring(riser,"Origin bearing cheek",(0,y,0),.030,.017,.012,"service")
            # The actual pin and its retainers turn with the upper arm. The
            # cheek, bushing and seal remain rigidly attached to the riser.
            boss(upper,"Turned end of through-pin",(0,y+face*.0091,0),.016,.0035,pinmat)
            ring(upper,"Corrosion resistant retainer",(0,y+face*.0110,0),.016,.012,.0022,pinmat)
            for x in (-.0077,.0077):
                boss(upper,"End plate screw",(x,y+face*.0112,0),.00245,.0014,"iron",True)
            ring(upper,"Elbow bearing cap",(ux,face*.022,uz),.025,.014,.005,"iron")
            boss(upper,"Elbow journal end",(ux,face*.025,uz),.014,.002,"silver")
        boss(upper,"Physical bearing sleeve",(0,0,0),.027,.052,"powder")
        boss(upper,"Through-pin",(0,0,0),.0159,.081,"silver")
        ring(upper,"Cast shoulder eye",(0,0,0),.034,.0269,.042,"arm_cast")
        ring(upper,"Distal elbow eye",(ux,0,uz),.030,.016,.045,"arm_cast")
        ring(riser,"Base cross tube",(0,0,0),.031,.017,.064,"powder")
        pins[side]=dict(joint="deck_pivot_"+side,parent=riser,child=upper,parent_pivot_xyz_m=[dx,0,dz],
                        child_pivot_xyz_m=[0,0,0],cheek_centers_y_m=ys,physical_barrel_radius_m=up[1]["radius"])
    used={i["geometry"] for i in data["instances"]};data["geometry"]={key:value for key,value in shapes.items() if key in used}
    assert {i["link"] for i in data["instances"]}==set(physical)-{"floor"}
    data.update(model_id=receipt["model"],run_id=receipt["run_id"],source_geometry_sha256=sha(geometry_file),source_world_sha256=source["world_sha256"],
                source_poses_sha256=sha(folder/"frames.ndjson.gz"),source_receipt_sha256=sha(folder/"receipt.json"),decision_owner=receipt["decision_owner"],
                hand_owner=receipt["hand_owner"],source_mesh_sha256=sha(prior),deck_hinges=pins)
    data["sources_sha256_lf"]["operator_ui/bake_shoulder_scout.py"]=hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    return json.dumps(data,separators=(",",":"),sort_keys=True,allow_nan=False).encode()


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source",type=Path,default=ROOT/"results/scout-shoulder-v2/native/motion")
    ap.add_argument("--out",type=Path,default=ROOT/"results/scout-shoulder-v2/mechanism.json.gz")
    ap.add_argument("--check",action="store_true")
    args=ap.parse_args();output=bake(args.source)
    if args.check:assert gzip.decompress(args.out.read_bytes())==output
    else:args.out.write_bytes(gzip.compress(output,compresslevel=9,mtime=0))
    print(args.out,sha(args.out))
