/* Wall-mounted service details. Metres in the existing factory survey. All
 * parts are optical and stay on the stationary faces, outside the openings.
 * The offline camera export consumes these same transforms. */
(() => {
  "use strict";
  function layout(site) {
    const byId = id => site.portals.find(p=>p.id===id).xy_m;
    const [c,north]=byId("north_c"), [a]=byId("north_a"), [b]=byId("north_b"), [d]=byId("north_d");
    const [e,south]=byId("south_e_court");
    const parts=[], labels=[];
    const dark=0x203337, rubber=0x1a2628, zinc=0x94a2a1, tin=0xc7cbc1, enamel=0x456364, edge=0x748688, gold=0xe6a044;
    // u is measured to the right when facing each cabinet. The survey's
    // panel thickness differs between the north face and the inside bay.
    let px,py,dir;
    function face(x,y,side) {px=x;py=y;dir=side;}
    function bar(color,u,z,gap,width,height,depth,axis=0) {
      parts.push([axis,color,px-dir*u,py+dir*(gap+.5*depth),z,width,depth,height]);
    }
    function bolt(u,z,gap) { bar(tin,u,z,gap,.016,.016,.009,1); }
    function label(u,z,gap,width,txt) { labels.push([px-dir*u,py+dir*gap,z,dir,width,txt]); }
    function pipe(x,bottom,top,dia,color) {
      bar(color,x,(bottom+top)*.5,.022,dia,top-bottom,dia,2);
      for(let z=bottom+.15;z<top-.06;z+=.72) {
        bar(dark,x,z,.0,dia+.045,.042,.026);
        bar(tin,x,z,.018,dia+.01,.029,dia+.008,2);
      }
    }
    function cabinet(name,width=.58,center=.88) {
      // Formed case, overlapping gasket and hinged front.
      bar(dark,0,center,0,width-.042,.743,.074);
      bar(enamel,0,center,.059,width,.734,.041);
      bar(rubber,0,center,.098,width-.028,.703,.008);
      bar(0x829b99,0,center,.104,width-.041,.688,.014);
      bar(tin,0,center+.365,.007,width+.019,.015,.122);
      for(const dz of [-.21,.21]) bar(zinc,-width/2+.014,center+dz,.095,.024,.072,.03,2);
      for(let i=0;i<6;++i) {
        bar(dark,-.026,center-.24+i*.023,.117,width-.172,.012,.006);
        bar(edge,-.026,center-.235+i*.023,.122,width-.166,.005,.007);
      }
      const latch=width/2-.064;
      bar(dark,latch,center+.015,.117,.038,.128,.009);
      bar(tin,latch,center+.005,.127,.016,.082,.019);
      bolt(latch,center+.061,.127);
      label(-width*.065,center+.19,.119,width*.64,name);
      for(const side of [-1,1]) {
        for(const z of [center-.31,center+.31]) bolt((width*.5-.046)*side,z,.119);
        const x=side*width*.24;
        pipe(x,.04,center-.362,.042,zinc);
        bar(rubber,x,center-.39,.016,.054,.054,.054,2);
      }
      bar(zinc,0,.057,0,width*.87,.081,.111);
    }
    function lines(lo,hi,height,levels,packing=false) {
      for (const z of levels) {
        bar(rubber,(lo+hi)/2,z,0,hi-lo,.094,.032);
        bar(zinc,(lo+hi)/2,z+.013,.032,hi-lo,.044,.036);
        bar(edge,(lo+hi)/2,z-.017,.034,hi-lo,.013,.044);
        for(let x=lo+.1;x<hi;x+=.62) bar(dark,x,z,.029,.027,.083,.039);
      }
      const foot=packing?.263:.108;
      for(let x=lo+.12;x<hi-.015;x+=.29)bar(0x324448,x,(height+foot)*.5,.001,.011,height-foot,.013);
      if(packing)return;
      bar(0x273938,(lo+hi)/2,.089,0,hi-lo,.156,.024);
      bar(edge,(lo+hi)/2,.167,0,hi-lo,.016,.046);
    }
    function vent(u,z,w) {
      bar(edge,u,z,.0,w,.44,.043);
      bar(rubber,u,z,.043,w-.034,.401,.012);
      for(let j=0;j<9;++j)bar(zinc,u,z-.162+.041*j,.052,w-.06,.017,.034);
      for(const side of [-1,1])bar(dark,u+side*w*.22,z,.074,.018,.405,.017);
    }
    for(const [x,id] of [[c+1.34,"C / SERVICE"],[a+1.30,"A / STORE"],[b-1.68,"B / INFEED"],[b+1.53,"B / LINE"]]) {
      face(x,north-.064,-1);
      const compact=id==="B / LINE";
      lines(-.41,.41,1.412,[]);
      cabinet(id,.49,.818);
      const up=id==="B / INFEED"?1.32:2.83;
      pipe(.324,.034,up,.039,zinc);
      pipe(.390,.034,up,.021,gold);
      if(compact){vent(-.031,1.826,.494);label(-.028,2.32,.009,.537,"LINE 02");}
    }
    // A cold return and insulated riser occupy the otherwise blank jambs.
    for(const [x,id] of [[c-.765,"C / 01"],[a-1.48,"A / 01"],[b-1.169,"B / 01"]]){
      face(x,north-.064,-1);
      pipe(-.047,.036,2.902,.057,edge);
      pipe(.061,.036,2.902,.069,zinc);
      for(const z of [.27,.97,2.38])bar(dark,.061,z,.017,.084,.059,.084,2);
      bar(dark,0,1.25,0,.241,.23,.102);
      bar(enamel,0,1.25,.102,.22,.209,.018);
      label(0,1.272,.121,.195,id);
      bar(gold,-.045,1.19,.121,.067,.021,.007);
    }
    face(c+3.08,north-.064,-1);
    lines(-1.04,1.2,2.915,[.47,2.39]);
    vent(-.37,1.62,1.);
    pipe(.42,.53,2.34,.075,zinc);
    pipe(.57,.53,2.34,.043,zinc);
    face(d+2.15,north-.001,-1);
    lines(-.724,.634,1.042,[.308,.892],true);
    lines(.772,2.317,1.042,[.308,.892],true);
    lines(2.478,4.05,1.042,[.308,.892],true);
    vent(.14,.604,.98);vent(1.56,.604,.98);
    pipe(3.40,.31,.844,.055,zinc);
    label(3.03,.58,.026,.54,"D / PACK");
    face(e+3.087,south-.010,1);
    cabinet("F / EAST",.64,1.04);
    pipe(.48,.055,2.41,.064,zinc);
    pipe(.58,.055,2.41,.035,gold);
    face(c-2.02,south,1);
    cabinet("E / WEST",.51,1.17);
    pipe(.39,.05,2.43,.077,zinc);
    // Floor-level drip channels and expansion joints on the Shipping wall.
    for(let i=0;i<4;++i) {
      face(e+3+i*3,south-.010,1);
      lines(-1.457,i===0?1.35:1.457,.208,[]);
      if(i!==2)pipe(-1.282,.18,2.42,.045,edge);
    }
    // A recessed louvre strip under the Packing glazing, behind the columns.
    face(d-2.2,north-.001,-1);
    lines(-1.09,1.05,1.024,[.305,.937],true);
    vent(.35,.604,.94);
    label(-.58,.597,.052,.66,"D / PACK");
    // The next bay is behind Scout when it waits for a slot in the court.
    face(c-1.34,north+.108,1);
    cabinet("C / WEST",.575,.872);
    pipe(-.41,.041,2.82,.056,zinc);
    pipe(-.50,.041,2.82,.024,gold);
    vent(.382,1.588,.927);
    bar(dark,.055,.223,0,1.136,.051,.037);
    // Inside the doors the service enclosures face back into the bank.
    for(const [x,id] of [[c+1.11,"C / CELL"],[b-1.545,"B / FEED"],[a-1.64,"A / RACK"]]){
      face(x,north+.112,1);
      cabinet(id,.481,1.05);
      pipe(.29,.018,2.81,.035,zinc);
    }
    // Return wall beyond the conveyor. Rotate the face a quarter turn to
    // use the same pressings and keep its readable side toward the aisle.
    const corner=byId("packing_portal")[0], first=parts.length, firstLabel=labels.length;
    face(-north-1.12,corner-.143,-1);
    cabinet("B / MOTOR 02",.62,.932);
    pipe(.49,.036,2.35,.065,zinc);
    pipe(.596,.036,2.35,.031,gold);
    vent(-.738,.606,.69);
    bar(rubber,-.725,.306,0,.657,.082,.033);
    bar(edge,0,.114,0,1.81,.18,.041);
    bar(tin,0,.208,0,1.81,.018,.054);
    for(let i=first;i<parts.length;++i) {
      const [axis,color,x,y,z,w,h,d]=parts[i];
      parts[i]=[axis===1?3:axis,color,y,-x,z,h,w,d];
    }
    for(let i=firstLabel;i<labels.length;++i) {
      const [x,y,z,side,w,text]=labels[i];
      labels[i]=[y,-x,z,side*2,w,text];
    }
    // Bolted kick rails behind the infeed pallet and the service cell.
    for(const x of [b+1.49,c+3.05]){
      face(x,north+.113,1);
      const len=x<b?1.75:.79;
      bar(rubber,0,.185,0,len,.209,.028);
      bar(edge,0,.212,.028,len,.068,.012);
      for(let j=.046;j<len;j+=.224)bolt(j-len*.5,.212,.04);
      bar(zinc,0,.318,0,len,.022,.05);
      vent(-.06,.69,.55);
      pipe(len*.42,.037,2.465,.05,zinc);
    }
    return {parts,labels};
  }
  function drawPlates(g,labels) {
    g.canvas.width=512;g.canvas.height=128*labels.length;
    labels.forEach((row,i)=>{
      const y=i*128;
      g.fillStyle="#142628";g.fillRect(0,y,512,128);
      g.fillStyle="#e5b464";g.fillRect(5,y+5,11,118);
      g.fillStyle="#eceadc";g.font="bold 54px Arial";g.fillText(row[5],35,y+68,447);
      for(let j=0;j<106;++j) {
        const width=(j*j+3*i)%3+1;
        g.fillRect(35+3.8*j,y+83,width,19);
      }
      g.fillStyle="#778982";g.fillRect(452,y+82,32,21);
    });
  }
  // A tile in surface metres. Mipmapped joints and a low contrast aggregate
  // avoid the crawling hairlines of separate, almost coplanar geometry.
  function aggregate(g) {
    const n=512,rad=Math.PI*2;
    let seed=14309;
    function sample(){seed=(Math.imul(1664525,seed)+1013904223)>>>0;return seed/4294967296;}
    g.canvas.width=g.canvas.height=n;
    const tile=g.createImageData(n,n);
    const bands=[4,16,64,128].map(k=>{
      const a=Float32Array.from({length:k*k},()=>sample()-.5);
      return (x,y)=>{
        const h=x*k/n,v=y*k/n,i=h|0,j=v|0,dx=h-i,dy=v-j;
        const q=(i+1)%k,r=(j+1)%k;
        return (a[j*k+i]*(1-dx)+a[j*k+q]*dx)*(1-dy)+(a[r*k+i]*(1-dx)+a[r*k+q]*dx)*dy;
      };
    });
    for(let y=0;y<n;y++)for(let x=0;x<n;x++){
      const index=(y*n+x)*4;
      const grit=sample()-.5;
      const aggregate=158+grit*36+bands[0](x,y)*19+bands[1](x,y)*31+bands[2](x,y)*18+bands[3](x,y)*17;
      const dx=Math.abs(x-.5*n),dy=Math.abs(y-.5*n),joint=Math.min(dx,dy);
      tile.data[index]=aggregate*(joint<1.5?.53:joint<2.5?1.17:joint<6?.93:1);
      tile.data[index+1]=aggregate;
      tile.data[index+2]=130+grit*43+bands[1](x,y)*68;
      tile.data[index+3]=255;
    }
    g.putImageData(tile,0,0);
    // Flecks in the resin and fine arcs of wear. No black skid trail.
    for(let i=0;i<58;i++){
      g.strokeStyle=i%2?"#232d3218":"#dadebd27";
      g.beginPath();const a=sample()*rad;
      g.arc(60+sample()*380,60+sample()*380,35+sample()*160,a,a+.08+sample()*.43);
      g.lineWidth=.35+sample()*1.1;g.stroke();
    }
  }
  function textures(world,T) {
    const g=document.createElement("canvas").getContext("2d");
    aggregate(g);
    const tile=new T.CanvasTexture(g.canvas);
    tile.wrapT=tile.wrapS=T.RepeatWrapping;tile.anisotropy=4;
    const undo=new Map();
    function dress(m) {
      if(!m?.isMeshStandardMaterial||undo.has(m))return;
      const floor=/^(Court \/ (asphalt|concrete)|concrete|Sealed facility floor|Aisle \/ worn epoxy vehicle lane|Survey \/ (ivory|store|line|paint))$/.test(m.name);
      const wall=/^(Hall (lower|panel|gasket)|Shipping \/ wall|Cabinet enamel|Dock enamel and powder coat|Court \/ (steel|green))$/.test(m.name);
      if(!floor&&!wall)return;
      const shader=m.onBeforeCompile,prior=m.customProgramCacheKey,base=prior.call(m);
      m.customProgramCacheKey=()=>base+(floor?"/slab":"/skin");
      m.onBeforeCompile=function(s,r) {
        shader.call(this,s,r);
        s.uniforms.lwAggregate={value:tile};
        s.vertexShader="varying vec3 lwMeters;\n"+s.vertexShader.replace("#include <project_vertex>",`#include <project_vertex>
          vec4 lwPos=vec4(transformed,1.);
          #ifdef USE_INSTANCING
            lwPos=instanceMatrix*lwPos;
          #endif
          lwMeters=(modelMatrix*lwPos).xyz;`);
        const finish=floor?`
          float lwFloor=1.-smoothstep(.012,.038,abs(lwMeters.z));
          vec3 lwStone=texture2D(lwAggregate,lwMeters.xy/2.65).rgb;
          float lwWear=texture2D(lwAggregate,lwMeters.yx*1.41).g;
          diffuseColor.rgb*=mix(1.,clamp(.02+1.15*lwStone.r+.26*lwWear,.36,1.10),lwFloor);
          roughnessFactor=clamp(roughnessFactor+lwFloor*(lwStone.b*.31-.20),.22,1.);`:`
          vec2 lwPanel=vec2(lwMeters.x+.87*lwMeters.y,lwMeters.z);
          float lwBase=smoothstep(0.,.85,lwMeters.z);
          float lwRuns=texture2D(lwAggregate,lwPanel*vec2(1.7,.13)).g;
          float lwGrain=texture2D(lwAggregate,lwPanel*vec2(.61,1.5)).g;
          diffuseColor.rgb*=clamp(.052+.29*lwBase+.59*lwRuns+.39*lwGrain,.50,1.14);
          roughnessFactor=clamp(roughnessFactor+(lwGrain-.67)*.39,.20,1.);`;
        s.fragmentShader="varying vec3 lwMeters; uniform sampler2D lwAggregate;\n"+s.fragmentShader.replace("#include <metalnessmap_fragment>","#include <metalnessmap_fragment>\n"+finish);
      };
      m.needsUpdate=true;
      undo.set(m,()=>{m.customProgramCacheKey=prior;m.onBeforeCompile=shader;m.needsUpdate=true;});
    }
    world.traverse(o=>{if(o.isMesh)dress(o.material);});
    return function dispose(){for(const revert of undo.values())revert();tile.dispose();};
  }
  if(typeof module==="object"&&module.exports){module.exports={layout,drawPlates,aggregate};return;}
  function install({world,T,site}) {
    const {parts,labels}=layout(site);
    const root=new T.Group();
    root.name="Service banks · optical fittings";
    const coat=new T.MeshStandardMaterial({name:"Cabinet enamel",roughness:.49,metalness:.39});
    const pipe=new T.MeshStandardMaterial({name:"Conduit",roughness:.38,metalness:.57});
    const t=new T.Object3D(),tint=new T.Color();
    for (const round of [false,true]){
      const batch=parts.filter(([axis])=>!!axis===round);
      const geometry=round?new T.CylinderGeometry(.5,.5,1,10):new T.BoxGeometry();
      const units=new T.InstancedMesh(geometry,round?pipe:coat,batch.length);
      batch.forEach(([axis,color,x,y,z,w,d,h],i)=>{
        t.position.set(x,y,z);
        t.rotation.x=axis===2?Math.PI/2:0;
        t.rotation.z=axis===3?-Math.PI/2:0;
        t.scale.set(axis===3?d:w,axis===2?h:axis===3?w:d,axis===2?d:h);
        t.updateMatrix();
        units.setMatrixAt(i,t.matrix);
        units.setColorAt(i,tint.setHex(color));
      });
      units.castShadow=units.receiveShadow=true;
      root.add(units);
    }
    const g=document.createElement("canvas").getContext("2d");
    drawPlates(g,labels);
    const plate=new T.CanvasTexture(g.canvas);
    plate.colorSpace=T.SRGBColorSpace;
    plate.anisotropy=4;
    const enamel=new T.MeshStandardMaterial({name:"Service identification",map:plate,roughness:.56});
    const geo=new T.BufferGeometry(),p=[],uv=[],ix=[];
    labels.forEach(([x,y,z,dir,w],i)=>{
      for(const [u,v] of [[0,0],[1,0],[1,1],[0,1]]){
        const across=Math.abs(dir)===2, shift=(u-.5)*Math.sign(dir)*w;
        p.push(x-(across?0:shift),y+(across?shift:0),z+(v-.5)*w*.25);
        uv.push(.004+.992*u,1-(i+.97-v*.94)/labels.length);
      }
      for(const j of [0,1,2,0,2,3])ix.push(i*4+j);
    });
    geo.setAttribute("position",new T.Float32BufferAttribute(p,3));
    geo.setAttribute("uv",new T.Float32BufferAttribute(uv,2));
    geo.setIndex(ix);geo.computeVertexNormals();
    const signs=new T.Mesh(geo,enamel);signs.receiveShadow=true;root.add(signs);
    for(const child of root.children)child.raycast=()=>{};
    world.add(root);
    const unpaint=textures(world,T);
    return {parts:parts.length,plates:labels.length,drawCalls:root.children.length,dispose(){
      unpaint();world.remove(root);
      for(const child of root.children){child.dispose?.();child.geometry.dispose();child.material.dispose();}
      plate.dispose();
    }};
  }
  let timer,asset;
  function start() {
    const scene=window.fleetVehicleCameraScene?.();
    if(!scene?.site?.portals || !window.fleetEnvironmentInspection){
      if(!document.hidden && document.documentElement.dataset.factoryEnvironment!=="unavailable")timer=setTimeout(start,180);
      return;
    }
    if (!asset)asset=install(scene);
    document.documentElement.dataset.serviceBanks=String(asset.parts);
  }
  function show(){if(!document.hidden&&!asset){clearTimeout(timer);start();}}
  document.addEventListener("visibilitychange",show);
  window.addEventListener("pagehide",event=>{
    if(event.persisted)return;
    document.removeEventListener("visibilitychange",show);
    clearTimeout(timer);asset?.dispose();
  });
  start();
})();
