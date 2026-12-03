/* Optical set dressing for the operating yard, in the square factory's metre frame (+Z up).
   The recorded route graph, truck rigs, loads and dedicated camera mounts remain authoritative. */
(() => {
  "use strict";
  const installed = new WeakMap();
  window.installPairedScene = function installPairedScene(frameWindow) {
    const scene = frameWindow.fleetVehicleCameraScene?.();
    if (!scene?.reg || !scene.world) return {enabled:false};
    if (installed.has(scene.world)) return installed.get(scene.world);
    const {T,world} = scene;
    const root = new T.Group();
    root.name = "East transfer works · optical fittings";
    const box = new T.BoxGeometry(1,1,1);
    const cylinder = new T.CylinderGeometry(.5,.5,1,16);
    const transform = new T.Object3D(), yAxis = new T.Vector3(0,1,0);
    const batches = new Map(), matrix = new T.Matrix4(), color = new T.Color();
    const coated = new T.MeshStandardMaterial({name:"Industrial powder coat",color:0xffffff,metalness:.26,roughness:.57});
    const metal = new T.MeshStandardMaterial({name:"Weathered zinc",color:0xffffff,metalness:.69,roughness:.42});
    const dry = new T.MeshStandardMaterial({name:"Yard concrete and seals",color:0xffffff,metalness:.01,roughness:.9});
    const glass = new T.MeshStandardMaterial({name:"Clerestory glass",color:0x829c9c,metalness:.48,roughness:.2});
    const light = new T.MeshStandardMaterial({name:"Opal diffuser",color:0xfff6d7,emissive:0xffebbb,emissiveIntensity:1.7});
    const steel=0x263c42, zinc=0x9baba9, teal=0x365654, rubber=0x26312f, ochre=0xcd913e;
    // The new apron and panels need metre-scale grain. Instanced boxes range
    // from a pin to a whole slab, so unit-box UVs would visibly stretch it.
    let seed=17501;
    const random=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);
    const side=128, pixels=new Uint8Array(side*side*4);
    for(let y=0;y<side;y++) for(let x=0;x<side;x++) {
      const i=4*(y*side+x);
      const band=Math.sin(y*2*Math.PI/side)+.55*Math.cos((x+y)*4*Math.PI/side);
      pixels[i]=Math.max(0,Math.min(255,122+33*band+(random()-.5)*118));
      pixels[i+1]=Math.max(0,Math.min(255,120+41*band+(random()-.5)*59));
      pixels[i+2]=pixels[i];pixels[i+3]=255;
    }
    const grain=new T.DataTexture(pixels,side,side);
    grain.wrapS=grain.wrapT=T.RepeatWrapping;grain.generateMipmaps=true;
    grain.minFilter=T.LinearMipmapLinearFilter;grain.magFilter=T.LinearFilter;grain.needsUpdate=true;
    for(const [material,strength] of [[coated,.22],[metal,.20],[dry,.43]]) {
      material.onBeforeCompile=shader=>{
        shader.uniforms.yardGrain={value:grain};
        shader.vertexShader="varying vec3 yardPosition;\n"+shader.vertexShader.replace("#include <project_vertex>",
          "yardPosition = (modelMatrix * instanceMatrix * vec4(transformed,1.)).xyz;\n#include <project_vertex>");
        shader.fragmentShader="varying vec3 yardPosition; uniform sampler2D yardGrain;\n"+shader.fragmentShader
          .replace("#include <color_fragment>","#include <color_fragment>\n"+
            "vec2 yardUV = vec2(yardPosition.x+yardPosition.y*.37,yardPosition.z+yardPosition.y*.69);"+
            "vec2 yardWear=texture2D(yardGrain,yardUV*.61).rg-.5;"+
            "diffuseColor.rgb*=1.+yardWear.r*"+strength.toFixed(2)+";")
          .replace("#include <roughnessmap_fragment>","#include <roughnessmap_fragment>\nroughnessFactor=clamp(roughnessFactor+yardWear.g*.20,.18,.97);");
      };
      material.customProgramCacheKey=()=>"yard-grain-1/"+strength;
    }
    let base = new T.Matrix4(), instances = 0, drawCalls = 0;
    function section(x,y,z,azimuth) {
      base = new T.Matrix4().makeRotationZ(azimuth);
      base.setPosition(x,y,z);
    }
    function add(geometry,material,tint,xyz,size,rotation) {
      const key=geometry.uuid+material.uuid;
      if (!batches.has(key)) batches.set(key,{geometry,material,parts:[]});
      transform.position.fromArray(xyz);
      transform.scale.fromArray(size);
      if (rotation) transform.quaternion.copy(rotation); else transform.quaternion.identity();
      transform.updateMatrix();
      batches.get(key).parts.push([matrix.multiplyMatrices(base,transform.matrix).clone(),tint]);
      instances++;
    }
    function block(m,t,x,y,z,w,d,h) { add(box,m,t,[x,y,z],[w,d,h]); }
    function beam(m,t,a,b,w,d=w,geometry=box) {
      const p=new T.Vector3(...a), q=new T.Vector3(...b), direction=q.clone().sub(p);
      const length=direction.length();
      add(geometry,m,t,p.lerp(q,.5).toArray(),[w,length,d],
        new T.Quaternion().setFromUnitVectors(yAxis,direction.normalize()));
    }
    function pipe(m,t,a,b,diameter) { beam(m,t,a,b,diameter,diameter,cylinder); }

    function printedFace(x,y,z,width,height,canvas,name,transparent=false) {
      const tex=new T.CanvasTexture(canvas);tex.colorSpace=T.SRGBColorSpace;tex.anisotropy=4;
      const material=new T.MeshStandardMaterial({name,map:tex,roughness:.70,metalness:.09,transparent,depthWrite:!transparent});
      const face=new T.Mesh(new T.PlaneGeometry(width,height),material);
      face.rotation.x=Math.PI/2;face.position.set(x,y,z);face.updateMatrix();
      face.matrix.premultiply(base);face.matrix.decompose(face.position,face.quaternion,face.scale);
      face.receiveShadow=true;root.add(face);drawCalls++;
    }
    function sign(x,y,z,width,height,bg,ink,main,sub) {
      const canvas=frameWindow.document.createElement("canvas");
      canvas.width=640; canvas.height=Math.max(112,Math.round(640*height/width));
      const ctx=canvas.getContext("2d"),h=canvas.height,w=canvas.width;
      ctx.fillStyle=bg;ctx.fillRect(0,0,w,h);
      ctx.fillStyle=ink;ctx.fillRect(0,0,w*.018,h);
      ctx.font="bold "+Math.round(h*(sub ? .49 : .67))+"px Arial";ctx.textBaseline="middle";
      ctx.fillText(main,w*.06,h*(sub ? .38 : .52),w*.89);
      if (sub) {
        ctx.font="bold "+Math.round(h*.17)+"px Arial";ctx.fillText(sub,w*.065,h*.80,w*.86);
      }
      printedFace(x,y,z,width,height,canvas,main);
    }
    function shutterFinish(s,w,h,number) {
      const skin=frameWindow.document.createElement("canvas");skin.width=640;skin.height=576;
      const g=skin.getContext("2d"),W=skin.width,H=skin.height;
      const dirt=g.createLinearGradient(0,H*.70,0,H);
      dirt.addColorStop(0,"rgba(49,40,31,0)");dirt.addColorStop(1,"rgba(50,46,36,.33)");
      g.fillStyle=dirt;g.fillRect(0,0,W,H);
      for(let k=0;k<135;k++){
        const x=random()*W,y=H*(.67+random()*.32);
        g.strokeStyle="rgba(45,42,37,"+(.025+random()*.09)+")";g.lineWidth=.5+random()*2.8;
        g.beginPath();g.moveTo(x,y);g.lineTo(x+(random()-.65)*32,y+random()*5);g.stroke();
      }
      g.font="bold 104px Arial";g.textAlign="right";g.fillStyle="rgba(244,237,208,.83)";
      g.fillText(number,W-56,H*.69);
      // Leave the section rebates physically visible through the enamel stencil.
      for(let j=1;j<17;j++)g.clearRect(0,H*j/17-1,W,3);
      printedFace(s,-.078,1.51,w-.12,h-.06,skin,"Shutter "+number+" · paint and rub marks",true);
    }

    // Shipping and packing use two eastbound lines at y=10.85 and 13.8, then
    // the Shipping truck turns at x=57.3. The scenic apron starts at the exact
    // east slab edge (x=58.8). No part of the loading hall stands in the aisles.
    const eastX=scene.reg.portalCenters.south_e[0]+7.0;
    section(eastX,12.45,0,-Math.PI/2);
    const w=17.6,d=3.05,h=4.60;
    block(dry,0x8d8e82,0,-.02,0-.078,w+.50,2*(eastX-58.8)+.04,.156);
    block(dry,0xb5b4a4,0,d/2,-.08,w+.38,d+.30,.16);
    block(coated,0x7d8b85,0,d/2,h-.17,w,d,.12);
    block(coated,teal,0,d,h/2,w,.10,h);
    for (const side of [-1,1]) {
      block(coated,0x8d9a91,side*w/2,d/2,h/2,.12,d,h);
      for(let u=.14;u<d;u+=.22) block(metal,0xa2ada3,side*(w/2+.067),u,h/2,.025,.028,h-.15);
    }
    // Build the facade around the openings: each shutter sits behind its guides.
    const bays=[-3.08,3.08], doorW=3.45, doorH=3.04;
    const intervals=[[-w/2,bays[0]-doorW/2],[bays[0]+doorW/2,bays[1]-doorW/2],[bays[1]+doorW/2,w/2]];
    for(const [lo,hi] of intervals) {
      block(coated,0x9ba59a,(lo+hi)/2,.035,1.83,hi-lo,.13,3.66);
      block(dry,0x858981,(lo+hi)/2,-.046,.215,hi-lo,.19,.43);
      for(let s=lo+.09;s<hi-.05;s+=.18) block(metal,0x909c93,s,-.047,2.04,.033,.045,3.19);
      block(coated,steel,(lo+hi)/2,-.11,.49,hi-lo,.065,.085);
    }
    block(coated,0x9eaaa0,0,.035,3.43,w,.13,.77);
    for(let s=-w/2+.08;s<w/2;s+=.22) block(metal,0x9ea79a,s,-.053,3.45,.032,.046,.74);
    block(coated,steel,0,.01,4.17,w,.16,.73);
    for(let i=0;i<23;i++) block(glass,0xffffff,-w/2+(i+.5)*w/23,-.092,4.16,w/23-.045,.033,.48);
    for(const z of [3.87,4.43,4.60]) block(metal,zinc,0,-.09,z,w+.16,.14,.075);
    for(const [i,s] of bays.entries()) {
      const shutter=i===0?0xbd852f:0x547479;
      block(dry,rubber,s,.08,doorH/2,doorW,.14,doorH);
      for(let j=0;j<17;j++) {
        const z=(j+.5)*doorH/17;
        block(coated,shutter,s,-.015,z,doorW-.09,.093,doorH/17-.010);
        block(coated,i===0?0xb17931:0x455f60,s,-.066,z+.055,doorW-.13,.018,.021);
      }
      for (const offset of [-.94,0,.94]) {
        block(dry,rubber,s+offset,-.083,1.77,.66,.045,.28);
        block(glass,0xffffff,s+offset,-.108,1.77,.59,.014,.207);
      }
      shutterFinish(s,doorW,doorH,i===0?"02":"01");
      for(const side of [-1,1]) {
        block(metal,steel,s+side*(doorW/2+.03),-.07,1.55,.13,.24,3.10);
        block(coated,ochre,s+side*(doorW/2+.22),-.35,.46,.13,.13,.89);
        block(dry,rubber,s+side*(doorW/2+.22),-.35,.50,.134,.134,.11);
        block(metal,zinc,s+side*(doorW/2+.22),-.35,.032,.245,.245,.052);
        const bumper=s+side*(doorW/2+.28);
        block(dry,rubber,bumper,-.165,.35,.32,.21,.36);
        for(const dz of [-.09,.085])pipe(metal,zinc,[bumper,-.269,.35+dz],[bumper,-.282,.35+dz],.041);
      }
      block(coated,teal,s,-.11,3.13,doorW+.29,.27,.22);
      block(dry,rubber,s,-.12,.066,doorW-.11,.09,.112);
      sign(s,-.261,3.30,1.71,.50,"#263d3c","#efe4bf",i===0?"E / 02":"E / 01","EAST TRANSFER DOCK");
      // Guarded kickplate, launch wedges and approach paint finish at the slab joint.
      for(const side of [-1,1]) block(dry,0xddb763,s+side*1.57,-1.64,.002,.055,2.10,.004);
    }
    // Sheltered service door and utility distribution panel at the left return.
    block(coated,steel,-7.04,-.115,1.09,1.23,.11,2.18);
    block(coated,0x537269,-7.04,-.181,1.075,1.08,.043,2.04);
    block(glass,0xffffff,-7.04,-.209,1.56,.63,.021,.45);
    block(metal,zinc,-6.65,-.228,.98,.19,.054,.036);
    block(coated,0x647b75,.05,-.17,1.02,.88,.32,1.27);
    for(let j=0;j<6;j++)block(metal,steel,.05,-.342,.64+j*.05,.58,.024,.014);
    sign(.05,-.339,1.42,.51,.17,"#e1d7bc","#243734","DB / E-14","");
    block(metal,steel,.32,-.362,1.12,.048,.063,.19);
    for(const x of [-.28,.31])pipe(metal,zinc,[x,-.21,1.66],[x,-.21,3.55],.055);
    pipe(coated,0x9c4838,[-8.34,-.16,3.67],[8.38,-.16,3.67],.079);
    for(const s of [-7.9,-4.8,-1.6,1.6,4.8,7.9]) {
      block(metal,steel,s,-.595,3.84,.077,1.23,.072);
      beam(metal,steel,[s,-.05,3.48],[s,-1.05,3.82],.06);
      block(coated,ochre,s,-1.14,3.92,.08,.082,.12);
    }
    block(coated,teal,0,-.59,3.90,w+.22,1.26,.11);
    block(coated,0x8b9991,0,-1.22,3.93,w+.24,.072,.145);
    for(const s of [-6.4,-3.08,0,3.08,6.4]){
      block(metal,steel,s,-.81,3.80,.95,.19,.07);
      block(light,0xffffff,s,-.81,3.757,.82,.12,.025);
    }
    // Concrete panel joints stop at the original road seam. Dark fork rubs and
    // the shallow steel sill break up the concrete at each vehicle door.
    for(const a of [-7.12,-3.03,1.10,5.23])block(dry,0x6e726c,a,-1.38,.001,.012,2.7,.002);
    block(dry,0x777a74,0,-1.18,.001,w+.3,.013,.002);
    for(const s of bays) {
      block(metal,0x788383,s,-.245,.012,doorW-.03,.23,.024);
      for(const lane of [-.69,.67]){
        for(let i=0;i<12;i++)block(dry,0x8b8c82,s+lane+i*.002,-.49-i*.13,.003,.080+.04*random(),.055,.003);
      }
    }
    // Two extract cowls and a ribbed duct rise above the parapet; the roof reads
    // as part of the same building in the overhead dispatch view.
    for(const x of [-4.50,4.20]) {
      block(metal,zinc,x,1.80,4.73,1.48,1.02,.52);
      block(metal,steel,x,1.8,5.02,1.54,1.09,.07);
      for(let j=0;j<10;j++) block(dry,rubber,x-.58+j*.127,1.28,4.75,.058,.034,.33);
    }

    // The southbound service loop stays on x=57.3 as far as y=1.5.
    // Off its end is a compact pump skid, backed by the southern perimeter.
    const southX=scene.reg.portalCenters.south_e[0]+2.70;
    section(southX,-4.85,0,Math.PI);
    block(dry,0x9c9e90,0,.16,.06,4.48,1.65,.12);
    block(coated,0x758c84,0,.85,1.40,4.42,.16,2.54);
    for(let i=0;i<27;i++)block(metal,0x99a69b,-2.10+i*.16,.753,1.43,.034,.052,2.53);
    block(metal,steel,0,.80,2.72,4.55,.32,.12);
    for(const x of [-1.94,1.94])block(metal,steel,x,.75,1.38,.12,.20,2.63);
    sign(0,.70,2.20,2.54,.66,"#314441","#f3cf8e","F / UTILITIES","FIRE WATER  ·  PUMP STATION");
    // A vessel, its access ladder and a pressure dial give the plant bay a
    // recognizable outline, with support feet on its own concrete foundation.
    block(dry,0xb5b6aa,-.80,1.86,.10,2.2,1.87,.20);
    pipe(metal,0x86978e,[-.80,1.90,.20],[-.80,1.90,.47],1.26);
    pipe(metal,0xb5bdb3,[-.80,1.90,.47],[-.80,1.90,3.88],1.60);
    for(const z of [.48,1.48,2.56,3.66,3.85])pipe(metal,zinc,[-.80,1.9,z],[-.80,1.9,z+.052],1.63);
    pipe(metal,zinc,[-.80,1.90,3.87],[-.80,1.90,4.03],1.49);
    pipe(metal,steel,[-.8,1.90,4.03],[-.8,1.90,4.22],.39);
    for(const x of [-.98,-.56])pipe(metal,steel,[x,1.03,.31],[x,1.03,4.20],.049);
    for(let i=0;i<14;i++)pipe(metal,zinc,[-.99,1.03,.45+i*.27],[-.55,1.03,.45+i*.27],.035);
    for(const x of [-1.32,-.36]){
      for(const v of [-.20,.20])block(metal,steel,x+v,.06,.22,.095,.42,.22);
      pipe(coated,0xba5440,[x-.30,.08,.48],[x+.30,.08,.48],.54);
      for(const side of [-1,1]) pipe(metal,zinc,[x+side*.294,.08,.48],[x+side*.323,.08,.48],.57);
      pipe(coated,0xa94939,[x,.075,.68],[x,.075,1.21],.13);
      pipe(metal,zinc,[x,.075,.80],[x,.075,.86],.19);
      for(let i=0;i<7;i++)pipe(coated,0x86483b,[x-.28+i*.074,.08,.48],[x-.26+i*.074,.08,.48],.57);
    }
    pipe(coated,0xa84936,[-1.68,.075,1.22],[.62,.075,1.22],.17);
    pipe(coated,0xa84936,[.61,.075,.25],[.61,.075,1.22],.17);
    for(const x of [-1.51,-.81,.28])pipe(metal,zinc,[x,.075,1.22],[x+.055,.075,1.22],.22);
    pipe(metal,zinc,[-.96,.075,1.22],[-.96,.075,1.46],.043);
    pipe(metal,zinc,[-.96,.10,1.56],[-.96,-.075,1.56],.23);
    pipe(coated,0xe2dfce,[-.96,-.075,1.56],[-.96,-.084,1.56],.20);
    beam(coated,steel,[-.96,-.088,1.56],[-1.005,-.088,1.61],.012);
    block(coated,steel,1.47,.31,.90,.72,.42,1.54);
    block(coated,0x789387,1.47,.081,.91,.63,.035,1.34);
    block(dry,rubber,1.47,.044,1.21,.40,.035,.26);
    for(const x of [1.32,1.5,1.66])pipe(coated,x===1.32?0xaf5237:0x7b9d76,[x,.057,.90],[x,.016,.90],.066);
    for(const x of [-1.98,1.98]) {
      block(metal,zinc,x,-.57,.145,.23,.23,.047);
      pipe(coated,ochre,[x,-.57,.17],[x,-.57,.91],.13);
      pipe(dry,rubber,[x,-.57,.61],[x,-.57,.72],.136);
    }

    // Register a strapping head over the existing Packing D infeed roller.
    // The conveyor centre is (48,24.50); the mast sits on either side of its
    // 0.86 m bed and all supports are outside the north transfer aisle.
    const [px,py]=scene.reg.portalCenters.north_d;
    section(px-.5,py+8.95,0,0);
    for(const sy of [-.59,.59]) {
      block(metal,steel,0,sy,.045,.45,.23,.09);
      block(coated,ochre,0,sy,1.40,.28,.16,2.65);
      block(metal,zinc,.01,sy-Math.sign(sy)*.086,1.78,.09,.04,1.74);
    }
    block(coated,ochre,0,0,2.73,.28,1.36,.21);
    block(metal,steel,0,0,2.602,.101,1.04,.046);
    block(coated,0x52635a,.22,-.60,1.10,.68,.36,.73);
    pipe(coated,0xd6ae6a,[.53,-.67,.53],[.53,-.89,.53],.48);
    pipe(metal,steel,[.53,-.909,.53],[.53,-.94,.53],.50);
    sign(.10,-.793,1.15,.55,.21,"#283b38","#f6e3c0","D / PACK","");

    for(const {geometry,material,parts} of batches.values()){
      const mesh=new T.InstancedMesh(geometry,material,parts.length);
      mesh.name=material.name+" · "+geometry.type;
      parts.forEach(([pose,tint],i)=>{
        mesh.setMatrixAt(i,pose);mesh.setColorAt(i,color.setHex(tint));
      });
      mesh.castShadow=material!==light;
      mesh.receiveShadow=true;root.add(mesh);drawCalls++;
    }
    world.add(root);
    const state={enabled:true,instances,drawCalls,locations:["East transfer docks","Shipping utility skid","Packing strapper"]};
    root.userData.optical=state;
    installed.set(world,state);
    return state;
  };
})();
