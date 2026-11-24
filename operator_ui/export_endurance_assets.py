"""Bake the new model's USD surfaces into measured-link-local browser mesh batches."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from pxr import UsdGeom,UsdPhysics
from operator_ui.export_studio_assets import collect_link,packed
from isaac_bridge.endurance_vehicle import LINKS,stage_for_profile
from sim.endurance import SPEC,model_sha256


def main():
    source_files=('sim/endurance-v2.json','sim/endurance.py','isaac_bridge/endurance_vehicle.py',
                  'isaac_bridge/finish.py','isaac_bridge/lifting_hardware.py','isaac_bridge/industrial_vehicle.py',
                  'operator_ui/export_studio_assets.py','operator_ui/export_endurance_assets.py')
    data=dict(schema='loadwise-render-meshes/1',vehicle_id=SPEC['model_id'],canonical_sha256=model_sha256(),
              frame=SPEC['frame'],materials={},geometry={},profiles={},bind={},parts={},
              payload_centers_m={p:c for p,c in SPEC['profiles'].items() if c},
              sources={p:hashlib.sha256((ROOT/p).read_bytes().replace(b'\r\n',b'\n')).hexdigest() for p in source_files},
              source_hash_domain='UTF-8 with LF line endings')
    for profile in data['payload_centers_m']:
        stage=stage_for_profile(profile)
        if any(p.HasAPI(UsdPhysics.RigidBodyAPI) or p.HasAPI(UsdPhysics.CollisionAPI) for p in stage.Traverse()):
            raise ValueError('The portable optical stage contains a physical body')
        cache=UsdGeom.XformCache()
        links={}; parts={}
        for link in LINKS:
            frame=stage.GetPrimAtPath('/World/Rover/'+link)
            at=list(cache.GetLocalTransformation(frame)[0].ExtractTranslation())
            if link in data['bind'] and data['bind'][link]!=at:
                raise ValueError('Running gear has inconsistent origins between loads')
            data['bind'][link]=at
            links[link],parts[link]=collect_link(stage,link,profile,data['materials'],data['geometry'],cache)
        data['profiles'][profile]=links;data['parts'][profile]=parts
    destination=ROOT/'operator_ui/static/endurance-v2.json.gz'
    with tempfile.NamedTemporaryFile(dir=destination.parent,delete=False) as temp:
        encoded=gzip.compress(packed(data),compresslevel=9,mtime=0)
        temp.write(encoded)
        name=temp.name
    Path(name).replace(destination)
    print(f"{destination.name} | {len(data['profiles'])} loads | {len(LINKS)} measured links | {len(data['geometry'])} batches | {len(encoded):,} bytes | {hashlib.sha256(encoded).hexdigest()}")


if __name__=='__main__':
    main()
