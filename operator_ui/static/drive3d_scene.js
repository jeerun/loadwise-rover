// WebGL perspective renderer for the practice yard. All meshes and sign artwork are local.
(() => {
  "use strict";
  const {terrain, obstacles, clamp} = LoadWisePractice;
  const TAU = Math.PI*2;
  const sub = (a,b) => a.map((q,i)=>q-b[i]);
  const dot = (a,b) => a.reduce((s,v,i)=>s+v*b[i],0);
  const cross = (a,b) => [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
  const unit = a => { const n=Math.hypot(...a)||1; return a.map(v=>v/n); };
  const rgb = s => [0,2,4].map(i=>parseInt(s.slice(i,i+2),16)/255);
  const ident = () => [1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
  function multiply(a,b) {
    const c=Array(16).fill(0);
    for(let j=0;j<4;j++) for(let i=0;i<4;i++) for(let k=0;k<4;k++) c[4*j+i]+=a[4*k+i]*b[4*j+k];
    return c;
  }
  function pose(x,y,z,yaw=0,pitch=0,roll=0) {
    // Active rotations Rz(yaw) Ry(pitch) Rx(roll).
    const c=Math.cos(yaw),s=Math.sin(yaw),p=Math.cos(pitch),q=Math.sin(pitch),u=Math.cos(roll),v=Math.sin(roll);
    return [c*p,s*p,-q,0,c*q*v-s*u,s*q*v+c*u,p*v,0,c*q*u+s*v,s*q*u-c*v,p*u,0,x,y,z,1];
  }
  function point(m,p) { return [0,1,2].map(i=>m[i]*p[0]+m[i+4]*p[1]+m[i+8]*p[2]+m[i+12]); }
  function camera(eye, at, aspect, fov) {
    const back=unit(sub(eye,at)), right=unit(cross([0,0,1],back)), up=cross(back,right);
    const view=[right[0],up[0],back[0],0,right[1],up[1],back[1],0,right[2],up[2],back[2],0,-dot(right,eye),-dot(up,eye),-dot(back,eye),1];
    const near=.035, far=95, f=1/Math.tan(fov/2);
    return multiply([f/aspect,0,0,0,0,f,0,0,0,0,(far+near)/(near-far),-1,0,0,2*far*near/(near-far),0],view);
  }
  function sunMatrix() {
    const center=[5,0,0],eye=[-10,-17,22],back=unit(sub(eye,center)),right=unit(cross([0,0,1],back)),up=cross(back,right);
    const view=[right[0],up[0],back[0],0,right[1],up[1],back[1],0,right[2],up[2],back[2],0,-dot(right,eye),-dot(up,eye),-dot(back,eye),1];
    return multiply([1/16,0,0,0,0,1/14,0,0,0,0,-2/70,0,0,0,-1,1],view);
  }
  class Mesh {
    constructor() { this.data=[]; }
    quad(a,b,c,d,color,uv) {
      const n=unit(cross(sub(b,a),sub(c,a))), col=rgb(color);
      const floor=(color==="526566"||color==="8b9991")&&n[2]>.8;
      const code=floor?-2:-1, vertices=[a,b,c,d], tex=uv||[[code,0],[code,0],[code,0],[code,0]];
      for (const i of [0,1,2,0,2,3]) this.data.push(...vertices[i],...n,...col,...tex[i]);
    }
    block(center,size,color,yaw=0,pitch=0) {
      const [x,y,z]=size.map(q=>q/2), t=pose(...center,yaw,pitch);
      const v=[[-x,-y,-z],[x,-y,-z],[x,y,-z],[-x,y,-z],[-x,-y,z],[x,-y,z],[x,y,z],[-x,y,z]].map(p=>point(t,p));
      for(const a of [[3,2,1,0],[4,5,6,7],[0,1,5,4],[2,3,7,6],[1,2,6,5],[3,0,4,7]]) this.quad(...a.map(i=>v[i]),color);
    }
    beam(a,b,width,color) {
      const d=unit(sub(b,a));
      const r=unit(cross(d,Math.abs(d[2])>.9?[0,1,0]:[0,0,1])), t=unit(cross(d,r));
      const corners=p=>[[-1,-1],[1,-1],[1,1],[-1,1]].map(([u,v])=>p.map((q,i)=>q+(u*r[i]+v*t[i])*width/2));
      const lo=corners(a),hi=corners(b);
      this.quad(...hi,color); this.quad(...lo.slice().reverse(),color);
      for(let i=0;i<4;i++){const j=(i+1)%4;this.quad(lo[i],lo[j],hi[j],hi[i],color);}
    }
    cylinder(center,rad,length,axis,color,n=16,r2=rad) {
      const [x,y,z]=center;
      const p=(i,side)=>{
        const a=TAU*i/n, r=side?r2:rad, u=Math.cos(a)*r,v=Math.sin(a)*r,d=(side-.5)*length;
        return axis==="z"?[x+u,y+v,z+d]:[x+u,y+d,z-v];
      };
      const c=side=>axis==="z"?[x,y,z+(side-.5)*length]:[x,y+(side-.5)*length,z];
      for(let i=0;i<n;i++){
        const j=(i+1)%n;
        this.quad(p(i,0),p(j,0),p(j,1),p(i,1),color);
        this.quad(c(0),p(j,0),p(i,0),c(0),color); this.quad(c(1),p(i,1),p(j,1),c(1),color);
      }
    }
    ellipsoid(center,radii,color) {
      const p=(a,l)=>[center[0]+radii[0]*Math.cos(a)*Math.cos(l),center[1]+radii[1]*Math.sin(a)*Math.cos(l),center[2]+radii[2]*Math.sin(l)];
      for (let j=0;j<6;j++)for(let i=0;i<10;i++){
        const a=i*TAU/10,b=(i+1)*TAU/10,l=-Math.PI/2+j*Math.PI/6,k=l+Math.PI/6;
        this.quad(p(a,l),p(b,l),p(b,k),p(a,k),color);
      }
    }
  }
  const labels=[
    ["NORTH FREIGHT","TERMINAL   /   04","#c1512e","#fff5ce"],["04","TRANSFER YARD","#20434b","#ebedcf"],
    ["A","KEEP LEFT","#e8b344","#201f1a"],["B","KEEP RIGHT","#e8b344","#201f1a"],
    ["11","LOADING BAY","#27534e","#f7f0c7"],["CARGO","30 KG NET","#c89e5a","#3b3024"],
    ["LW","ELECTRIC","#f3aa2d","#282d2c"],["N F L","INTERMODAL","#2e4e58","#e2d4ae"],
    ["07%","RAMP","#e8d7ac","#212825"],["SLOW","CROSSING","#b05b34","#fff2ce"]
  ];
  function atlas(gl) {
    const canvas=document.createElement("canvas");canvas.width=1024;canvas.height=512;
    const ctx=canvas.getContext("2d");
    labels.forEach(([main,subline,bg,fg],i)=>{
      const x=(i%4)*256,y=Math.floor(i/4)*128;
      ctx.fillStyle=bg;ctx.fillRect(x,y,256,128);
      ctx.strokeStyle=fg;ctx.lineWidth=2;ctx.strokeRect(x+6,y+6,244,116);
      ctx.fillStyle=fg;ctx.textAlign="center";ctx.font="900 "+(main.length>7?30:main.length>3?43:63)+"px Arial";
      ctx.fillText(main,x+128,y+78,225);ctx.font="bold 14px Arial";ctx.fillText(subline,x+128,y+106,225);
    });
    window.LoadWiseYardSurfaceAtlas?.(ctx);
    const t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,canvas);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);gl.generateMipmap(gl.TEXTURE_2D);
  }
  function sign(mesh,center,right,up,id) {
    const corn=(a,b)=>center.map((v,i)=>v+a*right[i]+b*up[i]);
    const x=(id%4)*.25,y=Math.floor(id/4)*.25;
    mesh.quad(corn(-1,-1),corn(1,-1),corn(1,1),corn(-1,1),"ffffff",
      [[x+.001,y+.249],[x+.249,y+.249],[x+.249,y+.001],[x+.001,y+.001]]);
  }
  function yard() {
    const m=new Mesh(), block=(...x)=>m.block(...x), beam=(...x)=>m.beam(...x);
    block([5,0,-.22],[100,100,.30],"8b9991");
    for(let i=-7;i<=25;i++){
      block([i*2,0,-.067],[.015,42,.004],"77847d");block([10,i*2,-.067],[76,.015,.004],"77847d");
    }
    function strip(x0,x1,y,w,color,offset=0,depth=.018) {
      const a=terrain(x0),b=terrain(x1),p=-Math.atan2(b-a,x1-x0);
      block([(x0+x1)/2,y,(a+b)/2+offset-depth/2],[Math.hypot(x1-x0,b-a),w,depth],color,0,p);
    }
    for(const [a,b] of [[-1.55,.55],[.55,2.55],[2.55,7.35],[7.35,9.35],[9.35,12.65]]){
      strip(a,b,0,4.45,"526566",0,.065);
      for(const side of [-1,1]) {
        strip(a,b,side*1.96,.032,"ddd6b5",.003);
        strip(a,b,side*2.15,.11,"bdb18d",.06,.12);
        strip(a,b,side*1.91,.018,"d8b367",.004);
      }
    }
    for(let x=-1;x<12.4;x+=.62) strip(x,x+.24,0,.026,"c5c2a1",.004);
    const chevron=(x,y,angle)=>{
      for(const s of [-1,1]){const m=pose(x,y,terrain(x)+.007,angle);beam(point(m,[-.18,s*.17,0]),point(m,[.04,0,0]),.028,"e1c974");}
    };
    for (const [x,y,a] of [[.7,.38,.35],[1.25,.62,.25],[2.05,.86,0],[3.75,.76,-.35],[4.4,.50,-.45],[5.1,.19,-.42],[6.17,-.65,-.18],[7.8,-.77,.32],[8.35,-.59,.30],[9.4,-.18,.23]]) chevron(x,y,a);
    for(const [x,y] of [[4.8,0],[8.65,0]])for(let j=-4;j<=4;j++)strip(x-.105,x+.105,y+j*.40,.19,"b2bbb2",.006);
    for(let i=0;i<2;i++){
      const b=obstacles[i],z=terrain(b.x), edge=i?1:-1;
      block([b.x,b.y,z+.085],[.44,1.80,.17],"788483");
      block([b.x,b.y,z+.35],[b.length,b.width,.56],"c99440");
      block([b.x,b.y,z+.642],[.405,1.78,.035],"dec58b");
      for(let j=-3;j<=3;j++) {
        const y=b.y+j*.235;
        beam([b.x-.196,y-.072,z+.22],[b.x-.196,y+.07,z+.53],.061,"413e34");
        beam([b.x+.196,y-.072,z+.22],[b.x+.196,y+.07,z+.53],.055,"413e34");
      }
      block([b.x,b.y+edge*.66,z+.86],[.028,.036,.53],"87928c");
      sign(m,[b.x-.025,b.y+edge*.66,z+1.04],[0,-.22,0],[0,0,.135],2+i);
    }
    for(let i=0;i<11;i++){const x=10.35+i*.12;strip(x,x+.055,-.70,.18,"ddb565",.005);strip(x,x+.055,.70,.18,"ddb565",.005);}
    for(const y of [-.57,.57]) strip(10.26,11.86,y,.055,"dcb65c",.008);
    for(const x of [10.26,11.86])strip(x,x+.052,0,1.18,"dcb65c",.008);
    function container(x,y,z,l,w,h,color) {
      block([x,y,z+h/2],[l,w,h],color);
      for(const s of [-1,1]){
        for(let i=-l/2+.15;i<l/2-.06;i+=.17)block([x+i,y+s*(w/2+.01),z+h/2],[.033,.035,h-.1],color);
        for(const a of [.055,h-.055])block([x,y+s*w/2,z+a],[l+.025,.065,.075],"566766");
        for(const a of [-w*.22,w*.22])block([x+s*(l/2+.016),y+a,z+h/2],[.027,.027,h*.90],"76807a");
      }
      sign(m,[x,y+(y<0?1:-1)*(w/2+.038),z+.57*h],[y<0?-1:1,0,0],[0,0,.24],7);
    }
    const stacks=[[-1,-4.45,0,4.7,1.5,1.45,"886e55"],[4.4,-4.6,0,4.9,1.55,1.55,"405d60"],
      [4.6,-4.56,1.55,4.65,1.48,1.37,"ae6551"],[10.2,-4.50,0,4.65,1.55,1.52,"a76a42"],
      [12,5.1,0,5.3,1.6,1.55,"507273"],[-4.6,5.0,0,4.4,1.5,1.5,"8c6b52"],[-4.6,5.0,1.5,4.4,1.5,1.4,"628487"]];
    stacks.forEach(args=>container(...args));
    // Warehouse millwork, working doors, clerestory glazing and a pipe gantry.
    block([4,8.9,2.10],[23,3.3,4.3],"b3b9ab");block([4,7.16,.35],[23,.12,.70],"748485");
    for(let x=-7;x<15.2;x+=.48) block([x,7.22,2.2],[.035,.07,3.9],"a3ada3");
    block([4,7.10,3.43],[23,.18,.64],"344b51");
    for(let x=-7;x<15.4;x+=.55)block([x,7.005,3.43],[.032,.04,.64],"889997");
    block([4,8.92,4.35],[23.3,3.70,.20],"607375");
    for(let i=0;i<3;i++) {
      const x=-1+i*5.5;block([x,7.03,1.08],[3.05,.15,2.16],"657373");
      for(let z=.11;z<2.1;z+=.13)block([x,6.935,z],[3.0,.018,.017],"8c9790");
      for(const s of [-1,1]){block([x+s*1.55,6.95,1.15],[.11,.16,2.30],"485c5d");}
    }
    sign(m,[5.5,7.0,2.73],[1.65,0,0],[0,0,.405],0);
    for(const x of [-2.3,12.95])for(const y of [-2.78,2.85]){
      block([x,y,2.12],[.15,.17,4.24],"718484");block([x,y,.38],[.26,.27,.76],"d1ac55");
      block([x,y,.34],[.27,.28,.10],"494c42");
    }
    for(const x of [-2.3,12.95]){
      for(const z of [3.96,4.35])block([x,.025,z],[.16,5.85,.13],"5e7477");
      for(let y=-2.7;y<2.72;y+=.68)beam([x,y,3.98],[x,y+.67,4.33],.07,"708283");
      block([x,.40,4.18],[.24,5.50,.07],"a58f6d");
    }
    sign(m,[12.80,-.03,3.51],[0,-1.08,0],[0,0,.43],4);
    sign(m,[-2.17,.08,3.56],[0,1.04,0],[0,0,.41],1);
    for (const x of [-.8,2,5.7,8.7,11.9]) for(const side of [-1,1]) {
      const y=side*2.50, z=terrain(x);
      m.cylinder([x,y,z+.27],.05,.54,"z","c1a15b",10);
      m.cylinder([x,y,z+.39],.051,.065,"z","eff1d9",10);
    }
    for(const x of [2.3,10.4,16.7]){
      block([x,-6.8,3.1],[.12,.12,6.2],"809290");
      block([x,-6.35,6.16],[.1,.98,.09],"7e8c8c");
      block([x,-5.9,6.1],[.38,.20,.085],"525f62");
    }
    for(let i=0;i<10;i++){
      const x=-27+i*6.5,h=3+(i*7%5)*.85;
      block([x,22+(i%2)*5,h/2],[4+i%3,3.5,h],"8faaa9");
      block([x,-23-(i%3)*2,1.7],[5.4,3.2,3.4],"90a8a7");
    }
    // Visible horizon from the forward camera beyond the delivery portal.
    for(let i=0;i<4;i++) {
      const x=19+i*4.9,y=4-i*4.1,h=3.2+i*.39;
      block([x,y,h/2],[3.2,4.3,h],"92a5a2");block([x,y,h+.09],[3.45,4.62,.18],"798e8c");
    }
    for(const s of [-1,1]){
      block([17.24,s*5.64,1.9],[.28,5.18,3.8],"9eaa9f");
      block([17.06,s*3.08,1.67],[.15,.14,3.34],"526866");
      for(let y=3.35;y<8;y+=.34)block([17.08,s*y,1.89],[.038,.026,3.67],"96a399");
    }
    block([17.18,0,3.64],[.37,6.3,.52],"99a89f");block([17.04,0,3.34],[.12,6.26,.12],"657c79");
    for(let i=0;i<5;i++){
      const x=15+i*1.5,y=-8.2+(i%2)*.8;
      m.cylinder([x,y,.85],.10,1.7,"z","7c7461",9);m.ellipsoid([x,y,2.12],[.88,.76,1.06],"829582");
    }
    if (window.LoadWiseYardProps) window.LoadWiseYardProps(m,sign);
    return m;
  }
  function bodyMesh(){
    const m=new Mesh(),b=(p,s,c)=>m.block(p,s,c);
    b([-.05,0,-.034],[.76,.44,.19],"343f40");b([-.04,0,.07],[.72,.48,.13],"dfa542");
    b([-.31,0,.13],[.16,.46,.22],"c28136");b([-.31,0,.25],[.19,.45,.04],"dba752");
    for(const side of [-1,1]){
      b([-.05,side*.247,.085],[.43,.015,.045],"3a4849");b([-.28,side*.242,.18],[.15,.015,.06],"e4b667");
      b([-.36,side*.157,.204],[.04,.087,.037],"a54630");b([.28,side*.153,.18],[.04,.088,.041],"f7e8ae");
      b([.27,side*.196,.30],[.049,.047,.62],"4a5b5f");b([.265,side*.180,.33],[.018,.014,.57],"a5b0aa");
      b([-.235,side*.202,.37],[.027,.031,.58],"48575b");
      b([.25,side*.118,-.035],[.042,.061,.13],"455253");b([.46,side*.118,-.093],[.37,.059,.031],"6c7976");
      b([.42,side*.19,.020],[.37,.031,.046],"8d6742");
    }
    b([.27,0,.56],[.055,.43,.048],"465658");
    b([-.01,0,.674],[.57,.48,.032],"ce9744");
    b([-.01,0,.683],[.49,.40,.016],"d2ae65");
    b([-.12,0,.168],[.16,.17,.047],"384549");b([-.191,0,.235],[.042,.17,.136],"3e4b50");
    b([.42,0,-.015],[.36,.41,.034],"a58358");b([.445,0,.118],[.35,.34,.236],"cda165");
    for(const x of [.32,.565]) { b([x,0,.238],[.024,.342,.012],"6b6c5a");b([x,-.175,.12],[.024,.012,.238],"6b6c5a");b([x,.175,.12],[.024,.012,.238],"6b6c5a"); }
    sign(m,[.443,-.177,.12],[.079,0,0],[0,0,.047],5);
    sign(m,[-.40,0,.185],[0,-.082,0],[0,0,.037],6);
    b([.125,0,.25],[.085,.30,.08],"485657");
    b([.096,0,.288],[.035,.082,.023],"78a89d");
    for(const s of [-1,1]){
      for(let j=0;j<5;j++)b([-.29+j*.035,s*.253,.135],[.020,.009,.056],"48514b");
      m.cylinder([.22,s*.132,.275],.019,.46,"z","3b4a4d",12);m.cylinder([.22,s*.132,.52],.010,.20,"z","a0b0ad",10);
      for(let k=0;k<8;k++)b([.226,s*.156,.23+k*.042],[.010,.010,.018],"333f3f");
      b([-.322,s*.205,.22],[.08,.03,.035],"d4bc80"); b([-.384,s*.182,.22],[.014,.051,.034],"c35f3f");
      b([-.259,s*.245,.37],[.019,.071,.042],"678082");
      m.beam([-.013,s*.199,.67],[.11,s*.197,.58],.023,"596368");
    }
    for(let i=0;i<8;i++) b([-.394,-.12+i*.034,.097],[.007,.019,.045],"4b5652");
    m.beam([.07,0,.183],[.055,0,.307],.018,"384749");
    for(let i=0;i<16;i++){
      const p=j=>[.055+.046*Math.cos(j*TAU/16),.067*Math.sin(j*TAU/16),.305+.023*Math.cos(j*TAU/16)];
      m.beam(p(i),p(i+1),.010,"374449");if(i%5===0)m.beam(p(i),[.055,0,.305],.007,"68716c");
    }
    return m;
  }
  function wheelMesh(){
    const m=new Mesh();
    m.cylinder([0,0,0],.082,.072,"y","263036",20);
    for (const s of [-1,1]) {
      m.cylinder([0,s*.038,0],.056,.008,"y","879395",16);
      m.cylinder([0,s*.045,0],.031,.009,"y","465659",12);
      m.block([.018,s*.051,0],[.027,.007,.010],"cfaa66");
    }
    for(let i=0;i<12;i++){
      const a=i*TAU/12;m.block([.080*Math.sin(a),0,.080*Math.cos(a)],[.018,.070,.009],"354045",0,a);
    }
    return m;
  }
  function actorMesh(actor) {
    const m=new Mesh(),g=actor.gait ?? 0, swing=Math.sin(g)*.18;
    const skin=actor.id==="west"?"b8896d":"ae7e60", shirt="49656a",vest="da9c42", pants="344c57";
    m.ellipsoid([0,0,.92],[.125,.163,.129],pants);
    for(const s of [-1,1]){
      const h=[0,s*.089,.91],k=[s*swing*.65+.026,s*.092,.52+Math.max(0,s*swing)*.15],f=[s*swing,s*.09,.13];
      m.beam(h,k,.131,pants);m.beam(k,f,.105,"405964");m.block([f[0]+.035,f[1],.060],[.208,.106,.102],"403d36");
      const sh=[0,s*.180,1.35],el=[-s*swing*.48,s*.196,1.105],wr=[-s*swing*.88+.04,s*.187,.95];
      m.beam(sh,el,.105,shirt);m.beam(el,wr,.075,skin);
      m.ellipsoid(wr,[.045,.043,.067],skin);
    }
    m.ellipsoid([0,0,1.19],[.137,.194,.262],vest);
    m.block([.118,0,1.16],[.031,.29,.040],"d8d1a2");m.block([-.126,0,1.16],[.027,.27,.040],"d8d1a2");
    for(const s of [-1,1])m.beam([.113,s*.097,1.18],[.09,s*.12,1.373],.029,"e4db9d");
    m.cylinder([0,0,1.45],.056,.11,"z",skin,10);m.ellipsoid([.006,0,1.585],[.095,.086,.125],skin);
    m.ellipsoid([0,0,1.668],[.103,.096,.077],"e4bc53");m.cylinder([.012,0,1.649],.113,.022,"z","edc760",14);
    return m;
  }
  function program(gl){
    const source=(type,code)=>{const s=gl.createShader(type);gl.shaderSource(s,code);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));return s;};
    const pr=gl.createProgram();
    gl.attachShader(pr,source(gl.VERTEX_SHADER,`
      attribute vec3 aPos,aNorm,aColor; attribute vec2 aUV; uniform mat4 uVP,uModel,uSun; uniform vec3 uEye;
      varying vec3 col; varying vec2 uv; varying float fog; varying vec3 site; varying vec4 lightPos;
      void main(){vec4 w=uModel*vec4(aPos,1.);vec3 n=normalize(mat3(uModel)*aNorm);
      float sun=max(dot(n,normalize(vec3(-.53,-.60,.77))),0.); float sky=max(n.z,0.);
      col=aColor*(vec3(.52,.57,.61)+sun*vec3(.48,.43,.33)+sky*.10);uv=aUV;site=w.xyz;lightPos=uSun*w;fog=smoothstep(11.,58.,distance(w.xyz,uEye));
      gl_Position=uVP*w;}`));
    gl.attachShader(pr,source(gl.FRAGMENT_SHADER,`
      precision highp float; varying vec3 col; varying vec2 uv; varying float fog; varying vec3 site; varying vec4 lightPos;
      uniform sampler2D uTex,uFloor,uDistant,uShadow; uniform float uShadowOn;uniform vec3 uEye;
      float lit(vec2 coord,float z){vec2 p=texture2D(uShadow,coord).rg;return step(z-.0026,p.x+p.y/255.);}
      void main(){vec3 base=col;
      if(uv.x>1.5){vec3 photo=texture2D(uDistant,vec2(uv.x-2.,uv.y)).rgb;gl_FragColor=vec4(mix(photo,vec3(.70,.78,.77),.09),1.);return;}
      if(uv.x>=0.)base=texture2D(uTex,uv).rgb*.96;
      else if(uv.x< -1.5){vec3 a=texture2D(uFloor,site.xy*.44).rgb,b=texture2D(uFloor,site.yx*.14+vec2(.27,.04)).rgb;
      vec3 material=.73*a+.27*b;base*=clamp(.41+material*1.15,.53,1.38);
      float grazing=pow(1.-abs(normalize(uEye-site).z),2.);
      float damp=smoothstep(.38,.69,dot(b,vec3(.28,.58,.14)));
      base=mix(base,vec3(.65,.73,.73),.12*grazing*damp);}
      vec3 sh=lightPos.xyz*.5+.5;
      if(uShadowOn>.5 && min(sh.x,sh.y)>.001 && max(sh.x,sh.y)<.999){
          float light=(lit(sh.xy,sh.z)+lit(sh.xy+vec2(.00075,0.),sh.z)+lit(sh.xy+vec2(0.,.00075),sh.z)+lit(sh.xy+vec2(.00075),sh.z))*.25;
          base*=mix(vec3(.57,.66,.73),vec3(1.),light);}
      gl_FragColor=vec4(mix(base,vec3(.70,.78,.77),fog*.86),1.);}`));
    gl.linkProgram(pr);if(!gl.getProgramParameter(pr,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(pr));return pr;
  }
  class Renderer {
    constructor(canvas) {
      const gl=canvas.getContext("webgl",{alpha:true,antialias:true,preserveDrawingBuffer:false,depth:true,stencil:true});
      if(!gl)throw Error("WebGL is unavailable. Enable graphics acceleration in your browser and reopen the yard.");
      this.gl=gl;this.canvas=canvas;this.pr=program(gl);gl.useProgram(this.pr);atlas(gl);
      gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);gl.clearColor(0,0,0,0);
      const find=n=>gl.getUniformLocation(this.pr,n);
      this.vp=find("uVP");this.transform=find("uModel");this.eye=find("uEye");
      this.sun=sunMatrix();gl.uniformMatrix4fv(find("uSun"),false,this.sun);
      gl.uniform1i(find("uTex"),0);gl.uniform1i(find("uFloor"),1);gl.uniform1i(find("uDistant"),2);gl.uniform1i(find("uShadow"),3);
      this.textures={};this.photoReady=false;
      this.loadImage("warehouse-floor.jpg",1,true);this.loadImage("warehouse-yard.jpg",2,false);
      this.attrs=["aPos","aNorm","aColor","aUV"].map(n=>gl.getAttribLocation(this.pr,n));
      this.yard=this.upload(yard());this.body=this.upload(bodyMesh());this.wheel=this.upload(wheelMesh());
      this.dynamic={buffer:gl.createBuffer(),n:0};this.lastEye=null;this.actors=new Map();
      const plate=new Mesh();plate.quad([17.21,3.07,-.065],[17.21,-3.07,-.065],[17.21,-3.07,3.35],[17.21,3.07,3.35],"ffffff",[[2,.83],[3,.83],[3,0],[2,0]]);
      this.photo=this.upload(plate);
      this.shadowPass();gl.useProgram(this.pr);gl.uniform1f(find("uShadowOn"),this.shadowOK?1:0);
      const flat=gl.createProgram();
      for(const [type,src] of [[gl.VERTEX_SHADER,`attribute vec3 p;uniform mat4 model,vp;
        float ground(vec2 pos){float h=.07*(clamp(pos.x-.55,0.,2.)-clamp(pos.x-7.35,0.,2.));return mix(h,-.065,smoothstep(2.14,2.35,abs(pos.y)));}
        void main(){vec3 w=(model*vec4(p,1.)).xyz;vec2 ray=vec2(.60,.68);
        vec2 s=w.xy+ray*(w.z-ground(w.xy));s=w.xy+ray*(w.z-ground(s));
        gl_Position=vp*vec4(s,ground(s)+.012,1.);}`],[gl.FRAGMENT_SHADER,`precision mediump float;void main(){gl_FragColor=vec4(.09,.14,.17,.33);}`]]){
        const sh=gl.createShader(type);gl.shaderSource(sh,src);gl.compileShader(sh);gl.attachShader(flat,sh);gl.deleteShader(sh);
      }
      gl.linkProgram(flat);this.projected={pr:flat,p:gl.getAttribLocation(flat,"p"),vp:gl.getUniformLocation(flat,"vp"),model:gl.getUniformLocation(flat,"model")};
    }
    loadImage(name,unit,tile) {
      const gl=this.gl,tex=gl.createTexture();gl.activeTexture(gl.TEXTURE0+unit);gl.bindTexture(gl.TEXTURE_2D,tex);
      gl.texImage2D(gl.TEXTURE_2D,0,gl.RGB,1,1,0,gl.RGB,gl.UNSIGNED_BYTE,new Uint8Array([144,144,144]));
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
      const img=new Image();img.onload=()=>{
        gl.activeTexture(gl.TEXTURE0+unit);gl.bindTexture(gl.TEXTURE_2D,tex);
        let source=img;
        if(tile){source=document.createElement("canvas");source.width=source.height=512;source.getContext("2d").drawImage(img,0,0,512,512);}
        gl.texImage2D(gl.TEXTURE_2D,0,gl.RGB,gl.RGB,gl.UNSIGNED_BYTE,source);
        if(tile){gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.REPEAT);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.REPEAT);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);gl.generateMipmap(gl.TEXTURE_2D);}
        this.textures[name]=true;if(!tile)this.photoReady=true;
      };
      const url=window.LoadWiseYardAssets?.[name] || (window.LoadWiseYardAssets ? null : name);
      if(url)img.src=url;
    }
    shadowPass(){
      const gl=this.gl,dim=1536,fb=gl.createFramebuffer(),rb=gl.createRenderbuffer(),tex=gl.createTexture();
      gl.activeTexture(gl.TEXTURE3);gl.bindTexture(gl.TEXTURE_2D,tex);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,dim,dim,0,gl.RGBA,gl.UNSIGNED_BYTE,null);
      for(const k of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER])gl.texParameteri(gl.TEXTURE_2D,k,gl.NEAREST);
      for(const k of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,k,gl.CLAMP_TO_EDGE);
      gl.bindFramebuffer(gl.FRAMEBUFFER,fb);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,tex,0);
      gl.bindRenderbuffer(gl.RENDERBUFFER,rb);gl.renderbufferStorage(gl.RENDERBUFFER,gl.DEPTH_COMPONENT16,dim,dim);
      gl.framebufferRenderbuffer(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.RENDERBUFFER,rb);
      this.shadowOK=gl.checkFramebufferStatus(gl.FRAMEBUFFER)===gl.FRAMEBUFFER_COMPLETE;
      if(this.shadowOK){
        const pr=gl.createProgram(),vs=gl.createShader(gl.VERTEX_SHADER),fs=gl.createShader(gl.FRAGMENT_SHADER);
        gl.shaderSource(vs,"attribute vec3 p;uniform mat4 sun;void main(){gl_Position=sun*vec4(p,1.0);}");
        gl.shaderSource(fs,"precision highp float;void main(){float u=gl_FragCoord.z*255.;gl_FragColor=vec4(floor(u)/255.,fract(u),0.,1.);}");
        for(const sh of [vs,fs]){gl.compileShader(sh);gl.attachShader(pr,sh);}gl.linkProgram(pr);gl.useProgram(pr);
        const pos=gl.getAttribLocation(pr,"p");gl.enableVertexAttribArray(pos);gl.bindBuffer(gl.ARRAY_BUFFER,this.yard.buffer);gl.vertexAttribPointer(pos,3,gl.FLOAT,false,44,0);
        gl.uniformMatrix4fv(gl.getUniformLocation(pr,"sun"),false,this.sun);gl.viewport(0,0,dim,dim);gl.clearColor(1,1,1,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.drawArrays(gl.TRIANGLES,0,this.yard.n);
        gl.disableVertexAttribArray(pos);gl.deleteProgram(pr);gl.deleteShader(vs);gl.deleteShader(fs);
      }
      gl.bindFramebuffer(gl.FRAMEBUFFER,null);gl.bindRenderbuffer(gl.RENDERBUFFER,null);gl.deleteFramebuffer(fb);gl.deleteRenderbuffer(rb);gl.clearColor(0,0,0,0);
    }
    upload(mesh,obj,stream=false) {
      const gl=this.gl,target=obj||{buffer:gl.createBuffer(),n:0};
      gl.bindBuffer(gl.ARRAY_BUFFER,target.buffer);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(mesh.data),stream?gl.DYNAMIC_DRAW:gl.STATIC_DRAW);
      target.n=mesh.data.length/11;return target;
    }
    draw(obj,matrix) {
      const gl=this.gl;gl.bindBuffer(gl.ARRAY_BUFFER,obj.buffer);
      this.attrs.forEach((a,i)=>{gl.enableVertexAttribArray(a);gl.vertexAttribPointer(a,i===3?2:3,gl.FLOAT,false,44,[0,12,24,36][i]);});
      gl.uniformMatrix4fv(this.transform,false,matrix);gl.drawArrays(gl.TRIANGLES,0,obj.n);
    }
    render(run,cam,people,assist) {
      const gl=this.gl,canvas=this.canvas,dpr=Math.min(window.devicePixelRatio||1,1.65);
      const w=Math.max(2,Math.round(canvas.clientWidth*dpr)),h=Math.max(2,Math.round(canvas.clientHeight*dpr));
      if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
      gl.viewport(0,0,w,h);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT|gl.STENCIL_BUFFER_BIT);
      const root=pose(run.x,run.y,run.bodyZ,run.yaw,-run.pitch);
      const angle=run.yaw+cam.pan, forward=[Math.cos(angle),Math.sin(angle),0];let eye,at;
      if(cam.mode==="Cockpit"){
        eye=point(root,[.06,0,.438]);
        const pitch=cam.tilt+.018;at=[eye[0]+forward[0]*Math.cos(pitch),eye[1]+forward[1]*Math.cos(pitch),eye[2]+Math.sin(pitch)];
      }else{
        const orbit=cam.mode==="Orbit",a=angle+(orbit?.85:.43),d=cam.distance*(orbit?1.12:1),e=clamp(cam.tilt+(orbit?.49:.35),.10,1.42);
        at=point(root,[orbit?.05:.38,0,.13]);eye=[at[0]-d*Math.cos(e)*Math.cos(a),at[1]-d*Math.cos(e)*Math.sin(a),at[2]+d*Math.sin(e)];
        eye[2]=Math.max(terrain(eye[0])+.12,eye[2]);
      }
      this.lastEye=eye;
      const vp=camera(eye,at,w/h,cam.mode==="Cockpit"?1.24:1.05);
      gl.uniform3fv(this.eye,eye);gl.uniformMatrix4fv(this.vp,false,vp);
      this.draw(this.yard,ident());if(this.photoReady)this.draw(this.photo,ident());
      const subjects=[[this.body,root]];
      for(const s of [-1,1])for(const side of [-1,1]){
        const xy=point(pose(run.x,run.y,0,run.yaw),[s*.34,side*.22,0]);
        const base=pose(xy[0],xy[1],terrain(xy[0])+.082,run.yaw+(s>0?run.steer:0));
        subjects.push([this.wheel,multiply(base,pose(0,0,0,0,run.wheel))]);
      }
      const details=new Mesh();
      const groundPoint=(x,y,add=.007)=>[x,y,terrain(x)+add];
      for(const axle of [-1,1])for(const side of [-1,1]){
        const upper=point(root,[axle*.31,side*.19,.013]),lower=point(pose(run.x,run.y,0,run.yaw),[axle*.34,side*.22,0]);
        lower[2]=terrain(lower[0])+.082;details.beam(upper,lower,.026,"aab5b0");
      }
      const snapshots=people?.people||[];
      for (const person of snapshots){
        if (!Number.isFinite(person.x+person.y)) continue;
        const phase=Math.round((((person.gait||0)%TAU+TAU)%TAU)*16/TAU)%16;
        const key=person.id+"-"+phase;
        if(!this.actors.has(key))this.actors.set(key,this.upload(actorMesh({...person,gait:phase*TAU/16})));
        const roadWeight=1-clamp((Math.abs(person.y)-2.14)/.21,0,1);
        subjects.push([this.actors.get(key),pose(person.x,person.y,terrain(person.x)*roadWeight-.065*(1-roadWeight),person.yaw||0)]);
      }
      // Project the moving roof, forks, tires and articulated workers onto the road.
      // A stencil mask blends each covered ground pixel once regardless of mesh overlap.
      if(gl.getContextAttributes().stencil){
        const sh=this.projected;gl.useProgram(sh.pr);gl.uniformMatrix4fv(sh.vp,false,vp);
        for(const attr of this.attrs)gl.disableVertexAttribArray(attr);
        gl.enableVertexAttribArray(sh.p);gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);
        gl.depthMask(false);gl.enable(gl.STENCIL_TEST);gl.stencilFunc(gl.EQUAL,0,255);gl.stencilOp(gl.KEEP,gl.KEEP,gl.INCR);
        for(const [object,matrix] of subjects){
          gl.bindBuffer(gl.ARRAY_BUFFER,object.buffer);gl.vertexAttribPointer(sh.p,3,gl.FLOAT,false,44,0);
          gl.uniformMatrix4fv(sh.model,false,matrix);gl.drawArrays(gl.TRIANGLES,0,object.n);
        }
        gl.disableVertexAttribArray(sh.p);gl.disable(gl.STENCIL_TEST);gl.disable(gl.BLEND);gl.depthMask(true);gl.useProgram(this.pr);
      }
      for(const [object,matrix] of subjects)this.draw(object,matrix);
      if(assist){
        for(const t of people?.tracks||[]){const pts=t.forecast||[];for(let i=1;i<pts.length;i+=2){details.beam(groundPoint(...pts[i-1],.012),groundPoint(...pts[i],.012),.024,"e5aa69");}}
        const pts=people?.path||[];
        for(let i=1;i<pts.length;i+=2)details.beam(groundPoint(...pts[i-1],.013),groundPoint(...pts[i],.013),.029,"94c7b4");
      }
      this.draw(this.upload(details,this.dynamic,true),ident());
    }
  }
  window.LoadWiseYardRenderer=Renderer;
})();
