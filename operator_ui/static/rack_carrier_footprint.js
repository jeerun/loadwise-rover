// The control packet and the force readings have a common Gazebo tick.
// A wheel center is a geometric reference even when its wrench is missing.
function floorSample(row, data) {
  const forces = data.newtons[row.seq - data.first];
  if (!forces || Math.round(row.t*1e9) !== row.seq*Math.round(data.dt*1e9))
    throw Error("Wrong control instant");
  const cg = [0, 0, 0];
  for (const [group, links] of Object.entries(data.links)) {
    links.forEach(([mass, u, v, w], index) => {
      const [x, y, z, a, b, c, d] = row.poses[group][index];
      const i = 2*(b*w-c*v), j = 2*(c*u-a*w), k = 2*(a*v-b*u);
      cg[0] += mass*(x+u+d*i+b*k-c*j);
      cg[1] += mass*(y+v+d*j+c*i-a*k);
      cg[2] += mass*(z+w+d*k+a*j-b*i);
    });
  }
  const center = cg.map(x => x/data.kg);
  const hubs = ["fl", "fr", "rl", "rr"].map(id => row.poses.rover[data.order.indexOf("wheel_"+id)]);
  const [fl, fr, rl, rr] = hubs;
  const edge = (p, q) => {
    const dx = q[0]-p[0], dy = q[1]-p[1];
    return (dx*(center[1]-p[1])-dy*(center[0]-p[0]))/Math.hypot(dx, dy);
  };
  // Front, right, left, rear in truck coordinates, regardless of camera angle.
  const margins = [edge(fr, fl), edge(rr, fr), edge(fl, rl), edge(rl, rr)];
  const width = Math.hypot(fl[0]-fr[0], fl[1]-fr[1]);
  const a = (fl[0]-fr[0])/width, b = (fl[1]-fr[1])/width;
  // Center the front axle at the top. Use one scale for both axes.
  const top = p => {
    const x = p[0]-(fl[0]+fr[0])/2, y = p[1]-(fl[1]+fr[1])/2;
    return [120-139*(a*x+b*y), 24-139*(b*x-a*y)];
  };
  return {center, hubs, margins, forces, top};
}

window.mountReachFloor = function(hud, turn, rig) {
  const {meta, order} = turn;
  if (!turn.native || turn.key!=="native-high" || meta.id!==evidence.run ||
      meta.dt!==evidence.dt || meta.world!==evidence.world || meta.floor!==evidence.floor ||
      meta.request!==evidence.first*meta.dt || Math.round((meta.stop+1.5)/meta.dt)!==evidence.last ||
      !Object.entries(meta.files).every(([path,digest])=>evidence.files[path]===digest) ||
      order.join()!==evidence.order.join() || evidence.links.rover.length!==order.length ||
      evidence.newtons.length!==evidence.last-evidence.first+1 ||
      !evidence.newtons.every(list=>list.length===4 && list.every(n=>n===null || Number.isFinite(n)&&n>=0)) ||
      Math.abs(Object.values(evidence.links).flat().reduce((m,v)=>m+v[0],0)-evidence.kg)>1e-7)
    throw Error("Different footprint recording");

  const start = floorSample(turn.values[evidence.first-1],evidence);
  if(!start.forces.every(v=>v>0) || !start.margins.every(v=>v>0))
    throw Error("Check the stationary sample before presenting it");
  const style = document.createElement("style");
  style.textContent = sheet;
  document.head.append(style);
  const layer = document.createElement("div");
  layer.className = "reachFloor";
  const diamond = '<path d="M0 -7 7 0 0 7 -7 0Z" fill="#ffbd73" stroke="#0b1c25" stroke-width="2"/>';
  const keys = ["Front left", "Front right", "Rear left", "Rear right"];
  layer.innerHTML = `
    <svg class="floorDrop" preserveAspectRatio="none" aria-hidden="true">
      <path class="floorOutline"/>
      <path class="plumbShadow"/><path class="plumbLine"/>
      <circle r="4" fill="#ffbf77" stroke="#13232d"/>
      <g>${diamond}</g>
    </svg>
    <aside class="floorBox" aria-label="Weight distribution, top view">
      <button type="button" aria-controls="reachFootprint" aria-expanded="true">
        <span><i></i> Center of mass</span><b></b>
        <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 6l5 5 5-5" fill="none" stroke="currentColor" stroke-width="1.7"/></svg>
      </button>
      <div id="reachFootprint">
        <div class="groundPlan">
          <div>Wheel loads <span>Gazebo · N</span></div>
          <svg viewBox="0 0 240 148" role="img">
            <path class="floorOutline"/>
            <text x="120" y="12" text-anchor="middle">Front</text>
            <text x="120" y="144" text-anchor="middle">Rear</text>
            ${keys.map((key,i)=>`<g data-corner="${i}">
              <circle class="floorRing" r="13"/><circle class="floorLoad"/>
              <text x="${i%2?23:-23}" y="5" text-anchor="${i%2?'start':'end'}"></text>
            </g>`).join("")}
            <path class="floorGuides"/>
            <g class="floorCG">${diamond}</g>
          </svg>
          <div class="floorNote"></div>
        </div>
        <div class="floorMargins">
          <div>To front axle <b></b></div>
          <div>To right edge <b></b></div>
          <div>To left edge <b></b></div>
          <div>To rear axle <b></b></div>
          <p></p>
        </div>
      </div>
    </aside>`;
  hud.append(layer);
  const el = sel => layer.querySelector(sel);
  const toggle = el("button"), details = el("#reachFootprint");
  const plan = el(".groundPlan svg"), overlay = el(".floorDrop");
  const corners = [...plan.querySelectorAll("[data-corner]")];
  const distances = [...layer.querySelectorAll(".floorMargins b")];
  const path = points => "M"+[0,1,3,2].map(i=>points[i].join(" ")).join(" L")+" Z";
  const put = (mark, p) => mark.setAttribute("transform","translate("+p.join(" ")+")");
  const move = open => {
    toggle.setAttribute("aria-expanded",String(open));
    details.hidden = !open;
    layer.classList.toggle("showPlan",open);
  };
  toggle.onclick = () => move(details.hidden);
  let compact = null;
  function hide() {
    compact=null;
    layer.hidden=true;
    hud.classList.remove("hasFloor");
  }
  hide();
  function paint(row,project,w,h) {
    const {center,hubs,forces,margins,top} = floorSample(row,evidence);
    const small = w < 760 || h < 560;
    if (compact!==small) {
      compact=small;
      layer.classList.toggle("floorMini",small);
      move(!small);
    }
    layer.hidden=false;
    hud.classList.add("hasFloor");
    layer.classList.toggle("floorShort",h<310 || w<360);
    layer.classList.toggle("floorTiny",h<245);
    const floor = p => project(p[0],p[1],meta.floor);
    const drop = floor(center), dot = project(...center);
    const poly = hubs.map(top), point = top(center);
    layer.dataset.seq=row.seq;
    layer.dataset.run=meta.id;
    overlay.setAttribute("viewBox",`0 0 ${w} ${h}`);
    el(".floorDrop .floorOutline").setAttribute("d",path(hubs.map(floor)));
    for (const line of overlay.querySelectorAll(".plumbLine,.plumbShadow"))
      line.setAttribute("d","M"+dot.join(" ")+" L"+drop.join(" "));
    put(overlay.querySelector("circle"),drop);
    put(overlay.querySelector("g"),dot);
    put(el(".floorCG"),point);
    el(".floorGuides").setAttribute("d",`M${point[0]} 24 V${point[1]} H${poly[1][0]}`);
    el(".groundPlan .floorOutline").setAttribute("d",path(poly));
    const height = (center[2]-meta.floor).toFixed(3)+" m";
    el("button b").textContent=height;
    toggle.setAttribute("aria-label","Center of mass height "+height+". Floor view and wheel loads");
    const description=[];
    corners.forEach((node,i)=>{
      put(node,poly[i]);
      const force = forces[i];
      const label = force===null ? "—" : force>0 && force<.05 ? "<0.1" : force.toFixed(1);
      node.classList.toggle("noPacket",force===null);
      node.querySelector("text").textContent=label;
      node.querySelector(".floorLoad").setAttribute("r",force===null?0:Math.sqrt(force)*.30);
      description.push(keys[i]+(force===null?" no reading":" "+label+" N"));
    });
    plan.setAttribute("aria-label","Wheel loads. "+description.join(", "));
    el(".floorNote").textContent=forces.includes(null)?"— No reading here":"◆ Projected center";
    distances.forEach((node,i)=>{node.textContent=Math.round(1000*margins[i])+" mm";});
    const dropMm = Math.round(1000*(start.center[2]-center[2]));
    el(".floorMargins p").textContent=row.seq===evidence.first ?
      `All four wheels carry weight. ${rig.ballast[0]} kg at the rear offsets the load.` :
      row.reason==="SET_TRAVEL_HEIGHT" ? `QNX holds travel. The center of mass has dropped ${dropMm} mm.` :
      row.seq===Math.round(meta.admit/meta.dt) ? `The center is now ${dropMm} mm lower. QNX grants travel.` :
      "The point shows gravity only. Braking shifts the wheel loads.";
  }
  return {paint,hide};
};
