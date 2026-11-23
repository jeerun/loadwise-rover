// Perspective rendering of SDF visual primitives at recorded Gazebo world transforms.
const add=(a,b)=>a.map((v,i)=>v+b[i]), sub=(a,b)=>a.map((v,i)=>v-b[i]);
const mul=(a,k)=>a.map(v=>v*k), dot=(a,b)=>a.reduce((n,v,i)=>n+v*b[i],0);
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const unit=a=>mul(a,1/(Math.hypot(...a)||1));
const rad=d=>Math.PI*d/180;
const clamp=(v,lo,hi)=>Math.min(hi,Math.max(lo,v));
function rotate(v,q) {
  const t=mul(cross(q,v),2);
  return add(v,add(mul(t,q[3]),cross(q,t)));
}
function euler(v,[roll,pitch,yaw]) {
  let [x,y,z]=v;
  [y,z]=[y*Math.cos(roll)-z*Math.sin(roll),y*Math.sin(roll)+z*Math.cos(roll)];
  [x,z]=[x*Math.cos(pitch)+z*Math.sin(pitch),-x*Math.sin(pitch)+z*Math.cos(pitch)];
  return [x*Math.cos(yaw)-y*Math.sin(yaw),x*Math.sin(yaw)+y*Math.cos(yaw),z];
}
function mesh(s) {
  const verts=[],faces=[];
  if(s.shape==="box"){
    for(const z of [-1,1])for(const y of [-1,1])for(const x of [-1,1])
      verts.push([x*s.size[0]/2,y*s.size[1]/2,z*s.size[2]/2]);
    for(const [side,indices] of [[0,2,3,1],[4,5,7,6],[0,1,5,4],[2,6,7,3],[0,4,6,2],[1,3,7,5]].entries())
      faces.push({indices,shade:1,edge:true,side});
  } else {
    // Texture bands on the SDF sphere reveal rotation about its measured local axle.
    const n=20,m=12;
    for(let i=0;i<=m;i++)for(let j=0;j<n;j++){
      const lat=Math.PI*(i/m-.5),lon=2*Math.PI*j/n,r=s.radius;
      verts.push([r*Math.cos(lat)*Math.cos(lon),r*Math.sin(lat),r*Math.cos(lat)*Math.sin(lon)]);
    }
    for(let i=0;i<m;i++)for(let j=0;j<n;j++){
      const k=(j+1)%n,indices=[i*n+j,(i+1)*n+j,(i+1)*n+k,i*n+k];
      let shade=i===1||i===m-2 ? 1.45 : 1;
      if((i===2||i===m-3)&&j%5===0)shade=2.1;
      if(i>=4&&i<=7&&j%4===1)shade=.82;
      faces.push({indices,shade,edge:false});
    }
  }
  return {...s,verts:verts.map(p=>add(euler(p,s.pose.slice(3)),s.pose.slice(0,3))),faces};
}
function routePoints(r){
  const points=[[0,0,0],[r.turn_start_m,0,0]];
  for(let i=1;i<=48;i++){
    const a=Math.PI*i/96;
    points.push([r.turn_start_m+r.radius_m*Math.sin(a),r.radius_m*(1-Math.cos(a)),0]);
  }
  points.push([r.turn_start_m+r.radius_m,r.radius_m+r.end_m-r.turn_end_m,0]);
  return points;
}
export class RobotScene {
  constructor(canvas) {
    this.canvas=canvas;this.ctx=canvas.getContext("2d",{alpha:false});
    this.camera="follow";this.azimuth=-53;this.elevation=29;this.zoom=1;
  }
  model(data,poses){
    this.meshes=data.shapes.map(s=>({...mesh(s),linkIndex:poses.link_order.indexOf(s.link)}));
    if(this.meshes.some(s=>s.linkIndex<0))throw Error("A visual is missing its measured link.");
    this.base=poses.link_order.indexOf("base");this.data=data;
    this.route=routePoints(data.route);
    this.track=poses.frames.filter((_,i)=>i%10===0).map(f=>[f.time_s,...f.poses[this.base].slice(0,2)]);
  }
  draw(frame) {
    if(!frame||!this.meshes)return;
    const c=this.ctx,canvas=this.canvas,box=canvas.getBoundingClientRect(),w=box.width,h=box.height;
    if(!w||!h)return;
    const dpr=Math.min(2,devicePixelRatio||1),cw=Math.round(w*dpr),ch=Math.round(h*dpr);
    if(canvas.width!==cw || canvas.height!==ch){canvas.width=cw;canvas.height=ch;}
    c.setTransform(dpr,0,0,dpr,0,0);
    const base=frame.poses[this.base],finish=this.route.at(-1),wide=this.camera==="route";
    const bounds=[];
    for(const s of this.meshes){
      const link=frame.poses[s.linkIndex],p=link.slice(0,3);
      if(s.shape==="box")bounds.push(...s.verts.map(v=>add(p,rotate(v,link.slice(3)))));
      else for(const dx of [-1,1])for(const dy of [-1,1])for(const dz of [-1,1])bounds.push(add(p,mul([dx,dy,dz],s.radius)));
    }
    const center=wide ? [finish[0]*.52,finish[1]*.40,.06] : [0,1,2].map(axis=>{
      const coords=bounds.map(p=>p[axis]);return (Math.min(...coords)+Math.max(...coords))/2;});
    const a=rad(this.azimuth),b=rad(this.elevation),back=[Math.cos(a)*Math.cos(b),Math.sin(a)*Math.cos(b),Math.sin(b)];
    const right=[-Math.sin(a),Math.cos(a),0],up=cross(back,right),lens=h/(2*Math.tan(rad(41)/2));
    const fit=bounds.map(p=>{const v=sub(p,center);return dot(v,back)+Math.max(Math.abs(dot(v,right))*lens/(w*.38),Math.abs(dot(v,up))*lens/(h*.355));});
    const distance=(wide ? 9.4*Math.max(1,1.08*h/w) : Math.max(1.72,...fit))/this.zoom;
    const eye=add(center,mul(back,distance));
    const camera=p=>{const v=sub(p,eye);return [dot(v,right),dot(v,up),-dot(v,back)];};
    const project=p=>[w/2+lens*p[0]/p[2],h*.53-lens*p[1]/p[2]];
    const near=.06;
    function line(p,q,color,width=1,dash=[]) {
      let x=camera(p),y=camera(q);
      if(x[2]<=near&&y[2]<=near)return;
      if(x[2]<near)x=add(x,mul(sub(y,x),(near-x[2])/(y[2]-x[2])));
      if(y[2]<near)y=add(y,mul(sub(x,y),(near-y[2])/(x[2]-y[2])));
      const u=project(x),v=project(y);
      c.beginPath();c.moveTo(...u);c.lineTo(...v);c.lineWidth=width;c.strokeStyle=color;c.setLineDash(dash);c.stroke();c.setLineDash([]);
    }
    function poly(points,fill,edge,weight=1) {
      if(points.length<3)return;
      c.beginPath();points.forEach((p,i)=>i?c.lineTo(...p):c.moveTo(...p));c.closePath();c.fillStyle=fill;c.fill();
      if(edge){c.lineWidth=weight;c.strokeStyle=edge;c.stroke();}
    }
    function groundPoly(points,color){
      let pts=points.map(camera),clipped=[];
      for(let i=0,j=pts.length-1;i<pts.length;j=i++){
        const p=pts[j],q=pts[i];
        if((p[2]>=near)!==(q[2]>=near))clipped.push(add(p,mul(sub(q,p),(near-p[2])/(q[2]-p[2]))));
        if(q[2]>=near)clipped.push(q);
      }
      poly(clipped.map(project),color);
    }
    const fog=c.createLinearGradient(0,0,0,h);
    fog.addColorStop(0,"#d1e1df");fog.addColorStop(.30,"#e6eae2");fog.addColorStop(1,"#f2f1e8");
    c.fillStyle=fog;c.fillRect(0,0,w,h);
    for(let i=-16;i<=28;i++){
      const n=i/2,col=i%2===0?"rgba(97,124,118,.23)":"rgba(114,137,126,.12)";
      line([n,-8,0],[n,14,0],col); line([-8,n,0],[14,n,0],col);
    }
    const normals=this.route.map((p,i)=>{
      const incoming=i?unit(sub(p,this.route[i-1])):[1,0,0];
      const outgoing=i<this.route.length-1?unit(sub(this.route[i+1],p)):[0,1,0];
      const tangent=unit(add(incoming,outgoing));return [-tangent[1]*.48,tangent[0]*.48,0];});
    const left=this.route.map((p,i)=>add(p,normals[i])),rightEdge=this.route.map((p,i)=>sub(p,normals[i]));
    groundPoly([...left,...rightEdge.slice().reverse()],"rgba(98,157,151,.13)");
    for(let i=1;i<this.route.length;i++){
      const p=this.route[i-1],q=this.route[i];
      line(left[i-1],left[i],"rgba(68,114,113,.34)",1.2);
      line(rightEdge[i-1],rightEdge[i],"rgba(68,114,113,.34)",1.2);
      line(p,q,"rgba(41,127,119,.57)",1.5,i===1||i===this.route.length-1?[8,8]:[]);
    }
    // The docking line is a virtual measurement plane perpendicular to the final straight.
    for(let i=0;i<10;i++){
      const x=finish[0]-.55+i*.11,y=finish[1];
      groundPoly([[x,y,0],[x+.11,y,0],[x+.11,y+.09,0],[x,y+.09,0]],i%2?"#dca641":"#38514a");
    }
    function floorLabel(p,label){
      const q=camera(p);if(q[2]<=near)return;const xy=project(q);
      if(xy[0]<8||xy[0]>w-90||xy[1]<22||xy[1]>h-15)return;
      c.font="600 12px system-ui";c.fillStyle="#45635e";c.fillText(label,...xy);
    }
    floorLabel([-.28,-.68,0],"START");floorLabel([finish[0]+.58,finish[1],0],"DOCK LINE");
    for(let i=1;i<this.track.length&&this.track[i][0]<=frame.time_s;i++){
      const p=this.track[i-1],q=this.track[i];line([p[1],p[2],.003],[q[1],q[2],.003],"rgba(0,113,107,.84)",wide?2.4:2);
    }
    const output=[],sun=unit([-.4,-.55,1]);
    const deck=this.meshes.find(s=>s.name==="deck"),cargo=this.meshes.find(s=>s.name==="cargo");
    const baseWorld=v=>add(base.slice(0,3),rotate(v,base.slice(3)));
    if(deck && cargo && cargo.pose[2]-cargo.size[2]/2>deck.pose[2]+deck.size[2]/2+.1){
      for(const x of [-1,1])for(const y of [-1,1]){
        const xy=[cargo.pose[0]+x*cargo.size[0]*.42,cargo.pose[1]+y*cargo.size[1]*.40];
        const start=baseWorld([...xy,deck.pose[2]+deck.size[2]/2]),end=baseWorld([...xy,cargo.pose[2]-cargo.size[2]/2]);
        line(start,end,"rgba(54,89,88,.67)",1.7,[5,4]);
      }
    }
    for(const s of this.meshes){
      const pose=frame.poses[s.linkIndex],q=pose.slice(3),origin=pose.slice(0,3);
      const vertices=s.verts.map(v=>add(origin,rotate(v,q))),cam=vertices.map(camera),proj=cam.map(project);
      if(s.shape==="sphere"){
        const p=origin,height=Math.max(0,p[2]-s.radius);
        const shadow=[];
        for(let j=0;j<20;j++){const angle=2*Math.PI*j/20;shadow.push([p[0]+.015+s.radius*1.14*Math.cos(angle),p[1]+.01+s.radius*Math.sin(angle),.001]);}
        groundPoly(shadow,`rgba(42,55,51,${.22*Math.exp(-height*6)})`);
      } else if(s.name==="deck"){
        const shade=vertices.slice(0,4).map(v=>[v[0]+v[2]*.28,v[1]+v[2]*.24,.001]);
        groundPoly([shade[0],shade[1],shade[3],shade[2]],"rgba(58,73,64,.18)");
      }
      for(const f of s.faces){
        const vi=f.indices,pts=vi.map(i=>vertices[i]);
        let normal=cross(sub(pts[1],pts[0]),sub(pts[2],pts[0]));
        if(Math.hypot(...normal)<1e-10)normal=cross(sub(pts[2],pts[0]),sub(pts[3],pts[0]));
        normal=unit(normal);
        if(dot(normal,sub(eye,pts[0]))<=0 || vi.some(i=>cam[i][2]<near))continue;
        const light=.69+.42*Math.max(0,dot(normal,sun))+.13*Math.max(0,normal[2]);
        const rgb=s.color.map(v=>Math.round(clamp((v*242+8)*light*f.shade,0,255)));
        const color=`rgb(${rgb.join(",")})`;
        output.push({depth:vi.reduce((n,i)=>n+cam[i][2],0)/vi.length,side:f.side,name:s.name,
          pts:vi.map(i=>proj[i]),color,edge:f.edge?"rgba(48,61,50,.47)":color,weight:f.edge?1.1:.65});
      }
    }
    output.sort((a,b)=>b.depth-a.depth).forEach(f=>{
      poly(f.pts,f.color,f.edge,f.weight);if(f.side===undefined || f.side===0)return;
      const uv=(u,v)=>f.pts[0].map((val,k)=>(1-v)*((1-u)*val+u*f.pts[1][k])+v*((1-u)*f.pts[3][k]+u*f.pts[2][k]));
      const band=(u1,v1,u2,v2,col)=>poly([uv(u1,v1),uv(u2,v1),uv(u2,v2),uv(u1,v2)],col);
      if(f.side===1){
        const g=c.createLinearGradient(...f.pts[0],...f.pts[2]);g.addColorStop(0,"rgba(255,255,231,.18)");g.addColorStop(1,"rgba(25,51,46,.08)");poly(f.pts,g);
        if(f.name==="cargo"){
          for(const u of [.20,.77])band(u,0,u+.037,1,"rgba(120,67,24,.46)");
          band(0,.49,1,.504,"rgba(108,66,29,.42)");
        }else if(f.name==="deck"){
          band(.055,.045,.945,.060,"rgba(209,232,224,.48)");
          band(.055,.94,.945,.955,"rgba(209,232,224,.48)");
          poly([uv(.86,.38),uv(.95,.50),uv(.86,.62),uv(.89,.50)],"#d8e5da");
          for(const u of [.06,.94])for(const v of [.08,.92]){const [x,y]=uv(u,v);c.beginPath();c.arc(x,y,2,0,Math.PI*2);c.fillStyle="#94a9a2";c.fill();}
        }
      }else{
        const g=c.createLinearGradient(...f.pts[0],...f.pts[2]);g.addColorStop(0,"rgba(248,250,218,.09)");g.addColorStop(1,"rgba(13,36,33,.10)");poly(f.pts,g);
        if(f.name==="deck"&&(f.side===2||f.side===3))band(0,.20,1,.24,"rgba(151,187,176,.40)");
      }
    });
    // Screen-space scale is evaluated at the camera target, in metres.
    const ruler=.25*lens/distance; if(!wide&&w>370){
      const x=w-26-ruler,y=h-24;
      c.strokeStyle="#526d64";c.lineWidth=1.5;c.beginPath();c.moveTo(x,y-4);c.lineTo(x,y);c.lineTo(x+ruler,y);c.lineTo(x+ruler,y-4);c.stroke();
      c.fillStyle="#466058";c.font="11px system-ui";c.fillText("0.25 m at focus",x,y-8);
    }
  }
}
