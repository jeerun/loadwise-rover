// Batched metric SDF meshes and a local type atlas. Z is up, +X runs out from the carrier.
(() => {
 "use strict";
 const add=(a,b)=>a.map((v,i)=>v+b[i]),sub=(a,b)=>a.map((v,i)=>v-b[i]),mul=(a,n)=>a.map(v=>v*n);
 const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],unit=a=>mul(a,1/(Math.hypot(...a)||1)),clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
 function rot(q,p){const t=mul(cross(q,p),2);return add(p,add(mul(t,q[3]),cross(q,t)));}
 const I=[0,0,0,0,0,0,1];
 const point=(pose,offset)=>add(pose.slice(0,3),rot(pose.slice(3),offset));
 const unitAxes=[[1,0,0],[0,1,0],[0,0,1]], staticPose=I;
 function cameraBox(id,center,axes,half){
  const span=unitAxes.map((_,i)=>half.reduce((s,h,k)=>s+Math.abs(axes[k][i])*h,0));
  return {id,center,axes,half,min:sub(center,span),max:add(center,span)};
 }
 function cameraProxy(id,b){return cameraBox(id,mul(add(b.min,b.max),.5),unitAxes,mul(sub(b.max,b.min),.5));}
 function cameraWorldBox(b,p){
  if(p===staticPose)return b;
  return cameraBox(b.id,point(p,b.center),b.axes.map(v=>rot(p.slice(3),v)),b.half);
 }
 // Project a segment onto the three local box axes. Padding includes the complete near plane.
 function firstHit(origin,delta,boxes,padding){
  let fraction=1,obstacle=null;
  for(const b of boxes){let near=0,far=fraction;
   for(let k=0;k<3;k++){const a=b.axes[k],h=b.half[k]+padding;
    const p=(origin[0]-b.center[0])*a[0]+(origin[1]-b.center[1])*a[1]+(origin[2]-b.center[2])*a[2];
    const d=delta[0]*a[0]+delta[1]*a[1]+delta[2]*a[2];
    if(Math.abs(d)<1e-9){if(Math.abs(p)>h){far=-1;break;}continue;}
    const a0=(-h-p)/d,a1=(h-p)/d;near=Math.max(near,Math.min(a0,a1));far=Math.min(far,Math.max(a0,a1));if(near>far)break;
   }
   if(near<=far&&near<=fraction){fraction=near;obstacle=b.id;}
  }return {fraction,obstacle};
 }
 class FactoryCamera{
  constructor(links){
   const armed=links.some(l=>l.name==="pad_l");this.links=[];
   for(const link of links){
    if(["body","left","right","trim","specimen","left_mount","right_mount","left_lever","right_lever"].includes(link.name)||/^(carriage|forearm|pad)_/.test(link.name))continue;
    const boxes=link.visuals.map(v=>{
     const half=v.type==="box"?mul(v.size,.5):[v.radius,v.radius,v.type==="sphere"?v.radius:v.length/2],q=v.pose.slice(3);
     return cameraBox(link.name+"/"+v.name,v.pose.slice(0,3),unitAxes.map(a=>rot(q,a)),half);
    });for(const b of scoutFactoryArt.cameraTrim?.(link.name,link.visuals,armed)??[])boxes.push(cameraProxy(link.name+"/"+b.name,b));
    this.links.push({name:link.name,boxes});
   }
   this.props=(scoutFactoryArt.cameraProps?.()??[]).map(b=>cameraProxy("factory/"+b.name,b));
  }
  nearby(poses,focus,range){
   const selected=[],within=b=>b.min.every((v,i)=>v<=focus[i]+range&&b.max[i]>=focus[i]-range);
   for(const b of this.props)if(within(b))selected.push(b);
   for(const group of this.links){
    const p=poses[group.name];if(!p)continue;
    if(!group.prev||p.some((v,i)=>v!==group.prev[i])){group.prev=[...p];group.world=group.boxes.map(b=>cameraWorldBox(b,p));}
    for(const b of group.world)if(within(b)) selected.push(b);
   }return selected;
  }
  resolve(mode,poses,eye,target,aspect){
   const onboard=mode==="onboard",focus=onboard?point(poses.body,[0,0,.050]):target;
   const radius=.004*Math.hypot(1,Math.tan((onboard?.99:.88)/2)*Math.hypot(1,aspect))+.004;
   const distance=Math.hypot(...sub(eye,focus)),boxes=this.nearby(poses,focus,distance+.30);
   let pivot=focus;
   if(firstHit(pivot,[0,0,0],boxes,radius).obstacle){
    // A returned solver pose may itself touch a cabinet. Move only the camera's aim.
    const alternatives=[[0,0,.044],[0,0,.069],[0,0,.025],[0,.025,.045],[0,-.025,.045],[-.026,0,.045],[.026,0,.045]].map(v=>point(poses.body,v));
    const clear=alternatives.find(p=>!firstHit(p,[0,0,0],boxes,radius).obstacle);
    if(clear)pivot=clear;
    else{
     const overhead=boxes.filter(b=>pivot[0]>=b.min[0]-radius&&pivot[0]<=b.max[0]+radius&&pivot[1]>=b.min[1]-radius&&pivot[1]<=b.max[1]+radius);
     pivot=[pivot[0],pivot[1],Math.max(pivot[2],...overhead.map(b=>b.max[2]))+radius+.005];
    }
   }
   const wish=sub(eye,pivot),raw=firstHit(pivot,wish,boxes,radius);
   const cap=(dir,hit)=>mul(dir,Math.max(0,hit.fraction-(hit.obstacle ? .0015 : 0)/(Math.hypot(...dir)||1)));
   let delta=cap(wish,raw),adjustment=raw.obstacle?"shortened":"clear";
   if(!onboard){
    const pts=[point(poses.body,[0,0,.045]),poses.left,poses.right,poses.pad_l,poses.pad_r].filter(Boolean).map(p=>p.slice(0,3));
    const witness=(offset)=>{const e=add(pivot,offset);return pts.reduce((n,p)=>n+Number(firstHit(e,sub(p,e),boxes,.001).obstacle!==null),0);};
    const maxLength=Math.hypot(...wish),hidden=witness(delta);
    if(raw.obstacle||hidden){
     const horizontal=unit([wish[0],wish[1],0]),side=[-horizontal[1],horizontal[0],0];
     const candidates=[delta];for(const [angle,z] of [[0,.78],[0,1.3],[.65,.85],[-.65,.85],[1.15,.65],[-1.15,.65],[Math.PI,.48],[0,3.8]]){
      const d=mul(unit(add(add(mul(horizontal,Math.cos(angle)),mul(side,Math.sin(angle))),[0,0,z])),maxLength);
      candidates.push(cap(d,firstHit(pivot,d,boxes,radius)));
     }
     let score=-Infinity;
     for(const candidate of candidates){const len=Math.hypot(...candidate);if(len<.025)continue;
      const similarity=dot(unit(candidate),unit(wish)),visibility=witness(candidate);
      const value=(len/maxLength)*1.8+similarity*(mode==="orbit"?2.4:1.05)-.78*visibility;
      if(value>score){score=value;delta=candidate;}
     }
     if(delta!==candidates[0])adjustment="alternate";
    }
   }
   const actual=add(pivot,delta),lookAt=onboard?add(actual,sub(target,eye)):pivot;
   return {eye:actual,target:lookAt,guard:{radius_m:radius,pivot,desired_eye:eye,desired_target:target,obstacle:raw.obstacle,adjustment,
    near_sweep_clear:!firstHit(pivot,sub(actual,pivot),boxes,radius).obstacle,protected_boom_m:Math.hypot(...delta),proxy_count:boxes.length}};
  }
  track(result,mode,poses,state){
   // Keep the previous usable angle during continuous playback. A seek or manual camera
   // change gets a fresh solution. Both the sight boom and temporal eye segment must clear.
   const {guard:g}=result,last=this.previous,dt=state.time_s-(last?.time_s??-Infinity);
   const remember=()=>{this.previous={run:state.run_id,mode,time_s:state.time_s,eye:result.eye,pivot:g.pivot,wish:g.desired_eye,result};return result;};
   if(!last||last.mode!==mode||last.run!==state.run_id||mode==="onboard"||dt<0||dt>.22)return remember();
   if(dt===0)return last.result.guard.radius_m===g.radius_m&&last.wish.every((v,i)=>v===g.desired_eye[i])?last.result:remember();
   const reach=Math.hypot(...sub(result.eye,g.pivot)),oldReach=Math.hypot(...sub(last.eye,g.pivot));
   const boxes=this.nearby(poses,g.pivot,Math.max(reach,oldReach)+.08),alpha=1-Math.exp(-dt/.10);
   const follow=add(last.eye,sub(g.pivot,last.pivot)),candidate=add(follow,mul(sub(result.eye,follow),alpha));
   const clear=(a,b)=>!firstHit(a,sub(b,a),boxes,g.radius_m).obstacle;
   if(clear(g.pivot,candidate)&&clear(last.eye,candidate)){
    result.eye=candidate;g.protected_boom_m=Math.hypot(...sub(candidate,g.pivot));g.tracked=true;
   }
   return remember();
  }
 }
 window.ScoutFactoryCamera=FactoryCamera;
 // A side elevation projects world X and Z directly. Scale and datum stay fixed for
 // each recorded window. Only the actual Gazebo link shapes move against the ruler.
 class GroundBalanceView {
  constructor(canvas){this.canvas=canvas;this.ctx=canvas.getContext("2d");}
  setScene(scene){
   this.windows=scene.balance_windows??[];
   const names=["source","receiver","right","body","left","left_mount","right_mount","carriage_l","carriage_r","forearm_l","forearm_r","pad_l","pad_r","specimen","left_lever","right_lever"];
   this.shapes=names.flatMap(name=>(scene.links.find(l=>l.name===name)?.visuals??[]).map(v=>({name,v})));
  }
  draw(s){
   const win=this.windows.find(w=>s.time_s>=w.start_s&&s.time_s<w.end_s);
   if(!win)return null;
   const c=this.canvas,k=this.ctx,w=c.clientWidth,h=c.clientHeight;if(!w||!h)return null;
   const dpr=Math.min(devicePixelRatio||1,2);
   if(c.width!==Math.round(w*dpr)||c.height!==Math.round(h*dpr)){c.width=Math.round(w*dpr);c.height=Math.round(h*dpr);}
   k.setTransform(dpr,0,0,dpr,0,0);k.clearRect(0,0,w,h);
   const scale=Math.min((w-14)/(win.max_x_m-win.min_x_m+.235),(h-15)/.183);
   const mid=(win.max_x_m+win.min_x_m)*.5+.018,ground=h-13;
   const X=x=>w/2+(x-mid)*scale,Z=z=>ground-z*scale;
   const leftEdge=mid-w/2/scale,rightEdge=mid+w/2/scale;
   // Grid divisions are 10 mm. Every fifth division is labelled relative to this window's datum.
   k.fillStyle="#e4e8dd";k.fillRect(0,ground,w,h-ground);
   k.lineWidth=.75;k.strokeStyle="#76887e";k.beginPath();k.moveTo(0,ground);k.lineTo(w,ground);k.stroke();
   k.textAlign="center";k.font=Math.max(7,Math.min(9,w/23))+"px Consolas,monospace";
   const tickStride=scale*.05<23?10:5;
   for(let n=Math.ceil((leftEdge-win.origin_m)*100);n<=(rightEdge-win.origin_m)*100;n++){
    const x=X(win.origin_m+n*.01),major=n%tickStride===0;
    k.strokeStyle=major?"#86968c":"#abb7ac";k.beginPath();k.moveTo(x,ground-(major?4:1));k.lineTo(x,ground+(major?4:2));k.stroke();
    if(major&&x>10&&x<w-10){k.fillStyle="#57665c";k.fillText(String(n*10),x,h-1);}
   }
   const origin=X(win.origin_m);k.setLineDash([3,2]);k.strokeStyle="#956533";k.lineWidth=1.15;
   k.beginPath();k.moveTo(origin,2);k.lineTo(origin,ground+2);k.stroke();k.setLineDash([]);
   const tones={body:"#d6a349",left:"#34473f",right:"#34473f",specimen:"#db743e",left_lever:"#b87e28",right_lever:"#b87e28",source:"#a2afa6",receiver:"#a2afa6"};
   function polygon(points){
    // Convex outline of the eight transformed cuboid corners in the side plane.
    points.sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
    const half=vs=>{const p=[];for(const v of vs){
     while(p.length>1){const a=p.at(-2),b=p.at(-1);if((b[0]-a[0])*(v[1]-a[1])-(b[1]-a[1])*(v[0]-a[0])>0)break;p.pop();}
     p.push(v);}return p.slice(0,-1);};
    const hull=half(points).concat(half([...points].reverse()));if(!hull.length)return;
    k.beginPath();k.moveTo(...hull[0]);for(const p of hull.slice(1))k.lineTo(...p);k.closePath();k.fill();k.stroke();
   }
   for(const {name,v} of this.shapes){
    const p=s.poses[name];if(!p)continue;const xyz=local=>point(p,point(v.pose,local));
    const fixture=name==="source"||name==="receiver";
    k.fillStyle=tones[name]??"#52786f";k.strokeStyle=fixture?"#8c9a90":"#354a40";k.lineWidth=fixture?.5:.75;
    if(v.type==="box"){const pts=[];
     for(const a of [-.5,.5])for(const b of [-.5,.5])for(const d of [-.5,.5]){
      const q=xyz([v.size[0]*a,v.size[1]*b,v.size[2]*d]);pts.push([X(q[0]),Z(q[2])]);}
     polygon(pts);
     if(name==="body"&&v.name==="shell"){
      // Mark its actual top edge so a near-square chassis has a clear orientation in profile.
      const a=xyz([-v.size[0]*.5,0,v.size[2]*.5]),b=xyz([v.size[0]*.5,0,v.size[2]*.5]);
      k.strokeStyle="#33594b";k.lineWidth=2.4;k.beginPath();k.moveTo(X(a[0]),Z(a[2]));k.lineTo(X(b[0]),Z(b[2]));k.stroke();
     }
    }else if(v.type==="sphere"){
     const q=xyz([0,0,0]);k.beginPath();k.arc(X(q[0]),Z(q[2]),v.radius*scale,0,Math.PI*2);k.fill();k.stroke();
     if(name==="left"){const spoke=xyz([v.radius*.82,0,0]);k.strokeStyle="#e2dec2";k.lineWidth=1.4;
      k.beginPath();k.moveTo(X(q[0]),Z(q[2]));k.lineTo(X(spoke[0]),Z(spoke[2]));k.stroke();}
    }
   }
   const axle=(s.poses.left[0]+s.poses.right[0])*.5,axlePx=X(axle),axleZ=(s.poses.left[2]+s.poses.right[2])*.5;
   if(Math.abs(origin-axlePx)>2){k.strokeStyle="#b48236";k.lineWidth=1.8;k.beginPath();k.moveTo(origin,ground+2);k.lineTo(axlePx,ground+2);k.stroke();}
   k.fillStyle="#fff6d5";k.beginPath();k.arc(axlePx,Z(axleZ),1.75,0,Math.PI*2);k.fill();
   const driveOff=["fall","deploy"].includes(s.phase);
   const motion=driveOff?"Drive off":s.axle_vx_mps>.005?"Forward":s.axle_vx_mps<-.005?"Back":"Holding";
   return {window:win.id,origin_m:win.origin_m,origin_time_s:win.start_s,axle_x_m:axle,delta_mm:(axle-win.origin_m)*1000,
    origin_px:origin,axle_px:axlePx,px_per_m:scale,body_pitch_deg:s.pitch_deg,time_s:s.time_s,motion};
  }
 }
 window.ScoutGroundBalanceView=GroundBalanceView;
 function slideDiagram(poses,eye,project,environment){
  // Only these six prismatic axes are drawn. Ends come from the measured parent/child
  // frames; slide joint origins are the neutral transforms in the archived factory SDF.
  const body=poses.body,axes=unitAxes.map(v=>rot(body.slice(3),v));
  const shell=cameraBox("chassis",point(body,[0,0,.037]),axes,[.038,.064,.033]);
  const obstacles=[...environment,shell],paths=[];
  function axis(a,b){
   const delta=sub(b,a);if(Math.hypot(...delta)<.0015)return;
   const count=Math.max(4,Math.ceil(Math.hypot(...delta)/.002));let connected=false;
   for(let i=0;i<=count;i++){const xyz=add(a,mul(delta,i/count)),v=sub(xyz,eye),xy=project(xyz);
    // The last 0.5 mm is the marker surface. Cabinets, stands and the shell occlude the guide.
    if(!xy||firstHit(eye,mul(v,Math.max(0,1-.0005/Math.hypot(...v))),obstacles,0).obstacle){connected=false;continue;}
    paths.push((connected?"L":"M")+xy[0].toFixed(2)+" "+xy[1].toFixed(2));connected=true;
   }
  }
  for(const [s,side] of [["l",1],["r",-1]]){
   const carriage=poses["carriage_"+s],forearm=poses["forearm_"+s],pad=poses["pad_"+s];
   axis(point(body,[.025,side*.035,.037]),carriage.slice(0,3));
   axis(carriage.slice(0,3),forearm.slice(0,3));
   axis(point(forearm,[.020,0,0]),pad.slice(0,3));
  }
  return paths.join(" ");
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
  machinedBox(size,color,material){
   // A rounded enclosure contained entirely inside the source SDF box, in its own link frame.
   const half=size.map(d=>d/2),r=Math.min(.0015,Math.min(...half)*.24),rgb=rgba(color);
   const stops=half.map(h=>[-h,r-h,h-r,h]);
   const vertex=(p)=>{
    const inner=p.map((x,k)=>clamp(x,r-half[k],half[k]-r)),normal=unit(sub(p,inner));
    this.vertex(add(inner,mul(normal,r)),normal,rgb,material,[0,0]);
   };
   for(let axis=0;axis<3;axis++)for(const sign of [-1,1]){
    const a=(axis+1)%3,b=(axis+2)%3;
    for(let i=0;i<3;i++)for(let j=0;j<3;j++){
     const corner=(u,v)=>{const p=[0,0,0];p[axis]=sign*half[axis];p[a]=stops[a][u];p[b]=stops[b][v];return p;};
     const points=[corner(i,j),corner(i+1,j),corner(i+1,j+1),corner(i,j+1)];
     for(const k of sign>0?[0,1,2,0,2,3]:[0,2,1,0,3,2])vertex(points[k]);
    }
   }
  }
  housing=(center,size,color,material=5)=>{
   const original=this.pose;
   this.pose=[...add(original.slice(0,3),rot(original.slice(3),center)),...original.slice(3)];
   this.machinedBox(size,color,material);
   this.pose=original;
  };
  beam=(a,b,width,color)=>{const v=unit(sub(b,a)),side=unit(cross(v,Math.abs(v[2])>.9?[0,1,0]:[0,0,1])),up=cross(v,side),points=p=>[[-1,-1],[1,-1],[1,1],[-1,1]].map(([i,j])=>add(p,add(mul(side,i*width/2),mul(up,j*width/2))));const l=points(a),r=points(b);for(let i=0;i<4;i++){const j=(i+1)%4;this.quad(l[i],l[j],r[j],r[i],color);}this.quad(...r,color);this.quad(...l.reverse(),color);};
  cyl=(c,r,len,axis,color)=>{const n=20,along=d=>axis==="z"?[0,0,d]:axis==="x"?[d,0,0]:[0,d,0],pt=(i,d)=>{const a=2*Math.PI*i/n,u=Math.cos(a)*r,v=Math.sin(a)*r;return add(c,axis==="z"?[u,v,d]:axis==="x"?[d,u,v]:[u,d,-v]);};
   for(let i=0;i<n;i++){const a=pt(i,-len/2),b=pt(i+1,-len/2),d=pt(i,len/2),e=pt(i+1,len/2);this.quad(a,b,e,d,color);
    const cap=add(c,along(len/2)),back=sub(mul(c,2),cap);this.quad(d,e,cap,cap,color);this.quad(b,a,back,back,color);}};
  sphere(r,color,mat){const N=48,M=24,v=(i,j)=>{const lon=2*Math.PI*i/N,lat=Math.PI*(j/M-.5);return [Math.cos(lon)*Math.cos(lat),Math.sin(lat),Math.sin(lon)*Math.cos(lat)];};
   for(let j=0;j<M;j++)for(let i=0;i<N;i++)for(const n of [v(i,j),v(i,j+1),v(i+1,j+1),v(i,j),v(i+1,j+1),v(i+1,j)])this.vertex(mul(n,r),n,color,mat,[0,0]);}
  sign=(c,r,u,id)=>{const xy=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([x,y])=>add(c,add(mul(r,x),mul(u,y))));const a=id%4/4,b=Math.floor(id/4)/4;
   this.quad(...xy,"#ffffff",4,[[a+.002,b+.248],[a+.248,b+.248],[a+.248,b+.002],[a+.002,b+.002]]);};
 }
 const vshader=`#version 300 es
 precision highp float;layout(location=0)in vec3 p;layout(location=1)in vec3 n;layout(location=2)in vec3 col;layout(location=3)in float tag;layout(location=4)in vec2 st;
 uniform mat4 vp,lightVP;uniform vec3 pos;uniform vec4 q;out vec3 world,N,C,localN,localP;out vec2 uv;flat out int mat;out vec4 sh;
 vec3 rot(vec3 v){return v+2.0*cross(q.xyz,cross(q.xyz,v)+q.w*v);}void main(){world=pos+rot(p);N=rot(n);C=col;localN=n;localP=p;uv=st;mat=int(tag+.5);sh=lightVP*vec4(world,1);gl_Position=vp*vec4(world,1);}`;
 const fshader=`#version 300 es
 precision highp float;in vec3 world,N,C,localN,localP;in vec2 uv;flat in int mat;in vec4 sh;out vec4 outColor;uniform vec3 eye,sun;uniform sampler2D depthTex,labels;
 ${window.scoutFactorySurface}
 float hash(vec2 p){return fract(sin(dot(p,vec2(12.9898,78.233)))*43758.5453);}
 float grain(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);}
 void main(){vec3 n=normalize(N),V=normalize(eye-world),base=C;float rough=.50;
 if(mat==1 && n.z>.7){
   float coarse=grain(world.xy*2.4),middle=grain(world.xy*20.);
   float fade=1.-smoothstep(.04,.32,length(fwidth(world.xy)*160.));
   float aggregate=(grain(world.xy*160.)-.5)*fade;
   vec2 seams=abs(fract(world.xy/1.25+.5)-.5)*1.25;
   float width=max(.0015,length(fwidth(world.xy)));
   float joint=1.-smoothstep(.0008,.0008+width,min(seams.x,seams.y));
   base=vec3(.49,.505,.515)+vec3((coarse-.5)*.072+(middle-.5)*.046+aggregate*.055);
   base*=1.-joint*.22;rough=.64;
 }
 if(mat==2){base=scoutTire(localN);rough=.87;}
 if(mat==5){float brush=.035*scoutGroove((localP.x+localP.z)*1120.,.13);base*=1.-brush;rough=.23;}
 if(mat==6){base*=.83+.17*scoutGroove((localP.x+localP.z)*610.,.25);rough=.78;}
 if(mat==4)base=texture(labels,uv).rgb;
 vec3 sc=sh.xyz/sh.w*.5+.5;float lit=max(0.,dot(n,sun)),occ=0.;
 if(all(greaterThan(sc,vec3(0.)))&&all(lessThan(sc,vec3(1.)))){
   float bias=.00013+.00055*(1.-lit);vec2 texel=1./vec2(textureSize(depthTex,0));
   for(int x=-1;x<=1;x++)for(int y=-1;y<=1;y++)occ+=sc.z-bias>texture(depthTex,sc.xy+vec2(x,y)*texel*1.15).r?1.:0.;
   occ/=9.;
 }
 vec3 l=scoutLit(base,n,V,sun,occ,rough);
 if(mat==3)l=mix(l,base,0.85)+vec3(.03);
 float haze=smoothstep(4.,16.,length(world-eye))*.14;outColor=vec4(mix(l,vec3(.72,.77,.80),haze),1);}`;
 function compile(gl,vs,fs){const sh=(type,src)=>{const h=gl.createShader(type);gl.shaderSource(h,src);gl.compileShader(h);if(!gl.getShaderParameter(h,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(h));return h;};const p=gl.createProgram();gl.attachShader(p,sh(gl.VERTEX_SHADER,vs));gl.attachShader(p,sh(gl.FRAGMENT_SHADER,fs));gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));return p;}
 class FloorScene extends ScoutLiveScene{
  constructor(canvas){super(canvas,document.createElement("span"));const gl=this.gl;this.main=this.binding(compile(gl,vshader,fshader));this.main.labels=gl.getUniformLocation(this.main.program,"labels");this.atlas=atlas(gl);this.sun=unit([-.57,-.81,1.2]);this.artReady=true;
   canvas.addEventListener("pointerdown",()=>this.setCamera("orbit"));this.request();}
  setCamera(name){this.mode=name;if(name==="chase"){this.yaw=-2.90;this.tilt=.33;this.zoom=1;}if(name==="orbit"){this.yaw=-2.54;this.tilt=.47;this.zoom=1;}if(name==="hands"){this.yaw=-1.04;this.tilt=.52;this.zoom=1;}this.onCamera?.(name);this.request();}
  reset(){this.setCamera("chase");}
  setModel(links){const gl=this.gl,data=[],m=new Batch(data);this.batches=[];
   this.cameraSolids=new FactoryCamera(links);
   const armed=links.some(l=>l.name==="carriage_l");
   for(const link of links){const first=data.length/12;for(const v of link.visuals){if(link.name==="body"&&v.name==="shell")continue;m.pose=v.pose;const mat=link.name==="floor"?1:v.name==="tire"?2:0;
    const mechanism=/^(carriage_|forearm_|pad_|left_lever|right_lever|left_mount|right_mount)/.test(link.name);
    if(v.type==="box"&&mechanism){
     const grip=link.name.startsWith("pad_")&&v.name==="face";
     const rail=v.name==="rail"||v.name.includes("rod")||v.name.includes("guide");
     const finish=grip?"#32515a":rail?"#a4adb0":link.name.includes("lever")?"#ba883b":"#596b72";
     m.machinedBox(v.size,finish,grip?6:5);
    }else if(v.type==="box"&&(link.name==="source"||link.name==="receiver")){
     const skin={support:"#b9c3bc",bracket:"#596d70",post:"#46565a",stand_off:"#889899"};
     m.box([0,0,0],v.size,skin[v.name]||v.color,5);
    }else if(v.type==="box")m.box([0,0,0],v.size,v.color,mat);
    else if(v.type==="sphere")m.sphere(v.radius,v.color.slice(0,3),mat);
    else if(v.type==="cylinder")m.cyl([0,0,0],v.radius,v.length,"z",v.color);}
    m.pose=I;scoutFactoryArt.dress(m,link.name,link.visuals,armed);this.batches.push({name:link.name,first,count:data.length/12-first});}
   const first=data.length/12;scoutFactoryArt.warehouse(m);this.batches.push({name:"set",first,count:data.length/12-first});
   if(this.buffer)gl.deleteBuffer(this.buffer);this.buffer=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,this.buffer);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(data),gl.STATIC_DRAW);
   this.bindVertices(this.buffer);
   this.request();}
  bindVertices(buffer){const gl=this.gl;gl.bindBuffer(gl.ARRAY_BUFFER,buffer);for(const [i,count,offset] of [[0,3,0],[1,3,12],[2,3,24],[3,1,36],[4,2,40]]){gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,count,gl.FLOAT,false,48,offset);}}
  cameraRequest(aspect){
   const body=this.poses.body,p=body.slice(0,3),q=body.slice(3),heading=rot(q,[1,0,0]);
   const yaw=Math.atan2(heading[1],heading[0]),fwd=[Math.cos(yaw),Math.sin(yaw),0],side=[-fwd[1],fwd[0],0];
   let eye,target;const x=p[0],mobile=aspect<1.18;
   if(this.mode==="mechanism"&&this.poses.left_lever&&this.poses.right_lever){
    // Fixed world bearing keeps the fall visible while the body pitches through 90 degrees.
    const center=point(body,[.008,0,.040]),pair=mul(add(this.poses.pad_l.slice(0,3),this.poses.pad_r.slice(0,3)),.5);
    target=add(mul(center,.69),mul(pair,.31));target[2]=Math.max(.055,target[2]);
    const d=(mobile?.39:.33)/this.zoom;eye=add(target,[d*.88,-Math.min(.095,d*.40),d*.57]);
   }else if(this.mode==="hands"&&this.poses.pad_l&&this.poses.pad_r){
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
   return {eye,target};}
  draw(){if(!this.artReady||!this.current||!this.batches)return;const gl=this.gl,c=this.canvas,w=c.clientWidth,h=c.clientHeight;if(!w||!h)return;
   const dpr=Math.min(2,devicePixelRatio||1);if(c.width!==Math.round(w*dpr)||c.height!==Math.round(h*dpr)){c.width=Math.round(w*dpr);c.height=Math.round(h*dpr);}
   const body=this.poses.body;if(!body)return;const p=body.slice(0,3),heading=rot(body.slice(3),[1,0,0]),yaw=Math.atan2(heading[1],heading[0]);
   const x=p[0],requested=this.cameraRequest(w/h);
   const solvedCamera=this.cameraSolids.resolve(this.mode,this.poses,requested.eye,requested.target,w/h);
   const protectedCamera=this.cameraSolids.track(solvedCamera,this.mode,this.poses,this.current);
   const {eye,target}=protectedCamera;
   const znear=.004,zfar=26,aspect=w/h,lens=1/Math.tan((this.mode==="onboard"?.99:.88)/2),pers=[lens/aspect,0,0,0,0,lens,0,0,0,0,(znear+zfar)/(znear-zfar),-1,0,0,2*znear*zfar/(znear-zfar),0];
   const vp=matrix(pers,look(eye,target)),litOrigin=[x+.15,0,.08];
   const shadowSpan=this.mode==="hands"||this.mode==="mechanism"?.42:this.mode==="onboard"?1.25:.77;
   const light=matrix([1/shadowSpan,0,0,0,0,1/shadowSpan,0,0,0,0,-2/6,0,0,0,-1.01,1],look(add(litOrigin,mul(this.sun,2.15)),litOrigin));
   const batches=this.batches.filter(b=>b.count&&(b.name==="set"||this.poses[b.name]));
   const pass=(u,m,depth)=>{gl.useProgram(u.program);gl.uniformMatrix4fv(u.vp,false,m);gl.uniformMatrix4fv(u.lightVP,false,light);
    if(!depth){gl.uniform3fv(u.eye,eye);gl.uniform3fv(u.sun,this.sun);gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,this.depthTexture);gl.uniform1i(u.depthTex,0);gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,this.atlas);gl.uniform1i(u.labels,1);}
    this.bindVertices(this.buffer);for(const b of batches){if(depth&&b.name==="floor")continue;const pose=b.name==="set"?I:this.poses[b.name];gl.uniform4fv(u.q,pose.slice(3));gl.uniform3fv(u.pos,pose.slice(0,3));gl.drawArrays(gl.TRIANGLES,b.first,b.count);}
   };
   gl.bindFramebuffer(gl.FRAMEBUFFER,this.fb);gl.viewport(0,0,this.shadowPixels,this.shadowPixels);gl.clear(gl.DEPTH_BUFFER_BIT);gl.enable(gl.POLYGON_OFFSET_FILL);gl.polygonOffset(2,4);pass(this.depth,light,true);gl.disable(gl.POLYGON_OFFSET_FILL);
   gl.bindFramebuffer(gl.FRAMEBUFFER,null);gl.viewport(0,0,c.width,c.height);gl.clearColor(.65,.76,.78,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);pass(this.main,vp,false);
   const proj=xyz=>{const t=i=>vp[i]*xyz[0]+vp[4+i]*xyz[1]+vp[8+i]*xyz[2]+vp[12+i],d=t(3);return d<=0?null:[w*(1+t(0)/d)/2,h*(1-t(1)/d)/2];};
   const centers={};for(const n of ["body","left","right","source","receiver","specimen","carriage_l","carriage_r","forearm_l","forearm_r","pad_l","pad_r","left_lever","right_lever"])if(this.poses[n])centers[n]=proj(this.poses[n]);
   if(this.onAxes){const show=this.drawAxes&&this.mode==="mechanism"&&this.poses.left_lever;
    this.onAxes(show?slideDiagram(this.poses,eye,proj,this.cameraSolids.nearby(this.poses,p,Math.hypot(...sub(eye,p))+.20)):"",w,h);}
   this.rendered={...this.current,renderer:"WebGL 2",camera:{mode:this.mode,eye,target,yaw_rad:this.yaw,zoom:this.zoom,guard:protectedCamera.guard},heading_rad:yaw,triangle_count:batches.reduce((s,b)=>s+b.count/3,0),guide_triangles:0,projected_centers_px:centers};
   if(this.onBalance&&this.current.mode==="recovery")this.rendered.balance_inset=this.onBalance(this.current);
  }
 }
 window.ScoutFloorScene=FloorScene;
})();
