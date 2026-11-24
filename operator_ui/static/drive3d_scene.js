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
  // Roughness classes for powder coat, exposed metal and the molded wheel tread.
  // Unlisted warehouse surfaces use a satin/matte finish.
  const surfaceRoughness=new Map();
  for(const [rough,colors] of [[.23,"a0b0ad bac2b7 97aaa9 c7d1cb b8c3bb a0a79c 818b82 92998b"],
                               [.34,"34444b 414f54 25373e 415259 52636a 46575b c58b34 e3a545"],
                               [.88,"263033 364044 202a2e 3c4443 cda165 8d6742 a58358"]])
    for(const color of colors.split(" "))surfaceRoughness.set(color,rough);
  const wood=new Set(["cda165","8d6742","a58358","b48e5f","ac895e","a58b64","b49870"]);
  const casting=new Set(["c99440","788483","d1ac55","e8b344"]);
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
    constructor() { this.data=[];this.features=[]; }
    feature(name,build) {
      const first=this.data.length/11;build();const count=this.data.length/11-first;
      if(!count)throw Error("An empty yard object was registered: "+name);
      const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];
      for(let n=first;n<first+count;n++)for(let i=0;i<3;i++){
        const xyz=this.data[n*11+i];lo[i]=Math.min(lo[i],xyz);hi[i]=Math.max(hi[i],xyz);
      }
      this.features.push({name,first,count,center:lo.map((v,i)=>(v+hi[i])/2),bounds:[lo,hi]});
    }
    quad(a,b,c,d,color,uv) {
      const n=unit(cross(sub(b,a),sub(c,a))), col=rgb(color);
      const floor=(color==="526566"||color==="8b9991")&&n[2]>.8;
      const code=floor?-2:wood.has(color)?-3:casting.has(color)?-4:-1;
      const material=[code,surfaceRoughness.get(color)??.63], vertices=[a,b,c,d], tex=uv||[material,material,material,material];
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
        return axis==="z"?[x+u,y+v,z+d]:axis==="x"?[x+d,y+u,z+v]:[x+u,y+d,z-v];
      };
      const c=side=>{
        const d=(side-.5)*length;
        return axis==="z"?[x,y,z+d]:axis==="x"?[x+d,y,z]:[x,y+d,z];
      };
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
  function atlasCanvas(scale=2) {
    const canvas=document.createElement("canvas");
    canvas.width=1024*scale;canvas.height=512*scale;
    const ctx=canvas.getContext("2d");
    ctx.scale(scale,scale);
    labels.forEach(([main,subline,bg,fg],i)=>{
      const x=(i%4)*256,y=Math.floor(i/4)*128;
      ctx.fillStyle=bg;ctx.fillRect(x,y,256,128);
      ctx.strokeStyle=fg;ctx.lineWidth=2;ctx.strokeRect(x+6,y+6,244,116);
      ctx.fillStyle=fg;ctx.textAlign="center";ctx.font="900 "+(main.length>7?30:main.length>3?43:63)+"px Arial";
      ctx.fillText(main,x+128,y+78,225);ctx.font="bold 14px Arial";ctx.fillText(subline,x+128,y+106,225);
    });
    window.LoadWiseYardSurfaceAtlas?.(ctx);
    return canvas;
  }
  function atlas(gl) {
    const canvas=atlasCanvas(gl.getParameter(gl.MAX_TEXTURE_SIZE)>=2048?2:1);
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
        let from=a;
        for(const [left,right] of [[4.45,5.35],[8.40,9.30]]){
          if(left>=b||right<=from)continue;
          if(from<left)strip(from,left,side*2.15,.11,"bdb18d",.06,.12);
          from=Math.max(from,right);
        }
        if(from<b)strip(from,b,side*2.15,.11,"bdb18d",.06,.12);
        strip(a,b,side*1.91,.018,"d8b367",.004);
      }
    }
    for(let x=-1;x<12.4;x+=.62) strip(x,x+.24,0,.026,"c5c2a1",.004);
    const chevron=(x,y,angle)=>{
      for(const s of [-1,1]){const transform=pose(x,y,terrain(x)+.002,angle);
        const pts=[[-.18,s*.158,0],[-.18,s*.183,0],[.056,0,0],[.03,0,0]].map(q=>point(transform,q));
        m.quad(...(s>0?pts.reverse():pts),"e1c974");}
    };
    for (const [x,y,a] of [[.7,.38,.35],[1.25,.62,.25],[2.05,.86,0],[3.75,.76,-.35],[4.4,.50,-.45],[5.1,.19,-.42],[6.17,-.65,-.18],[7.8,-.77,.32],[8.35,-.59,.30],[9.4,-.18,.23]]) chevron(x,y,a);
    for(const x of [4.9,8.85])for(let j=-4;j<=4;j++)strip(x-.105,x+.105,j*.40,.19,"b2bbb2",.002);
    for(const x of [4.9,8.85])for(const side of [-1,1]){
      const p=(dx,dy)=>[x+dx,side*dy,LoadWiseTraffic.surface(x+dx,dy)];
      const quad=[p(-.45,2.225),p(.45,2.225),p(.45,3.125),p(-.45,3.125)];
      m.quad(...(side>0?quad:quad.reverse()),"8b9991");
    }
    for(let i=0;i<2;i++){
      const b=obstacles[i],z=terrain(b.x), edge=i?1:-1;
      block([b.x,b.y,z+.085],[.44,1.80,.17],"788483");
      block([b.x,b.y,z+.35],[b.length,b.width,.56],"c99440");
      block([b.x,b.y,z+.642],[.405,1.78,.035],"dec58b");
      for(const face of [-1,1]){
        const bx=b.x+face*.192;
        for(const y of [-.66,.66]){
          block([bx,b.y+y,z+.580],[.007,.15,.031],"554e40");
          block([bx+face*.005,b.y+y,z+.581],[.005,.122,.019],"e7dfb4");
          m.cylinder([bx+face*.005,b.y+y,z+.157],.022,.009,"x","97aaa9",10);
        }
        for(const y of [-.40,.40])block([b.x+face*.221,b.y+y,z+.067],[.003,.181,.051],"414947");
      }
      for(let j=-3;j<=3;j++) {
        const y=b.y+j*.235;
        beam([b.x-.196,y-.072,z+.22],[b.x-.196,y+.07,z+.53],.061,"413e34");
        beam([b.x+.196,y-.072,z+.22],[b.x+.196,y+.07,z+.53],.055,"413e34");
      }
      block([b.x-.15,b.y+edge*.38,z+.81],[.028,.036,.42],"87928c");
      sign(m,[b.x-.173,b.y+edge*.38,z+.94],[0,-.22,0],[0,0,.135],2+i);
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
    // The east door opens onto the modeled dispatch apron behind the terminal.
    for(const s of [-1,1]){
      block([17.24,s*5.64,1.9],[.28,5.18,3.8],"9eaa9f");
      block([17.06,s*3.08,1.67],[.15,.14,3.34],"526866");
      for(let y=3.35;y<8;y+=.34)block([17.08,s*y,1.89],[.038,.026,3.67],"96a399");
    }
    block([17.18,0,3.64],[.37,6.3,.52],"99a89f");
    m.feature("door-lintel",()=>block([17.04,0,3.34],[.12,6.26,.12],"657c79"));
    for(let i=0;i<5;i++){
      const x=15+i*1.5,y=-8.2+(i%2)*.8;
      m.cylinder([x,y,.85],.10,1.7,"z","7c7461",9);m.ellipsoid([x,y,2.12],[.88,.76,1.06],"829582");
    }
    if (window.LoadWiseYardProps) window.LoadWiseYardProps(m,sign);
    return m;
  }
  function bodyMesh(){
    const m=new Mesh(),b=(p,s,c)=>m.block(p,s,c);
    // Rings describe the folded hood and cast counterweight. Each bevel catches the yard light.
    function panel(cx,cy,rings,colors){
      const outline=([z,halfX,halfY,r])=>[
        [-halfX+r,-halfY],[halfX-r,-halfY],[halfX,-halfY+r],[halfX,halfY-r],
        [halfX-r,halfY],[-halfX+r,halfY],[-halfX,halfY-r],[-halfX,-halfY+r]
      ].map(([x,y])=>[cx+x,cy+y,z]);
      const edges=rings.map(outline);
      for(let j=1;j<edges.length;j++)for(let i=0;i<8;i++){
        const n=(i+1)%8;m.quad(edges[j-1][i],edges[j-1][n],edges[j][n],edges[j][i],colors[j-1]);
      }
      const cap=edges[edges.length-1],center=[cx,cy,cap[0][2]];
      for(let i=0;i<8;i++)m.quad(center,cap[i],cap[(i+1)%8],center,colors[colors.length-1]);
    }
    panel(-.032,0,[[-.135,.335,.190,.065],[-.104,.358,.217,.064],[.031,.368,.230,.051],[.066,.354,.235,.052]],["384548","303b3e","505c5a","424d49"]);
    panel(-.032,0,[[.043,.350,.221,.047],[.069,.362,.241,.052],[.128,.352,.240,.046],[.148,.337,.221,.046]],["25373e","34444b","414f54","52636a"]);
    panel(-.278,0,[[.080,.109,.218,.043],[.132,.116,.231,.043],[.216,.115,.225,.045],[.256,.101,.207,.051],[.271,.086,.190,.046]],["25373e","34444b","415259","52636a","46575b"]);
    for(const side of [-1,1]){
      b([-.05,side*.247,.085],[.43,.015,.045],"3a4849");b([-.28,side*.242,.18],[.15,.015,.06],"e4b667");
      b([-.36,side*.157,.204],[.04,.087,.037],"a54630");b([.28,side*.153,.18],[.04,.088,.041],"f7e8ae");
      b([.27,side*.196,.30],[.049,.047,.62],"4a5b5f");b([.265,side*.180,.33],[.018,.014,.57],"a5b0aa");
      b([-.235,side*.202,.37],[.027,.031,.58],"48575b");
      b([.25,side*.118,-.035],[.042,.061,.13],"455253");b([.46,side*.118,-.093],[.37,.059,.031],"6c7976");
      b([.42,side*.19,.020],[.37,.031,.046],"8d6742");
    }
    b([.27,0,.56],[.055,.43,.048],"465658");
    panel(-.01,0,[[.649,.265,.223,.023],[.659,.282,.239,.027],[.678,.282,.239,.027],[.688,.268,.225,.030]],["25373e","c58b34","414f54","52636a"]);
    for(const y of [-.172,-.088,0,.088,.172]){
      b([-.002,y,.689],[.403,.014,.005],"46575b");
    }
    b([-.207,0,.691],[.049,.373,.010],"404d4a");
    panel(-.115,0,[[.140,.074,.075,.015],[.151,.086,.092,.022],[.178,.088,.091,.023],[.188,.078,.083,.025]],
      ["25373e","263033","485257","454e50"]);
    panel(-.190,0,[[.174,.018,.078,.015],[.207,.024,.088,.016],[.279,.024,.088,.016],[.313,.016,.074,.014]],
      ["303b3e","384549","454e50","515b5d"]);
    b([.42,0,-.015],[.36,.41,.034],"a58358");b([.445,0,.118],[.35,.34,.236],"cda165");
    for(const x of [.32,.565]) { b([x,0,.238],[.024,.342,.012],"6b6c5a");b([x,-.175,.12],[.024,.012,.238],"6b6c5a");b([x,.175,.12],[.024,.012,.238],"6b6c5a"); }
    sign(m,[.443,-.177,.12],[.079,0,0],[0,0,.047],5);
    sign(m,[-.40,0,.185],[0,-.082,0],[0,0,.037],6);
    // The battery cover, amber seam and finger recess are folded into the rear shell.
    b([-.378,0,.142],[.007,.319,.009],"e3a545");
    b([-.383,0,.103],[.017,.102,.019],"25373e");
    for(const side of [-1,1]){
      b([-.282,side*.238,.227],[.095,.006,.016],"c58b34");
      sign(m,[-.277,side*.243,.182],[side<0?.045:-.045,0,0],[0,0,.018],6);
      b([.444,side*.174,.032],[.315,.004,.007],"8d6742");
      for(const z of [.079,.164])b([.441,side*.173,z],[.32,.003,.003],"a58358");
      for(const x of [.32,.565]){
        b([x,side*.181,.167],[.032,.009,.028],"97aaa9");
        b([x,side*.186,.168],[.013,.003,.013],"384549");
      }
    }
    // Tilted hydraulic hoses follow the mast. All are contained within the original truck and load.
    for(const y of [-.125,.125]){
      m.beam([.194,y,.095],[.184,y,.324],.009,"263033");
      m.beam([.184,y,.324],[.201,y,.387],.009,"364044");
      m.beam([.201,y,.387],[.217,y,.408],.009,"263033");
    }
    // A compact work camera under the overhead guard, clear of the cockpit view.
    b([.182,0,.608],[.064,.102,.041],"25373e");
    b([.216,0,.607],[.005,.077,.026],"172930");
    for(const y of [-.025,.025])b([.219,y,.608],[.004,.016,.013],"759298");
    for(const s of [-1,1])m.cylinder([-.374,s*.18,.149],.006,.006,"y","97aaa9",8);
    // Stacked counterweight and an elastomer stop are inset at both ends.
    panel(-.253,0,[[-.080,.125,.190,.036],[-.068,.133,.203,.038],[-.044,.133,.203,.038],[-.036,.122,.190,.036]],
      ["25373e","202a2e","414f54","34444b"]);
    b([-.381,0,-.058],[.015,.264,.019],"263033");
    // Two lamp recesses share an optical bar with a guarded ranging window.
    b([-.389,0,.226],[.022,.293,.042],"263033");
    b([-.402,0,.226],[.005,.107,.025],"162429");
    for(const s of [-1,1]){
      m.cylinder([-.405,s*.028,.226],.009,.004,"x","759298",14);
      for(let j=0;j<4;j++)b([-.402,s*(.073+j*.017),.229],[.005,.010,.012],"c25738");
      b([-.402,s*.101,.212],[.004,.072,.004],"b8c3bb");
      // Stamped side door with captive quarter-turn fasteners and a removable filter.
      b([-.112,s*.242,.092],[.229,.005,.083],"25373e");
      b([-.112,s*.246,.093],[.215,.004,.071],"414f54");
      for(const x of [-.203,-.024])for(const z of [.068,.117])
        m.cylinder([x,s*.250,z],.005,.003,"y","a0b0ad",8);
      for(let i=0;i<7;i++)b([-.170+i*.019,s*.249,.093],[.009,.002,.034],"202a2e");
      b([-.281,s*.249,.154],[.068,.005,.023],"d0d0be");
      for(let i=0;i<8;i++)b([-.306+i*.006,s*.252,.154],[i%3===0?.003:.0015,.001,.015],"34444b");
    }
    // Lowered mast rails, chain sheaves and a captive idler pin move with the sprung deck.
    for(const s of [-1,1]){
      b([.246,s*.168,.283],[.018,.021,.47],"263033");
      b([.258,s*.168,.280],[.007,.019,.463],"97aaa9");
      m.cylinder([.248,s*.154,.500],.029,.019,"y","34444b",18);
      m.cylinder([.248,s*.166,.500],.013,.006,"y","b8c3bb",12);
    }
    m.cylinder([-.146,-.140,.702],.031,.021,"z","25373e",20);
    m.cylinder([-.146,-.140,.727],.024,.035,"z","b77c36",20,.021);
    m.cylinder([-.146,-.140,.747],.023,.007,"z","414f54",20);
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
    for(const s of [-1,1]){
      // A molded rub strip, reflectors and wheel hardware give the panels a readable scale.
      b([-.104,s*.243,.084],[.305,.010,.027],"263537");
      b([-.287,s*.231,.200],[.118,.007,.011],"f2cc76");
      for(const x of [-.205,-.068,.12])m.cylinder([x,s*.249,.115],.005,.005,"y","818b82",8);
      b([-.372,s*.162,.217],[.037,.077,.036],"414846");
      b([-.392,s*.162,.222],[.005,.060,.016],"e96b46");
      b([-.392,s*.162,.208],[.005,.060,.006],"f8bc6d");
      for(const x of [-.30,.264]){
        b([x,s*.211,-.064],[.070,.041,.105],"505c58");
        m.cylinder([x,s*.228,-.078],.023,.034,"y","757f78",12);
      }
      // Work lights and grille stay above the cockpit sight line.
      b([.241,s*.169,.630],[.051,.072,.038],"3c4646");
      b([.269,s*.169,.630],[.007,.058,.025],"f5e6b8");
      for(const y of [-.016,0,.016])b([.275,s*.169+y,.631],[.003,.002,.022],"a2a799");
      b([-.032,s*.248,-.035],[.177,.032,.019],"697571");
      for(let k=0;k<6;k++)b([-.100+.026*k,s*.250,-.022],[.012,.029,.004],"424f4d");
    }
    // Raised stitching and short control levers remain legible in the driver's view.
    for(const y of [-.063,-.034,0,.034,.063])b([-.168,y,.233],[.010,.007,.092],"626b66");
    for(let i=0;i<2;i++){
      const y=-.108-.035*i;m.beam([.048,y,.185],[.070,y,.262-.010*i],.007,"8e9990");
      m.ellipsoid([.070,y,.268-.010*i],[.012,.011,.016],i?"444d49":"855936");
    }
    m.beam([.07,0,.183],[.055,0,.307],.018,"384749");
    for(let i=0;i<16;i++){
      const p=j=>[.055+.046*Math.cos(j*TAU/16),.067*Math.sin(j*TAU/16),.305+.023*Math.cos(j*TAU/16)];
      m.beam(p(i),p(i+1),.010,"374449");if(i%5===0)m.beam(p(i),[.055,0,.305],.007,"68716c");
    }
    return m;
  }
  function wheelMesh(){
    const m=new Mesh();
    m.cylinder([0,0,0],.080,.056,"y","263033",28);
    for (const s of [-1,1]) {
      m.cylinder([0,s*.032,0],s>0?.080:.073,.009,"y","364044",28,s>0?.073:.080);
      m.cylinder([0,s*.038,0],.060,.004,"y","202a2e",24);
      m.cylinder([0,s*.041,0],.049,.004,"y","a0a79c",20);
      m.cylinder([0,s*.044,0],.039,.005,"y","596560",20);
      m.cylinder([0,s*.047,0],.021,.006,"y","c3944f",16);
      for(let i=0;i<6;i++){
        const a=i*TAU/6;
        m.cylinder([.052*Math.cos(a+.2),s*.044,.052*Math.sin(a+.2)],.0044,.003,"y","263033",8);
        m.cylinder([.030*Math.cos(a),s*.049,.030*Math.sin(a)],.0045,.005,"y","c2c4b7",6);
      }
    }
    for(let i=0;i<26;i++){
      const a=i*TAU/26;
      const tread=(angle,y,r)=>[r*Math.sin(angle),y,r*Math.cos(angle)];
      for(const side of [-1,1]){
        const foot=tread(a,side*.001,.081),edge=tread(a+.085,side*.025,.081);
        const foot2=tread(a+.11,side*.001,.081),edge2=tread(a+.196,side*.025,.081);
        m.quad(foot,foot2,edge2,edge,"3c4443");
        m.quad(edge,edge2,tread(a+.196,side*.026,.079),tread(a+.085,side*.026,.079),"263033");
      }
    }
    return m;
  }
  function wheelGuard(){
    const m=new Mesh(),arc=(a,y,r)=>[r*Math.sin(a),y,r*Math.cos(a)];
    for(let i=0;i<12;i++){
      const a=(i/12-.5)*2.62,b=((i+1)/12-.5)*2.62;
      m.quad(arc(a,-.033,.102),arc(b,-.033,.102),arc(b,.033,.102),arc(a,.033,.102),"34444b");
      for(const side of [-1,1]){
        const y=side*.033;
        m.quad(arc(a,y,.102),arc(a,y,.093),arc(b,y,.093),arc(b,y,.102),"414f54");
      }
    }
    m.block([0,0,.115],[.093,.056,.032],"34444b");
    return m;
  }
  function actorMesh(cart) {
    const m=new Mesh(),spec=LoadWiseTraffic.cartSpec,r=spec.bumperRadius,red=cart.id==="shuttle"?"9f4936":"347482";
    m.cylinder([0,0,.109],r,.049,"z","2c3436",56);
    m.cylinder([0,0,.147],r-.008,.038,"z",red,56);
    m.cylinder([0,0,.170],r-.014,.010,"z","d8d9c9",48);
    m.block([0,0,.205],[.25,.17,.060],"67787a");
    m.block([0,0,.257],[.204,.145,.067],"aab9b1");
    for(const s of [-1,1]){
      m.block([0,s*.073,.260],[.195,.009,.013],red);
      for(const x of [-.095,.095]){
        const y=s*.105,wr=spec.wheelRadius,phase=cart.wheelAngle||0;
        m.cylinder([x,y,wr],wr,.043,"y","263033",28);
        m.cylinder([x,y+s*.022,wr],.027,.005,"y","a6b3b2",20);
        for(let k=0;k<5;k++){const q=phase+k*TAU/5;
          m.cylinder([x+.017*Math.cos(q),y+s*.025,wr-.017*Math.sin(q)],.003,.004,"y","3f4c52",8);}
      }
    }
    m.block([.194,0,.144],[.011,.085,.018],"85d8d5");
    m.block([-.194,0,.144],[.011,.085,.018],"b7563f");
    m.cylinder([-.050,0,.299],.024,.018,"z","22343c",24);return m;
  }
  function linked(gl,vertex,fragment){
    const pr=gl.createProgram();
    for(const [type,src] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,fragment]]){
      const shader=gl.createShader(type);gl.shaderSource(shader,src);gl.compileShader(shader);
      if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(shader));
      gl.attachShader(pr,shader);gl.deleteShader(shader);
    }
    gl.linkProgram(pr);if(!gl.getProgramParameter(pr,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(pr));return pr;
  }
  function program(gl){
    const source=(type,code)=>{const s=gl.createShader(type);gl.shaderSource(s,code);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));return s;};
    const pr=gl.createProgram();
    gl.attachShader(pr,source(gl.VERTEX_SHADER,`
      attribute vec3 aPos,aNorm,aColor; attribute vec2 aUV; uniform mat4 uVP,uModel,uSun; uniform vec3 uEye;
      varying vec3 col,normal,part; varying vec2 uv; varying float fog; varying vec3 site; varying vec4 lightPos;
      void main(){vec4 w=uModel*vec4(aPos,1.);vec3 n=normalize(mat3(uModel)*aNorm);
      normal=n;col=aColor;part=aPos;
      uv=aUV;site=w.xyz;lightPos=uSun*w;fog=smoothstep(13.,72.,distance(w.xyz,uEye));
      gl_Position=uVP*w;}`));
    gl.attachShader(pr,source(gl.FRAGMENT_SHADER,`
      precision highp float; varying vec3 col,normal,part; varying vec2 uv; varying float fog; varying vec3 site; varying vec4 lightPos;
      uniform sampler2D uTex,uShadow; uniform float uShadowOn;uniform vec3 uEye,uTruck;
      float lit(vec2 coord,float z,float bias){vec2 p=texture2D(uShadow,coord).rg;return step(z-bias,p.x+p.y/255.);}
      float grain(vec2 p){vec3 r=fract(vec3(p.xyx)*.1031);r+=dot(r,r.yzx+33.33);return fract((r.x+r.y)*r.z);}
      float noiseAt(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(grain(i),grain(i+vec2(1,0)),f.x),mix(grain(i+vec2(0,1)),grain(i+1.),f.x),f.y);}
      void main(){vec3 base=col,n=normalize(normal),v=normalize(uEye-site),sun=normalize(vec3(-.53,-.60,.77));
      float rough=uv.x<0.?uv.y:.56,occlusion=1.;
      if(uv.x>=0.)base=texture2D(uTex,uv).rgb;
      else if(uv.x< -3.5){
        float grit=noiseAt(vec2(part.x+part.y,part.z)*46.);
        base*=.96+.085*grit;
      }else if(uv.x< -2.5){
        float grain=noiseAt(vec2(part.x*14.+part.z*2.,(part.y+part.z)*180.));
        base*=.972+.061*grain;
      }else if(uv.x< -1.5){float slab=noiseAt(site.xy*.83),aggregate=noiseAt(site.xy*6.2);
      float nearField=1.-smoothstep(3.,12.,distance(uEye,site));float grit=noiseAt(site.xy*55.);
      float track=exp(-pow((abs(site.y)-.83)*3.2,2.))*(.42+noiseAt(site.xy*vec2(.55,8.))*.58);
      base*=.91+.11*slab+.047*aggregate+(grit-.5)*.058*nearField-.042*track;
      rough=mix(.83,.53,smoothstep(.28,.72,slab)*track);
      vec2 delta=site.xy-uTruck.xy,axis=vec2(cos(uTruck.z),sin(uTruck.z));
      vec2 local=vec2(dot(axis,delta),dot(vec2(-axis.y,axis.x),delta));
      vec2 wheel=(abs(local)-vec2(.34,.22))/vec2(.10,.073);
      occlusion=1.-.20*exp(-dot(local/vec2(.50,.30),local/vec2(.50,.30)))-.29*exp(-dot(wheel,wheel));}
      vec3 sh=lightPos.xyz*.5+.5;
      float visibility=1.,facing=max(dot(n,sun),0.);
      if(uShadowOn>.5 && min(sh.x,sh.y)>.001 && max(sh.x,sh.y)<.999){
          float bias=.0011+.0022*(1.-facing);
          visibility=.25*(lit(sh.xy+vec2(-.00042,-.00042),sh.z,bias)+lit(sh.xy+vec2(.00042,-.00042),sh.z,bias)
                         +lit(sh.xy+vec2(-.00042,.00042),sh.z,bias)+lit(sh.xy+vec2(.00042,.00042),sh.z,bias));}
      vec3 linear=pow(base,vec3(2.2));
      vec3 bounce=mix(vec3(.32,.295,.26),vec3(.66,.78,.94),clamp(n.z*.52+.48,0.,1.));
      vec3 diffuse=linear*(bounce*occlusion+visibility*facing*vec3(1.03,.91,.73));
      float nv=clamp(dot(n,v),0.,1.),gloss=1.-rough;
      float highlight=pow(max(dot(n,normalize(v+sun)),0.),mix(10.,155.,gloss*gloss));
      vec3 light=diffuse+vec3(1.,.92,.80)*highlight*visibility*facing*(.014+.25*gloss*gloss)
                        +vec3(.15,.19,.23)*pow(1.-nv,4.)*gloss*gloss;
      vec3 mapped=pow(max(light/(1.+.22*light),vec3(0.)),vec3(1./2.2));
      gl_FragColor=vec4(mix(mapped,vec3(.73,.79,.80),fog*.64),1.);}`));
    gl.linkProgram(pr);if(!gl.getProgramParameter(pr,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(pr));return pr;
  }
  class Renderer {
    constructor(canvas) {
      const gl=canvas.getContext("webgl",{alpha:true,antialias:true,preserveDrawingBuffer:false,depth:true,stencil:true});
      if(!gl)throw Error("WebGL is unavailable. Enable graphics acceleration in your browser and reopen the yard.");
      this.gl=gl;this.canvas=canvas;this.pr=program(gl);gl.useProgram(this.pr);atlas(gl);
      gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);gl.clearColor(0,0,0,0);
      const find=n=>gl.getUniformLocation(this.pr,n);
      this.vp=find("uVP");this.transform=find("uModel");this.eye=find("uEye");this.truck=find("uTruck");
      this.sun=sunMatrix();gl.uniformMatrix4fv(find("uSun"),false,this.sun);
      gl.uniform1i(find("uTex"),0);gl.uniform1i(find("uShadow"),3);
      this.attrs=["aPos","aNorm","aColor","aUV"].map(n=>gl.getAttribLocation(this.pr,n));
      const site=yard();this.features=site.features;
      this.yard=this.upload(site);this.body=this.upload(bodyMesh());this.wheel=this.upload(wheelMesh());this.guard=this.upload(wheelGuard());
      this.dynamic={buffer:gl.createBuffer(),n:0};this.lastEye=null;this.actors=new Map();
      this.skyProgram=linked(gl,`attribute vec2 xy;varying vec2 screen;void main(){screen=xy;gl_Position=vec4(xy,0.,1.);}`,
        `precision highp float;varying vec2 screen;uniform vec3 front,right,up;
        void main(){vec3 ray=normalize(front+screen.x*right+screen.y*up);
        float altitude=max(ray.z,0.),toward=max(dot(ray,normalize(vec3(-.53,-.60,.77))),0.);
        vec3 haze=mix(vec3(.73,.80,.81),vec3(.91,.83,.67),toward*.70);
        vec3 sky=mix(haze,vec3(.32,.55,.69),smoothstep(-.035,.78,altitude));
        sky+=vec3(.14,.10,.045)*pow(toward,24.)+.20*vec3(1.,.89,.68)*smoothstep(.9991,.9997,toward);
        gl_FragColor=vec4(sky,1.);}`);
      this.skyBuffer=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,this.skyBuffer);
      gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,3,-1,-1,3]),gl.STATIC_DRAW);
      this.skyAttr=gl.getAttribLocation(this.skyProgram,"xy");
      this.skyUniform=["front","right","up"].map(k=>gl.getUniformLocation(this.skyProgram,k));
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
    sky(eye,at,aspect,fov) {
      const gl=this.gl,front=unit(sub(at,eye)),right=unit(cross(front,[0,0,1])),up=cross(right,front),t=Math.tan(fov/2);
      gl.disable(gl.DEPTH_TEST);gl.depthMask(false);gl.useProgram(this.skyProgram);
      for(const attr of this.attrs)gl.disableVertexAttribArray(attr);
      gl.bindBuffer(gl.ARRAY_BUFFER,this.skyBuffer);gl.enableVertexAttribArray(this.skyAttr);
      gl.vertexAttribPointer(this.skyAttr,2,gl.FLOAT,false,0,0);
      [front,right.map(v=>v*t*aspect),up.map(v=>v*t)].forEach((v,i)=>gl.uniform3fv(this.skyUniform[i],v));
      gl.drawArrays(gl.TRIANGLES,0,3);gl.disableVertexAttribArray(this.skyAttr);
      gl.depthMask(true);gl.enable(gl.DEPTH_TEST);gl.useProgram(this.pr);
    }
    probeScene(){
      const gl=this.gl,w=384,h=Math.round(w*this.canvas.height/this.canvas.width);
      if(!this.probeProgram){
        this.probeProgram=linked(gl,"attribute vec3 p;uniform mat4 vp,model;void main(){gl_Position=vp*model*vec4(p,1.);}",
          "precision highp float;uniform float id;void main(){gl_FragColor=vec4(id,0.,0.,1.);}");
      }
      const pr=this.probeProgram,fb=gl.createFramebuffer(),tex=gl.createTexture(),rb=gl.createRenderbuffer();
      gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,tex);
      gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,w,h,0,gl.RGBA,gl.UNSIGNED_BYTE,null);
      for(const k of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER])gl.texParameteri(gl.TEXTURE_2D,k,gl.NEAREST);
      for(const k of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,k,gl.CLAMP_TO_EDGE);
      gl.bindFramebuffer(gl.FRAMEBUFFER,fb);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,tex,0);
      gl.bindRenderbuffer(gl.RENDERBUFFER,rb);gl.renderbufferStorage(gl.RENDERBUFFER,gl.DEPTH_COMPONENT16,w,h);gl.framebufferRenderbuffer(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.RENDERBUFFER,rb);
      if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE)throw Error("Yard depth probe is unavailable");
      gl.disable(gl.DITHER);gl.viewport(0,0,w,h);gl.clearColor(0,0,0,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.useProgram(pr);
      const pos=gl.getAttribLocation(pr,"p"),id=gl.getUniformLocation(pr,"id"),model=gl.getUniformLocation(pr,"model");
      for(const attr of this.attrs)gl.disableVertexAttribArray(attr);gl.enableVertexAttribArray(pos);
      const bind=(object,matrix)=>{gl.bindBuffer(gl.ARRAY_BUFFER,object.buffer);gl.vertexAttribPointer(pos,3,gl.FLOAT,false,44,0);gl.uniformMatrix4fv(model,false,matrix);};
      gl.uniformMatrix4fv(gl.getUniformLocation(pr,"vp"),false,this.lastVP);
      gl.uniform1f(id,0);bind(this.yard,ident());gl.drawArrays(gl.TRIANGLES,0,this.yard.n);
      for(const [object,matrix] of this.lastSubjects){bind(object,matrix);gl.drawArrays(gl.TRIANGLES,0,object.n);}
      bind(this.yard,ident());
      this.features.forEach((f,i)=>{gl.uniform1f(id,(i+1)/255);gl.drawArrays(gl.TRIANGLES,f.first,f.count);});
      const bytes=new Uint8Array(w*h*4);gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,bytes);
      const features=this.features.map(f=>({name:f.name,bounds_m:f.bounds,triangles:f.count/3,visible_pixels:0,u:0,v:0}));
      for(let i=0;i<w*h;i++){const f=features[bytes[i*4]-1];if(f){f.u+=i%w+.5;f.v+=h-Math.floor(i/w)-.5;f.visible_pixels++;}}
      for(const f of features){f.u=f.visible_pixels?f.u/f.visible_pixels:null;f.v=f.visible_pixels?f.v/f.visible_pixels:null;}
      gl.disableVertexAttribArray(pos);gl.enable(gl.DITHER);gl.bindFramebuffer(gl.FRAMEBUFFER,null);
      gl.deleteFramebuffer(fb);gl.deleteRenderbuffer(rb);gl.deleteTexture(tex);gl.activeTexture(gl.TEXTURE0);
      gl.viewport(0,0,this.canvas.width,this.canvas.height);gl.useProgram(this.pr);gl.clearColor(0,0,0,0);
      return {size:[w,h],camera_m:this.lastEye,features};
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
    render(run,cam,carts,assist) {
      const gl=this.gl,canvas=this.canvas;
      const dpr=Math.min(Math.max(1.20,window.devicePixelRatio||1),2,Math.sqrt(3840*2160/Math.max(1,canvas.clientWidth*canvas.clientHeight)));
      const w=Math.max(2,Math.round(canvas.clientWidth*dpr)),h=Math.max(2,Math.round(canvas.clientHeight*dpr));
      if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
      gl.viewport(0,0,w,h);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT|gl.STENCIL_BUFFER_BIT);
      const root=pose(run.x,run.y,run.bodyZ,run.yaw,-run.pitch);
      const angle=run.yaw+cam.pan, forward=[Math.cos(angle),Math.sin(angle),0];let eye,at;
      if(cam.mode==="Cockpit"){
        eye=point(root,[.091,0,.438]);
        const pitch=cam.tilt+.018;at=[eye[0]+forward[0]*Math.cos(pitch),eye[1]+forward[1]*Math.cos(pitch),eye[2]+Math.sin(pitch)];
      }else if(cam.mode==="Traffic"&&carts?.carts?.length){
        const view=LoadWiseTraffic.trafficCamera(carts.carts,run,cam);eye=view.eye;at=view.at;
      }else{
        const orbit=cam.mode==="Orbit",detail=cam.mode==="Detail";
        const a=angle+(detail?2.30:orbit?.85:.43),d=cam.distance*(orbit?1.12:1),e=clamp(cam.tilt+(detail?.25:orbit?.49:.35),.10,1.42);
        at=point(root,[detail?.083:orbit?.05:.38,0,detail?.17:.13]);eye=[at[0]-d*Math.cos(e)*Math.cos(a),at[1]-d*Math.cos(e)*Math.sin(a),at[2]+d*Math.sin(e)];
        eye[2]=Math.max(terrain(eye[0])+.12,eye[2]);
      }
      const side=unit(cross(sub(at,eye),[0,0,1])).map(q=>q*cam.slide);
      eye=eye.map((q,i)=>q+side[i]);at=at.map((q,i)=>q+side[i]);
      this.lastEye=eye;const fov=cam.mode==="Cockpit"?1.24:["Detail","Traffic"].includes(cam.mode)?.83:1.05;
      const vp=camera(eye,at,w/h,fov);this.lastVP=vp;this.sky(eye,at,w/h,fov);
      gl.uniform3fv(this.eye,eye);gl.uniformMatrix4fv(this.vp,false,vp);
      gl.uniform3f(this.truck,run.x,run.y,run.yaw);
      this.draw(this.yard,ident());
      const subjects=[[this.body,root]];
      for(const s of [-1,1])for(const side of [-1,1]){
        const xy=point(pose(run.x,run.y,0,run.yaw),[s*.34,side*.22,0]);
        const base=pose(xy[0],xy[1],terrain(xy[0])+.082,run.yaw+(s>0?run.steer:0));
        subjects.push([this.guard,base]);
        subjects.push([this.wheel,multiply(base,pose(0,0,0,0,run.wheel))]);
      }
      const details=new Mesh();
      const beacon=point(root,[-.146,-.140,.729]);
      details.cylinder(beacon,.0245,.010,"z",run.contactFlash>0?"ec6040":assist?"91bc9e":"efb352",20);
      const groundPoint=(x,y,add=.007)=>[x,y,terrain(x)+add];
      for(const axle of [-1,1])for(const side of [-1,1]){
        const upper=point(root,[axle*.31,side*.19,.013]),lower=point(pose(run.x,run.y,0,run.yaw),[axle*.34,side*.22,0]);
        lower[2]=terrain(lower[0])+.082;
        const pivot=point(root,[axle*.20,side*.184,-.022]);
        const knuckle=lower.map((v,i)=>v+.29*(upper[i]-v));
        details.beam(pivot,lower,.033,"444d4d");details.beam(upper,knuckle,.027,"657471");
        details.beam(knuckle,lower,.021,"bac2b7");
        const motor=lower.map((v,i)=>v+.41*(pivot[i]-v));
        details.beam(motor,lower,.053,"34444b");
        // The chrome rod follows two independently moving attachment points.
        const mount=point(root,[axle*.275,side*.204,-.04]);
        const collar=mount.map((v,i)=>v+.56*(lower[i]-v));
        details.beam(mount,collar,.031,"263033");details.beam(collar,lower,.015,"c7d1cb");
      }
      const snapshots=carts?.carts||[];
      for (const cart of snapshots){
        if (!Number.isFinite(cart.x+cart.y)) continue;
        const phase=Math.round((((cart.wheelAngle||0)%TAU+TAU)%TAU)*16/TAU)%16;
        const key=cart.id+"-"+phase;
        if(!this.actors.has(key))this.actors.set(key,this.upload(actorMesh({...cart,wheelAngle:phase*TAU/16})));
        const contact=LoadWiseTraffic.floorPose(cart);
        subjects.push([this.actors.get(key),pose(cart.x,cart.y,contact.z,cart.yaw,contact.pitch,contact.roll)]);
      }
      // Project the moving roof, forks, tires and articulated carts onto the road.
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
      this.lastSubjects=subjects;
      if(assist){
        for(const t of carts?.tracks||[]){const pts=t.forecast||[];for(let i=1;i<pts.length;i+=2){details.beam(groundPoint(...pts[i-1],.012),groundPoint(...pts[i],.012),.024,"e5aa69");}}
        const pts=carts?.path||[];
        for(let i=1;i<pts.length;i+=2)details.beam(groundPoint(...pts[i-1],.013),groundPoint(...pts[i],.013),.029,"94c7b4");
      }
      this.draw(this.upload(details,this.dynamic,true),ident());
    }
  }
  window.LoadWisePracticeGeometry={yard,actorMesh,atlasCanvas};
  window.LoadWiseYardRenderer=Renderer;
})();
