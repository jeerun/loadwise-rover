// Printed, metre-referenced strips on the two outside guide faces. The same
// faces travel with mast_assembly in the aisle, the balance view and the replay.
function guideScale(T,mast){
  if(mast.getObjectByName("F-RT · scale"))return;
  const panel=document.createElement("canvas");
  panel.width=64;panel.height=4096;
  const g=panel.getContext("2d"),[width,depth]=rig.web;
  const gloss=g.createLinearGradient(0,0,64,0);
  for(const [stop,col] of [[0,"#465350"],[.13,"#a4b5ae"],[.18,"#293d40"],[.74,"#243334"],[1,"#566968"]])gloss.addColorStop(stop,col);
  g.fillStyle=gloss;g.fillRect(0,0,64,4096);
  const bottom=rig.rails[0][3]-rig.length/2;
  for(let i=Math.ceil(bottom*20);i/20<bottom+rig.length;i++){
    const y=4096*(1-(i/20-bottom)/rig.length);
    g.fillStyle=i%10?"#d1e7e4":"#ffb345";
    g.fillRect(12,y,i%10?(i%2?13:26):51,i%10?5:12);
    if(i%10===0){
      g.font="bold 32px Arial";g.fillText((i/20).toFixed(1),12,y-6,47);
    }
  }
  for(let i=0;i<6;i++){
    g.fillStyle=i%2?"#ffb12f":"#15272b";
    g.setTransform(1,-.62,0,1,0,59+i*36);
    g.fillRect(0,0,64,37);
  }
  const texture=new T.CanvasTexture(panel);
  texture.colorSpace=T.SRGBColorSpace;texture.anisotropy=4;
  const surface=new T.MeshStandardMaterial({map:texture,roughness:.46,metalness:.41});
  const plane=new T.PlaneGeometry(width*.82,rig.length);
  for(const [,x,y,z] of rig.rails){
    const decal=new T.Mesh(plane,surface);
    decal.name="F-RT · scale";decal.receiveShadow=true;
    decal.position.set(x,y+Math.sign(y)*(depth/2+.0004),z);
    decal.rotation.set(Math.PI/2,0,y>0?Math.PI:0,"ZYX");
    decal.raycast=()=>{};mast.add(decal);
  }
}

// Isolated inspection stage. Only geometry and materials are shared with
// Shipping F. Neither stage writes transforms into the other's link tree.
function reachBench({T,world},hud){
  const stage=new T.Scene(), lens=new T.OrthographicCamera(-2,2,2,-2,.05,120);
  lens.up.set(0,0,1);
  stage.background=new T.Color(0x14222e);
  stage.environment=world.environment;
  stage.environmentIntensity=.62;
  stage.fog=new T.FogExp2(0x1c303d,.038);
  const key=new T.DirectionalLight(0xffedd7,3.0);
  key.position.set(3,-4.5,7);key.castShadow=true;
  key.shadow.mapSize.set(1536,1536);
  Object.assign(key.shadow.camera,{left:-4,right:4,bottom:-4,top:4,near:.1,far:19});
  key.shadow.camera.updateProjectionMatrix();
  key.shadow.normalBias=.001;key.shadow.bias=-.00008;key.shadow.radius=3;
  const rim=new T.DirectionalLight(0xb3eeff,3.1);
  rim.position.set(-3,4,4);
  const sky=new T.HemisphereLight(0xe2efff,0x928981,1.3);
  sky.position.set(0,0,1);stage.add(sky,key,rim);
  const ground=new T.Mesh(new T.PlaneGeometry(160,160),
    new T.MeshStandardMaterial({color:0x233744,roughness:.67,metalness:.32}));
  ground.receiveShadow=true;ground.position.z=-.0001;stage.add(ground);
  const grid=new T.GridHelper(22,44,0x43626c,0x375761);
  grid.rotation.x=Math.PI/2;grid.position.z=.0003;
  grid.material.transparent=true;grid.material.opacity=.45;stage.add(grid);

  const axes=new T.Group(), shadow=new T.Group();
  stage.add(axes,shadow);
  const v=[], add=(x,y,u,w)=>v.push(x,y,.001,u,w,.001);
  // Lines are the axle separation and track of the actual four-wheel SDF.
  for(const sign of [-1,1]){
    add(rig.rear,sign*rig.halfTrack,rig.front,sign*rig.halfTrack);
    for(const ax of [rig.rear,rig.front]){
      add(ax,-rig.halfTrack,ax,rig.halfTrack);
      add(ax,sign*.41,ax,sign*.27);
    }
  }
  const support=new T.BufferGeometry();
  support.setAttribute("position",new T.Float32BufferAttribute(v,3));
  axes.add(new T.LineSegments(support,new T.LineBasicMaterial({color:0x74d3ca})));
  const stamp=document.createElement("canvas");stamp.width=stamp.height=128;
  const ink=stamp.getContext("2d"), grad=ink.createRadialGradient(64,64,0,64,64,63);
  grad.addColorStop(0,"rgba(0,3,9,.95)");grad.addColorStop(.4,"rgba(0,3,9,.52)");grad.addColorStop(1,"rgba(0,3,9,0)");
  ink.fillStyle=grad;ink.fillRect(0,0,128,128);
  const shade=new T.MeshBasicMaterial({transparent:true,map:new T.CanvasTexture(stamp),depthWrite:false});
  function foot(x,y,w,d){
    const m=new T.Mesh(new T.PlaneGeometry(w,d),shade);
    m.position.set(x,y,.0006);shadow.add(m);
  }
  foot(0,0,1.43,.93);
  for(const x of [rig.rear,rig.front])for(const y of [rig.halfTrack,-rig.halfTrack])foot(x,y,.23,.13);

  const links=new Map(),rest=new Map(),memo=new Map();
  const pallet=new T.Group();
  stage.name="F-RT balance";
  pallet.name="F-RT rack pallet";
  let active=null,materialised=false;
  stage.add(pallet);
  function attach(){
    if(materialised)return true;
    const root=world.getObjectByName("F-RT / simulated reach truck");
    const stock=world.getObjectByName("Shipping F / working inventory")?.userData.inspection;
    if(!stock||!root?.getObjectByName("F-RT/fork")?.children.length)return false;
    for(const part of root.children){
      if(!part.name.startsWith("F-RT/"))continue;
      const id=part.name.slice(5), mesh=part.clone();
      links.set(id,mesh);rest.set(id,part.position.clone());stage.add(mesh);
    }
    for(const part of rig.timber){
      const piece=new T.Mesh(stock.box,stock.timber);
      piece.scale.fromArray(part.size);piece.position.fromArray(part.at);
      piece.castShadow=piece.receiveShadow=true;pallet.add(piece);
    }
    materialised=true;return true;
  }
  function carton(id){
    if(active)active.visible=false;
    if(!memo.has(id)){
      const {byCargo,prints}=world.getObjectByName("Shipping F / working inventory").userData.inspection;
      const record=byCargo.get(id), origin=new T.Vector3(...record.item.center_xyz_m), copy=new T.Group();
      for(const p of record.parts){
        const m=new T.Mesh(p.mesh.geometry,p.mesh.material);
        p.global.decompose(m.position,m.quaternion,m.scale);m.position.sub(origin);
        m.castShadow=m.receiveShadow=true;copy.add(m);
      }
      // The hall batches all labels. Copy only vertices belonging to this ID.
      for(const sheet of prints){
        const {mesh,stride,original}=sheet, lo=record.index*stride, hi=lo+stride;
        const g=new T.BufferGeometry(), raw=mesh.geometry;
        for(const [name,a] of Object.entries(raw.attributes)){
          const values=name==="position"?original:a.array;
          g.setAttribute(name,new T.BufferAttribute(values.slice(lo*a.itemSize,hi*a.itemSize),a.itemSize,a.normalized));
        }
        if(raw.index){
          const idx=Array.from(raw.index.array).filter(i=>i>=lo&&i<hi).map(i=>i-lo);
          g.setIndex(idx);
        }
        g.translate(-origin.x,-origin.y,-origin.z);
        const cover=new T.Mesh(g,mesh.material);
        cover.renderOrder=mesh.renderOrder;copy.add(cover);
      }
      copy.name=id;memo.set(id,copy);stage.add(copy);
    }
    active=memo.get(id);active.visible=true;return active;
  }

  const $=x=>hud.querySelector("[data-"+x+"]");
  const pt=new T.Vector3(), centre=new T.Vector3(), eye=new T.Vector3();
  const attr=(e,n,v)=>e.setAttribute(n,String(v));
  const line=(name,a,b)=>attr($(name),"d","M"+a.join(",")+" L"+b.join(","));
  const mark=(name,xy)=>attr($(name),"transform","translate("+xy.join(" ")+")");
  const put=(name,xy,y,text,side)=>{
    const e=$(name);e.textContent=text;
    const x=side==="left"?12:width-e.offsetWidth-12;
    const top=Math.max(53,Math.min(height-38,y-13));
    e.style.left=x+"px";e.style.top=top+"px";
    line(name+"-line",xy,[side==="left"?x+e.offsetWidth:x,top+e.offsetHeight/2]);
  };
  function setPose(obj,array){
    obj.position.fromArray(array);obj.quaternion.fromArray(array,3);
  }
  // An orthographic close-up of the actual rear-left link. No change of
  // vertical scale or artificial tire lift. The dimension comes from the
  // collision sphere, whose smooth contour differs from the tread mesh.
  const macro=new T.Scene(), zoomLens=new T.OrthographicCamera(-1,1,1,-1,.01,2);
  macro.background=new T.Color(0xbadfe1);macro.environment=world.environment;
  macro.environmentIntensity=.52;zoomLens.up.set(0,0,1);
  const sidelight=new T.DirectionalLight(0xe5f5ff,3.4);
  const soft=new T.HemisphereLight(0xf1fcff,0xb5c4d8,1.05);
  soft.position.set(0,0,1);macro.add(sidelight,soft);
  const pad=$("macro-frame"), side=new T.Vector3();
  const viewport=new T.Vector4(), crop=new T.Vector4(),size=new T.Vector2();
  let wheel,box=null,pair=null;
  function detail(row,frame=pad){
    const rect=frame.getBoundingClientRect(),outer=hud.getBoundingClientRect();
    const w=rect.width,h=rect.height;
    if(!w||!h)return null;
    const hub=links.get("wheel_rl");
    if(!wheel){wheel=hub.clone();macro.add(wheel);}
    const scale=h/.046, top=.046*.76;
    const R=rig.radius*scale, y=(top-row.gap/1000)*scale, floor=top*scale;
    const delta=R-Math.sqrt(Math.max(0,R*R-w*w/4));
    const path=(id,d)=>attr(frame.querySelector("[data-"+id+"]"),"d",d);
    path("sphere","M0 "+(y-delta)+" A"+R+" "+R+" 0 0 0 "+w+" "+(y-delta));
    path("floor","M0 "+floor+"H"+w+"V"+h+"H0Z");
    path("measure","M"+(w/2)+" "+y+"V"+floor);
    return {row,top,half:w/(2*scale),rect:[(rect.left-outer.left)/outer.width,
      (outer.bottom-rect.bottom)/outer.height,w/outer.width,h/outer.height]};
  }
  function tire(renderer,{row,top,half,rect}){
    wheel.position.set(0,0,rig.radius+row.gap/1000);
    wheel.quaternion.copy(links.get("wheel_rl").quaternion);
    side.set(0,1,0).applyQuaternion(wheel.quaternion);
    side.z=0;side.normalize();
    // The lower 24 percent is below the floor datum.
    zoomLens.left=-half;zoomLens.right=half;
    zoomLens.top=top;zoomLens.bottom=top-.046;
    zoomLens.position.copy(side).multiplyScalar(.46);
    zoomLens.lookAt(0,0,0);zoomLens.updateProjectionMatrix();
    sidelight.position.set(-.52,.25,-.43).add(side);
    const dims=rect.map((k,i)=>Math.round(k*(i%2?size.y:size.x)));
    renderer.setScissor(...dims);renderer.setViewport(...dims);
    renderer.render(macro,zoomLens);
  }
  function recorded(turn,row){
    for(const [i,name] of turn.order.entries())setPose(links.get(name),row.poses.rover[i]);
    setPose(carton(rig.donor.id),row.poses.selected_carton[0]);
    pallet.visible=true;setPose(pallet,row.poses.pallet[0]);
    const base=links.get("base");
    shadow.position.set(base.position.x,base.position.y,0);
    shadow.rotation.z=new T.Euler().setFromQuaternion(base.quaternion,"ZYX").z;
    centre.set(base.position.x,base.position.y,1.56);
  }
  function look(camera){
    camera.position.copy(centre).add(eye);
    camera.lookAt(centre);camera.updateProjectionMatrix();camera.updateMatrixWorld(true);
  }
  const right=lens.clone();
  let width,height,signature;
  function camera(w,h,view){
    width=w;height=h;
    const ok=attach();
    $("loading").hidden=ok&&!view.message;
    $("loading").textContent=view.message||"Loading F-RT…";
    if(!ok||view.message||(!view.reading&&!view.row)){
      hud.classList.add("noPose");stage.visible=false;signature=box=pair=null;return lens;
    }
    stage.visible=true;
    const {reading:q,row,turn,stock,angle}=view;
    const next=[width,height,row?turn.key:stock.cargo_id,row?.seq,q?.stroke,q?.force,q?.ballast,
      q?.load,!!view.current,angle,view.second?.key,view.tires].join("/");
    if(next===signature)return lens;
    signature=next;box=pair=null;
    hud.classList.remove("noPose");
    hud.classList.toggle("benchRecorded",!!row);
    axes.visible=!row;
    eye.set(row?3:-3.6,-9,2.5);
    if(angle===1)eye.set(0,-10,.9);
    if(angle===2)eye.set(view.second?-5.7:5.7,-8,3.05);
    if(view.second){
      // One scale and orientation, fitted to the unobstructed area. Only
      // translation follows each base. Never shift or rotate the recording.
      const area=hud.getBoundingClientRect();
      const free=hud.querySelector(".testSpace").getBoundingClientRect();
      const scale=Math.min(w/2/2.82,(Math.max(1,free.height)/area.height*h)/3.84);
      const mid=(free.top+free.height/2-area.top)/area.height*h;
      pair=[turn,view.second].map((source,i)=>{
        const sample=source.values[row.seq-1],cam=i?right:lens;
        recorded(source,sample);
        centre.x+=.26*Math.cos(shadow.rotation.z);
        centre.y+=.26*Math.sin(shadow.rotation.z);
        centre.z=1.64;
        cam.right=w/4/scale;cam.left=-cam.right;cam.top=mid/scale;cam.bottom=cam.top-h/scale;
        look(cam);
        return {source,sample,cam,detail:detail(sample,$("tread-"+i))};
      });
      return lens;
    }
    if(row){
      // Gazebo poses remain in world coordinates. The single-truck overview
      // follows translation only. Profile and nose views also follow heading,
      // never pitch or roll. Matched tests above keep one common fixed angle.
      recorded(turn,row);
      if(angle)eye.applyAxisAngle(lens.up,shadow.rotation.z);
      else eye.set(6.7,-6.7,2.5);
      // Follow an anchor between mast and carriage so the load stays clear
      // of the tire detail. Never move a link to accommodate a caption.
      centre.x+=.38*Math.cos(shadow.rotation.z);
      centre.y+=.38*Math.sin(shadow.rotation.z);
      centre.z=1.72;
    }else{
      for(const [name,mesh] of links){
        mesh.position.copy(rest.get(name));mesh.quaternion.identity();
      }
      if(view.current)for(const [i,key] of ["fl","fr","rl","rr"].entries()){
        links.get("knuckle_"+key).rotation.z=view.current.steer_rad[i];
        links.get("wheel_"+key).rotation.set(0,view.current.roll_rad[i],view.current.steer_rad[i],"ZYX");
      }
      links.get("fork").position.z=q.stroke;
      shadow.position.set(0,0,0);shadow.rotation.z=0;
      pallet.visible=!!q.load;
      if(active)active.visible=false;
      if(q.load){
        carton(stock.cargo_id).position.set(rig.reach,0,q.cargoZ);
        active.rotation.set(0,0,-Math.PI/2);
        pallet.position.set(rig.reach,0,q.bottom);pallet.rotation.set(0,0,-Math.PI/2);
      }
      centre.set(.29,0,1.58);
    }
    const compact=h<480||w<620, zoom=h<300?5.65:compact?5.08:4.62;
    // Keep a single scale for the full turn, including the raised carton.
    const free=w<760?Math.max(.30*w,.38*w-20):Math.min(.42*w,.92*w-476);
    // Reserve 42 px at each end of a short lens for its camera toolbar
    // and recording clock. The same scale holds before and after lowering.
    const span=Math.max(zoom,3*h/w,row?2.08*h/free:0,row?3.94*h/Math.max(h-84,h*.5):0);
    const half=span*w/h/2;
    lens.left=-half;lens.right=half;lens.top=span/2;lens.bottom=-span/2;
    look(lens);
    const project=(x,y,z)=>{
      pt.set(x,y,z).project(lens);
      return [(1+pt.x)*w/2,(1-pt.y)*h/2];
    };
    if(row){
      const at=project(...links.get("wheel_rl").position.toArray());
      mark("wheel",at);
      put("gap-tag",at,h*.55,"Rear left · "+gapText(row.gap),"left");
      box=detail(row);
      if(turn.native)view.floor?.paint(row,project,w,h);
    }else{
      const com=project(q.x,0,q.z), base=project(q.pressure,0,.004);
      const rear=project(rig.rear,0,0), front=project(rig.front,0,0);
      const weight=project(...rig.ballast.slice(1));
      mark("mass",com);mark("pressure",base);mark("pivot",front);
      line("gravity",com,base);line("base",rear,front);
      put("mass-tag",com,Math.min(h*.49,com[1]-20),"CG · "+q.z.toFixed(3)+" m","left");
      put("ballast-tag",weight,h*.72,q.ballast?rig.ballast[0]+" kg ballast":"Mass excluded","left");
      const target=q.load?project(rig.reach,0,q.cargoZ):project(.62,0,q.stroke+rig.pocket);
      put("fork-tag",target,Math.min(h*.62,target[1]-25),q.load?+q.load.toFixed(1)+" kg on forks":"Empty forks","right");
      put("front-tag",front,h*.82,"Front axle","right");
      hud.classList.toggle("outside",!q.supported);
    }
    return lens;
  }
  function render(renderer){
    const previous=renderer.toneMappingExposure;
    try{
      renderer.toneMappingExposure=1.08;
      if(!pair)renderer.render(stage,lens);
      if(box||pair){
        renderer.getSize(size);renderer.getViewport(viewport);renderer.getScissor(crop);
        const test=renderer.getScissorTest();
        try{
          renderer.setScissorTest(true);
          if(box)tire(renderer,box);
          if(pair){
            const split=Math.floor(size.x/2);
            for(const [i,p] of pair.entries()){
              const dims=[i?split:0,0,i?size.x-split:split,size.y];
              renderer.setScissor(...dims);renderer.setViewport(...dims);
              recorded(p.source,p.sample);
              renderer.render(stage,p.cam);
              if(p.detail)tire(renderer,p.detail);
            }
          }
        }finally{
          renderer.setViewport(viewport);renderer.setScissor(crop);renderer.setScissorTest(test);
        }
      }
    }finally{renderer.toneMappingExposure=previous;}
  }
  return {camera,render,invalidate(){signature=null;}};
}
