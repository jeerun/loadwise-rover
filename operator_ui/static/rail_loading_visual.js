/* West receiving berth. A metre-scale engineering cutaway drawn from the load-plan
   snapshot. The near rail and near hangers are sectioned away to reveal the freight. */
function mountRailLoadingVisual(container, spec) {
  const rail = spec.rail || spec;
  const car = rail.car;
  const station = rail.stations.find(item => item.id === "west");
  const vehicle = (spec.ground || spec.feeder)?.vehicle;
  const fork = vehicle?.fork;
  const fixture = spec.berth?.fixture_geometry;
  const [plateLength, plateWidth] = fixture?.lift_size_xy_m || [1.28, 1.06];
  const figure = document.createElement("figure");
  figure.className = "rail-cut";
  figure.innerHTML = `<div class="rail-cut-bar"><b>West loading berth</b>
    <span role="group" aria-label="Loading diagram view"><button type="button" aria-pressed="true">Cutaway</button><button type="button" aria-pressed="false">Plan</button></span></div>
    <canvas role="img" aria-label="Feeder, loading table and shuttle"></canvas>
    <figcaption><span class="rail-cut-feed"></span><span class="rail-cut-support"></span></figcaption>`;
  container.append(figure);
  const canvas = figure.querySelector("canvas");
  const ctx = canvas.getContext("2d");
  const buttons = [...figure.querySelectorAll("button")];
  const feedText = figure.querySelector(".rail-cut-feed"), supportText = figure.querySelector(".rail-cut-support");
  let state, plan = false, frame = 0, disposed = false;
  const shades = new Map();
  function tint(hex, gain) {
    const key = hex + gain;
    if (!shades.has(key)) {
      const color = parseInt(hex.slice(1), 16);
      const rgb = [16, 8, 0].map(s => Math.min(255, Math.round(((color >> s) & 255) * gain)));
      shades.set(key, "rgb(" + rgb.join(",") + ")");
    }
    return shades.get(key);
  }
  function render() {
    frame = 0;
    if (!state || !ctx || disposed) return;
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    if (canvas.width !== Math.round(w*dpr) || canvas.height !== Math.round(h*dpr)) {
      canvas.width = Math.round(w*dpr); canvas.height = Math.round(h*dpr);
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const baseX = state.lift.x_m, baseY = state.lift.y_m;
    const vehicleX = state.feeder.x_m - baseX, vehicleY = state.feeder.y_m - baseY;
    const deckX = state.shuttle.x_m - baseX, deckY = state.shuttle.y_m - baseY;
    const top = car.deck_top_m, halfL = car.length_m / 2, halfW = car.width_m / 2;
    const westX = station.x_m - baseX;
    const railMin = rail.track.x_m[0] - baseX, railMax = westX + halfL + .33;
    const heading = state.feeder.yaw_rad, cs = Math.cos(heading), sn = Math.sin(heading);
    const scene = [], labels = [];
    const unscaled = ([x,y,z]) => plan ? [x,-y] : [.943*x-.332*y,-.16*x-.455*y-.876*z];
    const depth = ([x,y,z]) => plan ? z : -.291*x-.826*y+.484*z;
    // Fixed framing preserves the visual scale while the AGV moves and the lift rises.
    const yStart = -(plateWidth/2 + (vehicle?.length_m || 1.85)/2 + .30);
    const bounds = [[-1.1,1.2,3.5], [railMax,1.1,4.05], [railMax,-1.1,0], [-.8,yStart-1,0], [railMin,1.1,4.05]];
    const coords = bounds.map(unscaled);
    const left = Math.min(...coords.map(p=>p[0])), right = Math.max(...coords.map(p=>p[0]));
    const north = Math.min(...coords.map(p=>p[1])), south = Math.max(...coords.map(p=>p[1]));
    const mx = w < 400 ? 15 : 25, my = w < 400 ? 12 : 16;
    const scale = Math.min((w-mx*2)/(right-left),(h-my*2)/(south-north));
    const ox = (w-scale*(left+right))/2, oy = (h-scale*(north+south))/2;
    const project = p => { const a=unscaled(p); return [ox+scale*a[0],oy+scale*a[1]]; };
    function path(points) {
      ctx.beginPath();
      for (let i=0;i<points.length;i++) {
        const p=project(points[i]); if(i) ctx.lineTo(...p); else ctx.moveTo(...p);
      }
    }
    function line(points, color, width=1, dash=[]) {
      path(points); ctx.strokeStyle=color; ctx.lineWidth=width; ctx.setLineDash(dash);ctx.stroke();ctx.setLineDash([]);
    }
    function flat(points, color) {path(points);ctx.closePath();ctx.fillStyle=color;ctx.fill();}
    function face(points, color) {
      scene.push({points,color,d:points.reduce((sum,p)=>sum+depth(p),0)/points.length});
    }
    function box(x,y,z,dx,dy,dz,color,yaw=0) {
      const c=Math.cos(yaw), s=Math.sin(yaw);
      const points=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([a,b])=>[x+(a*dx*c-b*dy*s)/2,y+(a*dx*s+b*dy*c)/2,z]);
      const up=points.map(([a,b])=>[a,b,z+dz]);
      face(up,tint(color,1.08));
      if (plan) return;
      for(let i=0;i<4;i++) {
        const j=(i+1)%4, ex=points[j][0]-points[i][0], ey=points[j][1]-points[i][1];
        if(-ey*.332+ex*.943>1e-6) face([points[i],points[j],up[j],up[i]],tint(color,.81-.13*ey/Math.hypot(ex,ey)));
      }
    }
    function label(p,text,color,dy=0,dx=0) {labels.push({p,text,color,dy,dx});}
    const background=ctx.createLinearGradient(0,0,w,h);
    background.addColorStop(0,"#15272c"); background.addColorStop(.52,"#223a40");background.addColorStop(1,"#13262b");
    ctx.fillStyle=background;ctx.fillRect(0,0,w,h);
    const floor=(a,b,c,d,color)=>flat([[a,b,0],[c,b,0],[c,d,0],[a,d,0]],color);
    floor(-1.08,yStart-.95,1.04,.62,"#31474a");
    floor(.84,-.97,railMax,.97,"#293e42");
    for(let x=-4;x<12;x++) line([[x,-9,0],[x,7,0]],"rgba(148,183,183,.12)",.8);
    for(let y=-8;y<8;y++) line([[-4,y,0],[12,y,0]],"rgba(148,183,183,.12)",.8);
    for(const side of [-1,1]) line([[side*.76,yStart-.45,0],[side*.76,-.82,0]],"#81948b",1,[5,5]);
    const shadow=(x,y,dx,dy)=>floor(x-dx/2,y-dy/2,x+dx/2,y+dy/2,"rgba(6,16,19,.29)");
    shadow(deckX+.06,deckY+.09,car.length_m,car.width_m);
    shadow(vehicleX,vehicleY-.22,vehicle?.width_m || .98,1.5);
    floor(-.72,-.59,.72,.60,"#0f2529");
    for(const x of [-.46,.46]){
      box(x,.65,0,.20,.18,.035,"#6d8986");
      box(x,.65,.035,.115,.105,top+.22,"#558784");
      box(x,.59,.035,.045,.019,top+.17,"#b1c6ba");
    }
    box(0,.67,top+.16,1.06,.14,.14,"#528583");
    const platform = state.lift.top_m;
    box(0,0,platform-.10,plateLength,plateWidth,.10,"#91b2a4");
    box((fixture?.pusher_center_offset_x_m ?? -.645)+state.pusher.stroke_m,0,platform+.065,
      fixture?.pusher_length_m || .06,.71,.25,"#e39a51");
    // Slice away the near beam/hangers in the cutaway; both rails are shown in plan.
    for(const side of plan ? [-1,1] : [1]) {
      const gy=side*rail.track.gauge_m/2;
      for(let x=railMin;x<railMax;x+=.66){
        const len=Math.min(.66,railMax-x), mid=x+len/2;
        box(mid,gy,rail.track.beam_bottom_m,len,.20,.035,"#76928f");
        box(mid,gy,rail.track.running_surface_m,len,.03,.165,"#607f7e");
        box(mid,gy,rail.track.beam_top_m-.024,len,.20,.024,"#91aaa1");
      }
    }
    for(const offset of car.bogie_center_offsets_x_m) {
      for(const side of plan ? [-1,1] : [1]){
        const y=deckY+side*.76, x=deckX+offset;
        box(x,y,car.bottom_m,.10,.065,.95,"#62837f");
        box(x,y,rail.track.running_surface_m,.51,.16,.14,"#789593");
      }
    }
    for(const side of [-1,1]){
      box(deckX,deckY+side*(halfW-.035),car.bottom_m,car.length_m,.07,top-car.bottom_m,"#588780");
    }
    for(const bay of car.pallets){
      const x=deckX+bay.offset_xy_m[0], y=deckY+bay.offset_xy_m[1];
      const bayLength=car.length_m/3, centerWidth=1.05;
      // Outer ledges frame the rollers. Keeping the opening clear in the drawn
      // deck also avoids a single long top face hiding a pallet runner in projection.
      for(const side of [-1,1]) {
        const edge=(car.width_m-centerWidth)/2;
        box(x,y+side*(centerWidth+edge)/2,car.bottom_m,bayLength-.004,edge,top-car.bottom_m-.023,"#697e78");
      }
      for(let i=-14;i<=14;i++){
        box(x+i*.045,y,top-.035,.041,centerWidth,.035,i%2?"#b2c6bf":"#92aaa7");
      }
      for(const side of [-1,1]) box(x,y+side*.66,top-.021,1.16,.034,.021,"#b28e64");
      const anchor=plan ? [x,y+.82,top] : [x,y-halfW,car.bottom_m];
      const secured=state.pallets.some(unit=>unit.slot_id===bay.id && unit.secured);
      label(anchor,bay.id+(secured?" ✓":""),secured?"#9fe2ce":state.active_slot_id===bay.id?"#ffba71":"#c2d2cd",plan?-10:10);
    }
    function truckBox(lateralX, lateralY, z, dx,dy,dz,color) {
      box(vehicleX+cs*lateralX-sn*lateralY,vehicleY+sn*lateralX+cs*lateralY,z,dx,dy,dz,color,heading);
    }
    function truckPoint(u,v,z) { return [vehicleX+cs*u-sn*v,vehicleY+sn*u+cs*v,z]; }
    function truckShell(u,z,length,width,height,chamfer,color) {
      const a=length/2,b=width/2,r=chamfer;
      const outline=[[-a,-b+r],[-a+r,-b],[a-r,-b],[a,-b+r],[a,b-r],[a-r,b],[-a+r,b],[-a,b-r]];
      const low=outline.map(([x,y])=>truckPoint(u+x,y,z));
      const high=outline.map(([x,y])=>truckPoint(u+.96*x,.94*y,z+height));
      face(high,tint(color,1.08));
      if(plan) return;
      for(let i=0;i<low.length;i++){
        const j=(i+1)%low.length,ex=low[j][0]-low[i][0],ey=low[j][1]-low[i][1];
        if(-ey*.332+ex*.943>0) face([low[i],low[j],high[j],high[i]],tint(color,.82-.15*ey/Math.hypot(ex,ey)));
      }
    }
    function wheel(u,v,r,width) {
      const faces=[-1,1].map(side=>Array.from({length:12},(_,i)=>{
        const a=i*Math.PI/6;return truckPoint(u+r*Math.cos(a),v+side*width/2,r+r*Math.sin(a));
      }));
      face(faces[0],"#334044");face(faces[1],"#334044");
      for(let i=0;i<12;i++){
        const j=(i+1)%12;face([faces[0][i],faces[0][j],faces[1][j],faces[1][i]],i<6?"#485557":"#1c2b2e");
      }
    }
    const bodyWidth=vehicle?.width_m || .98, heel=fork?.heel_x_m ?? -.05, tineLength=fork?.length_m || .80;
    for (const side of [-1,1]) {
      wheel(-.59,side*(bodyWidth*.5-.07),.085,.115);
      wheel(.54,side*.38,.055,.096);
      truckBox(.28,side*.38,.112,.91,.092,.069,"#546969");
    }
    truckBox(-.51,0,.105,.76,.75,.12,"#273d40");
    truckShell(-.51,.217,.80,bodyWidth*.86,.26,.09,"#45827e");
    truckShell(-.52,.477,.77,bodyWidth*.88,.057,.08,"#233a3d");
    truckShell(-.53,.534,.74,bodyWidth*.85,.12,.09,"#c9d4bf");
    truckShell(-.57,.654,.58,.69,.042,.07,"#a7b2a4");
    for(const side of [-1,1]) truckBox(-.898,side*.25,.52,.023,.13,.035,"#ffdc99");
    truckBox(-.62,0,.696,.22,.20,.13,"#334749");
    truckBox(-.62,0,.826,.17,.15,.097,"#dec089");
    truckBox(-.118,0,.15,.104,.65,.25,"#70918a");
    for(const offset of fork?.center_y_m || [-.23,.23]){
      const dz=fork?.thickness_m || .05;
      truckBox(heel+tineLength/2,offset,state.feeder.fork_top_m-dz,tineLength,fork?.width_m || .15,dz,"#c2d0c4");
    }
    for(const unit of state.pallets){
      if(!Number.isFinite(unit.x_m)||!Number.isFinite(unit.bottom_m)) continue;
      const x=unit.x_m-baseX,y=unit.y_m-baseY,z=unit.bottom_m;
      const active=unit.unit_id===state.active_unit_id, height=unit.height_m ?? .66;
      const [length,width]=unit.size_xy_m || [1.20,.80];
      const boardTop=Math.min(.14,height), binHeight=height-boardTop;
      for(const d of [-.46,0,.46]) box(x+d,y,z,.105,width,.105,"#b48f67");
      box(x,y,z+.105,length,width,boardTop-.105,"#ceb48b");
      if(unit.cargo_size_m) {
        const [cx,cy,cz]=unit.cargo_size_m;
        box(x,y,z+boardTop,cx,cy,cz,"#c29d70");
        box(x,y,z+boardTop+cz-.003,cx,Math.min(.047,cy*.12),.003,"#ddbd8a");
        box(x+.10*cx,y-cy/2-.002,z+boardTop+.25*cz,Math.min(.24,cx*.46),.004,Math.min(.11,cz*.4),"#e4dec9");
      } else if(binHeight>.001){
        const lid=Math.min(.018,binHeight);
        box(x,y,z+boardTop,length-.07,width-.06,binHeight,"#d29a63");
        box(x,y,z+height-lid,length-.064,width-.053,lid,"#e6b780");
        for(const d of [-.35,.35]) {
          box(x+d,y,z+height-.004,.035,width-.056,.004,"#596361");
          box(x+d,y-width/2+.029,z+boardTop,.035,.007,binHeight,"#596361");
        }
        box(x+.04,y-width/2+.024,z+boardTop+binHeight*.30,.28,.008,binHeight*.27,"#e1dfc9");
      }
      if(active) label([x,y,z+height],String(unit.unit_id),"#ffbf7c",-12);
    }
    scene.sort((a,b)=>a.d-b.d);
    for(const item of scene) flat(item.points,item.color);
    const truckLabel=state.feeder.id;
    label([vehicleX-.50*cs,vehicleY-.50*sn,.52],truckLabel,"#9fe2ce",13,-40);
    if(!plan) {
      const dimX=westX+halfL+.20, dimY=-halfW;
      line([[dimX,dimY,.04],[dimX,dimY,top]],"rgba(181,211,201,.58)",1,[3,4]);
      for(const z of [0,top]) line([[dimX-.09,dimY,z],[dimX+.09,dimY,z]],"#a9c3b8");
      label([dimX,dimY,top*.50],top.toFixed(2)+" m","#bbd2c5",0,27);
    }
    for(const {p,text,color,dy,dx} of labels){
      const q=project(p), font=w<420?10:12;
      ctx.font="600 "+font+"px ui-monospace, Consolas, monospace";
      const tw=ctx.measureText(text).width+9, th=font+6;
      const lx=Math.max(tw/2+2,Math.min(w-tw/2-2,q[0]+dx)),ly=Math.max(th/2+2,Math.min(h-th/2-2,q[1]+dy));
      if(dx) {
        ctx.strokeStyle=color;ctx.lineWidth=.8;ctx.beginPath();ctx.moveTo(...q);ctx.lineTo(lx,ly);ctx.stroke();
      }
      ctx.fillStyle="#19292c";ctx.fillRect(lx-tw/2,ly-th/2,tw,th);
      ctx.textAlign="center";ctx.textBaseline="middle";ctx.fillStyle=color;ctx.fillText(text,lx,ly);
    }
  }
  function requestDraw() {
    if (frame || disposed) return;
    frame = window.requestAnimationFrame(render);
  }
  function choosePlan(next) {
    plan=next;
    buttons.forEach((b,i)=>b.setAttribute("aria-pressed",String(i===Number(plan))));
    requestDraw();
  }
  const chooseCut=()=>choosePlan(false), chooseTop=()=>choosePlan(true);
  buttons[0].addEventListener("click",chooseCut);buttons[1].addEventListener("click",chooseTop);
  const observer=typeof ResizeObserver!=="undefined" ? new ResizeObserver(requestDraw) : null;
  observer?.observe(canvas);
  window.addEventListener("resize",requestDraw);
  return {
    update(snapshot) {
      state=snapshot;
      const active=state.pallets.find(p=>p.unit_id===state.active_unit_id);
      const feeder=state.feeder.id+" · Low-lift pallet AGV";
      const support=active ? active.unit_id+" → "+active.slot_id+" · "+String(active.support).replaceAll("_"," ") : state.secured_count+" / "+car.pallets.length+" secured";
      if(feedText.textContent!==feeder) feedText.textContent=feeder;
      if(supportText.textContent!==support) {
        supportText.textContent=support;canvas.setAttribute("aria-label",feeder+". "+support);
      }
      requestDraw();
    },
    destroy() {
      disposed=true;observer?.disconnect();window.removeEventListener("resize",requestDraw);
      if(frame) window.cancelAnimationFrame(frame);
      buttons[0].removeEventListener("click",chooseCut);buttons[1].removeEventListener("click",chooseTop);
      figure.remove();
    }
  };
}
