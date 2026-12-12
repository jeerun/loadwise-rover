// Pickup scenery is visual. Coordinate the two floor lanes and shelf rows with
// isaac_bridge/capture_twin_forklift.py and isaac_bridge/industrial_racks.py.
function pickupWarehouse(studio, lanes) {
  const {T,world,group,texture,paint,draw,box,batch,label,shade} = studio;
  let seed=19;
  const random = () => (seed = (1664525*seed+1013904223)>>>0) / 4294967296;
  const building=group();
  const floorName="Sealed facility floor";
  const stone=studio.scan(floorName),normal=studio.scan(floorName,"normalMap");
  const concrete = stone || texture(768,768,(ctx,w,h)=>{
    ctx.fillStyle="#94836c";ctx.fillRect(0,0,w,h);
    const layer=document.createElement("canvas");
    for(const [size,alpha] of [[8,.10],[24,.12],[80,.21],[215,.24],[768,.26]]) {
      layer.width=layer.height=size;
      const g=layer.getContext("2d"), image=g.createImageData(size,size);
      for(let i=0;i<image.data.length;i+=4) {
        const v=255*random();
        image.data.set([v,v,v,255],i);
      }
      g.putImageData(image,0,0);
      ctx.globalAlpha=alpha;
      ctx.drawImage(layer,0,0,w,h);
    }
    ctx.globalAlpha=1;
    for(let i=0;i<130;i++){
      const x=random()*w,y=random()*h;
      ctx.beginPath();ctx.moveTo(x,y);
      ctx.lineTo(x+random()*80-40,y+random()*30-14);
      ctx.lineWidth=1+random()*2;
      ctx.strokeStyle=i%2?"#241c1615":"#fff5e01b";ctx.stroke();
    }
  });
  concrete.wrapS=concrete.wrapT=T.RepeatWrapping;
  concrete.repeat.set(20,10);
  const finish=new T.MeshStandardMaterial({map:concrete,roughness:.59,metalness:.025,envMapIntensity:.32});
  if(stone){
    // Keep the two-metre aggregate scan legible in motion on small screens.
    finish.onBeforeCompile=shader=>{
      shader.fragmentShader=shader.fragmentShader.replace("#include <map_fragment>",
        "#include <map_fragment>\nfloat luma=dot(diffuseColor.rgb,vec3(.2126,.7152,.0722));"+
        "diffuseColor.rgb=mix(vec3(.195,.19,.18),mix(diffuseColor.rgb,vec3(luma),.4),.69);");
    };
  }
  if(normal){
    normal.repeat.copy(concrete.repeat);
    finish.normalMap=normal;
    finish.normalScale.set(.34,.34);
  } else {
    finish.bumpMap=concrete;
    finish.bumpScale=.0016;
  }
  const floor=draw(world,new T.PlaneGeometry(40,20),finish,[-6,2,0]);
  floor.castShadow=false;
  for(const x of [-7,-3,.032,4.03,8.03])box(building,0x565550,[x,0,.0004],[.006,20,.0003]);
  for(const y of [-5,-3,0,3])box(building,0x565550,[0,y,.0004],[40,.006,.0003]);
  for(const [i,y] of lanes.entries()) {
    for(const sign of [-1,1]){
      box(building,0xd3c6aa,[.75,y+sign*.61,.0007],[2.20,.025,.0003]);
      for(const x of [-.34,1.84])box(building,0xd99425,[x,y+sign*.49,.0008],[.027,.25,.0003]);
    }
    label(building,[2.1,y,.001],[.55,.28],[0,0,Math.PI/2],i?"B":"A","#e7d9bf");
  }
  const zinc=paint(0x808f90,.58,.53), post=paint(0x354856,.42,.45);
  const timber=paint(0x977654,.86,0), board=paint(0x675342,.86,0);
  // Ambient contact at the stock's bottom edge and shaded shelf interiors,
  // also visible in the distant bays outside the vehicle shadow frustum.
  const paper=texture(128,128,(c,w,h)=>{
    const v=c.createLinearGradient(0,0,0,h);
    v.addColorStop(0,"#e3d8d0");v.addColorStop(.025,"#fff");
    v.addColorStop(.56,"#f4ede9");v.addColorStop(.95,"#e6dbd0");v.addColorStop(1,"#98836e");
    c.fillStyle=v;c.fillRect(0,0,w,h);
    for(let i=0;i<128;i+=2){c.fillStyle="rgba(66,38,18,"+(.065*random())+")";c.fillRect(i,0,1,h)}
    c.fillStyle="#62381730";c.fillRect(0,0,2,h);c.fillRect(w-2,0,2,h);
  });
  const stock=[0xbc9066,0xa7815d,0xbe9e7b,0x927153,0xbb8855,0x8d6945].map(c=>{
    const m=paint(c,.9,0);m.map=paper;return m;
  });
  for(const y of [6.75,-3.54]){
    const face=y>0?-1:1;
    for(let i=0;i<=10;i++){
      const x=-16.35+i*2.78;
      for(const s of [-1,1]) {
        box(building,post,[x,y+s*.53,2.86],[.073,.08,5.72]);
        box(building,zinc,[x,y+s*.53,.013],[.15,.15,.026]);
        box(building,i%4?0x983e0a:0xdf9915,[x,y+s*.53,.14],[.092,.099,.252]);
        box(building,post,[x-.029,y+s*.574,2.92],[.014,.019,5.40]);
        box(building,0x1d282d,[x,y+s*.57,2.92],[.024,.012,5.4]);
      }
      for(let j=0;j<4;j++)box(building,zinc,[x,y,.935+j*1.35],[.032,.046,1.68],0,[(j%2?1:-1)*.638,0,0]);
      if(i===10)continue;
      const center=x+1.39;
      for(const z of [.22,2.08,3.96]){
        for(const s of [-1,1]){
          box(building,0xc75c13,[center,y+s*.53,z],[2.715,.065,.138]);
          box(building,0x76330e,[center,y+s*.53,z-.062],[2.704,.078,.02]);
        }
        box(building,board,[center,y,z+.052],[2.66,1.011,.041]);
        box(building,0x787473,[center,y-face*.58,z+.923],[2.695,.018,1.78]);
        box(building,0xded4c0,[x+.19,y+face*.566,z],[.244,.004,.077]);
        for(const k of [0,1,2])box(building,0x303f41,[x+.14+k*.038,y+face*.569,z],[.018,.004,.036]);
        for(const dx of [-.66,.66]){
          const a=center+dx;
          if(random()<.1 && Math.abs(a)>6)continue;
          box(building,board,[a,y,z+.094],[1.12,.92,.042]);
          for(const off of [-.51,0,.51])box(building,timber,[a+off,y,z+.16],[.082,.92,.09]);
          box(building,timber,[a,y,z+.198],[1.12,.92,.038]);
          box(building,board,[a,y,z+.226],[1.12,.92,.018]);
          const h=.26+random()*.18, count=(Math.abs(a)>6?1:2)+Math.floor(random()*2);
          const bin=random()<.15;
          for(let level=0;level<count;level++)for(const sign of [-1,1]) {
            const q=a+sign*.26, t=z+.237+h*(level+.5), m=stock[Math.floor(random()*stock.length)];
            box(building,bin?0x415451:m,[q,y,t],[.505,.842,h-.006]);
            if(bin)box(building,0x606b65,[q,y,t+h/2-.029],[.516,.865,.054]);
            else box(building,0xc09873,[q,y+face*.422,t+.5*h-.047],[.045,.004,.09]);
            if(random()<.54){
              box(building,0xddd6c4,[q+.119,y+face*.424,t-.046],[.117,.006,.066]);
              box(building,0x777367,[q+.119,y+face*.43,t-.055],[.074,.006,.017]);
            }
          }
        }
      }
    }
    shade(building,-2.5,y,.0011,38,3.25,.95);
    shade(building,-2.5,y,.0015,42,1.89,.87);
    box(building,0x959895,[-3,y-face*1.6,4],[34,.16,8]);
  }
  box(building,0x747875,[-20,1,4],[.32,14,8]);
  for(const y of [-2.12,2.12,6.20]){
    box(building,post,[-19.8,y,2.15],[.2,3.38,4.3]);
    box(building,zinc,[-19.68,y,2.04],[.07,3.1,4.04]);
    for(let i=0;i<18;i++)box(building,0x535b61,[-19.64,y,.12+i*.217],[.01,3.10,.016]);
    for(const s of [-1,0,1]){
      box(building,0x293033,[-19.615,y+s*.95,2.14],[.04,.78,.29]);
      box(building,0x87959c,[-19.586,y+s*.95,2.14],[.024,.71,.215]);
    }
    for(const s of [-1,1])box(building,0xffb124,[-19.25,y+s*1.65,.53],[.115,.115,1.06]);
  }
  batch(building);
}
