// Runs the production planning functions and compiled module in Node. No VM connection.
import assert from "node:assert/strict";
import {spawnSync} from "node:child_process";
import {readFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import {createHash} from "node:crypto";

const root = fileURLToPath(new URL("../", import.meta.url));
const py = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");
const registration = spawnSync(py, ["-B", "-c", [
  "import json",
  "from operator_ui.aisle_planner import render, read, SITE, sha",
  "from runtime.square_dispatch import OUTPUT",
  "from gazebo_bridge.check_square_dispatch import audit",
  "saved=read(OUTPUT/'report.json')",
  "assert saved==audit(OUTPUT) and saved['site_sha256']==sha(SITE)",
  "print(json.dumps([render().decode(),saved]))"
].join("\n")], {cwd:root, encoding:"utf8",maxBuffer:2**21});
if (registration.status!==0) throw Error(registration.stderr||String(registration.error));
const [html,report]=JSON.parse(registration.stdout);
const src=html.split("<script>")[1].split("</script>")[0];
const pin=createHash("sha256").update(src).digest("base64");
assert(html.includes("'sha256-"+pin+"'"));
const source=name=>readFileSync(new URL("static/aisles/"+name,import.meta.url),"utf8").replaceAll("\r\n","\n");
const deployed=source("plan.min.js");
assert(deployed.length>0&&src.includes(deployed));
const prefix=src.slice(0,src.indexOf(deployed));
assert(prefix.startsWith('(() => {"use strict";')&&prefix.endsWith('";\n'));
const expose="site,wasm,kernel,solve,validateJob,calculate,spreadsheet,scenarioFile,restore,preset,newJob,parseLayout,customPlan,alternative,bottleneck,editExisting,exampleText,jobSheet,parseJobs,stress,stressSheet";
// Run the full archive, limits and independent shortest-path oracle twice.
for(const code of [source("plan.js"),deployed])verifyKernel(code);
function verifyKernel(code){
const core=Function("return "+prefix+code+"\nreturn {"+expose+"};})();")();
const {site,kernel,newJob,solve,preset,calculate,restore,spreadsheet,customPlan,alternative,bottleneck}=core;
const bytes=Buffer.from(core.wasm,"base64");
assert.equal(createHash("sha256").update(bytes).digest("hex"),site.kernel);
assert.deepEqual(WebAssembly.Module.imports(new WebAssembly.Module(bytes)),[]);
assert.equal(site.sha256,report.site_sha256);
assert.equal(report.cases.length,186);
let admitted=0,held=0;
function checkRecord(c) {
  const j=newJob(c.origin_station,c.destination,site.roles.findIndex(r=>r.id===c.vehicle));
  const r=solve(site,j,c.closed_edges.concat(c.door_open?[]:["ef_gate"]),c.input_age_ms);
  assert.equal(r.reason,c.reason,c.case);
  assert.equal(r.ok,c.decision==="ADMIT");
  assert.deepEqual(r.nodes,c.waypoints);
  if(c.edge_ids)assert.deepEqual(r.edges.map(e=>e.id),c.edge_ids);
  assert(Math.abs(r.distance-c.distance_m)<1e-8);
  assert(Math.abs(r.gap-c.min_clearance_m)<1e-8);
  if(r.ok)admitted++;else held++;
}
report.cases.forEach(checkRecord);
assert.equal(admitted,114);assert.equal(held,72);
const archive={admit:admitted,hold:held};
assert.equal(site.cases.length,4);
site.cases.forEach((c,i)=>{
  checkRecord(c);
  const plan=preset(i), row=calculate(plan).rows[0];
  assert.equal(row.record.seq,i+1);
  plan.jobs[0].width+=.001;
  assert.equal(calculate(plan).rows[0].record,null);
});
const early=preset(0);early.age=250;
assert(calculate(early).rows[0].test.ok);
early.age++;
assert.equal(calculate(early).rows[0].test.reason,"STALE_INPUT");
const detour=preset(1);
assert(Math.abs(calculate(detour).extra-488.4)<1e-8);
assert.equal(alternative(detour,calculate(detour).rows[0]).id,"ef_gate");
assert.equal(alternative(preset(2),calculate(preset(2)).rows[0]).id,"ef_gate");
const fresh=preset(0);
fresh.blocked=["shipping_east"];
fresh.jobs.push(newJob("packing","storage",1,5));
assert.equal(calculate(fresh).trips,17);

// Exercise the raw API independently of form validation. A bad link invalidates
// the entire prior graph until the next reset, including the previous answer.
assert(kernel.reset(2,.8,.1));
assert(kernel.aisle(0,1,6,1,0,0));
assert.equal(kernel.evaluate(1,0,0,1,7,1,0),0);
assert.equal(kernel.distance(),6);
assert.equal(kernel.aisle(0,1,Infinity,1,0,0),0);
assert.equal(kernel.evaluate(1,0,0,1,7,1,0),-1);
assert.equal(kernel.distance(),0);
assert.equal(kernel.point(0),-1);
assert.equal(kernel.reset(49,.8,.1),0);
assert.equal(kernel.reset(2,NaN,.1),0);
assert.equal(kernel.reset(2,.8,0),0);
assert(kernel.reset(2,1,.1));
assert.equal(kernel.aisle(0,2,5,2,0,1),0);
assert(kernel.reset(2,1,.1));
assert(kernel.aisle(0,1,5,2,0,1));
assert.equal(kernel.aisle(1,0,5,2,0,1),0);
assert(kernel.reset(2,1,.1));
assert(kernel.aisle(0,1,5,2,0,0));
assert.equal(kernel.evaluate(2,0,0,1,7,1,0),-1);

for(const bad of ["","=SUM(1),D,1,1","A,A,2,2","A,B,1,2\nB,A,1,3","A,B,0,1","A,B,-4,2","A,B,1,NaN",
  "A,B,5,1\nb,C,1,1","X,Y,1,0","A,B,1,1e9","A,B,1,2,3","A,B,+2,1","A,=1,2,2",
  "A,B,2,3\nC,<img src='xyz'>,3,4",Array.from({length:48},(_,i)=>i+","+(i+1)+",1,1").join("\n")]){
  assert.throws(()=>customPlan(bad),bad);
}
const sample=customPlan(core.exampleText);
sample.jobs[0].trips=6;
sample.blocked=["L1"];
const job2=newJob("p0","p3",0,10);
job2.width=2.21;
sample.jobs.push(job2);
const sum=calculate(sample);
assert.equal(sum.held,10);assert.equal(sum.matched,6);assert.equal(sum.extra,72);
assert.equal(sum.planned,192);assert.equal(sum.rows[0].record,null);
assert.equal(sum.rows[1].test.reason,"INSUFFICIENT_WIDTH");assert.equal(bottleneck(sample,sum.rows[1]),2.4);
const saved=JSON.parse(core.scenarioFile(sample));
assert.deepEqual(restore(saved),sample);
assert.equal(spreadsheet(sample),spreadsheet(restore(saved)));
for(const broken of [{kernel:"wrong"},{site:"wrong"},{age:-1},{age:""},{age:2.5},{jobs:[]},
                     {jobs:sample.jobs.concat(Array(24).fill(job2))},{blocked:["L5"]},{blocked:["L2","L2"]},
                     {jobs:[{...job2,width:Infinity}]},{jobs:[{...job2,to:"constructor"}]}])
  assert.throws(()=>restore({...saved,...broken}));
const changed=core.editExisting(sample,customPlan(core.exampleText.split("\n").slice(1).reverse().join("\n")));
assert(changed.updated);assert.deepEqual(changed.blocked,["L4"]);
assert.equal(calculate(changed).extra,72);
const tab=customPlan("from\tto\tlength_m\twidth_m\nStore 1\tPickup\t1.2\t1.04");
tab.jobs[0].width=.8;
assert.equal(calculate(tab).planned,1.2);
tab.jobs[0].width=.801;
assert.equal(calculate(tab).held,1);
const chain=customPlan(Array.from({length:47},(_,i)=>i+","+(i+1)+",1,1").join("\n"));
assert.equal(calculate(chain).rows[0].test.nodes.length,48);

// Independent all-pairs distances with no shared routing code. The generated
// networks exercise ties, closures, disconnected paths and side-gap equality.
let seed=20261212, checked=0, admittedLocal=0, blockedLocal=0;
function rand(n){
  seed=(Math.imul(1664525,seed)+1013904223)>>>0;
  return Math.floor(n*seed/(2**32));
}
function distances(layout,job,closed,ignoreWidth){
  const keys=Object.keys(layout.points), n=keys.length;
  const d=keys.map((_,i)=>keys.map((_,j)=>i===j?0:Infinity));
  for(const e of layout.links){
    if(closed.includes(e.id)||(!ignoreWidth&&e.width+1e-10<job.width+2*job.margin))continue;
    const a=keys.indexOf(e.a), b=keys.indexOf(e.b);
    d[a][b]=d[b][a]=e.length;
  }
  for(let k=0;k<n;k++)for(let i=0;i<n;i++)for(let j=0;j<n;j++)d[i][j]=Math.min(d[i][j],d[i][k]+d[k][j]);
  return d;
}
for(let t=0;t<64;t++){
  const n=3+rand(8),lines=[];
  for(let i=0;i<n;i++)for(let k=i+1;k<n;k++){
    if(i+1!==k&&rand(3))continue;
    lines.push([i,k,rand(10)+1,(7+rand(13))/10].join(","));
  }
  const {layout}=customPlan(lines.join("\n"));
  const closed=layout.links.filter(()=>rand(5)===0).map(e=>e.id);
  const j={...newJob(),width:(5+rand(7))/10,margin:(1+rand(2))/10};
  const open=distances(layout,j,[],false),active=distances(layout,j,closed,false),wide=distances(layout,j,closed,true);
  for(let a=0;a<n;a++)for(let b=0;b<n;b++)if(a!==b){
    const test=solve(layout,{...j,from:"p"+a,to:"p"+b},closed,250);
    checked++;
    if(isFinite(active[a][b])){
      assert(test.ok);
      assert.equal(test.distance,active[a][b]);
      admittedLocal++;
    }else{
      assert(!test.ok);
      assert.equal(test.reason,isFinite(wide[a][b])?"INSUFFICIENT_WIDTH":isFinite(open[a][b])?"AISLE_CLOSED":"NO_CLEAR_ROUTE");
      blockedLocal++;
    }
  }
}
assert(checked>1500&&admittedLocal>0&&blockedLocal>0);
const max=[];
for(let i=0;max.length<97;i++)for(let k=i+1;k<48&&max.length<97;k++)max.push([i,k,1,2].join(","));
assert.throws(()=>customPlan(max.join("\n")));
const full=customPlan(max.slice(0,96).join("\n"));
full.jobs=Array.from({length:24},()=>({...full.jobs[0],trips:100000}));
assert.equal(calculate(restore(JSON.parse(core.scenarioFile(full)))).trips,2400000);

const initial=customPlan(core.exampleText);
const shift=core.parseJobs(initial,"from,to,trips,loaded_width_m,gap_m\nReceiving,Packing,6,1.26,0.16\nReceiving,Junction,4,1.86,0.12\nWest,Packing,3,2.01,0.12\n");
assert.deepEqual(core.parseJobs(shift,core.jobSheet(shift)),shift);
assert.equal(calculate(shift).matched,10);assert.equal(calculate(shift).held,3);
assert.equal(calculate(shift).planned,168);
const ranking=core.stress(shift);
assert.deepEqual(ranking[0],{id:"L1",name:"Receiving – Junction",held:4,detoured:6,extra:72,affected:[1,2]});
assert.equal(core.stressSheet(shift).trim().split(/\r\n/).length,5);
assert.equal(core.stress({...shift,age:251}).filter(r=>r.held||r.detoured).length,0);
assert.equal(core.stress({...shift,blocked:["L1"]}).length,3);
assert.equal(core.parseJobs(initial,"Receiving\tPacking\t1\t.6\t.12").jobs[0].trips,1);
for(const bad of ["","Receiving,Packing,1,.8","A,Packing,1,2,3","Receiving,Receiving,1,1,1",
  "Receiving,Packing,0,1,1","Receiving,Packing,2.7,1,1","Receiving,Packing,1,1,0","Receiving,Packing,=3,1,1",
  "Receiving,Packing,1,1,1\n".repeat(25)])assert.throws(()=>core.parseJobs(initial,bad));
assert.throws(()=>core.parseJobs(detour,core.jobSheet(shift)));
const natural=core.parseJobs(customPlan("\u0e04\u0e25\u0e31\u0e07,Test,2,1.4"),"\u0e04\u0e25\u0e31\u0e07,Test,1,0.6,0.1");
assert.equal(calculate(natural).planned,2);
function verifyStress(plan){
  const baseline=calculate(plan),list=core.stress(plan,baseline);
  assert.equal(list.length,plan.layout.links.length-plan.blocked.length);
  for(const [i,item] of list.entries()){
    if(i>0)assert(list[i-1].held>item.held||list[i-1].held===item.held&&list[i-1].extra>=item.extra);
    const after=calculate({...plan,blocked:[...plan.blocked,item.id]});
    assert.equal(item.held,after.held-baseline.held);
    let change=0,longer=0;
    for(const [k,row]of after.rows.entries())if(row.test.ok){
      const delta=row.test.distance-baseline.rows[k].test.distance;
      if(delta>1e-8)longer+=row.j.trips;
      change+=row.j.trips*delta;
    }
    assert(Math.abs(change-item.extra)<1e-7);
    assert.equal(longer,item.detoured);
  }
}
[detour,shift,chain,full,{...shift,blocked:["L1"]}].forEach(verifyStress);

console.log(JSON.stringify({nativeArchive:report.cases.length,presenter:site.cases.length,archive,presenterAdmits:admitted-archive.admit,presenterHolds:held-archive.hold,
  generatedChecks:checked,admittedLocal,blockedLocal,sha256:site.kernel,source:code===deployed?"published":"readable"}));
}
