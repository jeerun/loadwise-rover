"""Attach the operating scenery after the public map's verified document write."""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path

from operator_ui.paired_optics_build import ENV_PUBLIC, PUBLIC, checked_bundle


def integrity(data):
    return b"sha256-" + b64encode(sha256(data).digest())


def register(files, page):
    bundle = checked_bundle(bundle="environment")
    root = Path(__file__).resolve().parents[1]
    survey = json.loads((root / "sim/factory_square.json").read_bytes())
    layout = dict(bounds_xy_m=survey["bounds_xy_m"], fixtures=[f for f in survey["fixtures"] if f["kind"] == "roller"])
    details = (root / "operator_ui/static/fleet_factory_finish.js").read_text(encoding="utf-8").encode()
    details += b"\n{" + b"const site=" + json.dumps(layout, separators=(",", ":")).encode() + b";" + b"""
      let equipment;
      const changes=new MutationObserver(fit);
      function fit(){
        if(!window.fleetEnvironmentInspection || equipment)return;
        changes.disconnect();
        equipment=window.installFleetFactoryFinish(window,site);
        document.documentElement.dataset.factoryEquipment=equipment.enabled?"ready":"unavailable";
      }
      changes.observe(document.documentElement,{attributes:true,attributeFilter:["data-factory-environment"]});
      fit();
      window.addEventListener("pagehide",e=>{
        if(e.persisted)return;
        changes.disconnect();equipment?.dispose?.();
      });
    }"""
    files["submission/factory-equipment.js"] = details
    loader = "submission/open-fleet.js"
    original = files[loader]
    closed = b"document.close();"
    if original.count(closed) != 1:
        raise ValueError("Expected the registered fleet writer")
    # Only the interactive driving edition requests the extra scene geometry.
    extension = (b'\nif(new URLSearchParams(location.search).get("drive")==="curves"){'
                 b'const module=document.createElement("script");module.src="factory-environment.min.js";'
                 b'module.integrity="' + integrity(bundle) + b'";module.crossOrigin="anonymous";'
                 b'module.dataset.fittings="' + integrity(files[PUBLIC]) + b'";'
                 b'document.head.appendChild(module);'
                 b'const equipment=document.createElement("script");equipment.src="factory-equipment.js";'
                 b'equipment.integrity="' + integrity(details) + b'";equipment.crossOrigin="anonymous";'
                 b'document.head.appendChild(equipment);}')
    writer = original.replace(closed, closed + extension)
    if files[page].count(integrity(original)) != 1:
        raise ValueError("Expected the pinned fleet bootstrap")
    files[page] = files[page].replace(integrity(original), integrity(writer))
    files[loader] = writer
    files[ENV_PUBLIC] = bundle
    return len(bundle), sha256(bundle).hexdigest()
