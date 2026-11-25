"""Link-mounted optical model for the complete, palletized Shipping F installation."""
import base64
import io
from collections import Counter

from isaac_bridge.capture_shipping_stock import add_prints, check_slots, rack_finish, timber_finish
from isaac_bridge.capture_square_factory import decode, lighting, registration, require, survey_finishes, workshop_materials
from isaac_bridge.pallet_shipping_scene import dress_pallet, position_bench
from isaac_bridge.shipping_pick_optics import box_parts


def truck(stage, cache, paths, sdf):
    from pxr import UsdGeom
    from isaac_bridge.finish import material, shell
    from isaac_bridge.mixed_floor_studio import forklift
    cache.mkdir(parents=True, exist_ok=True)
    forklift(stage, cache, {"rover": paths, "pallet": {"load": "/World/DonorOnly/load"}})
    stage.RemovePrim("/World/DonorOnly")
    base = paths["mast_assembly"]
    stage.RemovePrim(base+"/Product")
    cast = base+"/PrecisionMast"
    parts = {name:(center, size) for name,center,size in box_parts(sdf, "rover", "mast_assembly")}
    iron = material(stage,"ReachMastEnamel",(.065,.106,.108),.35,.62)
    steel = material(stage,"ReachMastRace",(.42,.48,.47),.27,.84)
    for i,(name,sign) in enumerate((("mast_right",-1),("mast_left",1))):
        (x,y,z),(w,d,h) = parts[name]
        stage.RemovePrim(cast+f"/Column{i}")
        root = cast+f"/ReachGuide{i}"
        shell(stage,root+"/Web",(x,y+sign*(d/2-.0035),z),(w,.007,h),.0018,iron)
        for j,edge in enumerate((-1,1)):
            shell(stage,root+f"/Flange{j}",(x+edge*(w/2-.0035),y,z),(.007,d,h),.0018,iron)
        shell(stage,root+"/GuideRace",(x+.013,y-sign*.010,z),(.004,.019,h-.028),.001,steel)
        shell(stage,root+"/Heel",(x,y,z-h/2+.024),(w+.018,d+.012,.048),.004,iron)
    stage.RemovePrim(cast+"/MastYoke1")
    shell(stage,cast+"/CrownTie",(x,0,z+h/2-.026),(.039,2*abs(y),.044),.004,iron)
    # The lower cover on the atlas has the same footprint as this ballast. Its black plinth
    # follows the deeper mass body, while the cast service cover remains on the mast link.
    (cx,cy,cz),(w,d,h) = parts["counterweight"]
    shell(stage,cast+"/BallastBed",(cx,cy,cz-h*.28),(w-.006,d-.006,h*.43),.014,iron)
    return paths


def location(sdf, name):
    values = [float(s) for s in sdf.findtext(f"world/model[@name='{name}']/pose").split()]
    require(values[3:]==[0.,0.,0.], "Fixture rotation changed")
    return values[:3]


def inventory(sdf, slots, selected):
    """Read carton bodies and pocket origins directly from this particular SDF."""
    stock = {}
    for bank in ("donor","adjacent_rack"):
        origin = location(sdf,bank)
        parts = {n:(c,d) for n,c,d in box_parts(sdf,bank,"shelf")}
        for n,(c,size) in parts.items():
            if not n.startswith("stock_"):
                continue
            stem=n.removeprefix("stock_")
            center=[a+b for a,b in zip(origin,c)]
            deck=parts["pallet_"+stem+"_deck"][0]
            runner,dims = parts["pallet_"+stem+"_runner_center"]
            pallet=[origin[0]+deck[0],origin[1]+deck[1],origin[2]+runner[2]-dims[2]/2]
            stock[stem.replace("_","-")] = (center,pallet,size)
    stock[selected]=(location(sdf,"selected_carton"),location(sdf,"pallet"),
                     next(iter(box_parts(sdf,"selected_carton","parcel")))[2])
    require(len(stock)==len(slots)==30,"Missing physical pallet or parcel")
    for slot in slots:
        center,pallet,size=stock[slot["id"]]
        require(max(abs(a-b) for a,b in zip(slot["size_m"],size))<1e-5 and
                max(abs(a-b) for a,b in zip(center[:2],pallet[:2]))<1e-5,"Misregistered timber carrier")
    return stock


def bind_cartons(hall, stock, np):
    from PIL import Image
    slots=stock["slots"]
    check_slots(slots)
    by_position={}
    for i,s in enumerate(slots):
        for part in s["parts"]:
            by_position[("Shipping / "+part["material"],tuple(round(v,5) for v in part["center_xyz_m"]))]=i
    matched=Counter()
    for item in hall["instances"]:
        _,_,mi,mat=item
        key=(hall["materials"][mi]["name"],tuple(round(v,5) for v in mat[12:15]))
        i=by_position.get(key)
        if i is not None:
            item[0]=f"sku{i:02d}/box"
            mat[12:15]=(np.asarray(mat[12:15])-slots[i]["center_xyz_m"]).tolist()
            matched[i]+=1
    require(matched=={i:3 for i in range(30)},"Missing carton stock surfaces")
    add_prints(hall,stock,np)
    prints=hall["instances"][-4:-1]
    del hall["instances"][-4:-1]
    for face,(item,n) in enumerate(zip(prints,(6,6,12),strict=True)):
        _,gi,mi,_=item
        geometry=hall["geometry"][gi]
        xyz=np.asarray(geometry["p"]).reshape(30,n,3)
        norms=np.asarray(geometry["n"]).reshape(30,n,3)
        uvs=np.asarray(geometry["uv"]).reshape(30,n,2)
        src=hall["materials"][mi]
        atlas=Image.open(io.BytesIO(base64.b64decode(src["map"]))) if face==0 else None
        for i,slot in enumerate(slots):
            uv=uvs[i].copy()
            material=mi
            if atlas:
                col,row=i%4,i//4
                tile=atlas.crop((col*512,row*256,(col+1)*512,(row+1)*256))
                buf=io.BytesIO()
                tile.save(buf,"PNG")
                material=len(hall["materials"])
                hall["materials"].append(dict(src,name=slot["id"]+" shipping label",
                                              map=base64.b64encode(buf.getvalue()).decode("ascii")))
                uv[:,0]=4*uv[:,0]-col
                uv[:,1]=8*uv[:,1]-7+row
            p=xyz[i]-slot["center_xyz_m"]
            require(np.all(abs(p)<=np.array(slot["size_m"])/2+.003),"Crossed print identities")
            hall["geometry"].append(dict(p=p.ravel(),n=norms[i].ravel(),uv=uv.ravel().tolist(),i=None))
            hall["instances"].append([f"sku{i:02d}/box",len(hall["geometry"])-1,material,np.eye(4).ravel().tolist()])


def assemble(stage,cache,hall,stock,sdf,selected,rover_order=(),rover_pose=()):
    import numpy as np
    from pxr import Gf,UsdGeom
    from isaac_bridge.capture_mobile_battery import world
    from isaac_bridge.finish import material,shell
    site,_=registration(hall)
    decode(hall,np)
    slots=stock["slots"]
    physical=inventory(sdf,slots,selected)
    bind_cartons(hall,stock,np)
    position_bench(hall,sdf)
    target=location(sdf,"f_sort_bed")
    counts=Counter()
    for group,_,mi,m in hall["instances"]:
        if group=="hall" and abs(m[12]-50.74)<=2.301 and abs(m[13]-4.38)<=.531 and 0<m[14]<1.2:
            counts[hall["materials"][mi]["name"]]+=1
            m[12]+=target[0]-50.74
            m[13]+=target[1]-4.38
    require(counts=={"Shipping / steel":33,"Shipping / frame":5,"Shipping / sill":4,"Shipping / enamel":2},
            "Conveyor assembly changed")
    order={}
    poses={}
    adjusted=[]
    for i,s in enumerate(slots):
        key=f"sku{i:02d}"
        box,pallet,size=physical[s["id"]]
        order[key]=["box","pallet"]
        poses[key]=[[*p,0,0,0,1] for p in (box,pallet)]
        adjusted.append(dict(s,center_xyz_m=box,bottom_m=box[2]-size[2]/2,pallet_origin_m=pallet))
    if rover_order:
        order["rover"]=rover_order
        poses["rover"]=rover_pose
    world(stage,cache,hall,order,{"poses":poses})
    survey_finishes(stage,cache,hall,np)
    workshop_materials(stage,cache,hall,np)
    timber_finish(stage,cache,hall,np)
    lighting(stage,site)
    rack_finish(stage)
    prototype="/World/Units/sku00/pallet/Timber"
    UsdGeom.Xform.Define(stage,prototype)
    dress_pallet(stage,sdf,{"load":prototype})
    for i in range(1,30):
        prim=UsdGeom.Xform.Define(stage,f"/World/Units/sku{i:02d}/pallet/Timber").GetPrim()
        prim.GetReferences().AddInternalReference(prototype)
        prim.SetInstanceable(True)
    receiver=None
    if rover_order:
        truck(stage,cache,{n:"/World/Units/rover/"+n for n in rover_order},sdf)
        parent="/World/Receiver"
        receiver=UsdGeom.Xform.Define(stage,parent).AddTranslateOp()
        receiver.Set(Gf.Vec3d(*location(sdf,"receiver")))
        enamel=material(stage,"ReceiverEnamel",(.09,.185,.17),.40,.55)
        steel=material(stage,"ReceiverSkid",(.31,.35,.35),.36,.78)
        for name,center,size in box_parts(sdf,"receiver","shelf"):
            shell(stage,parent+"/"+name,center,size,.004,enamel if "post" in name else steel)
    ops={k:[UsdGeom.Xformable(stage.GetPrimAtPath(f"/World/Units/{k}/{n}")).GetOrderedXformOps()[0]
            for n in names] for k,names in order.items()}
    return adjusted,poses,ops,receiver
