// Reuse the signed downloads from Shipping-Turn-Evidence. The map never
// drives the replay, and moving the replay cursor never writes a vehicle.
const turnFiles="../results/endurance-v2/shipping-loaded-turn/";
async function readBalanceTurn(key,signal){
  const meta=historySet.runs[key];
  if(!Object.hasOwn(historySet.runs,key))throw Error("Unknown comparison");
  async function request(file){
    const reply=await fetch(turnFiles+key+"/"+file,{signal});
    if(!reply.ok)throw Error("Missing turn sample");
    const data=await reply.arrayBuffer();
    const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",data)),
      x=>x.toString(16).padStart(2,"0")).join("");
    if(hash!==meta.files[file])throw Error("Recording digest differs");
    if(!file.endsWith(".gz"))return new TextDecoder().decode(data);
    const stream=new Blob([data]).stream().pipeThrough(new DecompressionStream("gzip"));
    return new Response(stream).json();
  }
  const native=meta.mode==="QNX";
  const [track,csv,wire]=await Promise.all([request("poses.json.gz"),request("trace.csv"),
    native?request("wire.json.gz"):null]);
  const order=track.link_order.rover, tires=["fl","fr","rl","rr"];
  const idx=tires.map(id=>order.indexOf("wheel_"+id));
  const [header,...rows]=csv.trim().split(/\r?\n/).map(s=>s.split(","));
  const require=ok=>{if(!ok)throw Error("Motion, clock or control record differs");};
  require(track.run_id===meta.id && track.frame==="world XYZ metres, quaternion xyzw" &&
    order.join()===["base","mast_assembly","fork",...tires.map(id=>"knuckle_"+id),...tires.map(id=>"wheel_"+id)].join() &&
    rows.length===meta.samples && track.frames.length===rows.length &&
    (!native||wire.length===rows.length));
  const values=track.frames.map(({seq,time_s:t,poses},i)=>{
    const row=rows[i], n=name=>{
      const v=row[header.indexOf(name)];
      require(v?.trim().length&&Number.isFinite(Number(v)));
      return Number(v);
    };
    const reason=row[header.indexOf("reason")];
    require(reason&&row.length===header.length&&seq===i+1 && n("seq")===seq && n("time_s")===t && Math.abs(t-meta.dt*seq)<1e-8 &&
      poses.rover.length===order.length && poses.pallet.length===1 && poses.selected_carton.length===1 &&
      Object.values(poses).flat().every(p=>p.length===7 && p.every(Number.isFinite) &&
        Math.abs(Math.hypot(...p.slice(3))-1)<1e-5));
    if(native){
      const pkt=wire[i], answer=pkt.command.split(" "), asked=pkt.request.split(" ");
      const same=(data,fields)=>data.length===fields.length && fields.every((v,j)=>Number(data[j])===n(v));
      require(pkt.seq===seq && asked.slice(0,4).join(" ")==="LWLT1 "+meta.id+" "+meta.world+" "+seq &&
        answer.slice(0,5).join(" ")==="LWLT1 C "+meta.id+" "+seq+" "+reason &&
        same(asked.slice(4),["time_s","requested_speed_mps","requested_curvature_inv_m","speed_mps","mast_m","mast_mps"]) &&
        same(answer.slice(5),["approved_speed_mps","approved_curvature_inv_m","mast_goal_m"]));
    }
    const clearance=idx.map(j=>(poses.rover[j][2]-rig.radius-meta.floor)*1000);
    return {seq,t,poses,reason,wire:wire?.[i],stroke:n("mast_m"),speed:n("speed_mps"),
      request:n("requested_speed_mps"),approved:n("approved_speed_mps"),curvature:n("requested_curvature_inv_m"),
      clearance,gap:clearance[2]};
  });
  const index=seconds=>Math.round(seconds/meta.dt)-1;
  const moving=values.slice(index(meta.request));
  require(Math.abs(values[index(meta.peakTime)].gap-meta.peak)<1e-6 &&
    Math.abs(Math.max(...moving.map(v=>v.gap))-meta.peak)<1e-6 &&
    moving.filter(v=>v.gap>historySet.threshold).length===meta.count &&
    (!native || moving.find(v=>v.reason==="ADMIT")?.t===meta.admit));
  return {meta,native,order,values,index,key};
}

// Express each free body in the rotating frame directly beneath it. Use the
// inverse quaternion of the support so driving the truck adds no cargo shift.
function relativeLoad([x,y,z,a,b,c,d],[px,py,pz]){
  const u=px-x,v=py-y,w=pz-z;
  const i=2*(c*v-b*w),j=2*(a*w-c*u),k=2*(b*u-a*v);
  return [u+d*i-b*k+c*j,v+d*j-c*i+a*k];
}
function traceLoad(turn){
  const origin=turn.index(turn.meta.request),fork=turn.order.indexOf("fork");
  const relative=p=>[relativeLoad(p.rover[fork],p.pallet[0]),relativeLoad(p.pallet[0],p.selected_carton[0])];
  const ref=relative(turn.values[origin].poses);
  for(let i=origin;i<turn.values.length;i++){
    const row=turn.values[i],pose=row.poses;
    const [pallet,box]=relative(pose).map(([x,y],n)=>1000*Math.hypot(x-ref[n][0],y-ref[n][1]));
    const [,,,a,b,c,d]=pose.rover[0];
    row.pallet=pallet;row.box=box;
    row.roll=Math.abs(Math.atan2(2*(d*a+b*c),1-2*(a*a+b*b)))*180/Math.PI;
  }
}

// The two host experiments share a schedule, not a trajectory. Refuse to
// align by array index if either clock or any steering/speed request differs.
function matchedStops(a,b){
  if(a.key!=="direct-high"||b.key!=="direct-low"||a.native||b.native||
     a.meta.id===b.meta.id||a.meta.step!==b.meta.step||a.meta.dt!==b.meta.dt||
     a.meta.request!==b.meta.request||a.meta.stop!==b.meta.stop||
     a.values.length!==b.values.length||a.order.join()!==b.order.join()||
     !a.values.every((r,i)=>{
        const other=b.values[i];
        return r.seq===other.seq&&r.t===other.t&&r.request===other.request&&
          r.curvature===other.curvature&&r.reason===other.reason;
     }))throw Error("Recorded stops do not share a request schedule");
  traceLoad(a);traceLoad(b);
  return b;
}
