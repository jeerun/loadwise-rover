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
        'const inventory=shipping.squareFleet.inventory.equipment,model=squareFleetSchedule(site,cases,inventory,runId,shipping.fleetCargo);':
            'const inventory=shipping.squareFleet.inventory.equipment,model=squareFleetSchedule(site,cases,inventory,runId,shipping.fleetCargo);'
            'window.loadWiseFleetTraffic=()=>[...model.actors.values()].map(a=>({id:a.code,xy:a.xy,yaw:a.angle,'
            'size:inventory.find(p=>p.id===a.asset).envelope_m,radius:a.radius,'
            'path:a.plan?[a.xy,...a.plan.filter(s=>s.t1>model.time).map(s=>s.b)]:(a.pendingRoute||'
            '(a.state==="Waiting"||a.handling?.phase==="pickup"?a.job?.route:null))?.xy_m||[]}));',
        'const token=generation;requesting.add(id);':
            'const token=generation;a.pendingRoute=row;requesting.add(id);',
        'finally{if(token===generation)requesting.delete(id);}':
            'finally{if(token===generation){a.pendingRoute=null;requesting.delete(id);}}',
        'a.job={ordinal:++serial,route:c,manifest:ticket};':
            'if(c.decision==="ADMIT"&&globalThis.loadWiseFreightRoad?.issue(c.xy_m,a.radius)){'
            'if(a.state==="Requesting")a.state="Ready";return false;}'
            'a.job={ordinal:++serial,route:c,manifest:ticket};',
        '+selected+destination+opened+paused;':
            '+selected+destination+opened+paused+(globalThis.loadWiseFreightRoad?.mode||"");',
        'const cargoIssue=model.cargoIssue(a,proposed);':
            'const cargoIssue=model.cargoIssue(a,proposed)||(c?.decision==="ADMIT"&&globalThis.loadWiseFreightRoad?.issue(c.xy_m,a.radius));',
        'if(ticket?.ok===false||model.cargoIssue(a,ticket))return;':
            'if(ticket?.ok===false||model.cargoIssue(a,ticket)||'
            '(row.decision==="ADMIT"&&globalThis.loadWiseFreightRoad?.issue(row.xy_m,a.radius)))return;',
        "for(const item of spec.fixtures){\n    const [x,y]=item.center_xy_m,[w,d,h]=item.size_m;":
            'const shippingHall=hall;\n  for(const item of spec.fixtures){\n'
            '    const hall=["f_manifest","f_sort_bed"].includes(item.id)?new T.Group():shippingHall;\n'
            '    if(hall!==shippingHall){hall.name="Rack workcell / "+item.id;'
            'hall.userData.surveyXY=item.center_xy_m;shippingHall.add(hall);}\n'
            '    const [x,y]=item.center_xy_m,[w,d,h]=item.size_m;',
        'if(reg&&typeof applyFleetCartonFinish==="function")applyFleetCartonFinish(T,items,world,shipping.site.fixtures);':
            'const printed=reg&&applyFleetCartonFinish(T,items,world,shipping.site.fixtures);\n'
            '  const rackMap=installShippingRackMap(T,registry,world,printed,focusRack);',
        'if(!paused&&!document.hidden&&!$("pilot")?.open)model.update(dt);':
            'if(!paused&&!document.hidden&&!$("pilot")?.open){model.update(dt);window.shippingRackMap.step(dt);'
            'window.factoryWorkcells?.advance(dt);'
            'if(window.factoryWorkcells)model.feedConveyor(window.factoryWorkcells.receiveCase);}',
        'reset();return {actors,dispatch,place,placeOption,handlingState,cargoIssue,update,record,reset,cancel,snapshot,eta,arrivals,':
            'function feedConveyor(receive){const key="conveyor/conveyor",cargo=receivers.get(key);'
            'if(cargo?.cargo_id==="parts-case"&&receive(cargo))receivers.delete(key);}\n'
            '  reset();return {actors,dispatch,place,placeOption,handlingState,cargoIssue,update,record,reset,cancel,snapshot,eta,arrivals,feedConveyor,',
        'stock:rackStock?.inspection()??null,':
            'stock:rackStock?.inspection()??null, rack_workcell:window.shippingRackMap?.rack.snapshot()??null,',
        'requesting.clear();rackStock?.reset();model.reset();':
            'requesting.clear();window.factoryWorkcells?.reset();window.shippingRackMap.reset();rackStock?.reset();model.reset();',
        'window.squareRailInspection=()=>({active,visible,following,corner_camera:atCorner,playing,case:key,frame_index:frameIndex,':
            'let transferMap=null;window.factoryRailMap={record,attachTransfer(build){'
            'transferMap=build({T,world,map,project});},apply(state){if(active)return;'
            'transferMap?.update(state.scope==="browser freight"?state:null);'
            'if(state.scope==="browser freight"){browserPose=[state.x_m,state.y_m,0];layers.setState({x_m:state.x_m,car_pose:browserPose,v_mps:state.speed_m_s});}'
            'else if(state.case_id&&allCases[state.case_id]){browserPose=null;key=state.case_id;selectTime(state.time_s);paint();}'
            'else{browserPose=null;key=state.at_berth==="north"?"corner_north":"eastbound";selectTime(state.at_berth==="west"?0:end());paint();}'
            'layers.cargoUnits.forEach((unit,i)=>{unit.visible=Boolean(state.slots[i]?.loaded);'
            'window.paintFactoryFreightUnit?.(T,unit,state.slots[i],spec.car.deck_top_m);});'
            '},restore(){transferMap?.update(null);browserPose=null;for(const unit of layers.cargoUnits){unit.visible=true;'
            'window.paintFactoryFreightUnit?.(T,unit,null,spec.car.deck_top_m);}}};\n'
            '  window.squareRailInspection=()=>browserPose?{active,visible,mode:"browser freight",x_m:browserPose[0],y_m:browserPose[1],'
            'command_m_s:null,seq:null,run_id:null,source_sha256:null,mesh:layers.inspection()}:'
            '({active,visible,following,corner_camera:atCorner,playing,case:key,frame_index:frameIndex,',
        'const carPose=()=>[currentX(),value(sample,"y_m")??spec.track.center_y_m,value(sample,"yaw_rad")??0];':
            'let browserPose=null;const carPose=()=>browserPose||[currentX(),value(sample,"y_m")??spec.track.center_y_m,value(sample,"yaw_rad")??0];',
        'function positionPin(){\n    if(!visible)return;':
            'function positionPin(){\n    transferMap?.pin(visible&&!active);if(!visible)return;',
        'if(visible)layers.drawPlan(ctx,project,scale);':
            'if(visible){layers.drawPlan(ctx,project,scale);if(!active)transferMap?.plan(ctx,project,scale);}',
        'if(active)return;active=true;panel.hidden=false;document.body.dataset.rail="true";':
            'if(active)return;window.factoryRailMap?.restore();active=true;panel.hidden=false;document.body.dataset.rail="true";',
        'for(const p of d.pallets)rotated(...p.offset_xy_m,...p.size_xy_m,body,':
            'for(const [i,p] of d.pallets.entries())if(cargoUnits[i].visible)rotated(...p.offset_xy_m,...p.size_xy_m,body,',
        'pallet_count:cargoUnits.length,gantry_count:d.portalX.length':
            'pallet_count:cargoUnits.length,loaded_positions:d.pallets.filter((p,i)=>cargoUnits[i].visible).map(p=>p.id),gantry_count:d.portalX.length',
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
            'active=true;window.shippingRackMap?.show(true);window.factoryWorkcells?.resyncRail();stage.visible=true;panel.hidden=false;layer.hidden=false;',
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
