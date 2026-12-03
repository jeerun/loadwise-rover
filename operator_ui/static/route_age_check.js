/* Inspect the archived route exchange in survey metres. No simulation runs in this view. */
(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const data = JSON.parse($("routeAgeData").textContent);
  const panel = $("routeCheck");
  const cases = data.cases;
  const admit = cases.find(row => row.decision === "ADMIT");
  const hold = cases.find(row => row.decision === "HOLD");
  const origin = data.survey.stations.find(station => station.id === data.origin_station);
  const target = data.survey.stations.find(station => station.id === data.destination);
  const controls = [[$("ageAtLimit"),admit],[$("agePastLimit"),hold]];
  const text = (id,value) => { $(id).textContent = value; };
  function svg(tag, attributes, label) {
    const node = document.createElementNS("http://www.w3.org/2000/svg",tag);
    for (const [key,value] of Object.entries(attributes)) node.setAttribute(key,value);
    if (label !== undefined) node.textContent = label;
    return node;
  }

  function drawSurvey() {
    const [ox,oy] = origin.xy_m, [dx,dy] = target.xy_m;
    const width = 600, height = 220;
    const scale = Math.min(width / (Math.abs(dx-ox)+4.8),height / (Math.abs(dy-oy)+4));
    const left = (ox+dx)/2-width/(2*scale), top = (oy+dy)/2+height*.53/scale;
    const screenX = x => (x-left)*scale, screenY = y => (top-y)*scale;
    $("planWorld").setAttribute("transform","matrix("+[scale,0,0,-scale,-left*scale,top*scale].join(" ")+")");
    for (const bank of data.survey.banks) {
      const [west,east,south,north] = bank.bounds_xy_m;
      $("planBanks").append(svg("rect",{x:west,y:south,width:east-west,height:north-south,
        fill:bank.id==="shipping" ? "#213432" : "#1c2b2e",stroke:"#64827b","stroke-width":2,"vector-effect":"non-scaling-stroke"}));
    }
    const grid = [];
    for (let x=Math.ceil(left); x<=left+width/scale; x++) grid.push("M",x,top,"v",-height/scale);
    for (let y=Math.floor(top); y>=top-height/scale; y--) grid.push("M",left,y,"h",width/scale);
    $("planGrid").setAttribute("d",grid.join(" "));
    for (const [id,station,role] of [["planOrigin",origin,"Origin"],["planDestination",target,"Destination"]]) {
      const [x,y] = station.xy_m, px=screenX(x), py=screenY(y);
      const marker = $(id);
      marker.setAttribute("cx",x); marker.setAttribute("cy",y); marker.setAttribute("r",8/scale);
      $("planLabels").append(
        svg("text",{x:px,y:py-38,"text-anchor":"middle",class:"plan-type"},role.toUpperCase()+" · "+station.department),
        svg("text",{x:px,y:py-15,"text-anchor":"middle",class:"plan-station"},station.name)
      );
    }
    const ruler = svg("g",{class:"plan-type","aria-hidden":"true"});
    ruler.append(svg("path",{d:"M21 195v5h"+scale+"v-5",fill:"none",stroke:"#b9ccc4","stroke-width":1.5}),
      svg("text",{x:21+scale/2,y:190,"text-anchor":"middle"},"1 m"));
    $("planLabels").append(ruler);
    for (const [x,y] of admit.xy_m.slice(1,-1)) {
      $("planVia").append(svg("circle",{cx:x,cy:y,r:3.5/scale,fill:"#122122",stroke:"#9bdfcc","stroke-width":1.5,"vector-effect":"non-scaling-stroke"}));
    }
  }
  function selectCase(row) {
    const allowed = row.decision === "ADMIT";
    const age = row.input_age_ms, limit = data.policy_max_age_ms;
    panel.dataset.decision = row.decision;
    for (const [button,record] of controls) button.setAttribute("aria-pressed",String(record === row));
    text("authoritySequence","#"+row.seq);
    text("authorityResult",row.decision);
    text("authorityReasonCode",row.reason);
    text("authorityReason",allowed
      ? "The input was at the "+limit+" ms limit. QNX returned a route through the gate."
      : "The input was "+(age-limit)+" ms past the limit. QNX held the request and returned no route.");
    const caption = allowed ? "Admitted path · "+row.waypoints.length+" returned waypoints · "+row.distance_m.toFixed(2)+" m"
                            : "No path returned · markers show the requested origin and destination.";
    text("authorityMapCaption",caption);
    text("planDescription",row.decision+" at "+age+" ms. "+caption+" This plan describes the route reply.");
    $("admittedPath").setAttribute("points",row.xy_m.map(point=>point.join(",")).join(" "));
    $("admittedPath").style.display = allowed ? "" : "none";
    $("planVia").style.display = allowed ? "" : "none";
    text("wireRequest",row.request); text("wireReply",row.command);
    text("guestDecisionTime",row.guest_decision_ns+" ns"); text("hostRoundTrip",row.host_roundtrip_ns+" ns");
    text("authorityNodes",allowed ? row.waypoints.join(" → ") : "No waypoints returned");
    text("authorityDistance",allowed ? row.distance_m.toFixed(2)+" m" : "No route");
    text("authorityClearance",allowed ? row.min_clearance_m.toFixed(2)+" m" : "No route");
    text("authorityMargin",row.required_margin_m.toFixed(2)+" m");
  }

  // Retain a selected order, an imported file and keyboard focus on the way back.
  const filePage = location.protocol === "file:";
  let enteredFromOrder = false;
  function viewURL(open) {
    const url = new URL(location.href);
    if (filePage) {
      // Chrome permits same-document fragments on local HTML without reloading the file.
      url.hash = open ? "route-check" : "orders";
    } else {
      if (open) url.searchParams.set("view","route-check"); else url.searchParams.delete("view");
      url.hash = "";
    }
    return url;
  }
  function syncView(focus) {
    const query = new URLSearchParams(location.search);
    const open = location.hash === "#route-check" || (location.hash !== "#orders" && query.get("view") === "route-check");
    const changed = panel.hidden === open;
    $("orderReview").hidden = open; panel.hidden = !open;
    $("openRouteCheck").href = viewURL(true).href; $("backToOrders").href = viewURL(false).href;
    document.title = (open ? "QNX route check" : "Shift review")+" · LoadWise Rover";
    if (changed && focus) $(open ? "authorityTitle" : enteredFromOrder ? "openRouteCheck" : "shiftReviewTitle").focus();
  }
  for (const [id,opening] of [["openRouteCheck",true],["backToOrders",false]]) {
    $(id).addEventListener("click",event => {
      if (event.button || event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return;
      event.preventDefault();
      if (opening) enteredFromOrder = true;
      history.pushState(null,"",viewURL(opening));
      syncView(true);
    });
  }
  window.addEventListener("popstate",() => syncView(true));
  window.addEventListener("hashchange",() => syncView(true));
  text("authorityAgeLimit",data.policy_max_age_ms+" ms");
  text("authorityRun",data.run_id);
  text("authorityGuest",[data.guest_identity.system,data.guest_identity.release,data.guest_identity.processor].join(" "));
  text("authoritySurveyHash",data.site_sha256); text("authorityWireHash",data.wire_sha256); text("authorityElfHash",data.elf_sha256);
  for (const [button,row] of controls) {
    button.textContent = row.input_age_ms+" ms";
    button.addEventListener("click",() => selectCase(row));
  }
  drawSurvey(); selectCase(admit); syncView(false);
})();
