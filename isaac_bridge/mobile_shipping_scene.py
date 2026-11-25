"""Fit the original lift truck and one surveyed carton to their recorded Gazebo links."""
import base64
import io
from xml.etree import ElementTree as ET

from isaac_bridge.capture_shipping_stock import add_prints, check_slots, timber_finish, rack_finish
from isaac_bridge.capture_square_factory import decode, lighting, registration, require, survey_finishes, workshop_materials
from isaac_bridge.shipping_pick_optics import box_parts


def fit_carton(scene, stock, address, np, intact=False):
    """Bind one carton's original artwork to its measured pose. Keep the rack in pallet trials."""
    from PIL import Image
    check_slots(stock["slots"])
    which=next(i for i,s in enumerate(stock["slots"]) if s["id"]==address)
    slot=stock["slots"][which]
    bay=which%5
    require(slot["bottom_m"]<.4 and (intact or bay in (0,4)), "Unknown shelf installation")
    xyz=np.asarray(slot["center_xyz_m"])
    adjacent=stock["slots"][which+(1 if bay==0 else -1)]["center_xyz_m"][0]
    cut=(xyz[0]+adjacent)/2
    bound=[]
    trimmed=[]
    for obj in scene["instances"]:
        _,_,mi,xf=obj
        mat=scene["materials"][mi]["name"]
        pos=np.asarray(xf[12:15])
        for part in slot["parts"]:
            if mat=="Shipping / "+part["material"] and np.max(np.abs(pos-part["center_xyz_m"]))<1e-5:
                obj[0]="selected_carton/parcel"
                xf[12:15]=(pos-xyz).tolist()
                bound.append(part["material"])
                break
        else:
            left,right=pos[0]-xf[0]/2,pos[0]+xf[0]/2
            if (not intact and mat in ("Shipping / red","Shipping / timber") and 0<pos[2]<.34 and
                    6.7<pos[1]<7.7 and left<xyz[0]<right and left<cut<right):
                left,right=(cut,right) if bay==0 else (left,cut)
                xf[0],xf[12]=right-left,(right+left)/2
                trimmed.append(mat)
    require(sorted(bound)==["kraft","label","timber"] and sorted(trimmed)==([] if intact else ["Shipping / red","Shipping / timber"]),
            "Visible selected carton or the source support differs from the survey")
    add_prints(scene,stock,np)
    front,top,sides,flange=scene["instances"][-4:]
    for obj,n in ((front,6),(top,6),(sides,12)):
        _,gi,mi,_=obj
        geo=scene["geometry"][gi]
        p=np.asarray(geo["p"]).reshape(-1,3)
        norm=np.asarray(geo["n"]).reshape(-1,3)
        uv=np.asarray(geo["uv"]).reshape(-1,2)
        mask=np.zeros(len(p),dtype=bool)
        mask[which*n:(which+1)*n]=True
        require(np.all(np.abs(p[mask]-xyz)<=np.asarray(slot["size_m"])/2+.003),"Carton print belongs to another location")
        coords=uv[mask].copy()
        if obj is front:
            s=dict(scene["materials"][mi])
            image=Image.open(io.BytesIO(base64.b64decode(s["map"])))
            col,row=which%4,which//4
            require(image.size==(2048,2048),"Unknown stock artwork")
            tile=image.crop((col*512,row*256,(col+1)*512,(row+1)*256))
            out=io.BytesIO()
            tile.save(out,format="PNG")
            s.update(name="Selected carton / "+address,map=base64.b64encode(out.getvalue()).decode("ascii"))
            scene["materials"].append(s)
            mi=len(scene["materials"])-1
            coords[:,0]=4*coords[:,0]-col
            coords[:,1]=1-8*(1-coords[:,1])+row
        scene["geometry"].append(dict(p=(p[mask]-xyz).ravel(),n=norm[mask].ravel(),uv=coords.ravel().tolist(),i=None))
        scene["instances"].append(["selected_carton/parcel",len(scene["geometry"])-1,mi,np.eye(4).ravel().tolist()])
        geo.update(p=p[~mask].ravel(),n=norm[~mask].ravel(),uv=uv[~mask].ravel().tolist())
    if intact:
        return
    strip=scene["geometry"][flange[1]]
    p=np.asarray(strip["p"]).reshape(-1,3)
    uv=np.asarray(strip["uv"]).reshape(-1,2)
    group=6*(which//5)
    face=p[group:group+6]
    lo,hi=min(face[:,0]),max(face[:,0])
    require(lo<cut<hi and face[:,2].max()<.34,"Unexpected rail trim")
    cut_vertices=(face[:,0]<cut) if bay==0 else (face[:,0]>cut)
    u=uv[group:group+6,0]
    u[cut_vertices]=u.min()+(u.max()-u.min())*(cut-lo)/(hi-lo)
    face[cut_vertices,0]=cut
    strip.update(p=p.ravel(),uv=uv.ravel().tolist())


def assemble(stage, cache, hall, stock, address, world_file, order, sample):
    import numpy as np
    from pxr import Gf, UsdGeom
    from isaac_bridge.capture_mobile_battery import world
    from isaac_bridge.finish import material,shell
    from isaac_bridge.mixed_floor_studio import forklift
    intact="pallet" in order
    require(set(order)-{"pallet"}=={"rover","selected_carton"} and order["selected_carton"]==["parcel"],
            "Expected a rolling truck and an independent carton")
    site,_=registration(hall)
    decode(hall,np)
    sdf=ET.parse(world_file).getroot()
    fit_carton(hall,stock,address,np,intact)
    if intact:
        from isaac_bridge.pallet_shipping_scene import position_bench
        position_bench(hall,sdf)
    world(stage,cache,hall,order,sample)
    survey_finishes(stage,cache,hall,np)
    workshop_materials(stage,cache,hall,np)
    timber_finish(stage,cache,hall,np)
    lighting(stage,site)
    rack_finish(stage)
    paths={model:{link:f"/World/Units/{model}/{link}" for link in links} for model,links in order.items()}
    # The atlas supplies a historical pallet too. Only the truck rig belongs to this trial.
    forklift(stage,cache,dict(rover=paths["rover"],pallet={"load":"/World/AtlasDonor/load"}))
    stage.RemovePrim("/World/AtlasDonor")
    if intact:
        from isaac_bridge.pallet_shipping_scene import dress_pallet
        dress_pallet(stage,sdf,paths["pallet"])
    steel=material(stage,"ShelfInsertSteel",(.28,.34,.35),.35,.77)
    enamel=material(stage,"ShelfStandEnamel",(.09,.185,.17),.40,.55)
    for model in (("receiver",) if intact else ("donor","receiver")):
        root="/World/Fixture/"+model
        p=[float(v) for v in sdf.findtext(f"world/model[@name='{model}']/pose").split()]
        require(p[3:]==[0,0,0],"Rotated receiver needs an optical transform")
        UsdGeom.Xform.Define(stage,root).AddTranslateOp().Set(Gf.Vec3d(*p[:3]))
        for name,center,size in box_parts(sdf,model,"shelf"):
            shell(stage,root+"/"+name,center,size,.004,enamel if "post" in name or "foot" in name else steel)
    return {model:{name:UsdGeom.Xformable(stage.GetPrimAtPath(root)).GetOrderedXformOps()[0]
                   for name,root in links.items()} for model,links in paths.items()}
