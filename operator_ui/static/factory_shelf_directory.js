/* The optical layout seeds a browser shift ledger. Shipping F owns its live inventory. */
function createFactoryShelfDirectory(catalog, rack) {
  if (catalog?.schema !== "loadwise-factory-shelf-directory/1") throw Error("Missing factory shelf catalog");
  const plans = [], moves = [], stock = new Map(), reservations = new Map();
  let serial = 0, moveSerial = 0;
  function seedStock() {
    stock.clear();
    for (const bay of catalog.slots.filter(l=>l.category==="stock"&&l.contents)) {
      stock.set(bay.id, {cargo_id:bay.cargo_id || "LOT/"+bay.id, contents:bay.contents,
        size_m:bay.unit_size_m?.slice(), retention:bay.retention, mass_kg:bay.mass_kg ?? null, origin:bay.id});
    }
  }
  seedStock();
  function locations() {
    const current = rack.snapshot();
    const shipping = [...current.slots, ...current.stands].map(loc => ({
      id:loc.id, zone:"F", rack:loc.rack || "STANDS", level:loc.level || 1,
      bay:loc.bay || Number(loc.id.split("-").at(-1)), xyz_m:loc.surface_xyz_m,
      category:loc.kind, contents:loc.contents, cargo_id:loc.cargo_id,
      mass_kg:loc.gross_mass_kg, reserved:loc.reserved_by, occupied:Boolean(loc.cargo_id)
    }));
    const own = catalog.slots.map(loc => {
      const unit=stock.get(loc.id);
      return {...loc, contents:unit?.contents ?? null, cargo_id:unit?.cargo_id ?? null, mass_kg:unit?.mass_kg ?? null,
        reserved:reservations.get(loc.id) ?? null, occupied:loc.category === "intake" ? null : Boolean(unit)};
    });
    return [...own, ...shipping];
  }
  function evaluate(from, to) {
    if (!from || !to) return {ok:false, reason:"Choose a pickup and a destination."};
    if (from.id === to.id) return {ok:false, reason:"Choose a different destination."};
    if (from.zone === "F" && to.zone === "F") {
      const decision = rack.preview("F-RT", from.id, to.id);
      return {...decision, mode:"workcell", reason:decision.ok ? "Browser reach truck · " + Math.ceil(decision.duration_s) + " simulated seconds." : decision.reason};
    }
    if (from.category === "intake") return {ok:false, reason:"Receiving A accepts deliveries. Choose stocked goods for pickup."};
    if (from.reserved || to.reserved) return {ok:false, reason:"A transfer has reserved this address."};
    if (!from.occupied) return {ok:false, reason:"The pickup bay is empty."};
    if (to.occupied) return {ok:false, reason:"The destination is occupied. Choose a vacant bay or a receiving point."};
    if (plans.some(p => [p.from,p.to].some(id=>id===from.id || id===to.id))) return {ok:false, reason:"Your request list already includes this pickup or destination."};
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
  function inventoryCheck(from, to) {
    if (from?.category!=="stock" || to?.category!=="stock")
      return {ok:false,reason:"Use a stock bay in Parts storage, Packing or Outbound at both ends."};
    const vacancy=evaluate(from,to);
    if (!vacancy.ok) return vacancy;
    const unit=stock.get(from.id), cap=to.support_size_m;
    if (!unit?.retention || !to.retention || !Array.isArray(unit.size_m) || !Array.isArray(cap) ||
        unit.size_m.length!==3 || cap.length!==3 || ![...unit.size_m,...cap].every(v=>Number.isFinite(v)&&v>0))
      return {ok:false,reason:"Package dimensions or the receiving envelope are unavailable."};
    if (unit.retention!==to.retention)
      return {ok:false,reason:"Kraft rolls need a pair of chocks. Flat loads need a clear shelf surface."};
    if (unit.size_m.some((axis,i)=>axis>cap[i]+1e-7))
      return {ok:false,reason:"This load exceeds the centered width, depth or height of the selected bay."};
    return {ok:true,reason:"Package fits the registered bay envelope."};
  }
  function reserveInventory(fromId, toId) {
    const rows=locations();
    const from=rows.find(l=>l.id===fromId), to=rows.find(l=>l.id===toId);
    const verdict=inventoryCheck(from,to);
    if (!verdict.ok) return verdict;
    const move={id:"M"+(++moveSerial), from:from.id, to:to.id, unit:{...stock.get(from.id)},
      status:"reserved", scope:"browser inventory shift", dispatch_authority:null};
    reservations.set(from.id,move.id); reservations.set(to.id,move.id);
    moves.push(move);
    return {ok:true, move:structuredClone(move)};
  }
  function changeMove(id, action) {
    const move=moves.find(m=>m.id===id);
    if (!move || reservations.get(move.from)!==id || reservations.get(move.to)!==id)
      return {ok:false, reason:"This move no longer owns both addresses."};
    if (action==="pickup" && move.status==="reserved" && stock.get(move.from)?.cargo_id===move.unit.cargo_id) {
      stock.delete(move.from);
      move.status="in transit";
    } else if (action==="place" && move.status==="in transit" && !stock.has(move.to)) {
      stock.set(move.to,{...move.unit});
      move.status="received";
    } else if (action==="cancel" && move.status==="reserved") {
      move.status="cancelled";
    } else if (action==="return" && move.status==="in transit" && !stock.has(move.from)) {
      stock.set(move.from,{...move.unit});
      move.status="returned";
    } else return {ok:false,reason:"This action does not match the current custody state."};
    if (move.status!=="in transit") {
      reservations.delete(move.from); reservations.delete(move.to);
    }
    return {ok:true,move:structuredClone(move)};
  }
  return {locations, evaluate, issue, requests:()=>structuredClone(plans),
    inventoryCheck, reserveInventory, changeMove, moves:()=>structuredClone(moves),
    remove(id) {const i=plans.findIndex(p=>p.id===id); if (i>=0) plans.splice(i,1);},
    reset(){plans.length=0;moves.length=0;reservations.clear();seedStock();}};
}

function installFactoryShelfDesk({catalog,rack,openShipping,activateShipping,locateShipping,sendPartsCase,showSection}) {
  const model = createFactoryShelfDirectory(catalog,rack);
  const zones = {A:"Parts storage",D:"Packing",E:"Outbound",F:"Shipping"};
  const dialog = document.createElement("dialog");
  dialog.id="factoryShelfDesk"; dialog.setAttribute("aria-labelledby","factoryShelfTitle");
  dialog.innerHTML=`<header><div><small>Factory dispatch</small><h2 id="factoryShelfTitle" tabindex="-1">Shelf transfers</h2></div><button type="button" id="shelfClose">Close</button></header>
    <div class="fsBody"><section><details id="shelfFinder"><summary>Find stocked cargo</summary>
      <label for="shelfCargoQuery">Cargo ID, contents or bay</label><input id="shelfCargoQuery" type="search" autocomplete="off"
        placeholder="e.g. F-N2-L3-B5" aria-controls="shelfCargoMatches">
      <p id="shelfCargoCount" role="status"></p><ul id="shelfCargoMatches" aria-label="Stocked cargo and current locations"></ul>
    </details><div class="fsEndpoints" aria-label="Choose which end of the transfer to edit">
      <button type="button" id="shelfFrom"><small>Pick up from</small><strong></strong></button>
      <button type="button" id="shelfTo"><small>Deliver to</small><strong></strong></button></div>
    <div class="fsFilters"><label>Department<select id="shelfZone"></select></label><label>Rack<select id="shelfRack"></select></label>
    <label>Level<select id="shelfLevel"></select></label></div>
    <h3 id="shelfBaysTitle">Bays</h3><div class="fsBays" role="group" aria-labelledby="shelfBaysTitle" id="shelfBays"></div>
    <p class="fsScope" id="shelfDetail"></p><div class="fsLinks"><button type="button" id="shelfLocate">Locate bay on map</button>
      <button type="button" id="shelfSpecial"></button></div></section>
    <aside><h3>Transfer request</h3><dl><dt>Load</dt><dd id="shelfLoad"></dd><dt>Pickup height</dt><dd id="shelfPickHeight"></dd>
      <dt>Delivery height</dt><dd id="shelfPlaceHeight"></dd></dl>
      <div class="fsActions"><button type="button" id="shelfMove" hidden aria-describedby="shelfLedgerScope">Reserve inventory move</button>
      <button type="button" id="shelfIssue" aria-describedby="shelfReason"></button></div>
      <p class="fsScope" id="shelfLedgerScope" hidden>Browser inventory shift. Confirm each pickup and placement here. Truck reach, travel and shelf ratings have no physical validation for this pair.</p>
      <p id="shelfReason" role="status" aria-live="polite"></p></aside></div>
    <footer><section id="shelfMovePanel" hidden><h3>Stock movements</h3><ol id="shelfMoves"></ol></section>
      <h3>Planned requests</h3><ol id="shelfRequests"></ol><p id="shelfNoRequests">No requests saved this shift.</p>
      <button type="button" id="shelfDownload" hidden>Export requests</button></footer>`;
  document.body.append(dialog);
  const get=id=>dialog.querySelector("#"+id), zoneField=get("shelfZone"), rackField=get("shelfRack"), levelField=get("shelfLevel");
  let intent="from", fromId=null, toId=null, zone="F", bank="", level=1, notice="", opener=null;
  const name=loc=>loc?.id || "Choose a location";
  const height=loc=>loc ? loc.xyz_m[2].toFixed(3)+" m" : "—";
  const state=loc=>loc.reserved ? "Reserved" : loc.category==="intake" ? "Receiving point" : loc.occupied ? "Occupied" : "Empty";
  const finder=get("shelfFinder"), query=get("shelfCargoQuery"), matches=get("shelfCargoMatches");
  let matchKey="",locateMatch=false;
  function refreshSearch(list){
    if(!finder.open)return;
    const terms=query.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const results=list.filter(loc=>{
      if(!loc.occupied || !loc.cargo_id)return false;
      const text=[loc.cargo_id,loc.id,loc.contents,zones[loc.zone]].join(" ").toLowerCase();
      return terms.every(term=>text.includes(term));
    });
    if(terms.length){
      const exact=query.value.trim().toLowerCase();
      results.sort((a,b)=>Number(b.cargo_id.toLowerCase()===exact)-Number(a.cargo_id.toLowerCase()===exact));
    }
    const key=JSON.stringify([locateMatch,results.map(loc=>[loc.id,loc.cargo_id,loc.contents])]);
    if(key===matchKey)return;
    matchKey=key;
    matches.replaceChildren(...results.map(loc=>{
      const line=document.createElement("li"),button=document.createElement("button");
      button.type="button";button.dataset.cargoLocation=loc.id;
      const title=document.createElement("strong"),detail=document.createElement("small");
      title.textContent=loc.contents || loc.cargo_id;
      detail.textContent=zones[loc.zone]+" · "+loc.id+(loc.cargo_id===loc.id?"":" · Cargo "+loc.cargo_id);
      button.append(title,detail);line.append(button);return line;
    }));
    get("shelfCargoCount").textContent=results.length
      ? results.length+" stocked "+(results.length===1?"item":"items")+
        (locateMatch?" · Select to show on the map.":" · Select a pickup.") : "No stocked cargo matches this search.";
  }
  function chooseCargo(id){
    const loc=model.locations().find(l=>l.id===id && l.occupied);
    if(!loc){refresh();return;}
    intent="from";fromId=loc.id;focusLocation(loc);notice="";finder.open=false;refresh();
    if(locateMatch)get("shelfLocate").click();
    else get("shelfLocate").focus();
  }
  finder.addEventListener("toggle",()=>{if(finder.open)refreshSearch(model.locations());});
  query.oninput=()=>refreshSearch(model.locations());
  matches.onclick=e=>{const btn=e.target.closest("[data-cargo-location]");if(btn)chooseCargo(btn.dataset.cargoLocation);};
  query.onkeydown=e=>{
    if(e.key!=="Enter")return;
    const first=matches.querySelector("button");
    if(first){e.preventDefault();if(matches.children.length===1)first.click();else first.focus();}
  };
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
    refreshSearch(list);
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
    const inventoryPair=from?.category==="stock" && to?.category==="stock";
    get("shelfMove").hidden=!inventoryPair;get("shelfLedgerScope").hidden=!inventoryPair;
    const fit=model.inventoryCheck(from,to);
    get("shelfMove").disabled=!fit.ok;
    get("shelfIssue").textContent=verdict.mode==="workcell"?"Send reach truck":"Save transfer request";
    get("shelfIssue").disabled=!verdict.ok;
    get("shelfReason").textContent=notice||(inventoryPair && verdict.ok && !fit.ok ? fit.reason+" You can save a review request." : verdict.reason);
    const saved=model.requests();get("shelfNoRequests").hidden=Boolean(saved.length);get("shelfDownload").hidden=!saved.length;
    const log=get("shelfRequests"), logKey=saved.map(p=>p.id).join("|");
    if(log.dataset.ids!==logKey){
      log.replaceChildren(...saved.map(p=>{const li=document.createElement("li"),text=document.createElement("span"),del=document.createElement("button");
        text.textContent=p.from+" → "+p.to+" · Engineering review";del.type="button";del.textContent="Remove";del.dataset.removePlan=p.id;
        del.setAttribute("aria-label","Remove request "+p.id);li.append(text,del);return li;}));log.dataset.ids=logKey;
    }
    const movementList=model.moves(), movementLog=get("shelfMoves");
    get("shelfMovePanel").hidden=!movementList.length;
    const movementKey=movementList.map(m=>m.id+" "+m.status).join("|");
    if(movementLog.dataset.key!==movementKey) {
      movementLog.replaceChildren(...movementList.slice().reverse().map(m=>{
        const row=document.createElement("li"), label=document.createElement("span"), actions=document.createElement("div");
        label.textContent=m.id+" · "+m.unit.cargo_id+" · "+m.from+" → "+m.to+" · "+m.status;
        const buttons=m.status==="reserved"?[["pickup","Confirm pickup"],["cancel","Cancel"]]:
          m.status==="in transit"?[["place","Confirm placement"],["return","Return to pickup"]]:[];
        for(const [action,title] of buttons) {
          const button=document.createElement("button");button.type="button";button.textContent=title;
          button.dataset.move=m.id;button.dataset.stockAction=action;button.setAttribute("aria-label",title+" · "+m.id);
          actions.append(button);
        }
        row.append(label,actions);return row;
      }));
      movementLog.dataset.key=movementKey;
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
  get("shelfMove").onclick=()=>{
    const result=model.reserveInventory(fromId,toId);
    notice=result.ok ? result.move.id+" reserved. Confirm pickup under Stock movements." : result.reason;
    refresh();
    if(result.ok) get("shelfMoves").querySelector('[data-stock-action="pickup"]')?.focus();
  };
  get("shelfMoves").onclick=e=>{
    const button=e.target.closest("[data-stock-action]");if(!button)return;
    const result=model.changeMove(button.dataset.move,button.dataset.stockAction);
    notice=result.ok?result.move.id+" · "+result.move.status+".":result.reason;
    refresh();
    const next=[...get("shelfMoves").querySelectorAll("[data-move]")].find(b=>b.dataset.move===button.dataset.move);
    (next || get("shelfFrom")).focus({preventScroll:true});
  };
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
    const end=intent,reopen=id=>open(id,end);opener=null;close();
    if(loc.category==="slot" && locateShipping){locateShipping(loc.id,reopen);return;}
    showSection(loc.zone);window.shippingRackMap.markLocation(loc,reopen);
    const pin=document.getElementById("factoryShelfPin");
    pin.setAttribute("aria-controls","factoryShelfDesk");
    document.getElementById("map").scrollIntoView({block:"center",behavior:"instant"});
    requestAnimationFrame(()=>{if(!pin.hidden)pin.focus({preventScroll:true});});};
  get("shelfSpecial").onclick=()=>{const loc=currentLocation(model.locations());if(!loc)return;close();
    if(loc.category==="intake")sendPartsCase(loc.tier);else if(loc.category==="slot")openShipping(loc.id);};
  get("shelfClose").onclick=close;
  dialog.addEventListener("close",()=>{if(opener?.isConnected&&!document.querySelector("dialog[open]"))opener.focus({preventScroll:true});});
  function close(){if(dialog.open)dialog.close();}
  function open(address,endpoint){
    locateMatch=false;
    const list=model.locations(), target=list.find(l=>l.id===address);
    if(target){intent=endpoint || (target.occupied?"from":"to");if(intent==="from")fromId=target.id;else toId=target.id;focusLocation(target);}
    else if(Object.hasOwn(zones,address)){zone=address;bank="";level=1;}
    notice="";if(!dialog.open){opener=document.activeElement;dialog.showModal();get("factoryShelfTitle").focus({preventScroll:true});}
    refresh();
  }
  function openFinder(returnTo){
    open();if(returnTo)opener=returnTo;
    locateMatch=true;query.value="";finder.open=true;refreshSearch(model.locations());query.focus();
  }
  return {open,openFinder,close,refresh,requests:model.requests,moves:model.moves,reset(){model.reset();window.shippingRackMap.markLocation(null);
    fromId=toId=null;notice="";intent="from";refresh();}};
}
