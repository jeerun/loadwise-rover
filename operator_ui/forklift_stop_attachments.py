"""Bind operator braking to the browser dispatch model in the public driving edition."""
from pathlib import Path


def stop_edits():
    static = Path(__file__).with_name("static")
    source = (static / "fleet_operator_stop.js").read_text(encoding="utf-8")
    ui = (static / "fleet_operator_stop_ui.js").read_text(encoding="utf-8")
    return {
        "  function cancel(id){": source + """
  const truckStop=createFleetOperatorStop({actors,now:()=>clock,order:a=>history.find(row=>row.order===a.job.ordinal),
    motion:cornerMotion,limits:globalThis.fleetCornerMotion.limits,timeline,intersects});
  function cancel(id){""",
        "if(a.turnPlan)return cornerMotion.schedule": "if(a.resumePath)return truckStop.restart(a.resumePath,start);\n    if(a.turnPlan)return cornerMotion.schedule",
        "const reserved=cornerMotion && first.motion?": "const reserved=first.sourcePiece?truckStop.reservations(plan):cornerMotion && first.motion?",
        "intersects(x,y,a.radius+b.radius)": "intersects(x,y,a.radius+b.radius+truckStop.headroom(a,b))",
        "if(!blocker){a.plan=plan;": "if(!blocker){a.operatorStop=null;a.plan=plan;",
        "const plan=a.plan;if(!plan)continue;": "if(truckStop.advance(a,clock))continue;\n      const plan=a.plan;if(!plan)continue;",
        "if(!a||!stations.has(destination)||a.plan": "if(!a||a.operatorStop||!stations.has(destination)||a.plan",
        "a.turnHold=null;a.turnPlan=null;a.job={ordinal": "a.operatorStop=null;a.resumePath=null;a.turnHold=null;a.turnPlan=null;a.job={ordinal",
        'if(!a||a.state!=="Waiting"||a.plan)return false;': 'if(!a||a.operatorStop||a.state!=="Waiting"||a.plan)return false;',
        "if(!a.plan)return null;\n    return Math.max": "if(!a.plan||a.operatorStop)return null;\n    return Math.max",
        "handling:handlingState(a),cargo_aboard:": "operator_stop:a.operatorStop?{...a.operatorStop,source:a.operatorStop.manual?'browser operator':'browser traffic'}:null,\n      handling:handlingState(a),cargo_aboard:",
        "reset();return {actors,dispatch,place,placeOption": "reset();return {actors,dispatch,stop:truckStop.stop,resume:truckStop.resume,place,placeOption",
        "function jobProgress(state, actor, row) {": """function jobProgress(state, actor, row) {
    const stop = actor.operator_stop;
    if (stop?.phase === "braking") return ["braking", stop.manual ? "Braking" : "Braking for traffic"];
    if (stop?.phase === "held") return ["operator-stop", "Operator stop"];
    if (stop?.phase === "traffic-wait") return ["traffic-wait", "Waiting for route clearance"];""",
        '    setText(phase, phaseLabel);': '''    setText(phase, phaseLabel);
    setText(monitor.querySelector(".motionEmpty"), actor.operator_stop
      ? (actor.operator_stop.manual ? "ETA on resume" : "ETA after clearance") : "No ETA yet");''',
        'const blocked=!!a.plan||!!a.handling||a.state==="Waiting";': 'const blocked=!!a.operatorStop||!!a.plan||!!a.handling||a.state==="Waiting";',
        'if(!row||a.plan||a.handling||a.state==="Waiting"': 'if(!row||a.operatorStop||a.plan||a.handling||a.state==="Waiting"',
        'a.state==="Waiting"&&!a.plan);': 'a.state==="Waiting"&&!a.plan&&!a.operatorStop);',
        'const going=!!a.job&&["Lifting"': 'const going=!!a.job&&(a.operatorStop||["Lifting"',
        '"QNX hold"].includes(a.state);': '"QNX hold"].includes(a.state));',
        '    changeText(code,a.code);': '    if(a.operatorStop){state=truckControls.status(a);action="review";label="View order";}\n    changeText(code,a.code);',
        'let text="";\n      if(h){': 'let text="";\n      if(a.operatorStop){text=truckControls.status(a);}\n      else if(h){',
        'window.squareFleetInspection=info;': ui + """
  const truckControls=installOperatorTruckControls(model,()=>selected,()=>{paint(true);render();});
  window.squareFleetInspection=info;""",
        'const a=model.actors.get(selected),opened=$("fleetDoor").value==="open";':
            'truckControls.refresh();\n    const a=model.actors.get(selected),opened=$("fleetDoor").value==="open";',
        "      manifest: row.manifest,\n      timeline:": "      manifest: row.manifest,\n      ...(row.browser_motion_events?{browser_motion_events:row.browser_motion_events}:{}),\n      timeline:",
        "const moving = actor.state === \"Moving\";": """const moving = actor.state === "Moving";
      const held = actor.operatorStop?.phase === "held";
      const showCamera = moving || held;""",
        "if (moving && !viewed) {": "if (showCamera && !viewed) {",
        "} else if (!moving && tile) {": "} else if (!showCamera && tile) {",
        'button.querySelector(".cameraTileState").hidden = !paused;': """const badge=button.querySelector(".cameraTileState");
        badge.hidden=!paused&&!held;
        text(badge,held?"Stopped":"Paused");""",
    }
