/* An order describes the requested load and receiving point. Route admission belongs
   to the native route record and movement belongs to the browser fleet scheduler. */
function squareFleetManifest(catalog,unit,station,draft) {
  const load=catalog.loads.find(v=>v.id===draft.cargo_id);
  if(!load)return {ok:false,reason:"Choose a registered load."};
  if(!load.vehicles.includes(unit.kind)){
    const names={carrier:"an Endurance carrier",forklift:"a pallet forklift",scout:"the service Scout"};
    return {ok:false,reason:"The recorded "+load.name.toLowerCase()+" task uses "+names[load.vehicles[0]]+". Choose that vehicle or another load."};
  }
  const tier=station.id==="storage"?draft.shelf_level:"approach";
  const shelf=tier==="low"||tier==="raised";
  if(station.id==="storage"&&!shelf&&tier!=="approach")return {ok:false,reason:"Choose a receiving shelf or the storage approach."};
  if(shelf&&(load.id!=="parts-case"||unit.kind!=="carrier"))
    return {ok:false,reason:"The two shelf transfers were recorded with the Endurance and its parts case. Choose Storage approach for this order."};
  const belt=station.id==="conveyor"&&unit.kind==="carrier"&&load.id==="parts-case";
  const surface=shelf?catalog.surfaces[tier]:belt?catalog.surfaces.conveyor:null;
  const height=surface?.height_m??null;
  const mm=height===null?"":Math.round(height*1000)+" mm";
  const label=shelf?(tier==="low"?"Low shelf":"Upper shelf")+" · "+mm:
    belt?"Conveyor infeed · "+mm:station.id==="storage"?"Storage approach":station.name;
  return {ok:true,cargo_id:load.id,cargo_label:load.name,mass_kg:load.mass_kg,
    reference:String(draft.reference||"").trim().slice(0,32),vehicle_id:unit.id,vehicle_kind:unit.kind,station_id:station.id,
    shelf_level:shelf?tier:null,height_m:height,target_label:label,target_kind:shelf?"shelf":belt?"conveyor":"approach",
    source_run_id:(surface||load.source)?.run_id??null,source_sha256:(surface||load.source)?.sha256??null,
    source_href:(surface||load.source)?.href??null,completion_event:"station_arrival"};
}

function installSquareFleetOrders({panel,site,units,shipping,changed}) {
  const catalog=shipping.fleetCargo;
  if(catalog?.schema!=="loadwise-fleet-cargo/1")throw Error("Missing verified cargo catalog");
  const $=id=>panel.querySelector("#"+id);
  const form=panel.querySelector(".fleetOrders"),vehicle=$("fleetVehicle"),destination=$("fleetDestination"),assign=$("fleetAssign");
  const make=(tag,text)=>{const node=document.createElement(tag);if(text!==undefined)node.textContent=text;return node;};
  const wrap=(text,input)=>{const label=make("label",text);label.append(input);return label;};
  function option(value,text){const node=make("option",text);node.value=value;return node;}
  function onlyLabel(input,text){const label=input.closest("label");for(const n of label.childNodes)if(n.nodeType===Node.TEXT_NODE){n.textContent=text;break;}return label;}
  onlyLabel(vehicle,"1 · Vehicle").classList.add("orderVehicle");
  onlyLabel(destination,"3 · Destination").classList.add("orderDestination");
  const cargo=make("select");cargo.id="fleetCargo";
  for(const load of catalog.loads)cargo.append(option(load.id,load.name+(load.mass_kg===null?"":" · "+load.mass_kg+" kg")));
  const cargoLabel=wrap("2 · Load",cargo);cargoLabel.className="orderCargo";destination.closest("label").before(cargoLabel);
  const tier=make("select");tier.id="fleetShelfTier";
  tier.append(option("approach","Approach only"));
  for(const [key,name] of [["low","Low shelf"],["raised","Upper shelf"]])
    tier.append(option(key,name+" · "+Math.round(catalog.surfaces[key].height_m*1000)+" mm"));
  const tierLabel=wrap("Receiving point",tier);tierLabel.className="orderTier";destination.closest("label").after(tierLabel);
  const note=make("div");note.id="fleetLoadEvidence";note.className="fleetLoadEvidence";
  const evidenceText=make("span"),evidenceLink=make("a");evidenceLink.textContent="Recorded handling ↗";
  note.append(evidenceText,evidenceLink);
  const reference=make("input");reference.type="text";reference.id="fleetLoadReference";reference.maxLength=32;reference.autocomplete="off";
  reference.placeholder="Optional consignment ID";
  const refLabel=wrap("Load reference",reference);
  const options=make("details");options.className="fleetOrderOptions";
  options.append(make("summary","Order details"),refLabel);
  const gate=$("fleetDoor").closest("label");options.append(gate);
  assign.before(note,options);assign.textContent="Send order";
  const ledger=$("fleetHistory"),expander=ledger.closest("details"),summary=expander.querySelector("summary");
  expander.classList.add("fleetOrderBook");expander.id="fleetOrderBook";summary.textContent="Order manifest";
  const explanation=make("p","A completed route records arrival at the requested station. Each handling link opens its separate physical study.");
  explanation.className="fleetOrderScope";
  const download=make("button","Save orders");download.type="button";download.id="fleetSaveOrders";
  ledger.before(explanation);ledger.after(download);
  const mapShortcut=make("button");mapShortcut.type="button";mapShortcut.id="fleetEditMapOrder";
  mapShortcut.setAttribute("aria-controls","fleetPanel");document.getElementById("map").append(mapShortcut);
  const css=make("style");css.textContent=`
    #fleetPanel .fleetOrders{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:8px 7px}
    #fleetPanel .fleetOrders label{min-width:0;margin:0;font:650 11px/1.3 system-ui,sans-serif;color:#c2d1c9}
    #fleetPanel .fleetOrders select,#fleetPanel .fleetOrders input{box-sizing:border-box;width:100%;max-width:100%;min-width:0;
      min-height:40px;padding:6px 5px;border:1px solid #566d60;border-radius:3px;background:#202f28;color:#eff3ee;font:550 12px/1.25 system-ui,sans-serif}
    #fleetPanel .orderVehicle{grid-column:1}#fleetPanel .orderCargo{grid-column:2}
    #fleetPanel .orderDestination{grid-column:1/-1}#fleetPanel .fleetOrders:has(.orderTier:not([hidden])) .orderDestination{grid-column:1}
    #fleetPanel .orderTier{grid-column:2}#fleetPanel .fleetOrders [hidden]{display:none!important}
    #fleetPanel .fleetLoadEvidence{grid-column:1/-1;padding:7px 9px;border-left:2px solid #7b998b;background:#26362d;
      color:#c8d6c9;font:500 11px/1.42 system-ui,sans-serif}
    #fleetPanel .fleetLoadEvidence a{display:inline-block;color:#deebdc;margin-left:6px;text-underline-offset:2px}
    #fleetPanel .fleetLoadEvidence[data-valid=false]{border-color:#f5ae77;background:#3a3025;color:#ffe0bd}
    #fleetPanel .fleetOrderOptions{grid-column:1/-1;padding:0;margin:0;color:#bac7be;text-align:left}
    #fleetPanel .fleetOrderOptions summary{font-size:12px;cursor:pointer;min-height:24px;align-content:center}
    #fleetPanel .fleetOrderOptions[open]{display:grid;grid-template-columns:1fr 1fr;gap:6px}
    #fleetPanel .fleetOrderOptions summary{grid-column:1/-1}
    #fleetPanel #fleetAssign{grid-column:1/-1;min-height:40px}#fleetPanel #fleetCancel{grid-column:1/-1}
    #fleetPanel .fleetOrderBook{margin-top:10px;padding:7px 0;border-top:1px solid #45594d;color:#e0e9df}
    #fleetPanel .fleetOrderBook summary{padding:5px 0;cursor:pointer;font-weight:650}
    #fleetPanel .fleetOrderScope{font:11px/1.4 system-ui,sans-serif;color:#bdccbf;margin:4px 0 7px}
    #fleetPanel #fleetHistory{padding:0;list-style:none;margin:0;max-height:255px;overflow:auto}
    #fleetPanel #fleetHistory li{display:grid;grid-template-columns:1fr auto;gap:1px 6px;padding:7px 0;border-top:1px solid #435449}
    #fleetPanel #fleetHistory li strong{min-width:0;overflow-wrap:anywhere;color:#eef2eb;font:650 12px/1.4 system-ui,sans-serif}
    #fleetPanel #fleetHistory li small{grid-column:1/-1;font:11px/1.45 system-ui,sans-serif;color:#bfd0c3;overflow-wrap:anywhere}
    #fleetPanel #fleetHistory li span{font:600 10px/1.45 ui-monospace,monospace;color:#efcf9d}
    #fleetPanel #fleetSaveOrders{margin-top:6px;min-height:34px;font-size:12px}
    #fleetEditMapOrder{display:none}
    @media(max-width:700px){body[data-fleet=true] #fleetEditMapOrder{display:block;position:absolute;z-index:4;bottom:8px;right:8px;
      min-height:44px;padding:6px 10px;border:1px solid #a4b798;border-radius:4px;background:#22342bf2;color:#fff1d6;
      font:650 12px/1.25 system-ui,sans-serif;cursor:pointer}}
    @media(max-width:600px){#fleetPanel .fleetOrders select,#fleetPanel .fleetOrders input,#fleetPanel #fleetAssign{min-height:44px}
      #fleetPanel .fleetOrderOptions summary,#fleetPanel .fleetOrderBook summary{min-height:32px}}
  `;document.head.append(css);
  const drafts=new Map(),stations=new Map(site.stations.map(s=>[s.id,s])),actors=new Map(units.map(u=>[u.id,u]));
  let current=null,saved=[];
  function defaults(unit){
    const first=catalog.loads.find(c=>c.mass_kg!==null&&c.vehicles.includes(unit.kind));
    return {cargo_id:first.id,shelf_level:unit.kind==="carrier"?"low":"approach",reference:""};
  }
  function proposal(unit){if(!drafts.has(unit.id))drafts.set(unit.id,defaults(unit));return drafts.get(unit.id);}
  function manifest(unit,dest,{preset=false}={}){
    const order=squareFleetManifest(catalog,unit,dest,preset?defaults(unit):proposal(unit));
    if(order.ok&&order.reference){
      const duplicate=saved.some(h=>h.vehicle!==unit.id&&h.manifest?.reference?.toLowerCase()===order.reference.toLowerCase()
        &&h.decision==="ADMIT"&&h.arrived_at===undefined&&h.cancelled_at===undefined);
      if(duplicate)return {ok:false,reason:"This load reference already has an active order. Choose its assigned vehicle or use another reference."};
    }
    return order;
  }
  function sync(unit,dest,blocked){
    current=unit;
    const d=proposal(unit);cargo.value=d.cargo_id;tier.value=d.shelf_level;
    if(reference.value!==d.reference)reference.value=d.reference;
    cargo.disabled=tier.disabled=reference.disabled=!!blocked;tierLabel.hidden=dest.id!=="storage";
    const ticket=manifest(unit,dest);
    note.dataset.valid=String(ticket.ok);evidenceLink.hidden=!ticket.ok||!ticket.source_href;
    let message=ticket.reason;
    if(ticket.ok){
      if(ticket.target_kind==="shelf")message="Requested receiving height "+Math.round(ticket.height_m*1000)+" mm. Compare the recorded shelf transfer.";
      else if(ticket.target_kind==="conveyor")message="Receiving B · "+Math.round(ticket.height_m*1000)+" mm infeed.";
      else if(ticket.cargo_id==="travel")message="Route to "+dest.name+" without assigning a load.";
      else message=catalog.loads.find(v=>v.id===ticket.cargo_id).demonstration+".";
      if(ticket.source_href)evidenceLink.href=ticket.source_href;
    }
    evidenceText.textContent=message;
    mapShortcut.textContent=unit.code+" → "+dest.department+" · "+(blocked?"View order":"Edit order");
    mapShortcut.setAttribute("aria-label",(blocked?"Review order":"Edit order")+" for "+unit.name+" to "+dest.name);
  }
  mapShortcut.onclick=()=>{
    if(cargo.disabled){expander.open=true;expander.scrollIntoView({block:"center"});summary.focus({preventScroll:true});}
    else{form.scrollIntoView({block:"center"});cargo.focus({preventScroll:true});}
  };
  $("fleetReset").addEventListener("click",()=>{drafts.clear();saved=[];},true);
  cargo.onchange=()=>{if(!current)return;const d=proposal(current);d.cargo_id=cargo.value;
    d.shelf_level=current.kind==="carrier"&&cargo.value==="parts-case"?"low":"approach";changed();};
  tier.onchange=()=>{if(current){proposal(current).shelf_level=tier.value;changed();}};
  reference.oninput=()=>{if(current){proposal(current).reference=reference.value;changed();}};
  function renderOrders(history,currentActors){
    saved=history;
    const latest=new Map(currentActors.map(a=>[a.id,a]));
    ledger.replaceChildren();
    for(const h of [...history].reverse()){
      const m=h.manifest,unit=actors.get(h.vehicle),active=latest.get(h.vehicle);
      const status=h.cancelled_at!==undefined?"Cancelled":h.arrived_at!==undefined?"Arrived at station":
        h.decision==="HOLD"?"QNX hold":active?.job?.ordinal===h.order?active.state:"Assigned";
      const row=make("li");row.dataset.order=String(h.order);row.dataset.state=status;
      const title=make("strong","#"+h.order+" · "+unit.code+" · "+(m?.cargo_label||"Travel order")+(m?.mass_kg!=null?" · "+m.mass_kg+" kg":""));
      row.append(title,make("span",status),make("small",stations.get(h.from).department+" → "+stations.get(h.to).department+" · "+
        (m?.target_label||stations.get(h.to).name)+(m?.reference?" · "+m.reference:"")+" · QNX #"+h.seq));
      ledger.append(row);
    }
    summary.textContent=history.length?"Order manifest · "+history.length:"Order manifest";
    if(!history.length)ledger.append(make("li","No orders sent this session."));
    download.disabled=!history.length;
  }
  download.onclick=()=>{
    const file=new Blob([JSON.stringify({schema:"loadwise-browser-fleet-orders/1",completion_event:"station_arrival",orders:saved},null,2)+"\n"],{type:"application/json"});
    const url=URL.createObjectURL(file),link=make("a");link.href=url;link.download="factory-orders.json";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  };
  return {sync,manifest,renderOrders};
}
