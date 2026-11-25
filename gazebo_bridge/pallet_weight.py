"""Use measured link mass and the Gazebo centre-of-mass force API to apply uniform gravity."""
import argparse
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from gazebo_bridge.mixed_floor import write
from gazebo_bridge.shipping_pallet_world import plan, world
from gazebo_bridge.shipping_pick_world import sha


def weight(link,ecm,g):
    from gz import math7
    inertial=link.world_inertial(ecm)
    mass=inertial.mass_matrix().mass()
    center=inertial.pose().pos()
    if not math.isfinite(mass) or mass<=0 or g<=0:
        raise ValueError("Invalid free-body weight")
    force=[0.,0.,-mass*g]
    return dict(mass_kg=mass,world_force_n=force,initial_world_com_m=[center.x(),center.y(),center.z()]),math7.Vector3d(*force)


def calibrate(out):
    from gz import math7, sim8 as gz
    step=.001
    g=plan()["gravity_mps2"]
    tree=ET.fromstring(world(step,"pallet"))
    scene=tree.find("world")
    # Independent unpacked calibration in free space. There is no contact to
    # supply vertical acceleration. Keep one implicit-gravity reference copy.
    for model in list(scene.findall("model")):
        if model.get("name") not in ("selected_carton","pallet"):
            scene.remove(model)
    import copy
    reference=copy.deepcopy(scene.find("model[@name='selected_carton']"))
    reference.set("name","implicit_reference")
    reference.find("link/gravity").text="true"
    scene.append(reference)
    names=["pallet","selected_carton","implicit_reference"]
    for i,name in enumerate(names):
        model=scene.find(f"model[@name='{name}']")
        model.find("pose").text=f"{i*2} 0 2 0 0 0"
        link=model.find("link")
        for sensor in link.findall("sensor"):
            link.remove(sensor)
    out.mkdir(parents=True,exist_ok=False)
    path=out/"drop.sdf"
    path.write_bytes(ET.tostring(tree,encoding="utf-8",xml_declaration=True))
    fixture=gz.TestFixture(str(path.resolve()))
    links,observed,forces,errors={},{},{},[]
    def update(info,ecm):
        try:
            if not links:
                scene=gz.World(gz.world_entity(ecm))
                for name in names:
                    model=gz.Model(scene.model_by_name(ecm,name))
                    link=gz.Link(model.link_by_name(ecm,"load" if name=="pallet" else "parcel"))
                    link.enable_velocity_checks(ecm,True)
                    links[name]=link
                    if name!="implicit_reference":
                        _,forces[name]=weight(link,ecm,g)
            for name,link in links.items():
                if name in forces:
                    link.add_world_force(ecm,forces[name])
                if int(info.iterations)==101:
                    observed[name]=link.world_linear_velocity(ecm).z()
        except Exception as exc:
            errors.append(exc)
    fixture.on_pre_update(update)
    fixture.finalize()
    if not fixture.server().run(True,101,False) or errors:
        raise RuntimeError(errors or "Drop calibration stopped")
    target=-g*.1
    if len(observed)!=3 or any(abs(v-target)>1e-6 for v in observed.values()):
        raise ValueError(f"Expected free-fall v_z={target}, measured {observed}")
    write(out/"receipt.json",dict(schema="loadwise-pallet-gravity-probe/1",world_sha256=sha(path.read_bytes()),
                                  gravity_mps2=g,elapsed_s=.1,step_s=step,expected_vz_mps=target,measured_vz_mps=observed))
    print("Uniform gravity drop",observed)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",required=True,type=Path)
    calibrate(cli.parse_args().out)
