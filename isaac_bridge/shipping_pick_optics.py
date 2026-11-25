"""Mount the photographed carton on its recorded Gazebo link inside the original Shipping F hall."""
from xml.etree import ElementTree as ET
import base64
import io

from isaac_bridge.capture_shipping_stock import add_prints, check_slots, rack_finish, timber_finish
from isaac_bridge.capture_square_factory import decode, lighting, registration, require, survey_finishes, workshop_materials


def register_stock(scene, stock, slot_id, np):
    """Replace one bay's flat board and beam section. Keep adjacent stock and the original print atlas."""
    check_slots(stock["slots"])
    slot = stock["slots"][0]
    require(slot["id"] == slot_id == "F-N1-L1-B1", "Unregistered shelf insert")
    origin = np.array(slot["center_xyz_m"])
    # Dividing line between the first and second registered bay.
    boundary = (origin[0] + stock["slots"][1]["center_xyz_m"][0]) / 2
    moved = []
    cuts = []
    for item in scene["instances"]:
        _, _, mat, transform = item
        name = scene["materials"][mat]["name"]
        pos = np.array(transform[12:15])
        for part in slot["parts"]:
            if name == "Shipping / " + part["material"] and np.max(np.abs(pos-part["center_xyz_m"])) < .00001:
                item[0] = "selected_carton/parcel"
                transform[12:15] = (pos-origin).tolist()
                moved.append(part["material"])
                break
        else:
            if (name in ("Shipping / timber", "Shipping / red") and pos[0] > boundary
                    and 0 < pos[2] < .34 and 6.7 < pos[1] < 7.7
                    and pos[0]-transform[0]/2 < origin[0] < pos[0]+transform[0]/2):
                right = pos[0]+transform[0]/2
                transform[0] = right-boundary
                transform[12] = (right+boundary)/2
                cuts.append(name)
    require(sorted(moved) == ["kraft","label","timber"] and sorted(cuts) == ["Shipping / red","Shipping / timber"],
            "Unexpected donor geometry; revise the versioned optical insert")
    add_prints(scene, stock, np)
    for item, n in zip(scene["instances"][-4:-1], (6,6,12), strict=True):
        _, index, mat, _ = item
        geo = scene["geometry"][index]
        p = np.asarray(geo["p"]).reshape(-1,3)
        normals = np.asarray(geo["n"]).reshape(-1,3)
        uv = np.asarray(geo["uv"]).reshape(-1,2)
        require(np.all(np.abs(p[:n]-origin) <= np.array(slot["size_m"])/2+.003),
                "Moving print face no longer matches the selected carton")
        moving_uv = uv[:n].copy()
        if n == 6 and np.allclose(normals[0], [0,-1,0]):
            # Give the foreground carton its own atlas tile so the close camera can
            # resolve the original type and fibre at full resolution.
            from PIL import Image
            surface = dict(scene["materials"][mat])
            atlas = Image.open(io.BytesIO(base64.b64decode(surface["map"])))
            require(atlas.size == (2048,2048), "Stock print atlas changed")
            tile = atlas.crop((0,0,512,256))
            data = io.BytesIO()
            tile.save(data,format="PNG")
            surface.update(name="Shipping F / selected stock print",map=base64.b64encode(data.getvalue()).decode("ascii"))
            scene["materials"].append(surface)
            mat = len(scene["materials"])-1
            moving_uv[:,0] *= 4
            moving_uv[:,1] = 1-(1-moving_uv[:,1])*8
        scene["geometry"].append(dict(p=(p[:n]-origin).ravel(), n=normals[:n].ravel(), uv=moving_uv.ravel().tolist(), i=None))
        scene["instances"].append(["selected_carton/parcel", len(scene["geometry"])-1, mat, np.eye(4).ravel().tolist()])
        geo.update(p=p[n:].ravel(), n=normals[n:].ravel(), uv=uv[n:].ravel().tolist())
    # Trim the original painted fascia and its atlas coordinates at the same physical cut.
    beam = scene["geometry"][scene["instances"][-4][1]]
    p = np.asarray(beam["p"]).reshape(-1,3)
    uv = np.asarray(beam["uv"]).reshape(-1,2)
    x0, x1 = p[:6,0].min(), p[:6,0].max()
    require(x0 < origin[0] < boundary < x1 and p[:6,2].max() < .34, "Unexpected beam UV registration")
    u0, u1 = uv[:6,0].min(), uv[:6,0].max()
    left = np.flatnonzero(p[:6,0] < boundary)
    p[left,0] = boundary
    uv[left,0] = u0+(u1-u0)*(boundary-x0)/(x1-x0)
    beam.update(p=p.ravel(), uv=uv.ravel().tolist())


def box_parts(sdf, name, link_name):
    link = sdf.find(f"world/model[@name='{name}']/link[@name='{link_name}']")
    for col in link.findall("collision"):
        pose = [float(v) for v in col.findtext("pose", "0 0 0 0 0 0").split()]
        require(pose[3:] == [0,0,0], "Rotated collision requires explicit optical registration")
        size = tuple(float(v) for v in col.findtext("geometry/box/size").split())
        yield col.get("name"), tuple(pose[:3]), size


def build(stage, cache, scene, stock, plan, world_path, order, frame):
    import numpy as np
    from pxr import Gf, UsdGeom
    from isaac_bridge.capture_mobile_battery import world
    from isaac_bridge.finish import material, shell
    from isaac_bridge.industrial_vehicle import cylinder
    site, _ = registration(scene)
    decode(scene,np)
    register_stock(scene,stock,plan["slot"],np)
    world(stage,cache,scene,order,frame)
    survey_finishes(stage,cache,scene,np)
    workshop_materials(stage,cache,scene,np)
    timber_finish(stage,cache,scene,np)
    lighting(stage,site)
    rack_finish(stage)
    materials = {
        "graphite": material(stage,"PickGraphite",(.065,.092,.095),.40,.56),
        "steel": material(stage,"PickBrushedSteel",(.32,.37,.40),.28,.78),
        "cast": material(stage,"PickCasting",(.16,.235,.235),.36,.54),
        "orange": material(stage,"PickServiceOrange",(.75,.215,.032),.36,.37),
    }
    sdf = ET.parse(world_path).getroot()
    for model, link in (("donor","shelf"),("receiver","shelf"),("station","travel"),("station","fork")):
        if model == "station":
            root = f"/World/Units/{model}/{link}"
        else:
            root = "/World/PickStation/"+model
            pos = list(map(float,sdf.findtext(f"world/model[@name='{model}']/pose").split()))
            require(pos[3:] == [0,0,0], "Static fixture registration changed")
            UsdGeom.Xform.Define(stage,root).AddTranslateOp().Set(Gf.Vec3d(*pos[:3]))
        for name, center, size in box_parts(sdf,model,link):
            surf = "steel" if name.startswith(("tine","rail","strip","stem")) else "cast" if name.startswith("post") else "graphite"
            shell(stage,root+"/"+name,center,size,.004,materials[surf])
            if name.startswith("strip"):
                x,y,z = center
                for i,dy in enumerate((-.32,.32)):
                    cylinder(stage,root+f"/{name}_seat_{i}",(x,y+dy,z+size[2]/2+.0001),
                             .007,.0003,"Z",materials["graphite"])
    # Fixed linear guide bed. The two side covers, fasteners and paint are optical trim.
    x,y,_ = plan["carton_center_m"]
    for i, side in enumerate((-1,1)):
        xx = x + side*.41
        path = f"/World/PickStation/Bed{i}"
        shell(stage,path+"/Sill",(xx,y-2.66,.069),(.095,3.40,.122),.011,materials["graphite"])
        shell(stage,path+"/WearStrip",(xx,y-2.66,.133),(.057,3.34,.009),.002,materials["steel"])
        shell(stage,path+"/Terminal",(xx,y-4.26,.102),(.116,.20,.157),.014,materials["orange"])
        for j,dy in enumerate((1.20,1.84,2.48,3.12,3.76)):
            cylinder(stage,path+f"/RailScrew{j}",(xx,y-dy,.138),.008,.002,"Z",materials["graphite"])
    return {f"{model}/{link}": UsdGeom.Xformable(stage.GetPrimAtPath(f"/World/Units/{model}/{link}")).GetOrderedXformOps()[0]
            for model, links in order.items() for link in links}
