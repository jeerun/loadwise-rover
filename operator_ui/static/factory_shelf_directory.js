/* Optical stock belongs to the floor layout. The Shipping F truck owns its live inventory. */
function createFactoryShelfDirectory(catalog, rack) {
  if (catalog?.schema !== "loadwise-factory-shelf-directory/1") throw Error("Missing factory shelf catalog");
  const plans = [];
  let serial = 0;
  function locations() {
    const current = rack.snapshot();
    const shipping = [...current.slots, ...current.stands].map(loc => ({
      id:loc.id, zone:"F", rack:loc.rack || "STANDS", level:loc.level || 1,
      bay:loc.bay || Number(loc.id.split("-").at(-1)), xyz_m:loc.surface_xyz_m,
      category:loc.kind, contents:loc.contents, cargo_id:loc.cargo_id,
      mass_kg:loc.gross_mass_kg, reserved:loc.reserved_by, occupied:Boolean(loc.cargo_id)
    }));
    return [...catalog.slots.map(loc => ({...loc, occupied:loc.category === "intake" ? null : Boolean(loc.contents)})), ...shipping];
  }
  function evaluate(from, to) {
    if (!from || !to) return {ok:false, reason:"Choose a pickup and a destination."};
    if (from.id === to.id) return {ok:false, reason:"Choose a different destination."};
    if (from.zone === "F" && to.zone === "F") {
      const decision = rack.preview("F-RT", from.id, to.id);
      return {...decision, mode:"workcell", reason:decision.ok ? "Browser reach truck · " + Math.ceil(decision.duration_s) + " simulated seconds." : decision.reason};
    }
    if (from.category === "intake") return {ok:false, reason:"Receiving A accepts deliveries. Choose stocked goods for pickup."};
    if (from.reserved || to.reserved) return {ok:false, reason:"A Shipping F transfer has reserved this address."};
    if (!from.occupied) return {ok:false, reason:"The pickup bay is empty."};
    if (to.occupied) return {ok:false, reason:"The destination is occupied. Choose a vacant bay or a receiving point."};
    if (plans.some(p => p.from === from.id || p.to === to.id)) return {ok:false, reason:"Your request list already includes this pickup or destination."};
    return {ok:true, mode:"request", reason:"Save for engineering review. Vehicle reach, load rating and transfer path require validation for this pair."};
  }
  function issue(fromId, toId) {
    const snapshot = locations();
    const from = snapshot.find(l => l.id === fromId), to = snapshot.find(l => l.id === toId);
    const verdict = evaluate(from, to);
    if (!verdict.ok) return verdict;
    if (verdict.mode === "workcell") return {...rack.submit("F-RT", from.id, to.id), mode:"workcell"};
    const ticket = {id:++serial, from:from.id, to:to.id, cargo:from.contents, cargo_id:from.cargo_id || null,
      gross_mass_kg:from.mass_kg ?? null, pickup_m:from.xyz_m, destination_m:to.xyz_m,
      scope:"layout planning", status:"engineering review", dispatch_authority:null};
    plans.push(ticket);
    return {...verdict, ticket};
  }
  return {locations, evaluate, issue, requests:()=>structuredClone(plans),
    remove(id) {const i=plans.findIndex(p=>p.id===id); if (i>=0) plans.splice(i,1);},
    reset(){plans.length=0;}};
}

function installFactoryShelfDesk({catalog,rack,openShipping,activateShipping,sendPartsCase,showSection}) {
  const model = createFactoryShelfDirectory(catalog,rack);
  const zones = {A:"Parts storage",D:"Packing",E:"Outbound",F:"Shipping"};
  const dialog = document.createElement("dialog");
  dialog.id="factoryShelfDesk"; dialog.setAttribute("aria-labelledby","factoryShelfTitle");
  dialog.innerHTML=`<header><div><small>Factory dispatch</small><h2 id="factoryShelfTitle" tabindex="-1">Shelf transfers</h2></div><button type="button" id="shelfClose">Close</button></header>
    <div class="fsBody"><section><div class="fsEndpoints" aria-label="Choose which end of the transfer to edit">
      <button type="button" id="shelfFrom"><small>Pick up from</small><strong></strong></button>
      <button type="button" id="shelfTo"><small>Deliver to</small><strong></strong></button></div>
    <div class="fsFilters"><label>Department<select id="shelfZone"></select></label><label>Rack<select id="shelfRack"></select></label>
    <label>Level<select id="shelfLevel"></select></label></div>
    <h3 id="shelfBaysTitle">Bays</h3><div class="fsBays" role="group" aria-labelledby="shelfBaysTitle" id="shelfBays"></div>
    <p class="fsScope" id="shelfDetail"></p><div class="fsLinks"><button type="button" id="shelfLocate">Locate bay on map</button>
      <button type="button" id="shelfSpecial"></button></div></section>
    <aside><h3>Transfer request</h3><dl><dt>Load</dt><dd id="shelfLoad"></dd><dt>Pickup height</dt><dd id="shelfPickHeight"></dd>
      <dt>Delivery height</dt><dd id="shelfPlaceHeight"></dd></dl><button type="button" id="shelfIssue" aria-describedby="shelfReason"></button>
      <p id="shelfReason" role="status" aria-live="polite"></p></aside></div>
    <footer><h3>Planned requests</h3><ol id="shelfRequests"></ol><p id="shelfNoRequests">No requests saved this shift.</p>
      <button type="button" id="shelfDownload" hidden>Export requests</button></footer>`;
  document.body.append(dialog);
  const get=id=>dialog.querySelector("#"+id), zoneField=get("shelfZone"), rackField=get("shelfRack"), levelField=get("shelfLevel");
  let intent="from", fromId=null, toId=null, zone="F", bank="", level=1, notice="", opener=null;
  const name=loc=>loc?.id || "Choose a location";
  const height=loc=>loc ? loc.xyz_m[2].toFixed(3)+" m" : "—";
  const state=loc=>loc.reserved ? "Reserved" : loc.category==="intake" ? "Receiving point" : loc.occupied ? "Occupied" : "Empty";
  function options(el,values,format) {
    const key=values.join("|");
    if (el.dataset.options===key) return;
    el.replaceChildren(...values.map(v=>new Option(format(v),v)));
    el.dataset.options=key;
  }
  function focusLocation(loc){if(loc){zone=loc.zone;bank=loc.rack;level=loc.level;}}
  function currentLocation(list){return list.find(l=>l.id===(intent==="from"?fromId:toId));}
  function refresh() {
    if(!dialog.open)return;
    const list=model.locations(), from=list.find(l=>l.id===fromId), to=list.find(l=>l.id===toId);
    for (const [id,side,loc] of [["shelfFrom","from",from],["shelfTo","to",to]]) {
      get(id).setAttribute("aria-pressed",String(intent===side));get(id).querySelector("strong").textContent=name(loc);
    }
    const rows=list.filter(l=>l.zone===zone), banks=[...new Set(rows.map(l=>l.rack))];
    if (!banks.includes(bank)) bank=banks[0];
    const levels=[...new Set(rows.filter(l=>l.rack===bank).map(l=>l.level))].sort((a,b)=>a-b);
    if(!levels.includes(level))level=levels[0];
    options(zoneField,Object.keys(zones),v=>zones[v]+" · "+v);zoneField.value=zone;
    options(rackField,banks,v=>v==="INTAKE"?"Receiving point":v==="STANDS"?"Transfer stands":v);rackField.value=bank;
    options(levelField,levels,v=>"Level "+v);levelField.value=String(level);
    const bays=rows.filter(l=>l.rack===bank&&l.level===level).sort((a,b)=>a.bay-b.bay);
    const group=get("shelfBays"), selected=currentLocation(list);
    // Preserve keyboard focus when an unrelated Shipping F job advances.
    if(group.dataset.rows!==bays.map(l=>l.id).join("|")){
      group.replaceChildren(...bays.map(loc=>{
        const btn=document.createElement("button");btn.type="button";btn.dataset.shelfBay=loc.id;
        btn.innerHTML="<strong></strong><small></small>";return btn;
      }));group.dataset.rows=bays.map(l=>l.id).join("|");
    }
    for(const [i,loc] of bays.entries()){
      const b=group.children[i];b.dataset.occupancy=state(loc);b.setAttribute("aria-pressed",String(selected?.id===loc.id));
      b.setAttribute("aria-label",loc.id+" · "+state(loc)+(loc.contents?" · "+loc.contents:""));
      b.firstElementChild.textContent=(loc.category==="stand"?"Stand ":"Bay ")+loc.bay;
      b.lastElementChild.textContent=state(loc);
    }
    const visible=bays.find(l=>l.id===selected?.id);
    get("shelfLocate").disabled=!visible;
    get("shelfDetail").textContent=visible ? (visible.contents || state(visible))+" · "+height(visible)+
      (visible.zone==="F" ? (visible.mass_kg!=null ? " · "+visible.mass_kg+" kg with pallet" : "")+" · Browser workcell" : visible.category==="intake" ? " · Recorded receiving surface" : " · Layout inventory; mass and rated capacity unavailable")
      : "Select a bay for "+(intent==="from"?"pickup.":"delivery.");
    get("shelfSpecial").hidden=!(visible?.category==="intake" || visible?.category==="slot");
    get("shelfSpecial").textContent=visible?.category==="intake"?"Prepare standard case delivery":"Open Shipping F reach truck";
    get("shelfLoad").textContent=from?.contents ? from.contents+(from.mass_kg!=null?" · "+from.mass_kg+" kg gross":" · mass unverified") : "—";
    get("shelfPickHeight").textContent=height(from);get("shelfPlaceHeight").textContent=height(to);
    const verdict=model.evaluate(from,to);
    get("shelfIssue").textContent=verdict.mode==="workcell"?"Send reach truck":"Save transfer request";
    get("shelfIssue").disabled=!verdict.ok;get("shelfReason").textContent=notice||verdict.reason;
    const saved=model.requests();get("shelfNoRequests").hidden=Boolean(saved.length);get("shelfDownload").hidden=!saved.length;
    const log=get("shelfRequests"), logKey=saved.map(p=>p.id).join("|");
    if(log.dataset.ids!==logKey){
      log.replaceChildren(...saved.map(p=>{const li=document.createElement("li"),text=document.createElement("span"),del=document.createElement("button");
        text.textContent=p.from+" → "+p.to+" · Engineering review";del.type="button";del.textContent="Remove";del.dataset.removePlan=p.id;
        del.setAttribute("aria-label","Remove request "+p.id);li.append(text,del);return li;}));log.dataset.ids=logKey;
    }
  }
  function chooseEnd(next){intent=next;notice="";focusLocation(currentLocation(model.locations()));refresh();}
  get("shelfFrom").onclick=()=>chooseEnd("from");get("shelfTo").onclick=()=>chooseEnd("to");
  zoneField.onchange=()=>{zone=zoneField.value;bank="";level=1;notice="";refresh();};
  rackField.onchange=()=>{bank=rackField.value;notice="";refresh();};
  levelField.onchange=()=>{level=Number(levelField.value);notice="";refresh();};
  get("shelfBays").onclick=e=>{const cell=e.target.closest("[data-shelf-bay]");if(!cell)return;
    if(intent==="from")fromId=cell.dataset.shelfBay;else toId=cell.dataset.shelfBay;
    notice="";refresh();};
  get("shelfRequests").onclick=e=>{const remove=e.target.closest("[data-remove-plan]");if(remove){model.remove(Number(remove.dataset.removePlan));notice="Request removed.";refresh();}};
  get("shelfIssue").onclick=()=>{
    if(fromId?.startsWith("F-")&&toId?.startsWith("F-"))activateShipping?.();
    const order=model.issue(fromId,toId);
    notice=order.ok?(order.mode==="workcell"?"Reach truck working · "+fromId+" → "+toId:"Request saved for review · "+fromId+" → "+toId):order.reason;
    refresh();
  };
  get("shelfDownload").onclick=()=>{
    const doc={schema:"loadwise-factory-shelf-requests/1",requests:model.requests()};
    const url=URL.createObjectURL(new Blob([JSON.stringify(doc,null,2)+"\n"],{type:"application/json"}));
    const a=document.createElement("a");a.href=url;a.download="factory-shelf-requests.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  };
  get("shelfLocate").onclick=()=>{const loc=currentLocation(model.locations());if(!loc)return;
    const end=intent;close();showSection(loc.zone);window.shippingRackMap.markLocation(loc,id=>open(id,end));
    document.getElementById("map").scrollIntoView({block:"center",behavior:"instant"});};
  get("shelfSpecial").onclick=()=>{const loc=currentLocation(model.locations());if(!loc)return;close();
    if(loc.category==="intake")sendPartsCase(loc.tier);else if(loc.category==="slot")openShipping(loc.id);};
  get("shelfClose").onclick=close;
  dialog.addEventListener("close",()=>{if(opener?.isConnected&&!document.querySelector("dialog[open]"))opener.focus({preventScroll:true});});
  function close(){if(dialog.open)dialog.close();}
  function open(address,endpoint){
    const list=model.locations(), target=list.find(l=>l.id===address);
    if(target){intent=endpoint || (target.occupied?"from":"to");if(intent==="from")fromId=target.id;else toId=target.id;focusLocation(target);}
    else if(Object.hasOwn(zones,address)){zone=address;bank="";level=1;}
    notice="";if(!dialog.open){opener=document.activeElement;dialog.showModal();get("factoryShelfTitle").focus({preventScroll:true});}
    refresh();
  }
  return {open,close,refresh,requests:model.requests,reset(){model.reset();window.shippingRackMap.markLocation(null);
    fromId=toId=null;notice="";intent="from";refresh();}};
}
