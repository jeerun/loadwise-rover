/* Optical fittings on the surveyed Shipping and Packing facades. Coordinates are metres, +Z up. */
(() => {
  "use strict";
  const installations = new WeakMap();
  window.installFleetFactoryArchitecture = function installFleetFactoryArchitecture(frameWindow,site) {
    const scene = frameWindow.fleetVehicleCameraScene?.();
    const portals = scene?.reg?.portalCenters;
    const outbound=site?.banks.find(b=>b.id==="outbound");
    if (!scene?.world || !outbound || !site.portals || !["north_d","north_e","south_e","south_e_court"].every(id => portals?.[id])) return {enabled:false};
    const {world,T} = scene;
    if (installations.has(world)) return installations.get(world);
    const root = new T.Group();
    root.name = "Factory facade fittings · Shipping / Packing";
    const cube = new T.BoxGeometry(1,1,1), round = new T.CylinderGeometry(.5,.5,1,12);
    const coat = new T.MeshStandardMaterial({name:"Dock enamel and powder coat",color:0xffffff,roughness:.66,metalness:.27});
    const metal = new T.MeshStandardMaterial({name:"Facade folded zinc and steel",color:0xffffff,roughness:.43,metalness:.59});
    const opal = new T.MeshStandardMaterial({name:"Canopy opal diffuser",color:0xffe6ba,emissive:0xffe0ad,emissiveIntensity:1.4});
    const iron=0x354747, green=0x405c59, zinc=0xb5b6a8, warm=0xe4ddcc, rubber=0x313b38, ochre=0xc98e4f;
    const batches = new Map(), mover = new T.Object3D(), upY = new T.Vector3(0,1,0);
    const point = (x,y,z) => new T.Vector3(origin[0]+tx*x+nx*y,origin[1]+ty*x+ny*y,z);
    const vertex=[], uv=[], triangles=[];
    let origin,nx,ny,tx,ty,azimuth;
    function face(at,x,y) {
      origin=at; nx=x; ny=y; tx=-y; ty=x; azimuth=Math.atan2(ty,tx);
    }
    function part(geo,mat,tint) {
      const key=geo.uuid+mat.uuid;
      if (!batches.has(key)) batches.set(key,{geo,mat,parts:[]});
      mover.updateMatrix();
      batches.get(key).parts.push([mover.matrix.clone(),tint]);
    }
    function box(tint,x,y,z,width,depth,height,mat=coat) {
      mover.position.copy(point(x,y,z)); mover.rotation.set(0,0,azimuth); mover.scale.set(width,depth,height);
      part(cube,mat,tint);
    }
    function rod(tint,a,b,diameter) {
      const p=point(...a), q=point(...b), dir=q.clone().sub(p);
      mover.position.copy(p.lerp(q,.5)); mover.scale.set(diameter,dir.length(),diameter);
      mover.quaternion.setFromUnitVectors(upY,dir.normalize()); part(round,metal,tint);
    }
    // All signs, weathered enamel and fan faces share one diffuse atlas and one draw.
    const atlas=frameWindow.document.createElement("canvas");
    atlas.width=1024;atlas.height=1024;
    const ctx=atlas.getContext("2d"), rows=4;
    const text=(s,x,y,size,col) => {
      ctx.fillStyle=col;ctx.font="700 "+size+"px Arial";ctx.fillText(s,x,y);
    };
    for (const [i,letter,sub] of [[0,"F","EAST DOCK"],[1,"D","COURT ENTRY"],[2,"F","EAST ENTRY"]]) {
      const label=site.departments.find(department=>department.id===letter).name.toUpperCase();
      ctx.save();ctx.translate(0,i*256);
      ctx.fillStyle="#294746";ctx.fillRect(0,0,1024,256);
      ctx.fillStyle="#b97e41";ctx.fillRect(0,0,17,256);ctx.fillRect(243,38,4,181);
      text(letter,41,212,221,"#f1e6cf");text(label,284,147,92,"#f2eadb");
      text(sub,289,205,35,"#d4b990");
      // Rivet heads, panel joints and rain marks belong to the painted plate.
      let seed=391;
      for (let j=0;j<340;j++){
        seed=(Math.imul(seed,1664525)+1013904223)>>>0;
        const x=seed%1024,y=(seed>>>10)%256;
        ctx.fillStyle=j%3?"rgba(13,30,25,.08)":"rgba(232,224,199,.13)";
        ctx.fillRect(x,y,1+(seed%3),j%8?1:4+seed%14);
      }
      for(const x of [15,1007]) for(const y of [15,239]){
        ctx.fillStyle="#152e2c";ctx.fillRect(x-4,y-4,8,8);ctx.fillStyle="#aba998";ctx.fillRect(x-2,y-3,4,4);
      }
      ctx.restore();
    }
    // The outlets have curved impeller vanes behind stationary wire guards.
    ctx.save();ctx.translate(0,768);ctx.fillStyle="#6f7d78";ctx.fillRect(0,0,256,256);
    ctx.translate(128,128);ctx.fillStyle="#263434";ctx.beginPath();ctx.arc(0,0,110,0,7);ctx.fill();
    for(let j=0;j<7;j++){
      ctx.rotate(2*Math.PI/7);ctx.fillStyle=j%2?"#586862":"#63726b";ctx.beginPath();ctx.moveTo(10,-12);
      ctx.bezierCurveTo(38,-45,86,-65,101,-27);ctx.quadraticCurveTo(69,-13,24,12);ctx.fill();
    }
    ctx.strokeStyle="#91998d";ctx.lineWidth=2;
    for(let r=24;r<115;r+=8){ctx.beginPath();ctx.arc(0,0,r,0,7);ctx.stroke();}
    for(let j=0;j<6;j++){ctx.rotate(Math.PI/6);ctx.fillStyle="#acb0a4";ctx.fillRect(-1,-106,2,212);}
    ctx.fillStyle="#6a7771";ctx.beginPath();ctx.arc(0,0,16,0,7);ctx.fill();ctx.restore();
    const texture=new T.CanvasTexture(atlas);texture.colorSpace=T.SRGBColorSpace;texture.anisotropy=4;
    function plate(i,x,y,z,w,h) {
      const first=vertex.length/3, top=1-i/rows, bottom=top-1/rows, right=i===3?.25:1;
      for(const [a,b] of [[-.5,-.5],[.5,-.5],[.5,.5],[-.5,.5]]) vertex.push(...point(x+a*w,y,z+b*h).toArray());
      uv.push(.001,bottom+.001,right-.001,bottom+.001,right-.001,top-.001,.001,top-.001);
      triangles.push(first,first+1,first+2,first,first+2,first+3);
    }
    function placard(i,x,y,z,w,h){
      box(iron,x,y-.025,z,w+.06,.05,h+.055);plate(i,x,y+.003,z,w,h);
    }
    // Exterior on the solid Shipping north wall, directly across from the Packing door.
    // The collision plane stays at its registered location. Low fittings project less than .20 m.
    const [dockX]=portals.north_d, [,courtY]=portals.south_e_court;
    face([dockX,courtY],0,1);
    box(iron,0,.08,.285,9.72,.095,.23);
    for(let i=-4;i<=4;i++) box(zinc,i*1.13,.142,.28,.065,.045,.24,metal);
    placard(0,-.80,.124,1.21,3.34,.83);
    for(const x of [1.94,3.07]){
      box(iron,x,.07,1.69,1.06,.14,1.63);box(zinc,x,.145,1.70,.99,.049,1.54,metal);
      plate(3,x,.173,1.94,.85,.85);
      for(let i=0;i<5;i++)box(iron,x,.178,1.11+i*.071,.81,.031,.027,metal);
    }
    for(const [x,z] of [[-4.33,2.59],[-4.19,2.69]]){
      rod(zinc,[x,.12,.38],[x,.12,z],.061);rod(zinc,[x,.12,z],[3.65,.12,z],.061);
      for(let i=-3;i<=3;i+=2)box(green,i,.136,z,.069,.080,.095,metal);
    }
    function canopy(x,w,z){
      box(iron,x,.22,z,w,.58,.085);
      box(zinc,x,.513,z+.012,w+.06,.043,.11,metal);
      const supports=Math.max(2,Math.ceil(w/1.52));
      for(let i=0;i<supports;i++){
        const u=x-w*.44+w*.88*i/(supports-1);
        box(green,u,.06,z-.14,.072,.09,.35);
        rod(zinc,[u,.065,z-.30],[u,.446,z-.040],.037);
      }
    }
    canopy(-.26,8.38,3.00);
    // A sealed switchboard with overhead cable trunking serves the adjacent Outbound bank.
    // Anchor it to the solid wall, west of the separate court gate and its painted department sign.
    const [west,east,,north]=outbound.bounds_xy_m;
    face([east-(east-west)/3,north],0,1);
    box(iron,0,.06,.38,2.50,.11,.19);
    for(const u of [-.80,0,.80]){
      box(green,u,.063,1.04,.777,.125,1.26);
      box(0x9daaa0,u,.132,1.04,.733,.025,1.19);
      box(rubber,u+.26,.158,.98,.025,.027,.099);
      for(let i=0;i<4;i++)box(iron,u,.153,.56+i*.048,.47,.025,.017);
      box(ochre,u-.16,.152,1.42,.22,.016,.072);
      rod(zinc,[u,.075,1.67],[u,.075,2.46],.071);
    }
    box(zinc,-.93,.098,2.50,4.61,.14,.15,metal);
    for(const u of [-2.86,-2.70]){
      rod(zinc,[u,.10,2.48],[u,.10,.34],.064);
      for(const z of [.60,1.47,2.18])box(iron,u,.110,z,.107,.088,.047,metal);
    }
    function entry(id,dx,dy,side) {
      const p=site.portals.find(p=>p.id===id), span=p.width_m, z=p.height_m;
      face(portals[id],dx,dy);
      canopy(0,span+.56,z+.37);
      box(iron,0,.23,z+.28,1.17,.24,.086);
      box(warm,0,.35,z+.27,1.09,.069,.100,opal);
      // A bolted external switch enclosure sits on the solid spandrel beside the opening.
      const x=side*(span*.5+.28);
      box(green,x,.089,.64,.33,.15,.39);box(zinc,x,.173,.65,.27,.025,.31,metal);
      box(rubber,x+.080,.193,.63,.019,.026,.082);
      rod(iron,[x,.07,.09],[x,.07,.443],.036);
      return z;
    }
    function header(id,dx,dy,side,label){
      const z=entry(id,dx,dy,side);
      for(const x of [-.62,.62])box(iron,x,.06,z+.48,.05,.08,.29);
      placard(label,0,.112,z+.64,1.69,.42);
    }
    header("north_d",0,-1,1,1);
    header("south_e",1,0,-1,2);
    // Shipping's exposed jambs carry laminated rubber fenders, recessed between steel cheeks.
    const shipping=site.portals.find(p=>p.id==="south_e");
    for(const side of [-1,1]){
      const shoulder=side*(shipping.width_m/2+.26);
      box(iron,shoulder,.076,1.42,.32,.10,.87,metal);
      for(let j=0;j<7;j++)box(rubber,shoulder,.142,1.095+j*.10,.26,.10,.086);
    }
    for(const u of [2.77,4.15]) {
      box(iron,u,.072,1.61,1.12,.12,1.23);
      for(let j=0;j<11;j++)box(zinc,u,.144,1.09+j*.103,1.01,.094,.039,metal);
      box(green,u,.12,2.25,1.23,.16,.052);
    }
    entry("north_e",1,0,1);
    const surface=new T.BufferGeometry();
    surface.setAttribute("position",new T.Float32BufferAttribute(vertex,3));
    surface.setAttribute("uv",new T.Float32BufferAttribute(uv,2));surface.setIndex(triangles);surface.computeVertexNormals();
    const print=new T.MeshStandardMaterial({name:"Dock enamel plates",map:texture,metalness:.16,roughness:.68});
    const boards=new T.Mesh(surface,print);boards.receiveShadow=true;boards.raycast=()=>{};root.add(boards);
    let instances=0;
    for (const {geo,mat,parts} of batches.values()){
      const mesh=new T.InstancedMesh(geo,mat,parts.length);
      parts.forEach(([matrix,tint],i)=>{mesh.setMatrixAt(i,matrix);mesh.setColorAt(i,new T.Color(tint));});
      mesh.castShadow=mat!==opal;mesh.receiveShadow=true;mesh.raycast=()=>{};
      root.add(mesh);instances+=parts.length;
    }
    world.add(root);
    const result={enabled:true,instances,drawCalls:root.children.length,locations:["shipping_court","outbound_court","north_d","south_e","north_e"],dispose(){
      world.remove(root);for(const o of root.children)o.dispose?.();
      for(const obj of [cube,round,coat,metal,opal,surface,print,texture])obj.dispose();
      installations.delete(world);
    }};
    installations.set(world,result);return result;
  };
})();
