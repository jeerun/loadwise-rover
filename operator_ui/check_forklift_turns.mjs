// Inspect actual browser actor and lens transforms for both archived QNX route admissions.
// Usage: node operator_ui/check_forklift_turns.mjs PYTHON CHROME STAGED_URL [OUT]
//        node operator_ui/check_forklift_turns.mjs --check [OUT]
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {gzipSync,gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";

const [python,chrome,origin,output]=process.argv.slice(2);
const recordedFolder="results/endurance-review/twin-mobile-pick/curved-travel";
const folder=(python==="--check"?chrome:output)||recordedFolder;
const json=async file=>JSON.parse(await readFile(file,"utf8"));
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const raw="results/endurance-v2/square-dispatch";
const site=await json(join(raw,"site.json")),report=await json(join(raw,"report.json"));
const inventory=await json("sim/square_equipment.json");
const footprint=inventory.equipment.find(row=>row.id==="forklift_d").envelope_m;
const ids=["forklift","forklift-2"],seq=[99,65];
const routes=seq.map(n=>report.cases.find(row=>row.seq===n));
const near=(a,b,eps=1e-6)=>assert.ok(Number.isFinite(a)&&Math.abs(a-b)<=eps,`${a} versus ${b} (tolerance ${eps})`);
const angle=(x,y)=>Math.atan2(Math.sin(x-y),Math.cos(x-y));
const diff=(a,b)=>[a[0]-b[0],a[1]-b[1]];
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1];
const unit=(a,b)=>{const d=diff(b,a),length=Math.hypot(...d);return d.map(v=>v/length);};
const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);

// Read the collision boxes directly from the archived survey, including wall thickness,
// lintels, fixtures and fixed equipment. The envelope includes the fork and load.
const surveyPath="results/endurance-v2/square-layout/layout.sdf";
const survey=await readFile(surveyPath,"utf8");
function obstacles(){
  const model=survey.match(/<model name="site">([\s\S]*?)<\/model>/)[1];
  const boxes=[];
  for(const [,id,body] of model.matchAll(/<collision name="([^"]+)">([\s\S]*?)<\/collision>/g)){
    if(id==="slab")continue;
    const parse=tag=>body.match(new RegExp("<"+tag+">([^<]+)</"+tag+">"))[1].trim().split(/\s+/).map(Number);
    const [x,y,z,rx,ry,rz]=parse("pose"),[l,w,h]=parse("size");
    assert.ok(rx===0&&ry===0&&rz===0,"Survey must use axis-aligned collision boxes");
    if(z-h/2>footprint[2])continue;
    boxes.push({id,points:[[x-l/2,y-w/2],[x+l/2,y-w/2],[x+l/2,y+w/2],[x-l/2,y+w/2]]});
  }
  assert.ok(boxes.length>35);return boxes;
}
function footprintAt(x,y,yaw){
  const [l,w]=footprint,c=Math.cos(yaw),s=Math.sin(yaw);
  return [[-1,-1],[1,-1],[1,1],[-1,1]].map(([i,j])=>[x+i*l/2*c-j*w/2*s,y+i*l/2*s+j*w/2*c]);
}
function edgeDistance(p,a,b){
  const d=diff(b,a),f=Math.min(1,Math.max(0,dot(diff(p,a),d)/dot(d,d)));
  return dist(p,[a[0]+f*d[0],a[1]+f*d[1]]);
}
function polygonGap(a,b){
  let separated=false,best=Infinity;
  for(const [p,q] of [[a,b],[b,a]]){
    for(let i=0;i<p.length;i++){
      const next=p[(i+1)%p.length],e=diff(next,p[i]),axis=[e[1],-e[0]];
      const own=p.map(v=>dot(v,axis)),other=q.map(v=>dot(v,axis));
      if(Math.max(...own)<Math.min(...other)||Math.max(...other)<Math.min(...own))separated=true;
      for(const pt of q)best=Math.min(best,edgeDistance(pt,p[i],next));
    }
  }
  return separated?best:0;
}
const barriers=obstacles();
function bends(route){
  return route.xy_m.slice(1,-1).flatMap((v,i)=>{
    const incoming=unit(route.xy_m[i],v),outgoing=unit(v,route.xy_m[i+2]);
    if(Math.abs(dot(incoming,outgoing)-1)<1e-8)return [];
    near(dot(incoming,outgoing),0);
    return [{point:v,name:route.waypoints[i+1],incoming,outgoing,edge:i}];
  });
}
// Independent composite Simpson quadrature. Use heading from the actual rendered truck
// to locate it on an Euler entry, a circular middle or a symmetric Euler exit.
function reference(corner,theta){
  const R=corner.radius_m,L=corner.spiral_length_m,A=Math.PI/2,S=R*A+L;
  const endAngle=L/(2*R);
  const s=theta<endAngle?Math.sqrt(2*R*L*theta):
    theta>A-endAngle?S-Math.sqrt(2*R*L*(A-theta)):R*theta+L/2;
  const bearing=t=>t<L?t*t/(2*R*L):t>S-L?A-(S-t)**2/(2*R*L):(t-L/2)/R;
  function integrate(to,fn){
    const cuts=[0,...[L,S-L].filter(v=>v<to),to];
    let total=0;
    for(let j=1;j<cuts.length;j++){
      const a=cuts[j-1],h=(cuts[j]-a)/32;
      let sum=fn(bearing(a))+fn(bearing(cuts[j]));
      for(let n=1;n<32;n++)sum+=(n%2?4:2)*fn(bearing(a+n*h));
      total+=sum*h/3;
    }
    return total;
  }
  const trim=integrate(S,Math.cos);
  return {u:trim-integrate(s,Math.cos),v:integrate(s,Math.sin),trim,S,
    curvature:Math.min(1,s/L,(S-s)/L)/R,phase:s<L?"entry":s>S-L?"exit":"core"};
}
function inspect(trace){
  assert.equal(trace.time_basis,"Browser fleet clock, seconds");assert.deepEqual(trace.orders.map(h=>h.seq),seq);
  for(const [i,o] of trace.orders.entries()){
    assert.deepEqual([o.vehicle,o.mode,o.run_id,o.decision,o.from,o.to,o.manifest.mass_kg],
      [ids[i],"RECORDED_QNX",report.run_id,"ADMIT",routes[i].origin_station,routes[i].destination,33]);
  }
  const result={min_reservation_margin_m:Infinity,vehicles:{}};
  for(const [i,id] of ids.entries()){
    const payload=trace.loads[id];
    assert.ok(payload&&payload.parts>0,"Observed pallet mesh in its travel position");
    for(const v of [payload.min,payload.max]){
      assert.ok(Math.abs(v[0])<=footprint[0]/2&&Math.abs(v[1])<=footprint[1]/2&&v[2]>=0&&v[2]<=footprint[2]);
    }
    const c=routes[i],turns=bends(c).map(corner=>({...corner,...trace.turns[id][corner.name],samples:[]}));
    let peakSpeed=0,peakYaw=0,minGap=Infinity,closest,travelled=0,arrival,firstMotion,maxSteerRate=0;
    for(let k=1;k<trace.rows.length;k++){
      const [t, ...vehicles]=trace.rows[k],p=vehicles[i],q=trace.rows[k-1][1+i],dt=t-trace.rows[k-1][0];
      near(dt,trace.step_s,1e-7);
      const [x,y,yaw]=p,[px,py,prior]=q;
      const length=Math.hypot(x-px,y-py),dyaw=angle(yaw,prior);
      const velocity=length/dt;
      assert.ok((p[4]-q[4])/dt<=.58001 && (q[4]-p[4])/dt<=.78001,"Finite load acceleration and braking");
      near(velocity,(p[4]+q[4])/2,.0025);
      for(const [j,[ax,ay]] of [[.34,.22],[.34,-.22],[-.34,.22],[-.34,-.22]].entries()){
        near(p[6][j],Math.atan2(p[5]*ax,1-p[5]*ay));
        const steerRate=Math.abs(p[6][j]-q[6][j])/dt;
        maxSteerRate=Math.max(maxSteerRate,steerRate);assert.ok(steerRate<=2.0001);
        // The wheel's own path differs at inside and outside contacts.
        const wheelSpeed=(p[7][j]-q[7][j])*.08/dt;
        const rolling=p[4]*Math.hypot(1-p[5]*ay,p[5]*ax),previous=q[4]*Math.hypot(1-q[5]*ay,q[5]*ax);
        near(wheelSpeed,(rolling+previous)/2,.003);
      }
      peakSpeed=Math.max(peakSpeed,velocity);peakYaw=Math.max(peakYaw,Math.abs(dyaw)/dt);travelled+=length;
      // A heading-only rotation during a forward move, or an instantaneous turn, fails here.
      if(length>1e-7){
        firstMotion??=t;
        const chord=Math.atan2(y-py,x-px);
        near(angle(chord,prior+dyaw/2),0,.005);
        assert.ok(velocity<=.930005,"Browser speed exceeds forklift travel setting");
      }
      assert.ok(Math.abs(dyaw)<.06,"Heading jump over "+dt+" s: "+dyaw);
      const xy=[x,y],body=footprintAt(x,y,yaw);
      for(const ob of barriers){
        const gap=polygonGap(body,ob.points);
        if(gap<minGap){minGap=gap;closest=ob.id;}
      }
      let nearest=Infinity;
      for(let j=0;j<c.xy_m.length-1;j++)nearest=Math.min(nearest,edgeDistance(xy,c.xy_m[j],c.xy_m[j+1]));
      if(nearest>1e-7){
        const match=turns.filter(corner=>{
          const rel=diff(xy,corner.point);
          const u=-dot(rel,corner.incoming),v=dot(rel,corner.outgoing);
          // The canonical route's two short dock approaches are 2.32 m long.
          return u>0&&v>0&&u<2.32&&v<2.32;
        });
        assert.equal(match.length,1,"Off a straight segment without one neighbouring admitted turn: "+xy);
        const corner=match[0],offset=diff(xy,corner.point),u=-dot(offset,corner.incoming),v=dot(offset,corner.outgoing);
        const heading=[Math.cos(yaw),Math.sin(yaw)],theta=Math.atan2(dot(heading,corner.outgoing),dot(heading,corner.incoming));
        assert.ok(theta>0&&theta<Math.PI/2);
        const at=reference(corner,theta);
        near(u,at.u,2e-7);near(v,at.v,2e-7);
        const sign=Math.sign(corner.incoming[0]*corner.outgoing[1]-corner.incoming[1]*corner.outgoing[0]);
        near(p[5],sign*at.curvature,2e-6);
        corner.samples.push({t,theta,phase:at.phase,edgeOffset:nearest});
      }
      if(p[3]==="Arrived" && !arrival)arrival=t;
    }
    // Maximum motion of any footprint point about the nearest sample, including rotation.
    const intervalPad=(peakSpeed+peakYaw*Math.hypot(...footprint.slice(0,2))/2)*trace.step_s/2+.001;
    assert.ok(minGap-intervalPad>=site.vehicles.forklift.margin_m,"Swept forklift margin at "+closest+" is "+minGap);
    assert.ok(arrival&&firstMotion);near(dist(trace.rows.at(-1)[i+1],c.xy_m.at(-1)),0,1e-8);
    near(arrival,trace.orders[i].arrived_at,trace.step_s+1e-6);
    near(trace.rows.at(-1)[i+1][2],Math.atan2(...unit(c.xy_m.at(-2),c.xy_m.at(-1)).reverse()));
    const measured=turns.map(corner=>{
      const g=corner.samples;assert.ok(g.length>=10,"No sustained measured turn at "+corner.name);
      const R=corner.radius_m;
      assert.deepEqual([...new Set(g.map(s=>s.phase))],["entry","core","exit"]);
      assert.ok(g[0].theta<.13&&g.at(-1).theta>Math.PI/2-.13,"Evidence stretches between both tangents");
      for(let j=1;j<g.length;j++)assert.ok(g[j].theta>g[j-1].theta,"Turns advance without reversing");
      const usable=id=>{const w=site.edges.find(e=>e.id===id).width_m;return (w-site.vehicles.forklift.width_m)/2-site.vehicles.forklift.margin_m;};
      const allowed=Math.min(usable(c.edge_ids[corner.edge]),usable(c.edge_ids[corner.edge+1]));
      const mid=reference(corner,Math.PI/4);
      assert.ok(mid.v<=allowed+1e-7,"Fits recorded admission width and margin");
      assert.ok(R>.275,"Arc falls below the geometric full-lock turning radius of the four wheel units");
      return {waypoint:corner.name,radius_m:R,spiral_length_m:corner.spiral_length_m,length_m:mid.S,trim_m:mid.trim,
        entry_sample_s:g[0].t,exit_sample_s:g.at(-1).t,samples:g.length};
    });
    const analyticLength=c.distance_m-measured.reduce((total,v)=>total+2*v.trim_m-v.length_m,0);
    near(travelled,analyticLength,.003);
    result.vehicles[id]={route_seq:seq[i],corners:measured,first_motion_s:firstMotion,arrival_s:trace.orders[i].arrived_at,
      measured_length_m:travelled,max_sampled_speed_m_s:peakSpeed,max_sampled_yaw_rate_rad_s:peakYaw,
      max_sampled_steer_rate_rad_s:maxSteerRate,minimum_sampled_survey_gap_m:minGap,between_samples_allowance_m:intervalPad,
      closest_survey_object:closest};
  }
  for(const row of trace.rows){
    const [a,b]=row.slice(1);
    const poses=[a,b,...trace.parked.map(v=>v.xy)];
    const radii=[trace.discs[0],trace.discs[1],...trace.parked.map(v=>v.radius)];
    for(let i=0;i<2;i++)for(let j=i+1;j<poses.length;j++){
      const margin=dist(poses[i],poses[j])-radii[i]-radii[j];
      result.min_reservation_margin_m=Math.min(result.min_reservation_margin_m,margin);
      assert.ok(margin>=.93*trace.step_s,"Concurrent reservations overlap after between-sample motion allowance");
    }
  }
  const lensCounts=Object.fromEntries(ids.map(id=>[id,0]));
  for(const lens of trace.lenses){
    const i=ids.indexOf(lens.vehicle),sample=trace.rows[Math.round((lens.elapsed_s-trace.rows[0][0])/trace.step_s)];
    if(!sample)continue;
    const [x,y,yaw]=sample[i+1];
    near(lens.xy_m[0],x);near(lens.xy_m[1],y);near(angle(lens.heading_rad,yaw),0);
    const pitch=-12*Math.PI/180,forward=[Math.cos(yaw)*Math.cos(pitch),Math.sin(yaw)*Math.cos(pitch),Math.sin(pitch)];
    for(let axis=0;axis<3;axis++)near(lens.forward[axis],forward[axis]);
    const mount=[x+.28*Math.cos(yaw),y+.28*Math.sin(yaw),.916];
    for(let axis=0;axis<3;axis++)near(lens.eye_m[axis],mount[axis]);
    if(result.vehicles[ids[i]].corners.some(k=>lens.elapsed_s>=k.entry_sample_s&&lens.elapsed_s<=k.exit_sample_s))lensCounts[ids[i]]++;
  }
  for(const id of ids)assert.ok(lensCounts[id]>=8,"Front lens sampled independently on bends "+id);
  result.front_lens_samples_on_curves=lensCounts;
  return result;
}

// Sample the production solver after each ordinary update, at a repeatable 20 ms of model time.
// Only its RAF clock is substituted; orders, motion, optical projection and geometry stay live.
function sampler(){
  if(!location.pathname.endsWith("/Fleet-Orders.html"))return;
  const raf=window.requestAnimationFrame.bind(window);
  const test=window.turnSampler={start:false,stamp:1000,step:.02,rows:[],lenses:[],lastLens:{},turns:{},loads:{}};
  const linkHistory=new Map(),tags=["fl","fr","rl","rr"];
  window.requestAnimationFrame=function(fn){
    if(fn.name!=="animate"||!String(fn).includes("model.update(dt)"))return raf(fn);
    return raf(()=>{
      if(test.start&&!test.done)test.stamp+=20;
      fn(test.stamp);
      if(!test.start||test.done)return;
      const scene=window.fleetVehicleCameraScene(),t=scene.clock();
      const all=[...scene.actors.values()],trucks=["forklift","forklift-2"].map(id=>scene.actors.get(id));
      if(!test.rows.length){
        test.discs=trucks.map(a=>a.radius);
        test.parked=all.filter(a=>a.kind!=="forklift").map(a=>({id:a.id,xy:a.xy.slice(),radius:a.radius}));
      }
      if(test.rows.at(-1)?.[0]!==t){
        const poses=trucks.map(a=>{
          const rig=scene.rigs.get(a.id),heading=rig.rotation.z;
          if(Math.hypot(rig.position.x-a.xy[0],rig.position.y-a.xy[1])>1e-7||Math.abs(Math.sin(heading-a.angle))>1e-7)throw Error("Unmatched rendered rig");
          if(a.turnPlan&&!test.turns[a.id])test.turns[a.id]=Object.fromEntries(a.turnPlan.turns.map(b=>[b.waypoint,b]));
          if(a.load&&!test.loads[a.id]){
            const T=scene.T,pallet=rig.getObjectByName("pallet/load"),bounds=new T.Box3();
            if(!pallet.visible)throw Error("Moving load hidden");
            rig.updateWorldMatrix(true,true);
            const inverse=rig.matrixWorld.clone().invert();let parts=0;
            pallet.traverse(o=>{
              if(!o.isMesh||!o.visible)return;
              o.geometry.computeBoundingBox();
              bounds.union(o.geometry.boundingBox.clone().applyMatrix4(inverse.clone().multiply(o.matrixWorld)));parts++;
            });
            test.loads[a.id]={parts,min:bounds.min.toArray(),max:bounds.max.toArray()};
          }
          const k=a.turnState;
          const steer=[],roll=[];
          for(const tag of tags){
            const key=a.id+tag,knuckle=rig.getObjectByName("rover/knuckle_"+tag),wheel=rig.getObjectByName("rover/wheel_"+tag);
            const orientation=knuckle.quaternion.clone().invert().multiply(wheel.quaternion),last=linkHistory.get(key);
            let spin=last?.spin||0;
            if(last&&k){
              const delta=orientation.clone().multiply(last.orientation.clone().invert());
              if(Math.hypot(delta.x,delta.z)>1e-7)throw Error("Wheel tilts away from its rolling axis");
              let step=2*Math.atan2(delta.y,delta.w);step=Math.atan2(Math.sin(step),Math.cos(step));spin+=step;
            }
            steer.push(k?knuckle.rotation.z:0);roll.push(spin);linkHistory.set(key,{orientation,spin});
          }
          return [a.xy[0],a.xy[1],a.angle,a.state,k?.speed||0,k?.k||0,steer,roll];
        });
        test.rows.push([t,...poses]);
      }
      for(const c of parent.document.querySelectorAll("#pairLenses canvas")){
        if(c.dataset.cameraStatus!=="ready")continue;
        const f=JSON.parse(c.dataset.cameraSample);
        if(f.frame===test.lastLens[f.vehicle])continue;
        test.lastLens[f.vehicle]=f.frame;
        if(t-f.elapsed_s<=.21)test.lenses.push(f);
      }
      if(trucks.every(a=>a.state==="Arrived"))test.done=true;
      if(t>150)throw Error("Forklifts did not finish within the inspection window");
    });
  };
}
const files={
  run:"submission/Run-Forklifts.html",camera:"submission/paired-optics.min.js",entry:"submission/paired-dispatch.js",
  drive:"submission/forklift-drive.min.js",edition:"submission/forklift-drive-edition.json"
};
const editables=["operator_ui/static/fleet_corner_motion.js","operator_ui/static/fleet_bay_light.js",
  "operator_ui/static/paired_tracking.js","operator_ui/static/paired_dispatch.js","operator_ui/static/paired_dispatch.html",
  "operator_ui/forklift_turn_attachments.py","operator_ui/forklift_drive_edition.py"];
// The captured entry and assembler from f41c5c195c0128dd7707a8d13db76831f68c5a10
// predate the Packing crossing. Keep their original bytes usable in the history-free kit.
const historicalReceipt="8d5bb65d346df32ecabe5508ddb966456c40bbc2ec23e8269a8b69d18dd3187f";
const historicalFiles=new Map([
  ["operator_ui/static/fleet_bay_light.js","fleet_bay_light.js"],
  ["operator_ui/static/paired_dispatch.html","paired_dispatch.html"],
  ["operator_ui/forklift_drive_edition.py","forklift_drive_edition.py"]
]);
async function sourceDigests(historical=false){
  return Object.fromEntries(await Promise.all(editables.map(async file=>{
    if(historical&&historicalFiles.has(file)){
      const bytes=await readFile(join(recordedFolder,"source-f41c5c19",historicalFiles.get(file)));
      return [file,sha(bytes)];
    }
    return [file,sha((await readFile(file,"utf8")).replaceAll("\r\n","\n"))];
  })));
}
const journal=join(raw,"wire.json.gz");
const wireBytes=await readFile(journal);
const recorded=JSON.parse(gunzipSync(wireBytes));
for(const route of routes){
  const row=recorded.find(packet=>packet.case===route.case);
  assert.ok(row,"Missing route exchange");
  const cmd=row.command.split(" ");
  assert.deepEqual(cmd.slice(0,6),["LWSQ1","C",report.run_id,String(route.seq),"ADMIT","ADMITTED"]);
  assert.equal(Number(cmd[8]),route.waypoints.length);assert.deepEqual(cmd.slice(9,-1),route.waypoints);
  for(const [i,node] of route.waypoints.entries())assert.deepEqual(site.nodes.find(p=>p.id===node).xy_m,route.xy_m[i]);
}
async function verifiedMovie(r){
  const film=await json(join(folder,"factory-run-capture.json"));
  assert.equal(film.manifest_sha256,r.manifest_sha256);assert.equal(film.native_run,report.run_id);
  assert.equal(film.drive_application_sha256,r.drive_application_sha256);
  assert.equal(film.schema,"loadwise-forklift-turn-film/1");
  assert.deepEqual(film.route_evidence.sequences,seq);assert.equal(film.route_evidence.sha256,sha(await readFile(journal)));
  const bytes=await readFile(join(folder,film.file));
  assert.equal(bytes.length,film.bytes);assert.equal(sha(bytes),film.sha256);
  const jpg=await readFile(join(folder,film.poster));
  assert.equal(film.poster_sha256,sha(jpg));assert.equal(jpg.readUInt16BE(0),0xffd8);
  const poster=film.samples.find(s=>s.view==="poster");
  assert.equal(film.poster_vehicle,"forklift-2");assert.equal(film.poster_sha256,poster.decoded_jpeg_sha256);
  near(poster.seek_s,film.marks[1].video_s+.75);near(film.poster_seek_s,poster.seek_s);
  assert.ok(poster.seek_s<film.marks[2].video_s && poster.source_frame_ms>=poster.seek_s*1000);
  // The verified capture uses an MP4 with one H.264 video track and no audio.
  function box(bytes,type){
    for(let i=0;i<bytes.length;){
      const len=bytes.readUInt32BE(i);assert.ok(len>=8&&i+len<=bytes.length);
      if(bytes.toString("ascii",i+4,i+8)===type)return bytes.subarray(i+8,i+len);
      i+=len;
    }
    assert.fail("Missing movie box "+type);
  }
  const track=box(box(bytes,"moov"),"trak"),header=box(track,"tkhd"),media=box(track,"mdia");
  const samples=box(box(media,"minf"),"stbl"),timing=box(media,"mdhd");
  assert.deepEqual([header.readUInt32BE(header.length-8)/65536,header.readUInt32BE(header.length-4)/65536],film.dimensions);
  assert.equal(box(samples,"stsd").toString("ascii",12,16),"avc1");
  assert.equal(box(samples,"stsz").readUInt32BE(8),film.actual_frames);
  assert.equal(timing[0],0);near(timing.readUInt32BE(16)/timing.readUInt32BE(12),film.duration_s,.0001);
  assert.deepEqual(film.dimensions,[1600,900]);assert.ok(film.actual_frames>150&&film.duration_s>=12&&film.duration_s<=18);
  const turn=r.measured.vehicles.forklift.corners[0];
  assert.ok(film.marks[0].s.t<turn.entry_sample_s);assert.ok(film.marks[1].s.t>turn.exit_sample_s);
  assert.ok(film.turn_track?.length>=10);
  const during=film.turn_track.filter(f=>f.vehicle==="forklift"&&f.waypoint===turn.waypoint);
  assert.ok(during.length>=8&&during.every(f=>f.vehicle==="forklift"),"Uninterrupted exterior camera through first turn");
  assert.deepEqual([...new Set(during.map(f=>f.phase))],["entry","core","exit"]);
  const corner={...bends(routes[0])[0],...turn};
  for(const f of during){
    assert.equal(f.source_seq,99);near(f.radius_m,turn.radius_m);
    const heading=[Math.cos(f.heading_rad),Math.sin(f.heading_rad)];
    const theta=Math.min(Math.PI/2,Math.max(0,Math.atan2(dot(heading,corner.outgoing),dot(heading,corner.incoming))));
    const p=reference(corner,theta),offset=diff(f.xy_m,corner.point);
    near(-dot(offset,corner.incoming),p.u,2e-7);near(dot(offset,corner.outgoing),p.v,2e-7);
  }
  assert.ok(Math.abs(angle(during.at(-1).heading_rad,during[0].heading_rad))>1.3,"Moving subject sweeps the visible bend");
  for(const m of film.marks)assert.equal(m.s.rate,1);
}
if(python==="--inspect-trace"){
  console.log(inspect(JSON.parse(gunzipSync(await readFile(chrome)))));
}else if(python==="--check"){
  const receipt=await readFile(join(folder,"turns.json")),r=JSON.parse(receipt);
  const historical=sha(receipt)===historicalReceipt;
  if(resolve(folder)===resolve(recordedFolder))assert.ok(historical,"The original curved-travel receipt changed");
  assert.equal(r.schema,"loadwise-forklift-curved-travel/1");
  const traceBody=await readFile(join(folder,r.trace_file));
  assert.equal(r.trace_sha256,sha(traceBody));
  assert.equal(r.journal_sha256,sha(await readFile(journal)));
  assert.equal(r.report_sha256,sha(await readFile(join(raw,"report.json"))));
  assert.equal(r.survey_sha256,sha(survey.replaceAll("\r\n","\n")));
  assert.equal(r.edition,"forklift-corner/1");assert.match(r.drive_application_sha256,/^[0-9a-f]{64}$/);
  assert.deepEqual(r.editable_sha256,await sourceDigests(historical));
  for(const file of ["paired-optics-build.json","forklift-drive-build.json"]){
    const archived=historical && file==="forklift-drive-build.json";
    const directory=archived?join(recordedFolder,"source-f41c5c19"):"operator_ui/static";
    const built=await json(join(directory,file));
    if(archived){
      assert.equal(sha(await readFile(join(directory,"forklift-drive.min.js"))),built.output.sha256);
      assert.equal(built.sources["operator_ui/static/fleet_bay_light.js"],r.editable_sha256["operator_ui/static/fleet_bay_light.js"]);
    }
    assert.equal(r.sources[built.output.public_path],built.output.sha256);
  }
  assert.equal(r.sources[files.run],r.editable_sha256["operator_ui/static/paired_dispatch.html"]);
  assert.equal(r.sources[files.entry],r.editable_sha256["operator_ui/static/paired_dispatch.js"]);
  const trace=JSON.parse(gunzipSync(traceBody));
  assert.deepEqual(inspect(trace),r.measured);
  await verifiedMovie(r);
  console.log("PASS five loaded forklift turns, lens alignment, arrival and moving capture");
}else{
  const url=new URL(origin);
  assert.ok(["localhost","127.0.0.1","[::1]"].includes(url.hostname));
  const manifestBody=Buffer.from(await(await fetch(new URL("manifest.json",url))).arrayBuffer());
  const manifest=JSON.parse(manifestBody);
  const r={schema:"loadwise-forklift-curved-travel/1",manifest_sha256:sha(manifestBody),
    journal_sha256:sha(await readFile(journal)),report_sha256:sha(await readFile(join(raw,"report.json"))),
    native_run:report.run_id,drive_application_sha256:manifest.forklift_driving_application_sha256,
    survey_sha256:sha(survey.replaceAll("\r\n","\n")),sources:{},editable_sha256:await sourceDigests()};
  assert.match(r.drive_application_sha256,/^[0-9a-f]{64}$/);
  for(const f of Object.values(files)){
    const b=Buffer.from(await(await fetch(new URL(f,url))).arrayBuffer());
    assert.equal(sha(b),manifest.files[f].sha256);r.sources[f]=sha(b);
  }
  await mkdir(folder,{recursive:true});
  await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
    await cdp("Emulation.setDeviceMetricsOverride",{width:1440,height:900,deviceScaleFactor:1,mobile:false});
    await cdp("Emulation.setEmulatedMedia",{features:[{name:"prefers-reduced-motion",value:"no-preference"}]});
    await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"("+sampler.toString()+")()"});
    await cdp("Page.navigate",{url:new URL(files.run,url).href});
    await until(()=>evaluate("document.body?.dataset.pair==='ready'"),"two admitted orders",100000);
    const get=s=>evaluate("pairFloor.contentWindow."+s);
    r.browser=info.product;r.edition=await get("document.documentElement.dataset.driveEdition");
    assert.ok(r.edition,"Drive edition identity");
    assert.equal(new URL(await get("location.href")).searchParams.get("drive"),"curves");
    await evaluate(`(()=>{const w=pairFloor.contentWindow,e=w.document.getElementById('fleetRate');e.value='1';
      e.dispatchEvent(new Event('change',{bubbles:true}));if(pairLenses.hidden)pairCameras.click();
      w.turnSampler.start=true;})()`);
    await until(async()=>{
      if(exceptions.length)throw Error("Browser exception while sampling: "+exceptions.join(", "));
      const state=await get(`eval("(()=>{const w=turnSampler,all=[...fleetVehicleCameraScene().actors.values()];return {done:w.done,held:all.find(a=>a.turnHold)?.turnHold}})()")`);
      if(state.held)throw Error("Browser route held: "+state.held);
      return state.done;
    },"two completed journeys",230000);
    const trace=await get(`eval("(()=>{const q=turnSampler,s=squareFleetInspection();return {time_basis:'Browser fleet clock, seconds',step_s:q.step,rows:q.rows,lenses:q.lenses,loads:q.loads,turns:q.turns,discs:q.discs,parked:q.parked,orders:s.history}})()")`);
    assert.deepEqual(exceptions,[]);
    r.trace_file="travel.json.gz";
    const data=gzipSync(JSON.stringify(trace),{level:9});
    try { r.measured=inspect(trace); }
    catch(error){
      const debug=join("build","curved-forklift-capture");
      await mkdir(debug,{recursive:true});await writeFile(join(debug,"inspection-failed.json.gz"),data);
      throw error;
    }
    r.trace_sha256=sha(data);await writeFile(join(folder,r.trace_file),data);
    await writeFile(join(folder,"turns.json"),JSON.stringify(r,null,2)+"\n");
    console.log("PASS curved dispatch:",r.measured);
  });
}
