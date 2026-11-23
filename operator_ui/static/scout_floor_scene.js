// Batched metric SDF meshes and a local type atlas. Z is up, +X runs out from the carrier.
(() => {
 "use strict";
 const add=(a,b)=>a.map((v,i)=>v+b[i]),sub=(a,b)=>a.map((v,i)=>v-b[i]),mul=(a,n)=>a.map(v=>v*n);
 const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],unit=a=>mul(a,1/(Math.hypot(...a)||1)),clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
 function rot(q,p){const t=mul(cross(q,p),2);return add(p,add(mul(t,q[3]),cross(q,t)));}
 const I=[0,0,0,0,0,0,1];
 const point=(pose,offset)=>add(pose.slice(0,3),rot(pose.slice(3),offset));
 function linkage(poses){
  const out=[],m=new Batch(out);
  const rod=(a,b,size,tone)=>{if(Math.hypot(...sub(a,b))>.0004)m.beam(a,b,size,tone);};
  const telescopic=(a,b,width)=>{const delta=sub(b,a);rod(a,b,width*.64,"#c8d6ca");rod(a,add(a,mul(delta,.56)),width,"#366964");};
  for(const [key,sign] of [["l",1],["r",-1]]){
   const c=poses["carriage_"+key],f=poses["forearm_"+key],j=poses["pad_"+key];if(!c||!f||!j)continue;
   // The six measured joint frames drive these display-only guides. Origins match the factory SDF.
   telescopic(point(poses.body,[.025,sign*.035,.037]),point(c,[0,0,0]),.006);
   telescopic(point(c,[0,0,0]),point(f,[0,0,0]),.005);
   const tip=point(f,[.020,0,0]);rod(tip,point(j,[0,0,0]),.0036,"#bcc9bb");
  }
  return new Float32Array(out);
 }
 function matrix(a,b){return Array.from({length:16},(_,n)=>{const i=n%4,j=n-i;return a[i]*b[j]+a[i+4]*b[j+1]+a[i+8]*b[j+2]+a[i+12]*b[j+3];});}
 function look(eye,at){const z=unit(sub(eye,at)),x=unit(cross([0,0,1],z)),y=cross(z,x);return [x[0],y[0],z[0],0,x[1],y[1],z[1],0,x[2],y[2],z[2],0,-dot(x,eye),-dot(y,eye),-dot(z,eye),1];}
 const rgba=h=>typeof h==="string"?[1,3,5].map(i=>parseInt(h.slice(i,i+2),16)/255):h.slice(0,3);
 function atlas(gl){
  const c=document.createElement("canvas");c.width=1024;c.height=1024;const k=c.getContext("2d");
  const cells=[["NORTH FREIGHT","TRANSFER HALL","#e0ddc3","#2d4c47"],["CELL  01","MACHINE SERVICE","#d8cda7","#2f4f4b"],["CELL  02","MACHINE SERVICE","#d8cda7","#2f4f4b"],["INSPECTION","STOP  /  RETURN","#28524e","#e7dab7"],["","", "#cba34d","#423f33"],["LW · S2","INSPECTION SCOUT","#d4c7a0","#294c4e"],["","", "#a89d75","#d3c79d"],["02","INSPECT","#4c6760","#cabf98"]];
  cells.push(["A","PICKUP","#305c55","#eee5b7"],["B","RECEIVER","#305c55","#eee5b7"]);
  for(const [i,[title,subline,bg,ink]] of cells.entries()){
   const x=(i%4)*256,y=Math.floor(i/4)*256;k.save();k.translate(x,y);k.beginPath();k.rect(0,0,256,256);k.clip();k.fillStyle=bg;k.fillRect(0,0,256,256);k.fillStyle=ink;
   if(i===4){for(let t=-256;t<512;t+=70){k.beginPath();k.moveTo(t,0);k.lineTo(t+30,0);k.lineTo(t+174,256);k.lineTo(t+144,256);k.fill();}}
   else if(i===6){k.beginPath();k.moveTo(128,27);k.lineTo(233,166);k.lineTo(166,166);k.lineTo(166,227);k.lineTo(91,227);k.lineTo(91,166);k.lineTo(23,166);k.fill();}
   else{k.strokeStyle=ink;k.lineWidth=4;k.strokeRect(8,10,240,236);k.textAlign="center";k.font="bold "+(title.length>9?34:48)+"px Arial";k.fillText(title,128,129,228);k.font="bold 20px Arial";k.fillText(subline,128,178,225);k.fillRect(28,189,200,5);}
   k.restore();
  }
  const t=gl.createTexture();gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,t);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,c);gl.generateMipmap(gl.TEXTURE_2D);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
  return t;
 }
 class Batch{
  constructor(all){this.all=all;this.pose=I;}
  vertex(p,n,color,mat,uv){const q=this.pose.slice(3),p1=add(this.pose.slice(0,3),rot(q,p));this.all.push(...p1,...rot(q,n),...color,mat,...uv);}
  quad(a,b,c,d,color,mat=0,uv=[[0,0],[1,0],[1,1],[0,1]]){const n=unit(cross(sub(b,a),sub(c,a))),v=[a,b,c,d],col=rgba(color);for(const i of [0,1,2,0,2,3])this.vertex(v[i],n,col,mat,uv[i]);}
  box=(c,d,color,mat=0)=>{const v=[];for(const z of [-1,1])for(const y of [-1,1])for(const x of [-1,1])v.push(add(c,[x*d[0]/2,y*d[1]/2,z*d[2]/2]));for(const f of [[0,2,3,1],[4,5,7,6],[0,1,5,4],[2,6,7,3],[0,4,6,2],[1,3,7,5]])this.quad(...f.map(i=>v[i]),color,mat);};
  beam=(a,b,width,color)=>{const v=unit(sub(b,a)),side=unit(cross(v,Math.abs(v[2])>.9?[0,1,0]:[0,0,1])),up=cross(v,side),points=p=>[[-1,-1],[1,-1],[1,1],[-1,1]].map(([i,j])=>add(p,add(mul(side,i*width/2),mul(up,j*width/2))));const l=points(a),r=points(b);for(let i=0;i<4;i++){const j=(i+1)%4;this.quad(l[i],l[j],r[j],r[i],color);}this.quad(...r,color);this.quad(...l.reverse(),color);};
  cyl=(c,r,len,axis,color)=>{const n=20,along=d=>axis==="z"?[0,0,d]:axis==="x"?[d,0,0]:[0,d,0],pt=(i,d)=>{const a=2*Math.PI*i/n,u=Math.cos(a)*r,v=Math.sin(a)*r;return add(c,axis==="z"?[u,v,d]:axis==="x"?[d,u,v]:[u,d,-v]);};
   for(let i=0;i<n;i++){const a=pt(i,-len/2),b=pt(i+1,-len/2),d=pt(i,len/2),e=pt(i+1,len/2);this.quad(a,b,e,d,color);
    const cap=add(c,along(len/2)),back=sub(mul(c,2),cap);this.quad(d,e,cap,cap,color);this.quad(b,a,back,back,color);}};
  sphere(r,color,mat){const N=28,M=15,v=(i,j)=>{const lon=2*Math.PI*i/N,lat=Math.PI*(j/M-.5);return [Math.cos(lon)*Math.cos(lat),Math.sin(lat),Math.sin(lon)*Math.cos(lat)];};
   for(let j=0;j<M;j++)for(let i=0;i<N;i++)for(const n of [v(i,j),v(i,j+1),v(i+1,j+1),v(i,j),v(i+1,j+1),v(i+1,j)])this.vertex(mul(n,r),n,color,mat,[0,0]);}
  sign=(c,r,u,id)=>{const xy=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([x,y])=>add(c,add(mul(r,x),mul(u,y))));const a=id%4/4,b=Math.floor(id/4)/4;
   this.quad(...xy,"#ffffff",4,[[a+.002,b+.248],[a+.248,b+.248],[a+.248,b+.002],[a+.002,b+.002]]);};
 }
 const vshader=`#version 300 es
 precision highp float;layout(location=0)in vec3 p;layout(location=1)in vec3 n;layout(location=2)in vec3 col;layout(location=3)in float tag;layout(location=4)in vec2 st;
 uniform mat4 vp,lightVP;uniform vec3 pos;uniform vec4 q;out vec3 world,N,C,localN;out vec2 uv;flat out int mat;out vec4 sh;
 vec3 rot(vec3 v){return v+2.0*cross(q.xyz,cross(q.xyz,v)+q.w*v);}void main(){world=pos+rot(p);N=rot(n);C=col;localN=n;uv=st;mat=int(tag+.5);sh=lightVP*vec4(world,1);gl_Position=vp*vec4(world,1);}`;
 const fshader=`#version 300 es
 precision highp float;in vec3 world,N,C,localN;in vec2 uv;flat in int mat;in vec4 sh;out vec4 outColor;uniform vec3 eye,sun;uniform sampler2D depthTex,labels;
 float hash(vec2 p){return fract(sin(dot(p,vec2(12.9898,78.233)))*43758.5453);}
 float grain(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);}
 void main(){vec3 n=normalize(N),V=normalize(eye-world),base=C;float gloss=.07;
 if(mat==1 && n.z>.7){float g=.5*grain(world.xy*2.3)+.3*grain(world.xy*19.)+.2*grain(world.xy*140.);
 vec2 seams=abs(fract(world.xy/1.25+.5)-.5)*1.25;float cut=1.-smoothstep(.001,.004,min(seams.x,seams.y));base=mix(vec3(.40,.45,.425),vec3(.62,.63,.565),g);base*=1.-cut*.26;gloss=.13;}
 if(mat==2){vec3 s=normalize(localN);float a=atan(s.z,s.x);base*=.78+.22*smoothstep(.15,.42,abs(sin(a*17.+s.y*2.)));float band=smoothstep(.68,.76,abs(s.y))*(1.-smoothstep(.82,.90,abs(s.y)));base=mix(base,vec3(.51,.55,.43),band*.6);base=mix(base,vec3(.94,.65,.23),(1.-smoothstep(.05,.12,abs(a)))*smoothstep(.5,.82,abs(s.y)));gloss=.04;}
 if(mat==4)base=texture(labels,uv).rgb;
 vec3 sc=sh.xyz/sh.w*.5+.5;float lit=max(0.,dot(n,sun)),occ=0.;
 if(all(greaterThan(sc,vec3(0.)))&&all(lessThan(sc,vec3(1.)))){float bias=.00055+.001*(1.-lit);for(int x=-1;x<=1;x++)for(int y=-1;y<=1;y++)occ+=sc.z-bias>texture(depthTex,sc.xy+vec2(x,y)/1024.).r?1.:0.;occ/=9.;}
 vec3 l=base*(vec3(.47,.52,.54)+(.13+.10*n.z)+vec3(.48,.44,.35)*lit*(1.-occ))*(1.-.19*occ);
 l+=gloss*pow(max(dot(reflect(-sun,n),V),0.),24.)*(1.-occ);
 if(mat==3)l=mix(l,base,0.85)+vec3(.03);
 float haze=smoothstep(3.,14.,length(world-eye))*.25;outColor=vec4(mix(l,vec3(.67,.76,.75),haze),1);}`;
 function compile(gl,vs,fs){const sh=(type,src)=>{const h=gl.createShader(type);gl.shaderSource(h,src);gl.compileShader(h);if(!gl.getShaderParameter(h,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(h));return h;};const p=gl.createProgram();gl.attachShader(p,sh(gl.VERTEX_SHADER,vs));gl.attachShader(p,sh(gl.FRAGMENT_SHADER,fs));gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));return p;}
 class FloorScene extends ScoutLiveScene{
  constructor(canvas){super(canvas,document.createElement("span"));const gl=this.gl;this.main=this.binding(compile(gl,vshader,fshader));this.main.labels=gl.getUniformLocation(this.main.program,"labels");this.atlas=atlas(gl);this.sun=unit([-.57,-.81,1.2]);this.artReady=true;
   canvas.addEventListener("pointerdown",()=>this.setCamera("orbit"));this.request();}
  setCamera(name){this.mode=name;if(name==="chase"){this.yaw=-2.90;this.tilt=.33;this.zoom=1;}if(name==="orbit"){this.yaw=-2.54;this.tilt=.47;this.zoom=1;}if(name==="hands"){this.yaw=-1.04;this.tilt=.52;this.zoom=1;}this.onCamera?.(name);this.request();}
  reset(){this.setCamera("chase");}
  setModel(links){const gl=this.gl,data=[],m=new Batch(data);this.batches=[];
   const armed=links.some(l=>l.name==="carriage_l");this.guideSource=null;this.guideCount=0;
   for(const link of links){const first=data.length/12;for(const v of link.visuals){if(link.name==="body"&&v.name==="shell")continue;m.pose=v.pose;const mat=link.name==="floor"?1:v.name==="tire"?2:0;
    if(v.type==="box")m.box([0,0,0],v.size,v.color,mat);else if(v.type==="sphere")m.sphere(v.radius,v.color.slice(0,3),mat);else if(v.type==="cylinder")m.cyl([0,0,0],v.radius,v.length,"z",v.color);}
    m.pose=I;scoutFactoryArt.dress(m,link.name,link.visuals,armed);this.batches.push({name:link.name,first,count:data.length/12-first});}
   const first=data.length/12;scoutFactoryArt.warehouse(m);this.batches.push({name:"set",first,count:data.length/12-first});
   if(this.buffer)gl.deleteBuffer(this.buffer);this.buffer=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,this.buffer);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(data),gl.STATIC_DRAW);
   if(!this.guideBuffer)this.guideBuffer=gl.createBuffer();this.bindVertices(this.buffer);
   this.request();}
  bindVertices(buffer){const gl=this.gl;gl.bindBuffer(gl.ARRAY_BUFFER,buffer);for(const [i,count,offset] of [[0,3,0],[1,3,12],[2,3,24],[3,1,36],[4,2,40]]){gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,count,gl.FLOAT,false,48,offset);}}
  draw(){if(!this.artReady||!this.current||!this.batches)return;const gl=this.gl,c=this.canvas,w=c.clientWidth,h=c.clientHeight;if(!w||!h)return;
   const dpr=Math.min(1.75,devicePixelRatio||1);if(c.width!==Math.round(w*dpr)||c.height!==Math.round(h*dpr)){c.width=Math.round(w*dpr);c.height=Math.round(h*dpr);}
   const body=this.poses.body;if(!body)return;const p=body.slice(0,3),q=body.slice(3),heading=rot(q,[1,0,0]),yaw=Math.atan2(heading[1],heading[0]),fwd=[Math.cos(yaw),Math.sin(yaw),0],side=[-fwd[1],fwd[0],0];
   let eye,target;const x=p[0],mobile=w/h<1.18;
   if(this.mode==="hands"&&this.poses.pad_l&&this.poses.pad_r){
    const center=mul(add(this.poses.pad_l.slice(0,3),this.poses.pad_r.slice(0,3)),.5);
    target=add(mul(point(body,[.018,0,.046]),.48),mul(center,.52));
    const tight=clamp((x-.09)/.17,0,1)*clamp((1.08-x)/.20,0,1);
    const d=(mobile?.395:.315)/this.zoom;
    eye=add(target,add(mul(fwd,d*.77),add(mul(side,-Math.min(.13,d*(.51-.18*tight))),[0,0,d*(.52+.24*tight)])));
   }else if(this.mode==="onboard"){eye=add(p,rot(q,[.035,0,.067]));target=add(eye,add(mul(fwd,1.0),[0,0,.025]));}
   else if(this.mode==="orbit"){let d=(mobile?.52:.43)/this.zoom;target=add(p,[0,0,.045]);eye=add(target,mul([Math.cos(this.yaw)*Math.cos(this.tilt),Math.sin(this.yaw)*Math.cos(this.tilt),Math.sin(this.tilt)],d));}
   else if(x<.36){const f=clamp((x-.1)/.26,0,1);eye=add(p,[.59-.24*f,-.028-.272*f,.091+.042*f]);target=add(p,[.003,0,.031]);}
   else{const tight=clamp((x-.88)/.23,0,1)*clamp((2.23-x)/.28,0,1),d=(mobile?.40:.33)/this.zoom;
    const initial=clamp((x-.36)/.48,0,1),angle=-.9-initial*1.91;
    eye=add(p,add(mul(fwd,Math.cos(angle)*d),add(mul(side,Math.sin(angle)*d*(1-.34*tight)),[0,0,.13])));
    target=add(p,add(mul(fwd,.07),[0,0,.044]));}
   const znear=.004,zfar=26,aspect=w/h,lens=1/Math.tan((this.mode==="onboard"?.99:.88)/2),pers=[lens/aspect,0,0,0,0,lens,0,0,0,0,(znear+zfar)/(znear-zfar),-1,0,0,2*znear*zfar/(znear-zfar),0];
   const vp=matrix(pers,look(eye,target)),litOrigin=[x+.15,0,.08];
   const light=matrix([1/1.48,0,0,0,0,1/1.48,0,0,0,0,-2/6,0,0,0,-1.01,1],look(add(litOrigin,mul(this.sun,2.15)),litOrigin));
   const batches=this.batches.filter(b=>b.count&&(b.name==="set"||this.poses[b.name]));
   if(this.guideSource!==this.current){this.guideSource=this.current;this.guideCount=0;if(this.poses.pad_l&&this.poses.pad_r){const g=linkage(this.poses);this.guideCount=g.length/12;
    gl.bindBuffer(gl.ARRAY_BUFFER,this.guideBuffer);gl.bufferData(gl.ARRAY_BUFFER,g,gl.DYNAMIC_DRAW);}}
   const pass=(u,m,depth)=>{gl.useProgram(u.program);gl.uniformMatrix4fv(u.vp,false,m);gl.uniformMatrix4fv(u.lightVP,false,light);
    if(!depth){gl.uniform3fv(u.eye,eye);gl.uniform3fv(u.sun,this.sun);gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,this.depthTexture);gl.uniform1i(u.depthTex,0);gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,this.atlas);gl.uniform1i(u.labels,1);}
    this.bindVertices(this.buffer);for(const b of batches){if(depth&&b.name==="floor")continue;const pose=b.name==="set"?I:this.poses[b.name];gl.uniform4fv(u.q,pose.slice(3));gl.uniform3fv(u.pos,pose.slice(0,3));gl.drawArrays(gl.TRIANGLES,b.first,b.count);}
    if(this.guideCount){this.bindVertices(this.guideBuffer);gl.uniform4fv(u.q,I.slice(3));gl.uniform3fv(u.pos,I.slice(0,3));gl.drawArrays(gl.TRIANGLES,0,this.guideCount);}
   };
   gl.bindFramebuffer(gl.FRAMEBUFFER,this.fb);gl.viewport(0,0,1024,1024);gl.clear(gl.DEPTH_BUFFER_BIT);gl.enable(gl.POLYGON_OFFSET_FILL);gl.polygonOffset(2,4);pass(this.depth,light,true);gl.disable(gl.POLYGON_OFFSET_FILL);
   gl.bindFramebuffer(gl.FRAMEBUFFER,null);gl.viewport(0,0,c.width,c.height);gl.clearColor(.65,.76,.78,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);pass(this.main,vp,false);
   const proj=xyz=>{const t=i=>vp[i]*xyz[0]+vp[4+i]*xyz[1]+vp[8+i]*xyz[2]+vp[12+i],d=t(3);return d<=0?null:[w*(1+t(0)/d)/2,h*(1-t(1)/d)/2];};
   const centers={};for(const n of ["body","left","right","source","receiver","specimen","carriage_l","carriage_r","forearm_l","forearm_r","pad_l","pad_r"])if(this.poses[n])centers[n]=proj(this.poses[n]);
   this.rendered={...this.current,renderer:"WebGL 2",camera:{mode:this.mode,eye,target,yaw_rad:this.yaw,zoom:this.zoom},heading_rad:yaw,triangle_count:batches.reduce((s,b)=>s+b.count/3,this.guideCount/3),guide_triangles:this.guideCount/3,projected_centers_px:centers};
  }
 }
 window.ScoutFloorScene=FloorScene;
})();
