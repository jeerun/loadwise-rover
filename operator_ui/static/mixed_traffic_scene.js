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
      for (const [b, color] of [[s.truck, "#c2ccc8"], [s.robot, "#74c5bf"]]) {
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
  const sky = new T.HemisphereLight(0xdce7ed, 0x8b8476, .92);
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
  const orange=surface("Case enamel",0xd7853f,.39,.30), amber=surface("Protective paint",0xddab55,.62,.09);
  const rubber=surface("Moulded rubber",0x222929,.88,.025), black=surface("Sensor glass",0x18292c,.25,.28);
  const light=surface("Running light",0xffedcf,.31,.09,{emissive:0xffddac,emissiveIntensity:.45});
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
  // Preserve the off-white skylights and shadowed bays from the factory's
  // captured linear HDR probe. Both lenses share Three's prefiltered result.
  const assets=layout.materials, rgbe=atob(assets.probe);
  const linear=new Uint16Array(rgbe.length);
  for(let i=0;i<rgbe.length;i+=4){
    const scale=2**(rgbe.charCodeAt(i+3)-136);
    for(let c=0;c<3;c++)linear[i+c]=T.DataUtils.toHalfFloat(rgbe.charCodeAt(i+c)*scale);
    linear[i+3]=0x3c00;
  }
  const environment=new T.DataTexture(linear,...assets.size,T.RGBAFormat,T.HalfFloatType);
  environment.mapping=T.EquirectangularReflectionMapping;environment.flipY=true;
  environment.minFilter=environment.magFilter=T.LinearFilter;
  environment.needsUpdate=true;world.environment=environment;textures.add(environment);
  let lastSample, lastView;
  function concreteTexture(data, colourSpace) {
    const texture=new T.TextureLoader().load("data:image/jpeg;base64,"+data,()=>{
      if(lastSample)render(lastSample,lastView);
    });
    texture.colorSpace=colourSpace;
    texture.wrapS=texture.wrapT=T.RepeatWrapping;
    texture.anisotropy=Math.min(8,renderer.capabilities.getMaxAnisotropy());
    textures.add(texture);
    return texture;
  }
  const floorMap=concreteTexture(assets.albedo,T.SRGBColorSpace);
  const floorNormal=concreteTexture(assets.normal,T.NoColorSpace);
  function slab(x,y,w,d,color,z) {
    const g=geometry(new T.PlaneGeometry(w,d)),uv=g.getAttribute("uv"),pos=g.getAttribute("position");
    for(let i=0;i<uv.count;i++)uv.setXY(i,(pos.getX(i)+x)/2,(pos.getY(i)+y)/2);
    const m=surface("Sealed industrial slab",color,.66,.045,
      {map:floorMap,normalMap:floorNormal,normalScale:new T.Vector2(.17,.17)});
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
    // The rack faces, label pockets and high-level services remain behind the
    // surveyed gateway, with a clear line of travel through the Packing D portal.
    for(let x=lo+1.5;x<hi-1;x+=3.4){
      const yy=y+indoor*3.4;
      for(const dx of [-1.38,1.38]){
        for(const dy of [-.41,.41]){
          kit.box(charcoal,x+dx,yy+dy,1.38,.066,.065,2.74);
          kit.box(steel,x+dx,yy+dy,.029,.14,.13,.057);
        }
        for(let h=.11;h<2.5;h+=.68)kit.strut(steel,[x+dx,yy-.40,h],[x+dx,yy+.40,h+.63],.027,false);
      }
      for(const [tier,z] of [.32,1.46,2.55].entries()){
        kit.box(timber,x,yy,z,2.77,.87,.065);
        for(const sy of [-1,1])kit.box(orange,x,yy+sy*.419,z-.045,2.84,.058,.12);
        for(const j of [-1,0,1]){
          const cx=x+j*.84,h=.34+.055*((tier+j+4)%3),base=z+.034;
          for(const sx of [-1,1])kit.box(timber,cx+sx*.237,yy,base+.025,.082,.66,.050);
          kit.box(kraft,cx,yy,base+.05+h/2,.71,.68,h);
          kit.box(tape,cx,yy,base+.052+h,.085,.685,.004);
          kit.box(tape,cx,yy-indoor*.341,base+.05+h*.84,.085,.003,h*.32);
          kit.box(pearl,cx+.19,yy-indoor*.343,base+.05+h*.53,.167,.003,.088);
          kit.box(charcoal,cx+.185,yy-indoor*.346,base+.05+h*.53,.099,.002,.010);
        }
        kit.box(pearl,x-1.05,yy-indoor*.450,z-.045,.26,.004,.065);
      }
      const end=back?t-.10:b+.10;
      kit.box(wall,x,end,1.20,3.39,.13,2.40);kit.box(panel,x,end,3.26,3.38,.10,1.53);
      kit.box(steel,x,end-indoor*.09,2.55,3.42,.065,.07);
      kit.box(charcoal,x-1.67,end,2.04,.088,.14,4.08);
      if(back){
        const py=y+2.61;
        kit.box(charcoal,x,py,3.44,3.42,.055,.076);
        for(const sx of [-1,1])kit.box(steel,x+sx*.46,py,3.29,.015,.015,.27);
        kit.box(steel,x,py,3.131,1.20,.134,.052);
        kit.box(light,x,py,3.100,1.13,.106,.012);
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
    const tyre=geometry(new T.LatheGeometry([[.58,-.40],[.78,-.50],[.95,-.44],[1,-.29],[1,.29],[.95,.44],[.78,.50],[.58,.40]]
      .map(([r,y])=>new T.Vector2(r*radius,y*width)),38));
    for(const [x,y] of positions) {
      const wheel=new T.Group(),kit=builder(wheel);
      wheel.position.set(x,y,radius);body.add(wheel);
      kit.add(tyre,rubber,0,0,0,1,1,1);
      const side=Math.sign(y);
      kit.add(cylinder,charcoal,0,side*(width/2-.003),0,radius*.70,.006,radius*.70);
      kit.add(cylinder,steel,0,side*(width/2+.001),0,radius*.55,.005,radius*.55);
      kit.add(cylinder,teal,0,side*(width/2+.004),0,radius*.23,.005,radius*.23);
      for(let i=0;i<6;i++){
        const a=i*Math.PI/3;kit.add(cylinder,charcoal,radius*.39*Math.sin(a),side*(width/2+.005),radius*.39*Math.cos(a),radius*.049,.004,radius*.049);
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
    const shade=new T.Mesh(plane,mat);shade.name="Contact shade";shade.position.z=.009;shade.scale.set(l*1.18,w*1.18,1);body.add(shade);
  }
  const robot=new T.Group();robot.name="Loaded court carrier";world.add(robot);
  const enamel=surface("Carrier / powder-coated teal",0x307674,.42,.34);
  const chalk=surface("Carrier / pearl service shell",0xc8cfca,.38,.34);
  const skin=surface("Case / impact polymer",0xb76032,.52,.02);
  const sole=surface("Case / corner overmould",0x45504d,.72,.05);
  hull(robot,charcoal,[[.067,-.463,.463,.369,.084],[.106,-.524,.531,.413,.077],[.240,-.51,.522,.415,.064]]);
  // Extruded formed side covers have actual tyre cut-outs at the four axle centres.
  const sideProfile=new T.Shape();
  sideProfile.moveTo(-.521,.114);sideProfile.lineTo(-.516,.215);
  sideProfile.quadraticCurveTo(-.493,.292,-.437,.319);sideProfile.lineTo(.254,.338);
  sideProfile.quadraticCurveTo(.398,.335,.466,.288);sideProfile.lineTo(.521,.228);
  sideProfile.lineTo(.510,.130);sideProfile.lineTo(.458,.113);
  sideProfile.absarc(.331,.113,.127,0,Math.PI,false);
  sideProfile.lineTo(.164,.084);sideProfile.lineTo(-.165,.084);sideProfile.lineTo(-.205,.113);
  sideProfile.absarc(-.332,.113,.127,0,Math.PI,false);
  sideProfile.closePath();
  const cover=geometry(new T.ExtrudeGeometry(sideProfile,{depth:.025,steps:1,curveSegments:18,
    bevelEnabled:true,bevelThickness:.0028,bevelSize:.0035,bevelSegments:3}));
  cover.rotateX(Math.PI/2);
  for(const s of [-1,1]){
    const cheek=new T.Mesh(cover,enamel);cheek.name="Cast cover and wheel openings";
    cheek.position.y=s<0?-.268:.293;cheek.castShadow=cheek.receiveShadow=true;robot.add(cheek);
  }
  // A continuous black optical belt is sandwiched between the belly and the removable lid.
  hull(robot,black,[[.236,-.502,.526,.516,.062],[.256,-.524,.546,.548,.072],[.285,-.516,.541,.549,.075]]);
  hull(robot,chalk,[[.282,-.513,.545,.552,.084],[.310,-.521,.550,.566,.085],
    [.342,-.469,.492,.549,.082],[.369,-.379,.372,.502,.061]]);
  const rkit=builder(robot);
  rkit.box(charcoal,.533,0,.254,.018,.244,.057);
  rkit.add(ball,black,.544,0,.253,.005,.049,.021);
  for(const s of [-1,1]){
    rkit.box(light,.528,s*.166,.296,.011,.094,.010);
    rkit.box(rubber,-.022,s*.292,.177,.235,.005,.090);
    for(let j=0;j<7;j++)rkit.box(steel,-.108+j*.027,s*.296,.176,.006,.002,.054);
    rkit.strut(steel,[-.158,s*.222,.365],[.138,s*.222,.365],.010);
  }
  // The transit case nests into both deck runners. Its four corner catches
  // wrap the lid seam; the shoulder lens has a clear line over the raised ribs.
  hull(robot,sole,[[.369,-.338,.266,.347,.038],[.398,-.348,.280,.374,.043],[.424,-.340,.275,.369,.040]]);
  hull(robot,skin,[[.406,-.338,.270,.362,.046],[.446,-.352,.283,.388,.042],
    [.586,-.352,.283,.388,.042],[.617,-.343,.278,.378,.039]]);
  hull(robot,sole,[[.615,-.345,.281,.378,.038],[.627,-.350,.284,.383,.040]]);
  hull(robot,skin,[[.626,-.349,.283,.383,.040],[.647,-.348,.282,.382,.041],[.666,-.319,.258,.352,.043]]);
  for(const x of [-.263,.196]){
    for(const s of [-1,1]){
      rkit.box(sole,x,s*.194,.538,.027,.012,.151);
      rkit.box(steel,x,s*.198,.608,.047,.014,.053);
      rkit.box(rubber,x,s*.204,.613,.023,.008,.015);
      rkit.box(charcoal,x,s*.198,.390,.068,.024,.047);
    }
  }
  for(const y of [-.119,0,.119])rkit.box(skin,-.031,y,.668,.492,.032,.008);
  for(const s of [-1,1]){
    rkit.box(sole,-.022,s*.194,.529,.130,.014,.047);
    rkit.box(skin,-.022,s*.201,.532,.096,.010,.014);
  }
  // Wide-angle inspection head on the rear shoulder. Its aperture clears the
  // load on the outboard side and stays below the declared 0.76 m overall height.
  const optic={x:-.423,y:-.257,z:.731,pitch:9*Math.PI/180};
  rkit.box(charcoal,-.454,optic.y,.537,.039,.038,.386);
  rkit.box(pearl,-.444,optic.y,.723,.058,.068,.072);
  rkit.box(black,optic.x+.007,optic.y,optic.z,.006,.047,.035);
  rkit.finish(); wheels(robot,[[-.332,-.256],[-.332,.256],[.331,-.256],[.331,.256]],.113,.073);contact(robot,1.10,.60);
  sign(robot,"LW / 04",-.047,-.195,.571,.164,.046,[0,-1,0]);

  const truck=new T.Group();truck.name="Electric delivery van";world.add(truck);
  const vanPaint=surface("Van / pearl alloy",0xc5c9c5,.32,.31);
  const inlay=surface("Van / sliding door pressing",0xb6bfbb,.40,.28);
  const trim=surface("Van / graphite composite",0x333b3e,.63,.17);
  const smoke=surface("Van / smoked laminated glass",0x455e69,.16,.34);
  smoke.vertexColors=true;
  // An opaque tint hides the cabin. A real view-dependent reflection of the
  // workshop environment runs over the bent glass as the delivery van passes.
  smoke.onBeforeCompile=shader=>{
    shader.fragmentShader=shader.fragmentShader.replace("#include <opaque_fragment>",`
      #ifdef ENVMAP_TYPE_CUBE_UV
        vec3 paneView=normalize(vViewPosition);
        vec3 panoramaRay=inverseTransformDirection(reflect(-paneView,normal), viewMatrix);
        float paneFresnel=0.15+0.48*pow(1.0-clamp(dot(normal,paneView),0.0,1.0),3.0);
        outgoingLight=mix(outgoingLight,textureCubeUV(envMap,panoramaRay,0.11).rgb,paneFresnel);
      #endif
      #include <opaque_fragment>`);
  };
  smoke.customProgramCacheKey=()=>"work-van-laminated-pane-v1";
  const finishGrain=paintTexture(128,128,(c,w,h)=>{
    const pixels=c.createImageData(w,h);let seed=1219;
    for(let i=0;i<pixels.data.length;i+=4){
      seed=(Math.imul(seed,1664525)+1013904223)>>>0;
      const grain=209+Math.round(32*seed/4294967296);
      pixels.data[i]=pixels.data[i+1]=pixels.data[i+2]=grain;pixels.data[i+3]=255;
    }
    c.putImageData(pixels,0,0);
  });
  finishGrain.colorSpace=T.NoColorSpace;
  finishGrain.wrapS=finishGrain.wrapT=T.RepeatWrapping;
  vanPaint.roughnessMap=inlay.roughnessMap=finishGrain;
  const red=surface("Van / rear light lens",0x9e302a,.27,.14,{emissive:0x66221a,emissiveIntensity:.37});
  const axleX=[-1.11,1.17],wheelZ=.326,kit=builder(truck);
  // Sections are x, half-width and crown height. Both skins share the actual
  // wheel stations; the lower sill is cut back around each rotating tyre.
  const stations=[[-1.795,.521,1.807],[-1.770,.627,1.899],[-1.711,.686,1.955],
    [-1.617,.716,1.982],[-1.38,.723,1.995],[-.81,.725,2.000],[-.12,.728,1.993],
    [.253,.729,1.972],[.391,.727,1.945],[.508,.721,1.883],[.69,.714,1.745],
    [1.045,.703,1.425],[1.233,.698,1.261],[1.339,.690,1.211],
    [1.532,.667,1.169],[1.645,.644,1.114],[1.723,.60,1.026],
    [1.771,.542,.954],[1.792,.492,.876]];
  function crossSection(x) {
    const i=Math.max(1,stations.findIndex(s=>s[0]>=x));
    const [a,b]=x>stations.at(-1)[0]?[stations.at(-2),stations.at(-1)]:[stations[i-1],stations[i]];
    const f=Math.max(0,Math.min(1,(x-a[0])/(b[0]-a[0])));
    const width=a[1]+(b[1]-a[1])*f,top=a[2]+(b[2]-a[2])*f;
    const archRadius=.377,dx=Math.min(...axleX.map(c=>Math.abs(x-c)));
    const bottom=dx<archRadius?wheelZ+Math.sqrt(archRadius**2-dx**2):.292;
    const belt=Math.min(1.09,top*.83);
    // Side swage, belt crease, shoulder and curved insulated roof.
    const half=[[width*.935,bottom],[width*.974,bottom+.030],[width*.989,bottom+.065],
      [width,Math.max(bottom+.075,belt-.115)],[width*.998,belt-.036],[width*.990,belt],
      [width*.976,belt+(top-belt)*.32],[width*.949,top-Math.max(.108,(top-belt)*.20)],
      [width*.911,top-.083],[width*.858,top-.043],[width*.754,top-.018],[width*.47,top-.006],[0,top]];
    return {half,top};
  }
  function sideAt(x,z,s,proud=0) {
    const {half}=crossSection(x);
    let j=half.findIndex(p=>p[1]>=z);
    if(j<0)j=half.length-1;if(j===0)return [x,s*(half[0][0]+proud),z];
    const [a,b]=[half[j-1],half[j]],t=(z-a[1])/Math.max(.0001,b[1]-a[1]);
    return [x,s*(a[0]+(b[0]-a[0])*t+proud),z];
  }
  function roofAt(x,u,proud) {
    const {half}=crossSection(x),y=Math.abs(u)*half[0][0]/.935;
    let hi=half.findIndex(v=>v[0]<=y&&v[1]>half[5][1]);
    if(hi<1)hi=half.length-1;
    const a=half[hi-1],b=half[hi],f=(a[0]-y)/(a[0]-b[0]);
    return [x,Math.sign(u)*y,a[1]+(b[1]-a[1])*f+proud];
  }
  function fabric(name,mat,verts,indices) {
    const g=geometry(new T.BufferGeometry());
    g.setAttribute("position",new T.Float32BufferAttribute(verts.flat(),3));g.setIndex(indices);g.computeVertexNormals();
    g.setAttribute("uv",new T.Float32BufferAttribute(verts.flatMap(([x,y,z])=>[x/.43,(z+.48*y)/.43]),2));
    const m=new T.Mesh(g,mat); m.name=name;m.castShadow=m.receiveShadow=true;truck.add(m);return m;
  }
  const xs=new Set(stations.map(s=>s[0]));
  for(let x=-1.7;x<1.74;x+=.082)xs.add(x);
  for(const c of axleX){
    for(let j=0;j<=44;j++)xs.add(c+.377*Math.cos(j*Math.PI/44));
    xs.add(c-.382);xs.add(c+.382);
  }
  const bodyPoints=[],bodyFaces=[];
  const ordered=Array.from(xs).sort((a,b)=>a-b);
  let ringSize;
  for(const [i,x] of ordered.entries()){
    const half=crossSection(x).half;
    const ring=[...half.map(([y,z])=>[x,-y,z]),...half.slice(0,-1).reverse().map(([y,z])=>[x,y,z])];
    ringSize=ring.length;bodyPoints.push(...ring);
    if(i>0)for(let j=0;j<ringSize;j++){
      const k=(j+1)%ringSize,a=(i-1)*ringSize+j,b=(i-1)*ringSize+k;
      bodyFaces.push(a,a+ringSize,b,b+ringSize,b,a+ringSize);
    }
  }
  // End caps have separate vertices for the folded nose and twin rear doors.
  for(const [offset,front] of [[0,false],[(ordered.length-1)*ringSize,true]]){
    const first=bodyPoints.length;bodyPoints.push(...bodyPoints.slice(offset,offset+ringSize));
    for(let j=1;j<ringSize-1;j++)if(front)bodyFaces.push(first,first+j+1,first+j);else bodyFaces.push(first,first+j,first+j+1);
  }
  fabric("Continuous pressed bodyshell",vanPaint,bodyPoints,bodyFaces);
  // Parametric patches conform to the same sheet surface, including at the A
  // pillar. Rounded normalized coordinates radius the glass without a flat card.
  function patch(name,mat,point,rows=6,cols=16) {
    const v=[],faces=[];
    for(let j=0;j<=rows;j++)for(let i=0;i<=cols;i++){
      v.push(point(i/cols,j/rows));
      if(j<rows&&i<cols){const a=j*(cols+1)+i;faces.push(a,a+1,a+cols+1,a+1,a+cols+2,a+cols+1);}
    }
    const m=fabric(name,mat,v,faces);
    // The structural shell casts the vehicle shadow. A second shadow from
    // a conforming finish produces interference patterns at close range.
    m.castShadow=false;
    return m;
  }
  function roundedWidth(t,r) {
    const gap=Math.max(0,r-Math.min(t,1-t));
    return r-Math.sqrt(Math.max(0,r*r-gap*gap));
  }
  function laminate(pane,isWindshield,rows=6,cols=16) {
    const colours=[];
    for(let j=0;j<=rows;j++)for(let i=0;i<=cols;i++){
      const height=isWindshield?1-j/rows:j/rows;
      const edgeTint=.82+.20*Math.sin(Math.PI*height);
      colours.push(edgeTint*(1-.15*height),edgeTint*(.97+.04*height),edgeTint*(.96+.10*height));
    }
    pane.geometry.setAttribute("color",new T.Float32BufferAttribute(colours,3));
    pane.receiveShadow=false;
  }
  // Concealed cabin, uninterrupted dark seal and a bowed front windscreen.
  for(const [mat,border] of [[rubber,0],[smoke,.018]]){
    const screen=patch("Raked front windshield",mat,(u,v)=>{
      const x=.430+border+v*(.817-2*border);
      const edge=.871-border-.055*v-roundedWidth(v,.083)*.53;
      const bow=.013*Math.sin(Math.PI*u)*Math.sin(Math.PI*v);
      return roofAt(x,(2*u-1)*edge,.006+border*.30+bow);
    });
    if(mat===smoke)laminate(screen,true);else screen.receiveShadow=false;
  }
  for(const sign of [-1,1]){
    const a=roofAt(1.199,.20*sign,.014),b=roofAt(1.136,.59*sign,.016);
    kit.strut(trim,a,b,.005);
  }
  // Rolled longitudinal channels sit below the central crown height.
  for(const rib of [-.66,-.45,.45,.66]){
    patch("Roof panel channel",inlay,(u,v)=>{
      const x=-1.52+1.52*u;
      const fade=Math.min(1,u*28,(1-u)*28);
      return roofAt(x,rib+(v-.5)*.014*fade,.0015);
    },1,22);
  }
  const cabinMat=smoke;cabinMat.side=T.DoubleSide;
  rubber.side=T.DoubleSide;trim.side=T.DoubleSide;inlay.side=T.DoubleSide;
  for(const s of [-1,1]){
    for(const [mat,border] of [[trim,0],[cabinMat,.023]]){
      const pane=patch("Cab door glass and seal",mat,(u,v)=>{
        const xx=.016+border+(1.197-2*border)*u,top=crossSection(xx).top;
        const z1=1.126+border+roundedWidth(u,.075)*.9;
        const z2=top-.096-border-roundedWidth(u,.095)*.53;
        const bow=.013*Math.sin(Math.PI*u)*Math.sin(Math.PI*v);
        return sideAt(xx,z1+(z2-z1)*v,s,.006+border*.30+bow);
      });
      if(mat===smoke)laminate(pane,false);else pane.receiveShadow=false;
    }
    // Shallow cargo-door pressing. The perimeter and handle are real hardware,
    // independent of the enclosed load.
    const pressing=patch("Cargo door recessed field",inlay,(u,v)=>{
      const edge=roundedWidth(v,.089)*.75;
      const x=-1.59+edge+u*(1.482-2*edge);
      const z=1.134+v*(crossSection(x).top-.234-1.134);
      return sideAt(x,z,s,.006);
    },12,28);
    pressing.receiveShadow=false;
    const seam=(a,b)=>{
      const segments=Math.ceil(Math.hypot(b[0]-a[0],b[1]-a[1])/.10);
      const point=f=>sideAt(a[0]+(b[0]-a[0])*f,a[1]+(b[1]-a[1])*f,s,.007);
      for(let k=0;k<segments;k++)kit.strut(trim,point(k/segments), point((k+1)/segments),.0041);
    };
    patch("Moulded rocker protector",trim,(u,v)=>{
      const x=-.707+u*1.478;
      const taper=Math.min(1,u*23,(1-u)*23);
      return sideAt(x,.331+v*(.078*taper+.012),s,.004);
    },2,30);
    for(const coords of [[[-.043,.39],[-.043,1.78]],[[-.043,1.78],[-.079,1.854]],
      [[-.079,1.854],[-1.543,1.852]],[[-1.543,1.852],[-1.62,1.78]],[[-1.62,1.78],[-1.62,.393]],
      [[.006,.39],[.006,1.80]],[[1.303,1.148],[1.361,1.06]],[[1.361,1.06],[1.367,.70]]])seam(...coords);
    kit.box(trim,-.168,s*.729,1.023,.125,.016,.031);
    kit.box(trim,.142,s*.730,1.025,.115,.015,.027);
    kit.box(charcoal,-.804,s*.732,1.012,1.06,.010,.018);
    for(const [idx,c] of axleX.entries()){
      const arc=(r,a,y)=>[c+r*Math.cos(a),s*y,wheelZ+r*Math.sin(a)];
      patch("Composite wheel arch lip",trim,(u,v)=>arc(.356+v*.033,u*Math.PI,.738-v*.008),2,36);
      patch("Dark wheel well return",rubber,(u,v)=>arc(.359,u*Math.PI,.735-v*.165),2,36);
      patch("Inner wheelhouse",rubber,(u,v)=>arc(.321+v*.057,u*Math.PI,.556),2,36);
      kit.box(rubber,c-.365,s*.620,.271,.024,.15,.158);
      if(idx===1){
        kit.box(painted,c+.391,s*.694,.936,.091,.012,.018);
      }
    }
    // Folding, low-projection mirrors fit within the 1.50 m operating width.
    kit.add(ball,trim,.803,s*.707,1.215,.077,.037,.042);
    kit.strut(trim,[.83,s*.675,1.177],[.821,s*.704,1.213],.011);
  }
  // Deep fascia, opposed lamp pods and split rear closures.
  hull(truck,trim,[[.24,-1.77,1.760,.982,.053],[.31,-1.800,1.800,1.075,.059],[.443,-1.780,1.791,1.113,.070]]);
  for(const s of [-1,1]){
    kit.box(red,-1.779,s*.511,1.163,.024,.060,.531);
    kit.box(light,-1.794,s*.511,1.019,.006,.040,.048);
    kit.box(steel,-1.787,s*.457,.785,.015,.076,.061);
    kit.strut(trim,[-1.794,s*.49,.399],[-1.794,s*.49,1.65],.005);
    const lampShape=[[-.47,.840],[-.255,.831],[-.26,.780],[-.461,.775]];
    const lensPoints=lampShape.map(([y,z])=>[1.796,s*Math.abs(y),z]);
    const faceMat=light;faceMat.side=T.DoubleSide;
    fabric("Recessed headlamp",faceMat,lensPoints,[0,1,2,0,2,3]);
    kit.box(black,1.792,s*.363,.771,.008,.22,.016);
    kit.box(trim,1.792,s*.353,.617,.012,.208,.13);
    kit.box(light,1.798,s*.383,.612,.002,.094,.028);
  }
  kit.strut(trim,[-1.794,0,.444],[-1.794,0,1.804],.005);
  kit.box(trim,-1.797,.055,1.008,.004,.071,.026);
  kit.box(trim,1.796,0,.683,.004,.49,.182);
  for(let k=0;k<4;k++)kit.box(charcoal,1.799,0,.622+k*.038,.002,.467,.010);
  kit.finish();
  // Keep all four reference axles and tyre travel distances. A crowned lathe
  // profile and dished steel rim preserve the true silhouette at floor height.
  const tyre=geometry(new T.LatheGeometry([[.187,-.088],[.267,-.091],[.306,-.083],[.321,-.065],[.326,-.042],
    [.326,.041],[.321,.065],[.306,.083],[.267,.090],[.187,.089]].map(([r,y])=>new T.Vector2(r,y)),48));
  const bead=geometry(new T.TorusGeometry(1,.011,6,48)),faceWheel=new T.Quaternion().setFromAxisAngle(new T.Vector3(1,0,0),Math.PI/2);
  for(const x of axleX)for(const s of [-1,1]){
    const wheel=new T.Group();wheel.position.set(x,s*.647,wheelZ);truck.add(wheel);
    const wheelKit=builder(wheel);wheelKit.add(tyre,rubber,0,0,0,1,1,1);
    for(const r of [.225,.274])wheelKit.add(bead,rubber,0,s*.088,0,r,r,r,faceWheel);
    wheelKit.add(cylinder,trim,0,0,0,.197,.173,.197);
    wheelKit.add(cylinder,steel,0,s*.085,0,.181,.012,.181);
    wheelKit.add(cylinder,charcoal,0,s*.093,0,.071,.006,.071);
    for(let n=0;n<8;n++){
      const a=n*Math.PI/4;
      wheelKit.add(cylinder,trim,.129*Math.sin(a),s*.092,.129*Math.cos(a),.023,.005,.023);
      wheelKit.add(cylinder,steel,.055*Math.sin(a),s*.097,.055*Math.cos(a),.009,.005,.009);
    }
    wheelKit.finish();wheelAxes.push({body:truck,wheel,radius:wheelZ});
  }
  // A small printed fleet number, on the actual cargo access leaf.
  const wordmark=paintTexture(512,128,(c,w,h)=>{
    c.fillStyle="#267978";c.fillRect(8,20,7,82);
    c.font="600 53px Arial";c.fillStyle="#39494a";c.fillText("LoadWise",29,76);
    c.font="27px Arial";c.fillText("FACILITIES  /  12",30,108);
  });
  const ink=surface("Van / printed identification",0xffffff,.64,.06,{map:wordmark,transparent:true,alphaTest:.38});
  ink.side=T.DoubleSide;
  for(const s of [-1,1]){
    const badge=patch("LoadWise fleet identification",ink,(u,v)=>sideAt(-.90-s*(u-.5)*.68,1.36+v*.17,s,.009),4,12);
    const uv=[];
    for(let j=0;j<=4;j++)for(let i=0;i<=12;i++)uv.push(i/12,j/4);
    badge.geometry.setAttribute("uv",new T.Float32BufferAttribute(uv,2));
    badge.receiveShadow=false;
  }
  contact(truck,3.60,1.50);
  for(const m of materials)if(m.isMeshStandardMaterial)m.envMapIntensity=.66;
  smoke.envMapIntensity=1.22;

  const mapCam=new T.OrthographicCamera(-8,8,5,-5,.05,95),lens=new T.PerspectiveCamera(55,1,.025,75);
  mapCam.up.set(0,0,1);lens.up.set(0,0,1);
  const target=new T.Vector3(crossX-.22,(north+south)/2+.75,.30);
  mapCam.position.copy(target).add(new T.Vector3(3.7,-8.5,6.75));mapCam.lookAt(target);
  let oldW=0,oldH=0;
  function render(s, view) {
    lastSample=s; lastView=view;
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
