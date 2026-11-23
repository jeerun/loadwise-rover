// Assemble the field report from the shipped recordings and the measured offline viewers.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {execFileSync} from "node:child_process";
import {copyFile,mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";

const [python,chrome,ffmpeg,out,previousCapture]=process.argv.slice(2);
if(!out) throw Error("Pass Python, Chrome, FFmpeg and a new capture directory.");
await mkdir(out,{recursive:false});
const sha=async file=>createHash("sha256").update(await readFile(file)).digest("hex");
const capture={scenes:[],clip_index:[],evidence:{assets:{}}};
const previous=previousCapture?JSON.parse(await readFile(path.join(previousCapture,"capture.json"),"utf8")):null;
function shot(seconds,caption,record) {
  const prefix="s"+capture.scenes.length+"-";
  const frames=Array.from({length:seconds*12},(_,i)=>prefix+String(i).padStart(3,"0")+".jpg");
  capture.scenes.push({seconds,caption,frames});
  capture.clip_index.push(record);
  return {prefix,frames};
}
async function excerpt(source,start,seconds,caption){
  const data=JSON.parse(await readFile(source.replace(".mp4",".json"),"utf8"));
  assert.equal(await sha(source),data.sha256);assert.ok(start+seconds<=Number(data.probe.format.duration));
  capture.evidence.assets[source]=data.sha256;
  const {prefix}=shot(seconds,caption,{source,media_s:[start,start+seconds]});
  execFileSync(ffmpeg,["-v","error","-n","-ss",String(start),"-i",source,"-t",String(seconds),
    "-an","-vf","crop=1280:720:0:0,fps=12","-q:v","2","-start_number","0",path.join(out,prefix+"%03d.jpg")],
    {windowsHide:true});
}
await excerpt("submission/Drive-Practice.mp4",2,8,"The same vehicle appears in the cab and on the plan. Pause a crossing to compare two decisions before resuming the live practice.");
await excerpt("submission/Forklift-Pickup.mp4",0,10,"Watch this forklift pick up a thirty-kilogram box. Our question is how a loaded robot should move when the floor or the traffic changes.");
await excerpt("submission/LoadWise-Rover.mp4",49,10,"QNX runs the motion governor on this x86 guest. Gazebo on the host advances the rover, cart and pallet after each decision.");
await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
  await cdp("Emulation.setDeviceMetricsOverride",{width:1280,height:720,deviceScaleFactor:1,mobile:false});
  await cdp("Network.enable");
  await cdp("Network.setBlockedURLs",{urls:["http://*","https://*","ws://*","wss://*"]});
  async function open(name,api) {
    const source="submission/"+name+".html";
    capture.evidence.assets[source]=await sha(source);
    await cdp("Page.navigate",{url:pathToFileURL(path.resolve(source)).href});
    await until(()=>evaluate("Boolean(window."+api+")"),api,15000);
    await evaluate("Promise.resolve("+api+".ready).then(()=>true)");
    return source;
  }
  async function play(source,api,start,end,seconds,caption,bindings){
    const record={source,sim_s:[start,end],...bindings};
    const {frames}=shot(seconds,caption,record);
    // Only reuse full, ordered frame lists from the identical viewer, camera selection,
    // simulation interval and Chromium version. A fresh invocation records every frame.
    if(previous?.browser===info.product&&previous.evidence.assets[source]===capture.evidence.assets[source]){
      const index=previous.clip_index.findIndex(item=>JSON.stringify(item)===JSON.stringify(record));
      const cached=previous.scenes[index];
      if(cached?.seconds===seconds&&cached.frames.length===frames.length&&
        cached.frames.every((f,i)=>f==="s"+index+"-"+String(i).padStart(3,"0")+".jpg")){
        await Promise.all(frames.map((f,i)=>copyFile(path.join(previousCapture,cached.frames[i]),path.join(out,f))));
        return;
      }
    }
    for(let i=0;i<frames.length;i++){
      const t=start+(end-start)*i/(frames.length-1);
      await evaluate(api+".seek("+t+");new Promise(done=>requestAnimationFrame(()=>done(true)))");
      const snap=await cdp("Page.captureScreenshot",{format:"jpeg",quality:89});
      await writeFile(path.join(out,frames[i]),Buffer.from(snap.data,"base64"));
    }
  }
  const slopes=await open("Grade-Drive","gradeDrive");
  await evaluate("gradeDrive.select('active','2ms');true");
  const opposite=await evaluate("gradeDrive.state()");
  await play(slopes,"gradeDrive",2.2,7.0,10,"A fixed load climbs on the left and descends on the right. Watch the axle travel reverse. The same QNX program commands both vehicles.",
    {mode:"qnx-axle-reference",run_ids:[opposite.ascent.run_id,opposite.descent.run_id]});
  const hill=await open("Downhill-Drive","downhillDrive");
  await evaluate("downhillDrive.select('qnx','2ms');true");
  const hillPair=await evaluate("downhillDrive.state()");
  assert.equal(hillPair.approach,"qnx");
  await play(hill,"downhillDrive",2.0,8.5,11,"Watch the front axle extend and the rear retract as these vehicles roll downhill. On the right, QNX sets both axle positions. Gazebo applies the forces.",
    {mode:"qnx-axle-reference",run_ids:[hillPair.locked.run_id,hillPair.active.run_id]});
  await play(hill,"downhillDrive",8.5,13.3,8,"Across the grade, RMS deck pitch was four degrees with locked axles and about five hundredths with active axles. Both revised runs reached the dock.",
    {mode:"qnx-axle-reference",run_ids:[hillPair.locked.run_id,hillPair.active.run_id]});
  const swerve=await open("Chicane-Challenge","chicaneChallenge");
  await evaluate("chicaneChallenge.select('early','qnx-2ms');chicaneChallenge.reveal();true");
  await play(swerve,"chicaneChallenge",1.65,5,9,"The raised box clears the first barrier with early steering. The late-run ghost clips its front right tire. Both responses came from the native QNX governor.",
    {mode:"qnx-steering",run_ids:["chicane-cab8283bcd43f68e","chicane-68c243e7539d5ffd"]});
  const timing=await open("Crossing-Timing","timingBench");
  const pair=async()=>{
    const state=await evaluate("timingBench.state()");
    return {mode:state.mode,run_ids:[state.A.run_id,state.B.run_id]};
  };
  assert.equal((await pair()).mode,"qnx-2ms");
  await play(timing,"timingBench",8.8,11.04,7,"We moved only the cart's departure. In these two native runs one cart cleared the lane. The other touched a fork tine.",await pair());
  await evaluate("timingBench.choose('A',-1,'ordinary');timingBench.choose('B',-1,'zoned');timingBench.source('qnx-2ms');true");
  await play(timing,"timingBench",9.4,14.1,7,"The mapped rover yielded and docked. In a separate parked-cart trial the speed limit added three point eight seconds.",await pair());
  await evaluate("document.getElementById('late-case').click();true");
  assert.equal((await pair()).mode,"host-2ms");
  await play(timing,"timingBench",11.8,14.92,9,"Now the cart leaves five seconds later. In this host simulation the faster rover clears the crossing. The slower rover is still in its path.",await pair());
  await play(timing,"timingBench",14.92,16.4,6,"At fourteen point nine seconds the cart hit the slower rover's front right wheel. Both carried the same load.",await pair());
  const floor=await open("Floor-Trials","floorTrials");
  async function terrain(key,start,end,seconds,caption) {
    await evaluate("floorTrials.select("+JSON.stringify(key)+");true");
    const state=await evaluate("floorTrials.state()");
    assert.equal(state.key,key);
    await play(floor,"floorTrials",start,end,seconds,caption,{mode:"host",run_ids:[state.run_id]});
  }
  await terrain("seam-2ms",10.3,13.3,7,"A separate ground test puts a twelve-millimetre floor joint under the wheels. The forklift kept the load and docked.");
  await terrain("ramp-2ms",10.5,16.5,8,"The seven-percent ramp pitched the chassis about four degrees. Both runs crested it. Only the finer physics step met the docking criterion.");
  const bench=await open("Suspension-Lab","suspensionLab");
  const benchState=await evaluate("suspensionLab.select('2ms');suspensionLab.state()");
  await play(bench,"suspensionLab",1.4,4.6,9,"On a stationary rig the wheel supports reproduce a downhill grade. The front axle extends and the rear retracts. The locked deck pitches four degrees.",
    {mode:"host-bench",run_ids:[benchState.locked.run_id,benchState.active.run_id]});
  const scout=await open("Scout-Transfer","scoutDesk");
  async function measuredScout(group,key,folder,start,end,seconds,caption,observeAt){
    const state=await evaluate("scoutDesk.select("+JSON.stringify(group)+","+JSON.stringify(key)+",2);scoutDesk.state()");
    assert.equal(state.key,key);assert.equal(state.ms,2);assert.equal(state.src,folder);
    assert.ok(state.range[0]<=start&&state.range[1]>=end);
    const mission=folder+"/mission.json", data=JSON.parse(await readFile(mission,"utf8"));
    if(data.run_id)assert.equal(state.id,data.run_id);
    const archive=JSON.parse(gunzipSync(await readFile(path.join(folder,"poses.json.gz"))).toString());
    const witnesses=[];
    for(const t of observeAt){
      const shown=await evaluate("scoutDesk.seek("+t+");scoutDesk.state()");
      const observed=archive.frames.find(frame=>Math.abs(frame.time_s-shown.sample)<1e-9);
      assert.ok(observed&&shown.sample<=t+1e-9);assert.deepEqual(shown.links,archive.links||archive.link_order);
      assert.ok(observed.poses.every((pose,i)=>pose.every((v,j)=>Math.abs(v-shown.poses[i][j])<=5.01e-8)));
      const witness={requested_sim_s:t,pose_sample_s:shown.sample,phase:shown.phase,chassis_pose:shown.poses[0]};
      if(group==="pick"){
        const idx=shown.links.findIndex(k=>k==="specimen"||k==="sample");assert.ok(idx>=0);
        witness.sample_pose=shown.poses[idx];
      }
      witnesses.push(witness);
    }
    const positions=witnesses.map(w=>w.chassis_pose[0]);
    if(group==="passage")assert.ok(Math.max(...positions)-Math.min(...positions)>2.4);
    if(group==="recover")assert.ok(Math.abs(witnesses[0].chassis_pose[4]-witnesses.at(-1).chassis_pose[4])>.65);
    if(group==="pick"){
      assert.ok(witnesses.at(-1).sample_pose[0]-witnesses[0].sample_pose[0]>.10);
      assert.ok(Math.max(...witnesses.map(w=>w.sample_pose[2]))-witnesses[0].sample_pose[2]>.02);
    }
    const bindings={mode:"host-gazebo",source_folder:folder,mission_sha256:await sha(mission),witnesses,
      trace_sha256:data.artifact_sha256["trace.csv"],poses_sha256:data.artifact_sha256["poses.json.gz"]};
    assert.equal(await sha(path.join(folder,"trace.csv")),bindings.trace_sha256);
    assert.equal(await sha(path.join(folder,"poses.json.gz")),bindings.poses_sha256);
    capture.evidence.assets[mission]=bindings.mission_sha256;
    await play(scout,"scoutDesk",start,end,seconds,caption,bindings);
  }
  await measuredScout("passage","dispatch","results/balance-scout/dispatch-2ms",.01,26,10,
    "A separate host-controlled scout balances on two wheels. It drives through the narrow gap, stops at the inspection station, then reverses beneath the loaded carrier.",[1.5,7.0,12.8,20,26]);
  await measuredScout("recover","active-front","results/scout-righting/active-front-2ms",.01,5.4,9,
    "After a settled fall, both levers push against the floor. The scout retracts them and stands on the tires alone. Wheel torque alone left it on its front.",[1.2,2.1,2.6,4.92]);
  const placementFolder="results/scout-place/both-2ms", auditFile="results/scout-place/audit.json";
  const audit=JSON.parse(await readFile(auditFile,"utf8")), placement=audit.runs["both-2ms"];
  const checks=placement.checks;
  assert.equal(placement.run_id,"place-1061a9ea3330061e");
  assert.ok(checks.lifted&&checks.pads_bearing_load&&checks.unsupported_by_tables&&checks.traveled&&checks.supported_at_destination);
  assert.ok(!placement.placed&&!checks.withdrawn&&!checks.settled);
  assert.equal(placement.placed_receiver_contact_fraction,1);
  capture.evidence.assets[auditFile]=await sha(auditFile);
  await measuredScout("pick","transfer",placementFolder,3.3,18.3,8,
    "The two-wheel scout lifts a sample onto a second shelf. It leaves the sample there, but misses the required hand clearance.",
    [3.3,5.9,8.8,12.8,14.5,17.0,18.3]);
  capture.browser=info.product;assert.deepEqual(exceptions,[]);
});
await excerpt("submission/LoadWise-Rover.mp4",77,11,"The original rack experiment compared fixed and adaptive control on QNX. Low and centered cargo delivered faster with adaptation. Moving the load sideways gave mixed results.");
await excerpt("submission/LoadWise-Rover.mp4",156,8,"Open a recording and export its evidence. You can trace an outcome to the vehicle pose, control decision and exact simulation run.");
await writeFile(path.join(out,"capture.json"),JSON.stringify(capture,null,2)+"\n");
