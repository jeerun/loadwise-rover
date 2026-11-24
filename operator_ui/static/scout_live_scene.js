// The only moving transforms are Gazebo world poses. Tire markings are material paint.
(() => {
  "use strict";
  const add=(a,b)=>a.map((v,i)=>v+b[i]),sub=(a,b)=>a.map((v,i)=>v-b[i]),mul=(a,k)=>a.map(v=>v*k);
  const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0),unit=a=>mul(a,1/(Math.hypot(...a)||1));
  const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
  const clamp=(v,lo,hi)=>Math.min(hi,Math.max(lo,v)),tau=2*Math.PI;
  function rotate(q,p){const t=mul(cross(q,p),2);return add(p,add(mul(t,q[3]),cross(q,t)));}
  function compose(a,b){
    const A=a.slice(3),B=b.slice(3);
    return [...add(a.slice(0,3),rotate(A,b.slice(0,3))),...add(add(mul(A.slice(0,3),B[3]),mul(B.slice(0,3),A[3])),cross(A,B)),A[3]*B[3]-dot(A.slice(0,3),B)];
  }
  function product(a,b){
    return Array.from({length:16},(_,n)=>{const i=n%4,j=n-i;return a[i]*b[j]+a[i+4]*b[j+1]+a[i+8]*b[j+2]+a[i+12]*b[j+3];});
  }
  function view(eye,at){
    const back=unit(sub(eye,at)),right=unit(cross([0,0,1],back)),up=cross(back,right);
    return [right[0],up[0],back[0],0,right[1],up[1],back[1],0,right[2],up[2],back[2],0,-dot(right,eye),-dot(up,eye),-dot(back,eye),1];
  }
  function perspective(fov,aspect,near,far){const f=1/Math.tan(fov/2);return [f/aspect,0,0,0,0,f,0,0,0,0,(near+far)/(near-far),-1,0,0,2*near*far/(near-far),0];}
  function ortho(h,n,f){return [1/h,0,0,0,0,1/h,0,0,0,0,-2/(f-n),0,0,0,-(f+n)/(f-n),1];}
  function project(m,p,w,h){
    const clip=i=>m[i]*p[0]+m[4+i]*p[1]+m[8+i]*p[2]+m[12+i],z=clip(3);
    return z<=0?null:[(1+clip(0)/z)*.5*w,(1-clip(1)/z)*.5*h];
  }
  function triangles(spec){
    const data=[],push=(p,n)=>data.push(...p,...n),quad=(a,b,c,d)=>{const normal=unit(cross(sub(b,a),sub(c,a)));for(const p of [a,b,c,a,c,d])push(p,normal);};
    if(spec.type==="box"){
      const d=spec.size.map(v=>v/2),v=[];
      for(const z of [-1,1])for(const y of [-1,1])for(const x of [-1,1])v.push([x*d[0],y*d[1],z*d[2]]);
      for(const s of [[0,2,3,1],[4,5,7,6],[0,1,5,4],[2,6,7,3],[0,4,6,2],[1,3,7,5]])quad(...s.map(i=>v[i]));
    }else if(spec.type==="sphere"){
      const point=(i,j)=>{const u=i*tau/32,v=(j/18-.5)*Math.PI;return [Math.cos(v)*Math.cos(u),Math.sin(v),Math.cos(v)*Math.sin(u)];};
      for(let i=0;i<32;i++)for(let j=0;j<18;j++)for(const n of [point(i,j),point(i,j+1),point(i+1,j+1),point(i,j),point(i+1,j+1),point(i+1,j)])push(mul(n,spec.radius),n);
    }else if(spec.type==="cylinder"){
      const point=(i,h)=>[spec.radius*Math.cos(i*tau/32),spec.radius*Math.sin(i*tau/32),h*spec.length/2];
      for(let i=0;i<32;i++){
        const a=point(i,-1),b=point(i+1,-1),c=point(i+1,1),d=point(i,1);quad(a,b,c,d);
        for(const [p,n] of [[a,-1],[[0,0,a[2]],-1],[b,-1],[d,1],[c,1],[[0,0,d[2]],1]])push(p,[0,0,n]);
      }
    }else throw Error("Unsupported SDF shape: "+spec.type);
    return data;
  }
  function program(gl,vs,fs){
    const compile=(type,src)=>{const s=gl.createShader(type);gl.shaderSource(s,src);gl.compileShader(s);
      if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));return s;};
    const p=gl.createProgram();gl.attachShader(p,compile(gl.VERTEX_SHADER,vs));gl.attachShader(p,compile(gl.FRAGMENT_SHADER,fs));gl.linkProgram(p);
    if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));return p;
  }
  const vertex=`#version 300 es
  precision highp float;
  layout(location=0)in vec3 p;layout(location=1)in vec3 n;
  uniform mat4 vp,lightVP;uniform vec4 q;uniform vec3 pos;out vec3 world;out vec3 normal;out vec3 localN;out vec4 shadow;
  vec3 rot(vec3 v){return v+2.0*cross(q.xyz,cross(q.xyz,v)+q.w*v);}
  void main(){world=pos+rot(p);normal=rot(n);localN=n;shadow=lightVP*vec4(world,1);gl_Position=vp*vec4(world,1);}`;
  // Both WebGL views shade the measured rolling envelope in the rotating wheel's local frame.
  const surface=`
  float scoutGroove(float phase,float halfWidth) {
    float d=abs(fract(phase+.5)-.5);
    float aa=clamp(fwidth(phase)*.65,.008,.40);
    return (1.-smoothstep(halfWidth-aa,halfWidth+aa,d))*(1.-smoothstep(.22,.62,aa));
  }
  vec3 scoutTire(vec3 direction) {
    vec3 s=normalize(direction);
    float angle=atan(s.z,s.x)/6.2831853, side=abs(s.y);
    float block=scoutGroove(angle*30.+abs(s.y)*4.,.100);
    float circum=scoutGroove(side*8.5,.065);
    vec3 rubber=mix(vec3(.168,.177,.177),vec3(.066,.077,.077),max(block*.84,circum*.58));
    float shoulder=smoothstep(.67,.78,side);
    vec3 sidewall=mix(vec3(.15,.16,.16),vec3(.29,.31,.30),scoutGroove(side*34.,.13)*.55);
    vec3 result=mix(rubber,sidewall,shoulder);
    float witness=(1.-smoothstep(.006,.014,abs(angle)))*smoothstep(.72,.79,side)*(1.-smoothstep(.89,.94,side));
    return mix(result,vec3(.89,.60,.22),witness);
  }
  vec3 scoutLit(vec3 base, vec3 n, vec3 v, vec3 light, float shadow, float roughness) {
    vec3 halfVector=normalize(v+light);
    float direct=max(dot(n,light),0.), sky=smoothstep(-.8,.65,n.z);
    vec3 ambient=mix(vec3(.43,.42,.40),vec3(.74,.78,.82),sky);
    vec3 diffuse=base*(ambient+vec3(.46,.44,.39)*direct*(1.-shadow))*(1.-.30*shadow);
    vec3 reflected=reflect(-v,n);
    float stripe=exp(-13.*abs(reflected.y+.38))*smoothstep(.06,.60,reflected.z);
    float spec=pow(max(0.,dot(n,halfVector)),mix(115.,11.,roughness));
    return diffuse+vec3(.78,.85,.89)*stripe*(1.-roughness)*.22
                  +vec3(.99,.94,.81)*spec*(1.-roughness)*.22*(1.-shadow);
  }`;
  window.scoutFactorySurface=surface;
  const fragment=`#version 300 es
  precision highp float;
  in vec3 world;in vec3 normal;in vec3 localN;in vec4 shadow;
  uniform vec3 color,eye,sun;uniform int material;uniform sampler2D depthTex;out vec4 outColor;
  vec2 grid(vec2 p){vec2 width=max(fwidth(p),vec2(.0001));return 1.-smoothstep(.15,1.0,abs(fract(p-.5)-.5)/width);}
  ${surface}
  void main(){
    vec3 N=normalize(normal),V=normalize(eye-world),L=normalize(sun);float direct=max(0.,dot(N,L));
    vec3 base=color;
    if(material==1 && N.z>.6){
      vec2 a=grid(world.xy/.025),b=grid(world.xy/.1);float fine=max(a.x,a.y),major=max(b.x,b.y);
      base=mix(vec3(.70,.72,.72),vec3(.48,.52,.53),fine*.30+major*.32);
    }else if(material==2){
      base=scoutTire(localN);
    }
    vec3 sc=shadow.xyz/shadow.w*.5+.5;float occ=0.;
    if(all(greaterThan(sc,vec3(0.)))&&all(lessThan(sc,vec3(1.)))){
      float bias=max(.00090,.0028*(1.-direct));vec2 pixel=1./vec2(textureSize(depthTex,0));
      for(int x=-1;x<=1;x++)for(int y=-1;y<=1;y++)occ+=sc.z-bias>texture(depthTex,sc.xy+vec2(x,y)*pixel*1.2).r?1.:0.;
      occ/=9.;
    }
    vec3 shaded=scoutLit(base,N,V,L,occ,material==2?.84:material==1?.60:.30);
    outColor=vec4(shaded,1);
  }`;
  const depthFragment=`#version 300 es
  precision highp float;out vec4 value;void main(){value=vec4(1.);}`;
  class Scene {
    constructor(canvas,label){
      this.canvas=canvas;this.label=label;this.shapes=[];this.poses={};this.pointers=new Map();
      const gl=canvas.getContext("webgl2",{antialias:true,alpha:false});if(!gl)throw Error("Enable WebGL 2 in this browser to display the live 3D view.");
      this.gl=gl;this.main=this.binding(program(gl,vertex,fragment));this.depth=this.binding(program(gl,vertex,depthFragment));
      this.sun=unit([-.52,-.70,1.35]);this.sunVP=product(ortho(.60,.05,2.6),view(add([.12,.03,.05],mul(this.sun,1.05)),[.12,.03,.05]));
      this.depthTexture=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,this.depthTexture);
      this.shadowPixels=Math.min(gl.getParameter(gl.MAX_TEXTURE_SIZE),canvas.clientWidth>720?2048:1024);
      gl.texImage2D(gl.TEXTURE_2D,0,gl.DEPTH_COMPONENT24,this.shadowPixels,this.shadowPixels,0,gl.DEPTH_COMPONENT,gl.UNSIGNED_INT,null);
      for(const key of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER])gl.texParameteri(gl.TEXTURE_2D,key,gl.NEAREST);
      for(const key of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,key,gl.CLAMP_TO_EDGE);
      this.fb=gl.createFramebuffer();gl.bindFramebuffer(gl.FRAMEBUFFER,this.fb);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,this.depthTexture,0);
      gl.drawBuffers([gl.NONE]);gl.readBuffer(gl.NONE);
      if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE)throw Error("WebGL could not allocate the shadow surface.");
      gl.bindFramebuffer(gl.FRAMEBUFFER,null);gl.enable(gl.DEPTH_TEST);
      this.reset();this.controls();new ResizeObserver(()=>this.request()).observe(canvas);
    }
    binding(program){const u={program};for(const k of ["vp","lightVP","q","pos","color","eye","sun","material","depthTex"])u[k]=this.gl.getUniformLocation(program,k);return u;}
    setModel(links){
      const gl=this.gl,packed=[];
      for(const link of links)for(const v of link.visuals){
        const first=packed.length/6,vertices=triangles(v);for(const n of vertices)packed.push(n);
        const role=link.name==="floor"||v.name==="slab"?1:v.name==="tire"?2:0;
        this.shapes.push({link:link.name,v,first,count:vertices.length/6,role});
        if(v.name==="loose")this.sampleLink=link.name;
      }
      this.buffer=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,this.buffer);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(packed),gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0);gl.enableVertexAttribArray(1);gl.vertexAttribPointer(0,3,gl.FLOAT,false,24,0);gl.vertexAttribPointer(1,3,gl.FLOAT,false,24,12);
      this.request();
    }
    update(state){this.current=state;this.poses=state.poses;this.request();}
    sampleClearance(poses){
      const bound=(link,name,bottom)=>{
        const shape=this.shapes.find(s=>s.link===link&&s.v.name===name);
        if(!poses[link]||shape?.v.type!=="box")return null;
        const p=compose(poses[link],shape.v.pose),q=p.slice(3);
        const half=shape.v.size.reduce((z,d,i)=>z+Math.abs(rotate(q,[0,1,2].map(j=>Number(i===j)))[2])*d/2,0);
        return p[2]+(bottom?-half:half);
      };
      const low=bound("specimen","loose",true),top=bound("source","support",false);
      return low===null||top===null?null:low-top;
    }
    reset(){this.yaw=-.48;this.tilt=.57;this.zoom=1;this.request();}
    magnify(factor){this.zoom=clamp(this.zoom*factor,.6,3.4);this.request();}
    controls(){
      const c=this.canvas,positions=this.pointers;
      c.addEventListener("pointerdown",e=>{if(e.button!==0)return;c.setPointerCapture(e.pointerId);positions.set(e.pointerId,[e.clientX,e.clientY]);});
      c.addEventListener("pointermove",e=>{const old=positions.get(e.pointerId);if(!old)return;const current=[e.clientX,e.clientY];
        if(positions.size===1){this.yaw-=(current[0]-old[0])*.008;this.tilt=clamp(this.tilt+(current[1]-old[1])*.006,.12,1.48);}
        else {const other=[...positions.entries()].find(([id])=>id!==e.pointerId)[1],a=Math.hypot(...sub(old,other)),b=Math.hypot(...sub(current,other));if(a>8&&b>8)this.magnify(b/a);}
        positions.set(e.pointerId,current);this.request();});
      for(const evt of ["pointerup","pointercancel","lostpointercapture"])c.addEventListener(evt,e=>positions.delete(e.pointerId));
      c.addEventListener("wheel",e=>{e.preventDefault();this.magnify(Math.exp(-clamp(e.deltaY,-200,200)*.0012));},{passive:false});
      c.addEventListener("keydown",e=>{switch(e.key){case "ArrowLeft":this.yaw-=.16;break;case "ArrowRight":this.yaw+=.16;break;
        case "ArrowUp":this.tilt=clamp(this.tilt+.10,.12,1.48);break;case "ArrowDown":this.tilt=clamp(this.tilt-.10,.12,1.48);break;
        case "+":case "=":this.magnify(1.18);break;case "-":this.magnify(1/1.18);break;case "Home":this.reset();break;default:return;}
        e.preventDefault();this.request();});
    }
    request(){if(this.queued)return;this.queued=true;requestAnimationFrame(()=>{this.queued=false;this.draw();});}
    draw(){
      const gl=this.gl,c=this.canvas,w=c.clientWidth,h=c.clientHeight;if(!w||!h)return;
      const dpr=Math.min(window.devicePixelRatio||1,2);
      if(c.width!==Math.round(w*dpr)||c.height!==Math.round(h*dpr)){c.width=Math.round(w*dpr);c.height=Math.round(h*dpr);}
      const aspect=w/h,center=[.102,.028,.070],d=.56*Math.max(1,1.30/aspect)/this.zoom;
      const eye=add(center,mul([Math.cos(this.yaw)*Math.cos(this.tilt),Math.sin(this.yaw)*Math.cos(this.tilt),Math.sin(this.tilt)],d));
      const vp=product(perspective(.68,aspect,.003,10),view(eye,center));
      const shapes=this.shapes.filter(s=>this.poses[s.link]).map(s=>[s,compose(this.poses[s.link],s.v.pose)]);
      const pass=(u,matrix,shadow)=>{
        gl.useProgram(u.program);gl.uniformMatrix4fv(u.vp,false,matrix);gl.uniformMatrix4fv(u.lightVP,false,this.sunVP);
        if(!shadow){gl.uniform3fv(u.eye,eye);gl.uniform3fv(u.sun,this.sun);gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,this.depthTexture);gl.uniform1i(u.depthTex,0);}
        for(const [s,p] of shapes){
          if(shadow&&s.role===1)continue;
          gl.uniform4fv(u.q,p.slice(3));gl.uniform3fv(u.pos,p.slice(0,3));
          if(!shadow){gl.uniform3fv(u.color,s.v.color.slice(0,3));gl.uniform1i(u.material,s.role);}
          gl.drawArrays(gl.TRIANGLES,s.first,s.count);
        }
      };
      gl.bindFramebuffer(gl.FRAMEBUFFER,this.fb);gl.viewport(0,0,this.shadowPixels,this.shadowPixels);gl.clear(gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.POLYGON_OFFSET_FILL);gl.polygonOffset(2,4);pass(this.depth,this.sunVP,true);gl.disable(gl.POLYGON_OFFSET_FILL);
      gl.bindFramebuffer(gl.FRAMEBUFFER,null);gl.viewport(0,0,c.width,c.height);gl.clearColor(.78,.81,.76,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);pass(this.main,vp,false);
      if(this.current){
        const centers=Object.fromEntries(Object.entries(this.poses).filter(([k])=>["left","right","specimen","body","source","receiver"].includes(k))
          .map(([k,p])=>[k,project(vp,p.slice(0,3),w,h)]));
        this.rendered={...this.current,renderer:"WebGL 2",mesh_count:shapes.length,triangle_count:shapes.reduce((n,[shape])=>n+shape.count/3,0),
          camera:{yaw_rad:this.yaw,elevation_rad:this.tilt,zoom:this.zoom,eye,target:center},projected_centers_px:centers};
      }
      const sample=this.poses[this.sampleLink];this.label.style.visibility="hidden";
      if(sample){const xy=project(vp,add(sample.slice(0,3),[0,0,.016]),w,h);
        if(xy && xy[0]>0 && xy[0]<w-76 && xy[1]>34 && xy[1]<h-40){this.label.style.left=xy[0]+"px";this.label.style.top=xy[1]+"px";this.label.style.visibility="visible";}}
    }
  }
  window.ScoutLiveScene=Scene;
})();
