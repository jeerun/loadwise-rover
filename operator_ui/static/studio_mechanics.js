/* Visible coverings for the archived load carriage, fixed mast, crate and running gear. */
(() => {
  "use strict";
  const cache=new WeakMap();
  function finishes(ctx){
    if(cache.has(ctx))return cache.get(ctx);
    const {T,material}=ctx;
    const wood=document.createElement("canvas");wood.width=768;wood.height=160;
    const ink=wood.getContext("2d");ink.fillStyle="#a57b4c";ink.fillRect(0,0,768,160);
    let seed=217;function noise(){seed=(Math.imul(1664525,seed)+1013904223)>>>0;return seed/4294967296;}
    for(let i=0;i<850;i++){const y=noise()*160,x=noise()*768,w=12+noise()*700;
      ink.strokeStyle=noise()>.49?"rgba(65,36,18,.19)":"rgba(250,220,173,.18)";ink.lineWidth=.25+noise()*.9;
      ink.beginPath();ink.moveTo(x,y);ink.bezierCurveTo(x+w*.4,y+noise()*4,x+w*.7,y-noise()*3,x+w,y+noise()*2);ink.stroke();}
    const texture=new T.CanvasTexture(wood);texture.colorSpace=T.SRGBColorSpace;texture.anisotropy=8;
    const label=document.createElement("canvas");label.width=640;label.height=256;const pen=label.getContext("2d");
    pen.fillStyle="#e5d7b3";pen.fillRect(0,0,640,256);pen.fillStyle="#253036";
    pen.font="bold 55px Arial";pen.fillText("LOADWISE",21,67);pen.fillRect(22,80,588,4);
    pen.font="35px Arial";pen.fillText("HANDLING UNIT",21,129);
    let xx=22;while(xx<601){const n=Math.floor(noise()*3)+2;pen.fillRect(xx,154,n,65);xx+=n+2+Math.floor(noise()*5);}
    const tagtex=new T.CanvasTexture(label);tagtex.colorSpace=T.SRGBColorSpace;tagtex.anisotropy=8;
    const f={wood:new T.MeshStandardMaterial({map:texture,roughness:.78,metalness:.01}),tag:new T.MeshStandardMaterial({map:tagtex,roughness:.6}),
      amber:material("#b88931",.42,.35),cast:material("#35444a",.56,.45),iron:material("#263237",.68,.36),zinc:material("#95a5a5",.77,.27),
      chrome:material("#d0d6d1",.88,.19),rubber:material("#282d2c",.02,.75),yellow:material("#d99f2d",.44,.37),coin:new T.CylinderGeometry(1,1,1,12)};
    cache.set(ctx,f);return f;
  }
  function cap(g,ctx,x,y,z,r,axis,finish){
    const m=ctx.mesh(g,finishes(ctx).coin,finish,[x,y,z],[r,r*.43,r]);
    if(axis==="x")m.rotation.z=-Math.PI/2;else if(axis==="z")m.rotation.x=Math.PI/2;
  }
  window.studioMechanism=function(g,s,ctx){
    const {mesh,rounded,unit,cyl}=ctx,[x,y,z]=s.size||[0,0,0],{name,anchor}=s,p=finishes(ctx);
    if(!s.size)return false;
    if(/^mast_(left|right)$/.test(name)){
      const sign=name.endsWith("left")?1:-1;
      rounded(g,[-x*.34,0,0],[x*.29,y,z],p.cast);
      for(const hand of [-1,1])rounded(g,[x*.09,hand*y*.424,0],[x*.82,y*.15,z],p.iron);
      const guide=mesh(g,cyl,p.chrome,[x*.20,-sign*y*.15,0],[x*.14,z*.94,x*.14]);guide.rotation.x=Math.PI/2;
      for(const h of [-.45,-.12,.33,.45])cap(g,ctx,-x*.1,sign*y*.50,z*h,x*.105,"y",p.zinc);
      const runner=mesh(g,cyl,p.cast,[x*.06,0,z*.45],[x*.43,y*.66,x*.43]);
      for(const side of [-1,1])cap(g,ctx,runner.position.x,side*y*.34,runner.position.z,x*.21,"y",p.chrome);
      return true;
    }
    if(name==="counterweight"){
      rounded(g,[0,0,0],[x,y,z],p.cast);rounded(g,[-x*.466,0,-z*.23],[x*.07,y*.93,z*.18],p.rubber);
      rounded(g,[0,0,z*.485],[x*.70,y*.82,z*.04],p.iron);
      for(let j=-3;j<=3;j++)rounded(g,[-.04*x,j*.088*y,z*.509],[x*.38,.024*y,z*.021],p.cast);
      for(const side of [-1,1]){
        rounded(g,[-x*.08,side*y*.488,0],[x*.68,y*.04,z*.28],p.amber);
        cap(g,ctx,-x*.35,side*y*.509,0,z*.046,"y",p.zinc);
      }return true;
    }
    if(name==="carriage"&&anchor==="fork"){
      rounded(g,[0,0,0],[x,y,z],p.cast);
      for(const k of [-1,1]){
        rounded(g,[x*.46,k*y*.37,0],[x*.10,y*.16,z*.88],p.zinc);
        for(const h of [-1,1])cap(g,ctx,x*.51,k*y*.37,h*z*.29,z*.055,"x",p.iron);
      }rounded(g,[x*.50,0,0],[x*.023,y*.45,z*.13],p.yellow);return true;
    }
    if(name.startsWith("tine_")){
      rounded(g,[-x*.04,0,0],[x*.92,y,z],p.zinc);
      rounded(g,[.45*x,0,-z*.12],[.1*x,y*.92,z*.72],p.chrome);return true;
    }
    if(name==="pallet_deck"||name.startsWith("runner_")){
      const n=name==="pallet_deck"?7:1;
      for(let i=0;i<n;i++){const yy=((i+.5)/n-.5)*y;rounded(g,[0,yy,0],[x,y/n*(n===1?1:.956),z],p.wood);
        if(n>1)for(const k of [-1,1])cap(g,ctx,k*x*.38,yy,z*.50,Math.min(.0022,z*.08),"z",p.iron);}
      return true;
    }
    if(name==="cargo"&&anchor==="load"){
      rounded(g,[0,0,0],[x,y,z],p.wood);
      for(const k of [-1,1]){
        rounded(g,[k*x*.32,0,0],[x*.025,y*1.005,z*1.007],p.iron);
        rounded(g,[k*x*.32,-y*.508,z*.05],[x*.055,y*.017,z*.12],p.zinc);
      }
      mesh(g,unit,p.tag,[x*.055,-y*.505,z*.073],[x*.38,y*.004,z*.29]);return true;
    }
    if(name==="column"&&/mount/.test(anchor)){
      rounded(g,[0,0,0],[x,y,z],p.iron);const rail=mesh(g,cyl,p.chrome,[.21*x,0,0],[x*.21,z*.98,x*.21]);rail.rotation.x=Math.PI/2;
      for(const k of [-1,1])rounded(g,[0,0,k*z*.455],[x,y,z*.044],p.zinc);return true;
    }
    return false;
  };
  window.studioWheelMounts=function(root,primary,links,ctx){
    if(!primary||!links.left||!links.right)return;
    // The two wheel centres define the axle. All stationary covers are children of the primary body.
    const {T,mesh,cyl}=ctx,p=finishes(ctx),centers=[links.left,links.right];
    for(const link of centers){
      const tip=primary.worldToLocal(link.getWorldPosition(new T.Vector3())),hand=Math.sign(tip.y);
      const r=Math.abs(tip.y)*.15;
      const tube=mesh(primary,cyl,p.cast,[tip.x,tip.y*.72,tip.z],[r,Math.abs(tip.y)*.46,r]);
      mesh(primary,cyl,p.zinc,[tip.x,tip.y*.85,tip.z],[r*.86,Math.abs(tip.y)*.11,r*.86]);
      const h=mesh(primary,cyl,p.iron,[tip.x,tip.y*.56,tip.z],[r*1.18,Math.abs(tip.y)*.14,r*1.18]);
      for(let j=0;j<6;j++){const a=j*Math.PI/3;cap(primary,ctx,h.position.x+.83*r*Math.cos(a),h.position.y+hand*.07*Math.abs(tip.y),h.position.z+.83*r*Math.sin(a),r*.13,"y",p.chrome);}
      tube.receiveShadow=true;
    }
  };
})();