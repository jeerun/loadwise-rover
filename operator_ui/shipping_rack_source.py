"""Compile the fleet inventory with the same carton placement as the Shipping F scene."""

def rack_geometry_script(static):
    optics = (static / "shipping_f_optics.js").read_text(encoding="utf-8")
    register = (static / "fleet_rack_geometry.js").read_text(encoding="utf-8")
    carton_start = "function carton(a,b,z,W,D,H){"
    rack_start = '    if(item.kind==="rack"){'
    rack_end = '    }else if(item.kind==="pallet"){'
    if any(optics.count(marker) != 1 for marker in (carton_start, rack_start, rack_end)):
        raise ValueError("Update Shipping F stock registration for the revised equipment builder")
    carton_body, rack = optics.split(carton_start, 1)[1].split(rack_start, 1)
    carton_body = carton_body.rstrip()
    if not carton_body.endswith("}"):
        raise ValueError("Shipping F carton geometry is incomplete")
    for token, source in (("/* REGISTERED CARTON PLATES */", carton_body[:-1].strip()),
                          ("/* REGISTERED RACK FIXTURE */", rack.split(rack_end, 1)[0].strip())):
        if register.count(token) != 1:
            raise ValueError("Missing Shipping F stock geometry insertion point")
        register = register.replace(token, source)
    return register
