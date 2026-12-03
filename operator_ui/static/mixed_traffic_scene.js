/* Z-up metres. Each view reads the same two footprint-centre poses from the crossing model. */
window.createMixedTrafficScene = function createMixedTrafficScene(canvas, layout) {
  "use strict";
  const site = layout.site || layout;
  const nodes = Object.fromEntries(site.nodes.map(n => [n.id, n.xy_m]));
  const [crossX, crossY] = nodes.hi_d;
  const stopY = window.LoadWiseMixedTraffic.config.stopBarY;
  const [, , south, north] = site.court_bounds_xy_m;
  const T = window.THREE;
  let renderer;
  try {
    if (T) renderer = new T.WebGLRenderer({canvas, antialias: true, alpha: false, powerPreference: "high-performance"});
  } catch { /* A plan frame is available when WebGL creation fails. */ }

  if (!renderer) {
    const ctx = canvas.getContext("2d");
    return {mode: "plan", dispose() {}, render(s) {
      const w = canvas.clientWidth, h = canvas.clientHeight;
      if (!ctx || !w || !h) return;
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      if (canvas.width !== Math.round(w * ratio) || canvas.height !== Math.round(h * ratio)) {
        canvas.width = Math.round(w * ratio); canvas.height = Math.round(h * ratio);
      }
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      const k = Math.min(w / 17.6, h / 8.9);
      const X = x => w / 2 + (x - crossX) * k, Y = y => h / 2 - (y - (north + south) / 2) * k;
      ctx.fillStyle = "#213337"; ctx.fillRect(0, 0, w, h);
      ctx.fillStyle = "#475455"; ctx.fillRect(0, Y(north), w, (north - south) * k);
      ctx.strokeStyle = "#c0a766"; ctx.lineWidth = Math.max(1, k * .045);
      for (const y of [north - .20, south + .20]) {
        ctx.beginPath(); ctx.moveTo(0, Y(y)); ctx.lineTo(w, Y(y)); ctx.stroke();
      }
      ctx.fillStyle = "#838982";
      for (const f of site.fixtures || []) {
        const [x, y] = f.center_xy_m, [a, b] = f.size_m;
        ctx.fillRect(X(x - a/2), Y(y + b/2), a*k, b*k);
      }
      ctx.fillStyle = "#fff0d1"; ctx.fillRect(X(crossX - .75), Y(stopY), 1.5*k, Math.max(2,.09*k));
      ctx.font = "600 12px system-ui"; ctx.textAlign = "center";
      ctx.fillText("PACKING D", X(crossX), Y(north + .20));
      for (const [b, color] of [[s.truck, "#db8e43"], [s.robot, "#74c5bf"]]) {
        if (!b) continue;
        ctx.save(); ctx.translate(X(b.x), Y(b.y)); ctx.rotate(-b.yaw);
        const l=b.lengthM*k, d=b.widthM*k;
        ctx.fillStyle=color; ctx.fillRect(-l/2,-d/2,l,d);
        ctx.fillStyle="#23343b"; ctx.fillRect(l*.15,-d*.38,l*.20,d*.76);
        ctx.fillStyle="#f8edbd"; ctx.fillRect(l*.43,-d*.39,Math.max(1,l*.035),d*.13);
        ctx.fillRect(l*.43,d*.26,Math.max(1,l*.035),d*.13); ctx.restore();
      }
    }};
  }

  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.65));
  renderer.outputColorSpace = T.SRGBColorSpace;
  renderer.toneMapping = T.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.02;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFSoftShadowMap;
  const world = new T.Scene();
  world.background = new T.Color(0xb7cbd0);
  world.fog = new T.FogExp2(0xc4d2d1, .027);
  const sky = new T.HemisphereLight(0xe0edff, 0x9c9382, 1.48);
  sky.position.set(0,0,1); world.add(sky);
  const sun = new T.DirectionalLight(0xffe4bd, 2.35);
  sun.position.set(crossX-12, crossY-9, 15);
  sun.target.position.set(crossX, crossY, 0);
  sun.castShadow = true; sun.shadow.mapSize.set(1024,1024);
  Object.assign(sun.shadow.camera, {left:-10, right:10, top:8, bottom:-8, near:4, far:43});
  sun.shadow.camera.updateProjectionMatrix(); sun.shadow.normalBias=.01; sun.shadow.bias=-.0002;
  world.add(sun, sun.target);
  const geometries = new Set(), materials = new Set(), textures = new Set();
  function geometry(g) { geometries.add(g); return g; }
  function surface(name, color, roughness=.58, metalness=.08, extra={}) {
    const m = new T.MeshStandardMaterial({name,color,roughness,metalness,...extra}); materials.add(m); return m;
  }
  const charcoal=surface("Powder coated steel",0x283b41,.49,.36), steel=surface("Zinc plated steel",0x9facab,.4,.48);
  const teal=surface("Carrier enamel",0x278382,.35,.30), pearl=surface("Machinery ivory",0xdddac9,.44,.22);
  const orange=surface("Tug enamel",0xd7853f,.39,.30), amber=surface("Protective paint",0xddab55,.62,.09);
  const rubber=surface("Moulded rubber",0x222929,.88,.025), black=surface("Sensor glass",0x18292c,.25,.28);
  const light=surface("Running light",0xffedcf,.31,.09,{emissive:0xffddac,emissiveIntensity:.45});
  const glass=surface("Laminated cab glazing",0xadcfcf,.21,.15,{transparent:true,opacity:.19,depthWrite:false,side:T.DoubleSide});
  const timber=surface("Pallet timber",0xa38058,.85,.01), kraft=surface("Shipping carton",0xb7996f,.92,.01);
  const wall=surface("Insulated dock cladding",0x879c9a,.68,.17), panel=surface("Dock doors",0x536a6c,.63,.23);
  const painted=surface("Alkyd line marking",0xd7c391,.80,.01), tape=surface("Packing tape",0xd8b482,.65,.09);
  const cube=geometry(new T.BoxGeometry(1,1,1)), cylinder=geometry(new T.CylinderGeometry(1,1,1,24));
  const ball=geometry(new T.SphereGeometry(1,16,10)), plane=geometry(new T.PlaneGeometry(1,1));
  const transform=new T.Object3D(), unitY=new T.Vector3(0,1,0);
  // All stationary parts of each body are batched. Wheel hubs have their own
  // link, and advance only by the distance travelled by their parent.
  function builder(parent) {
    const bins=new Map();
    function add(g,m,x,y,z,a,b,c,q) {
      const key=g.id+"/"+m.id;
      if (!bins.has(key)) bins.set(key,{g,m,rows:[]});
      transform.position.set(x,y,z); transform.scale.set(a,b,c);
      if (q) transform.quaternion.copy(q); else transform.quaternion.identity();
      transform.updateMatrix(); bins.get(key).rows.push(transform.matrix.clone());
    }
    function box(m,x,y,z,a,b,c) {add(cube,m,x,y,z,a,b,c);}
    function strut(m,a,b,r,round=true) {
      const A=new T.Vector3(...a), B=new T.Vector3(...b), delta=B.clone().sub(A), len=delta.length();
      if (!len) return;
      const q=new T.Quaternion().setFromUnitVectors(unitY,delta.divideScalar(len));
      A.lerp(B,.5);add(round?cylinder:cube,m,A.x,A.y,A.z,r,len,r,q);
    }
    function finish() {
      for (const {g,m,rows} of bins.values()) {
        const item=new T.InstancedMesh(g,m,rows.length);
        rows.forEach((r,i)=>item.setMatrixAt(i,r));
        item.castShadow=!m.transparent && g!==plane; item.receiveShadow=!m.transparent;
        parent.add(item);
      }
    }
    return {add,box,strut,finish};
  }
  function hull(parent,mat,levels) {
    // Horizontal chamfered rings produce the rolled shoulders of a cast body.
    const rings=levels.map(([z,lo,hi,w,c])=>[[lo,-w/2+c,z],[lo+c,-w/2,z],[hi-c,-w/2,z],[hi,-w/2+c,z],
      [hi,w/2-c,z],[hi-c,w/2,z],[lo+c,w/2,z],[lo,w/2-c,z]]);
    const pos=[]; const tri=(a,b,c)=>pos.push(...a,...b,...c);
    for(let i=1;i<rings.length;i++)for(let j=0;j<8;j++){
      const k=(j+1)%8,a=rings[i-1],b=rings[i];tri(a[j],a[k],b[k]);tri(a[j],b[k],b[j]);
    }
    for(let j=1;j<7;j++){tri(rings[0][0],rings[0][j+1],rings[0][j]);tri(rings.at(-1)[0],rings.at(-1)[j],rings.at(-1)[j+1]);}
    const g=geometry(new T.BufferGeometry());g.setAttribute("position",new T.Float32BufferAttribute(pos,3));g.computeVertexNormals();
    const m=new T.Mesh(g,mat);m.castShadow=m.receiveShadow=true;parent.add(m);
  }
  function paintTexture(w,h,draw) {
    const c=document.createElement("canvas"); c.width=w; c.height=h; draw(c.getContext("2d"),w,h);
    const t=new T.CanvasTexture(c);t.colorSpace=T.SRGBColorSpace;t.anisotropy=4;textures.add(t);return t;
  }
  // A small sky/yard radiance map gives painted steel, zinc and glass something
  // to reflect. THREE prefilters it on first use, shared by both cameras.
  const environment=paintTexture(256,128,(ctx,w,h)=>{
    const g=ctx.createLinearGradient(0,0,0,h);
    for(const [at,tone] of [[0,"#97b8ce"],[.34,"#dce7e8"],[.50,"#cecfbd"],[.64,"#848a7c"],[1,"#696a60"]])g.addColorStop(at,tone);
    ctx.fillStyle=g;ctx.fillRect(0,0,w,h);
    for(const x of [13,85,187]){ctx.fillStyle="#f3efe0";ctx.fillRect(x,40,26,14);ctx.fillStyle="#79878b";ctx.fillRect(x,57,35,7);}
  });
  environment.mapping=T.EquirectangularReflectionMapping;world.environment=environment;
  // World-metre UVs give concrete aggregate the same scale across slabs and cameras.
  const floorMap=paintTexture(256,256,(ctx,w,h)=>{
    const p=ctx.createImageData(w,h);let seed=80624;
    for(let y=0;y<h;y++)for(let x=0;x<w;x++){
      seed=(Math.imul(seed,1664525)+1013904223)>>>0;
      const n=((seed/4294967296)-.5)*23+3.2*Math.sin(x*2*Math.PI/128+Math.sin(y*2*Math.PI/64))+2.8*Math.cos(y*2*Math.PI/128);
      const i=4*(y*w+x);p.data[i]=151+n;p.data[i+1]=157+n;p.data[i+2]=153+n;p.data[i+3]=255;
    } ctx.putImageData(p,0,0);
  });
  floorMap.wrapS=floorMap.wrapT=T.RepeatWrapping;
  function slab(x,y,w,d,color,z) {
    const g=geometry(new T.PlaneGeometry(w,d)),uv=g.getAttribute("uv"),pos=g.getAttribute("position");
    for(let i=0;i<uv.count;i++)uv.setXY(i,(pos.getX(i)+x)/2,(pos.getY(i)+y)/2);
    const m=surface("Sealed industrial slab",color,.73,.055,{map:floorMap});
    const floor=new T.Mesh(g,m);floor.position.set(x,y,z);floor.receiveShadow=true;world.add(floor);
  }
  const [west,east]=site.bounds_xy_m;
  slab((west+east)/2,(south+north)/2,east-west+19,45,0xe9e4cd,-.018);
  slab((west+east)/2,(south+north)/2,east-west,north-south,0x848f91,-.004);
  const staticKit=builder(world), cutaway=new T.Group();world.add(cutaway);const frontKit=builder(cutaway);
  for (const y of [south+.15,north-.15]) {
    for (let x=west+.5;x<east;x+=1.85) {
      if (site.portals.some(p=>Math.abs(p.xy_m[1]-y)<.3 && Math.abs(p.xy_m[0]-x)<p.width_m*.5+.33)) continue;
      staticKit.box(painted,x,y,.002,.95,.033,.004);
    }
  }
  for(let x=west+2.4;x<east;x+=3.2)staticKit.box(panel,x,(north+south)/2,.001,.013,north-south-.03,.002);
  staticKit.box(pearl,crossX,stopY,.007,1.50,.09,.008);
  const legend=paintTexture(384,142,(c,w,h)=>{
    c.fillStyle="#f0e9d3";c.textAlign="center";c.textBaseline="middle";c.font="bold 119px Arial";c.fillText("STOP",w/2,h/2,w-22);
  });
  const stopInk=surface("Approach stencil",0xd8d0b9,.87,.01,{map:legend,transparent:true,alphaTest:.4,depthWrite:false});
  const stencil=new T.Mesh(plane,stopInk);
  stencil.scale.set(1.13,.40,1);stencil.position.set(crossX,stopY-.39,.010);world.add(stencil);
  for(const side of [-1,1]){
    for(const offset of [.24,.74,1.24])staticKit.box(painted,crossX+side*.746,stopY-offset,.006,.040,.28,.006);
  }
  for(const x of [crossX-5.15,crossX+4.15]){
    staticKit.box(painted,x,crossY,.005,.77,.049,.006);
    for(const side of [-1,1]){
      const a=[x+.36,crossY,.005],b=[x+.14,crossY+side*.13,.005];
      staticKit.strut(painted,a,b,.030,false);
    }
  }
  function sign(parent,text,x,y,z,w,h,normal,color="#dae2db",sub="") {
    const map=paintTexture(576,192,(c,W,H)=>{
      c.fillStyle="#243e43";c.fillRect(0,0,W,H);c.fillStyle="#e4a75c";c.fillRect(0,0,10,H);
      c.fillStyle=color;c.font="bold "+(sub?"77":"101")+"px Arial";c.fillText(text,29,sub?96:132,W-46);
      if(sub){c.font="30px Arial";c.fillText(sub,31,155,W-50);}
    });
    const m=new T.Mesh(plane,surface("Printed "+text,0xffffff,.62,.055,{map}));
    m.scale.set(w,h,1);m.position.set(x,y,z);
    const n=new T.Vector3(...normal),up=new T.Vector3(0,0,1);
    m.quaternion.setFromRotationMatrix(new T.Matrix4().makeBasis(up.clone().cross(n),up,n));
    parent.add(m);
  }
  // Registered doors interrupt the façade at their actual clear openings.
  for (const bank of site.banks) {
    const [lo,hi,b,t]=bank.bounds_xy_m, back=b>=north-.01, y=back?b:t;
    const indoor=back?1:-1, kit=back?staticKit:frontKit;
    const portals=site.portals.filter(p=>p.axis==="y" && Math.abs(p.xy_m[1]-y)<.03 && p.xy_m[0]>lo && p.xy_m[0]<hi).sort((a,b)=>a.xy_m[0]-b.xy_m[0]);
    let start=lo+.02;
    function skin(a,b) {
      if(b-a<.08)return;
      const n=Math.ceil((b-a)/2.3),step=(b-a)/n;
      for(let i=0;i<n;i++){
        const cx=a+step*(i+.5);kit.box(wall,cx,y+indoor*.08,1.15,step-.025,.12,2.22);
        kit.box(charcoal,cx,y+indoor*.035,.14,step-.015,.146,.27);
        kit.box(panel,cx,y+indoor*.10,2.73,step-.05,.075,.85);
        for(const zz of [2.29,2.69,3.20])kit.box(steel,cx,y+indoor*.035,zz,step,.048,.043);
        for(let j=1;j<9;j++)kit.box(wall,a+(i+j/9)*step,y+indoor*.009,1.20,.025,.021,2.03);
        kit.box(charcoal,a+step*i+.025,y,1.69,.063,.15,3.33);
      }
    }
    for(const p of portals) {
      const [px]=p.xy_m,half=p.width_m/2;skin(start,px-half-.1);start=px+half+.1;
      for (const sx of [-1,1]){
        kit.box(charcoal,px+sx*(half+.05),y,1.46,.10,.18,2.92);
        staticKit.strut(amber,[px+sx*(half+.18),y-indoor*.15,.02],[px+sx*(half+.18),y-indoor*.15,.69],.046);
        staticKit.strut(charcoal,[px+sx*(half+.18),y-indoor*.15,.47],[px+sx*(half+.18),y-indoor*.15,.51],.047);
      }
      kit.box(charcoal,px,y,p.height_m+.12,p.width_m+.21,.15,.20);
      if(p.id==="north_d")sign(world,"PACKING D",px,y-.102,p.height_m+.13,1.44,.38,[0,-1,0],"#e9e7d5","MATERIAL HANDOFF");
    }
    skin(start,hi-.02);
    // Stock and cross-bracing behind the open bays give drivers real depth cues.
    for(let x=lo+1.5;x<hi-1;x+=3.4){
      const yy=y+indoor*3.4;
      for(const dx of [-1.38,1.38])for(const dy of [-.41,.41])kit.box(charcoal,x+dx,yy+dy,1.38,.066,.065,2.74);
      for(const z of [.32,1.46,2.55]){
        kit.box(timber,x,yy,z,2.77,.87,.065);
        for(const sy of [-1,1])kit.box(orange,x,yy+sy*.419,z-.045,2.84,.058,.12);
        for(const j of [-1,0,1]){
          const cx=x+j*.84;kit.box(kraft,cx,yy,z+.24,.71,.68,.41);
          kit.box(tape,cx,yy,z+.446,.085,.69,.006);
        }
      }
    }
  }
  for (const f of site.fixtures || []) {
    const [x,y]=f.center_xy_m,[w,d,h]=f.size_m;
    for(const sx of [-1,1])for(const sy of [-1,1])staticKit.box(charcoal,x+sx*(w/2-.10),y+sy*(d/2-.038),h/2,.052,.049,h);
    if(f.kind==="roller"){
      for(let dx=-w/2+.06;dx<w/2;dx+=.11)staticKit.strut(steel,[x+dx,y-d/2+.02,h-.018],[x+dx,y+d/2-.02,h-.018],.031);
      for(const sy of [-1,1])staticKit.box(teal,x,y+sy*(d/2-.024),h-.062,w,.043,.107);
    } else staticKit.box(timber,x,y,h-.037,w,d,.074);
  }
  staticKit.finish(); frontKit.finish();

  const wheelAxes=[];
  function wheels(body,positions,radius,width) {
    for(const [x,y] of positions) {
      const wheel=new T.Group(),kit=builder(wheel);
      wheel.position.set(x,y,radius);body.add(wheel);
      kit.add(cylinder,rubber,0,0,0,radius,width,radius);
      const side=Math.sign(y);
      kit.add(cylinder,charcoal,0,side*(width/2+.001),0,radius*.70,.006,radius*.70);
      kit.add(cylinder,steel,0,side*(width/2+.006),0,radius*.39,.007,radius*.39);
      for(let i=0;i<6;i++){
        const a=i*Math.PI/3;kit.add(cylinder,charcoal,radius*.26*Math.sin(a),side*(width/2+.012),radius*.26*Math.cos(a),radius*.041,.006,radius*.041);
      }
      kit.finish();wheelAxes.push({body,wheel,radius});
    }
  }
  function contact(body,l,w) {
    const map=paintTexture(128,64,(c,W,H)=>{
      c.save();c.scale(W/2,H/2);const g=c.createRadialGradient(1,1,.14,1,1,1);
      g.addColorStop(0,"rgba(10,16,18,.49)");g.addColorStop(.68,"rgba(10,16,18,.28)");g.addColorStop(1,"rgba(10,16,18,0)");
      c.fillStyle=g;c.fillRect(0,0,2,2);c.restore();
    });
    const mat=new T.MeshBasicMaterial({map,transparent:true,depthWrite:false,toneMapped:false});materials.add(mat);
    const shade=new T.Mesh(plane,mat);shade.position.z=.009;shade.scale.set(l*1.18,w*1.18,1);body.add(shade);
  }
  const robot=new T.Group();robot.name="Loaded court carrier";world.add(robot);
  hull(robot,charcoal,[[.080,-.51,.51,.47,.052],[.145,-.55,.55,.55,.083],[.218,-.53,.53,.56,.075]]);
  hull(robot,teal,[[.19,-.53,.53,.55,.060],[.29,-.54,.53,.57,.068],[.345,-.48,.48,.52,.047]]);
  const rkit=builder(robot);rkit.box(pearl,0,0,.356,.89,.48,.041);
  rkit.box(black,.529,0,.245,.018,.356,.072);
  for(const y of [-.188,.188])rkit.box(light,.524,y,.283,.022,.065,.018);
  for(const y of [-.239,.239])rkit.box(charcoal,-.045,y,.400,.70,.025,.066);
  rkit.box(orange,-.054,0,.574,.68,.446,.330);
  rkit.box(charcoal,-.054,0,.745,.688,.452,.030);
  for(const x of [-.27,.16])for(const s of [-1,1])rkit.box(steel,x,s*.223,.683,.051,.011,.084);
  // Wide-angle inspection head on the rear shoulder. Its aperture clears the
  // load on the outboard side and stays below the declared 0.76 m overall height.
  const optic={x:-.423,y:-.257,z:.731,pitch:9*Math.PI/180};
  rkit.box(charcoal,-.454,optic.y,.537,.039,.038,.386);
  rkit.box(pearl,-.444,optic.y,.723,.058,.068,.072);
  rkit.box(black,optic.x+.007,optic.y,optic.z,.006,.047,.035);
  rkit.finish(); wheels(robot,[[-.332,-.256],[-.332,.256],[.331,-.256],[.331,.256]],.113,.073);contact(robot,1.10,.60);
  sign(robot,"LW / 04",-.054,-.225,.590,.335,.112,[0,-1,0]);

  const truck=new T.Group();truck.name="Human-driven electric works truck";world.add(truck);
  hull(truck,charcoal,[[.215,-1.72,1.67,1.07,.13],[.36,-1.8,1.80,1.26,.12],[.56,-1.77,1.74,1.30,.11]]);
  hull(truck,orange,[[.47,.016,1.68,1.30,.080],[.63,-.012,1.76,1.40,.094],[.80,.034,1.65,1.35,.13]]);
  const kit=builder(truck);
  kit.box(steel,-.83,0,.606,1.81,1.35,.068);
  for(let i=0;i<9;i++)kit.box(timber,-1.65+i*.201,0,.653,.192,1.31,.045);
  for(const s of [-1,1]){
    kit.box(charcoal,-.84,s*.686,.735,1.84,.053,.207);
    kit.box(orange,-.84,s*.714,.77,1.80,.019,.115);
    kit.box(steel,.579,s*.662,.483,.62,.14,.067);
  }
  kit.box(kraft,-.922,0,.925,1.16,.96,.494);
  for(const x of [-1.32,-.51]){
    kit.box(tape,x,0,1.177,.065,.97,.012);
    for(const sy of [-1,1])kit.box(tape,x,sy*.483,.931,.065,.013,.497);
  }
  // Slim pillars and laminated glass preserve a sight line to the driver.
  for(const s of [-1,1]){
    kit.strut(charcoal,[.165,s*.628,.74],[.232,s*.582,1.906],.047,false);
    kit.strut(charcoal,[1.545,s*.628,.78],[1.278,s*.582,1.906],.052,false);
    kit.strut(steel,[.166,s*.632,1.04],[1.487,s*.632,1.04],.032,false);
    kit.box(orange,.205,s*.647,.93,.11,.027,.32);
  }
  function pane(points) {
    const g=geometry(new T.BufferGeometry());g.setAttribute("position",new T.Float32BufferAttribute(points.flat(),3));g.setIndex([0,1,2,0,2,3]);g.computeVertexNormals();
    truck.add(new T.Mesh(g,glass));
  }
  pane([[1.49,-.615,1.05],[1.49,.615,1.05],[1.273,.578,1.895],[1.273,-.578,1.895]]);
  for(const s of [-1,1])pane([[.197,s*.624,1.055],[1.479,s*.624,1.055],[1.26,s*.575,1.895],[.231,s*.575,1.895]]);
  hull(truck,pearl,[[1.893,.16,1.34,1.25,.07],[1.947,.145,1.35,1.29,.07],[2.00,.23,1.29,1.19,.075]]);
  kit.box(charcoal,1.742,0,.55,.10,1.21,.091);
  kit.box(black,1.71,0,.687,.059,.53,.122);
  for(const s of [-1,1]){
    kit.box(light,1.694,s*.490,.722,.088,.188,.068);
    kit.box(orange,-1.726,s*.573,.535,.073,.16,.062);
  }
  const uniform=surface("Driver coveralls",0x274851,.86,.01), highVis=surface("High-visibility workwear",0xe1a647,.81,.01);
  const skin=surface("Operator",0x995f44,.86,.01), lid=surface("Safety helmet",0xebede0,.57,.04);
  kit.box(charcoal,.52,-.105,.909,.403,.48,.12);kit.box(rubber,.325,-.105,1.154,.076,.46,.44);
  kit.add(ball,uniform,.574,-.104,1.062,.178,.165,.180);
  kit.add(ball,highVis,.548,-.100,1.328,.174,.207,.255);
  kit.box(pearl,.68,-.101,1.313,.050,.318,.035);
  kit.add(ball,skin,.591,-.098,1.657,.116,.105,.137);kit.add(ball,skin,.696,-.101,1.65,.031,.036,.034);
  kit.add(ball,lid,.579,-.10,1.739,.134,.119,.085);kit.add(cylinder,lid,.604,-.10,1.724,.149,.016,.133,new T.Quaternion().setFromAxisAngle(new T.Vector3(1,0,0),Math.PI/2));
  kit.strut(charcoal,[1.14,-.096,.835],[.988,-.096,1.207],.026);
  const steering=new T.Mesh(geometry(new T.TorusGeometry(.144,.012,8,32)),rubber);steering.position.set(.986,-.10,1.217);steering.rotation.y=-.66;truck.add(steering);
  for(const s of [-1,1]) {
    const yy=-.105+s*.157;
    kit.strut(uniform,[.565,yy,1.445],[.736,yy+s*.027,1.257],.063);
    kit.strut(highVis,[.736,yy+s*.027,1.257],[.908,yy,1.227],.049);
    kit.add(ball,skin,.932,yy,1.232,.044,.039,.044);
    kit.strut(uniform,[.60,yy,.999],[.858,yy,.940],.080);
    kit.strut(uniform,[.858,yy,.940],[.956,yy,.778],.066);
    kit.box(rubber,.987,yy,.758,.17,.103,.073);
  }
  kit.finish();wheels(truck,[[-1.11,-.647],[-1.11,.647],[1.17,-.647],[1.17,.647]],.326,.182);contact(truck,3.60,1.50);
  sign(truck,"T / 12",-.81,-.726,.770,.62,.106,[0,-1,0]);
  for(const m of materials)if(m.isMeshStandardMaterial)m.envMapIntensity=.66;

  const mapCam=new T.OrthographicCamera(-8,8,5,-5,.05,95),lens=new T.PerspectiveCamera(55,1,.025,75);
  mapCam.up.set(0,0,1);lens.up.set(0,0,1);
  const target=new T.Vector3(crossX-.22,(north+south)/2+.75,.30);
  mapCam.position.copy(target).add(new T.Vector3(3.7,-8.5,6.75));mapCam.lookAt(target);
  let oldW=0,oldH=0;
  function render(s, view) {
    const w=canvas.clientWidth,h=canvas.clientHeight;
    if(!w||!h)return;
    if(oldW!==w || oldH!==h) {
      renderer.setSize(w,h,false);oldW=w;oldH=h;
      const aspect=w/h,half=Math.max(3.50,(w<520?6.95:7.65)/aspect);
      Object.assign(mapCam,{left:-half*aspect,right:half*aspect,top:half,bottom:-half});mapCam.updateProjectionMatrix();
      lens.aspect=aspect;lens.fov=2*Math.atan(Math.tan(106*Math.PI/360)/aspect)*180/Math.PI;lens.updateProjectionMatrix();
    }
    robot.position.set(s.robot.x,s.robot.y,0);robot.rotation.z=s.robot.yaw;
    truck.visible=Boolean(s.truck);
    if(s.truck){truck.position.set(s.truck.x,s.truck.y,0);truck.rotation.z=s.truck.yaw;}
    for(const {body,wheel,radius} of wheelAxes) {
      if(!body.visible)continue;
      wheel.rotation.y=(body.position.x*Math.cos(body.rotation.z)+body.position.y*Math.sin(body.rotation.z))/radius;
    }
    const onboard=view==="onboard"; cutaway.visible=onboard;
    if(onboard) {
      const c=Math.cos(s.robot.yaw),d=Math.sin(s.robot.yaw);
      lens.position.set(s.robot.x+optic.x*c-optic.y*d,s.robot.y+optic.x*d+optic.y*c,optic.z);
      lens.lookAt(lens.position.x+c,lens.position.y+d,optic.z+Math.tan(optic.pitch));
    }
    renderer.render(world,onboard?lens:mapCam);
  }
  return {mode:"webgl", render, dispose() {
    for(const g of geometries)g.dispose();for(const m of materials)m.dispose();for(const t of textures)t.dispose();
    world.traverse(o=>{if(o.isInstancedMesh)o.dispose();});sun.shadow.dispose();renderer.dispose();
  }};
};
