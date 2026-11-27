"""Connect the current operator's rack workcell to the signed map's own clock and stock geometry."""

import json
from pathlib import Path
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "operator_ui/static"
PLAN = ROOT / "results/endurance-v2/shipping-pallet-matrix/plan.json"
CARGO = ROOT / "sim/shipping_f_cartons.json"


def rack_map_edits():
    setup = json.loads(PLAN.read_bytes())
    reference = PLAN.parent / setup["conditions"][0] / "world.sdf"
    world = ElementTree.parse(reference)
    truck = world.find(".//model[@name='rover']")
    setup["truck_link_poses"] = {
        link.attrib["name"]: list(map(float, link.findtext("pose", "0 0 0 0 0 0").split()))
        for link in truck.findall("link")
    }
    setup["pallet_parts"] = [
        {"size": list(map(float, part.findtext("geometry/box/size").split())),
         "pose": list(map(float, part.findtext("pose").split()))}
        for part in world.findall(".//model[@name='pallet']/link/visual")
    ]
    plan = json.dumps(setup, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    cargo = json.dumps(json.loads(CARGO.read_bytes()), separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    modules = "\n".join((STATIC / name).read_text("utf-8")
                        for name in ("rack_slot_orders.js", "rack_slot_scene.js"))
    early = (f'<script id="rackSlotPlan" type="application/json">{plan}</script>'
             f'<script id="rackCartonManifest" type="application/json">{cargo}</script>'
             f'<script>{modules}</script>')
    return {
        "</head>": early + "</head>",
        "for(const item of spec.fixtures){\n    const [x,y]=item.center_xy_m,[w,d,h]=item.size_m;":
            'const shippingHall=hall;\n  for(const item of spec.fixtures){\n'
            '    const hall=["f_manifest","f_sort_bed"].includes(item.id)?new T.Group():shippingHall;\n'
            '    if(hall!==shippingHall){hall.name="Rack workcell / "+item.id;'
            'hall.userData.surveyXY=item.center_xy_m;shippingHall.add(hall);}\n'
            '    const [x,y]=item.center_xy_m,[w,d,h]=item.size_m;',
        'if(reg&&typeof applyFleetCartonFinish==="function")applyFleetCartonFinish(T,items,world,shipping.site.fixtures);':
            'const printed=reg&&applyFleetCartonFinish(T,items,world,shipping.site.fixtures);\n'
            '  const rackMap=installShippingRackMap(T,registry,world,printed);',
        'if(!paused&&!document.hidden&&!$("pilot")?.open)model.update(dt);':
            'if(!paused&&!document.hidden&&!$("pilot")?.open){model.update(dt);window.shippingRackMap.step(dt);}',
        'stock:rackStock?.inspection()??null,':
            'stock:rackStock?.inspection()??null, rack_workcell:window.shippingRackMap?.rack.snapshot()??null,',
        'requesting.clear();rackStock?.reset();model.reset();':
            'requesting.clear();window.shippingRackMap.reset();rackStock?.reset();model.reset();',
        'return covered?null:item;':
            'return covered?null:rackMap.hitLocation(hit.object,item);',
        'if(plan&&section()!=="F")return;':
            'if(plan&&section()&&section()!=="F")return;',
        'select(hit.id,plan?"plan":"mesh");':
            'select(hit.id,plan?"plan":"mesh");rackMap.open(hit.id);',
        "if(tag.textContent!==i.id)tag.textContent=i.id;":
            "const tagText=rackMap.label(i.id);if(tag.textContent!==tagText)tag.textContent=tagText;",
        'rackStock?.positionTag();':
            'rackStock?.positionTag();window.shippingRackMap?.pin(project,viewedSection()?.id);',
        'active=true;stage.visible=true;panel.hidden=false;layer.hidden=false;':
            'active=true;window.shippingRackMap?.show(true);stage.visible=true;panel.hidden=false;layer.hidden=false;',
        'if(!active)return;active=false;cancelAnimationFrame(raf);stage.visible=false;':
            'if(!active)return;active=false;window.shippingRackMap?.show(false);cancelAnimationFrame(raf);stage.visible=false;',
        'ctx.fillStyle=i.id===selected?"#f3bd75":"#aa8865";':
            'ctx.fillStyle=i.id===selected?"#f3bd75":rackMap.occupied(i.id)?"#aa8865":"#334a4c";',
        'for (const [i, item] of items.entries()) {\n    const col = i % 4':
            'const labels=new Map(JSON.parse(document.getElementById("rackCartonManifest").textContent)'
            '.cartons.map(c=>[c.cargo_id,c]));\n  for (const [i, item] of items.entries()) {\n    const col = i % 4',
        'ink.fillText("SHIPPING  /  F",248,85);':
            'ink.fillText("SHIPPING  /  CARTON ID",248,85);',
        'ink.fillText("TIER  " + item.level + "     BAY  " + item.bay,248,154);':
            'ink.fillText(labels.get(item.id).net_mass_kg.toFixed(1)+" KG NET",248,154);',
    }


def rack_order_edition(page):
    for original, replacement in rack_map_edits().items():
        key = original.encode()
        if page.count(key) != 1:
            raise ValueError(f"Missing or ambiguous rack workcell attachment: {original}")
        page = page.replace(key, replacement.encode())
    return page
