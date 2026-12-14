// All customer data and computation stay in this document. The module has no imports.
const kernel = new WebAssembly.Instance(
  new WebAssembly.Module(Uint8Array.from(atob(wasm), c => c.charCodeAt(0)))
).exports;
const MAX_JOBS = 24, MAX_EDGES = 96, MAX_POINTS = 48;
const DEMO = "Transfer Court", FORMAT = "loadwise-aisle-plan/1";
const titles = {storage:"Storage A",conveyor:"Conveyor B",service:"Service C",
  packing:"Packing D",dispatch:"Outbound E",shipping:"Shipping F"};
const exampleText = "from,to,length_m,width_m\nReceiving,Junction,12,2.2\nJunction,Packing,8,1.8\nReceiving,West,14,2.4\nWest,Packing,18,2.2";
const scenarioNames = ["Open gate","Close gate","Block both","Stale input"];
const names = {ef_gate:"E–F gate",shipping_east:"East entrance to F",outbound_court:"E to central road",
  outbound_west:"West entrance to E",outbound_approach:"E approach",scout_dock:"Service bay aisle",
  conveyor_dock:"Conveyor aisle",shelf_dock:"Storage aisle",packing_dock:"Packing aisle"};
const reasonText = {
  INCOMPATIBLE:"The destination does not accept this vehicle. Change the vehicle or destination.",
  STALE_INPUT:"The observation is older than "+site.ageLimit+" ms. Check for a fresh reading before planning again.",
  NO_CLEAR_ROUTE:"No open path connects these stations. Check the aisle connections.",
  DOOR_CLOSED:"The gate and the other route are unavailable. Reopen an entrance or choose another destination.",
  AISLE_CLOSED:"A closed aisle cuts this route. Reopen a connection or change the trip.",
  INSUFFICIENT_WIDTH:"There is a path, but the loaded vehicle needs more width. Check the narrow points or another vehicle."
};
function requireValue(condition,message) { if(!condition) throw new Error(message); }
function bounded(x,min,max,label,integer=false) {
  const n=Number(x);
  requireValue((typeof x==="number"||typeof x==="string"&&/^(?:\d+(?:\.\d*)?|\.\d+)$/.test(x.trim()))&&
    Number.isFinite(n)&&n>=min&&n<=max&&(!integer||Number.isInteger(n)),
    label+" must be "+(integer?"a whole number ":"")+"between "+min+" and "+max+".");
  return n;
}
function cleanName(x) {
  const value=x.trim().normalize("NFC");
  requireValue(/^[\p{L}\p{N}][\p{L}\p{N}\p{M} _./()&'-]{0,35}$/u.test(value),
    "Use 1–36 characters per location, starting with a letter or number. Omit commas and spreadsheet formulas.");
  return value;
}
function table(raw,header) {
  const lines=raw.replace(/^\uFEFF/,"").trim().split(/\r\n?|\n/);
  const delimiter=lines[0].includes("\t")?"\t":",";
  const fields=line=>line.split(delimiter).map(c=>c.trim().replace(/^"([^"]*)"$/,"$1"));
  if(fields(lines[0]).join(",").toLowerCase()===header) lines.shift();
  return lines.map(fields);
}
function parseLayout(raw) {
  requireValue(typeof raw==="string"&&raw.length<=32768,"Use a smaller aisle list (32,768 characters maximum).");
  const lines=table(raw,"from,to,length_m,width_m");
  requireValue(lines.length>0&&lines.length<=MAX_EDGES,"Enter 1–96 two-way aisles.");
  const points={},stops={},links=[],ids=new Map(),seen=new Set();
  function point(raw) {
    const name=cleanName(raw),key=name.toLowerCase();
    if(!ids.has(key)) {
      const id="p"+ids.size;
      ids.set(key,id); points[id]=null;
      stops[id]={id,name,node:id,vehicles:site.roles.map(r=>r.id)};
    }
    const id=ids.get(key);
    requireValue(stops[id].name===name,"Use the same spelling for "+stops[id].name+".");
    return id;
  }
  lines.forEach((f,i)=>{
    try {
      requireValue(f.length===4,"Enter From, To, length in metres and clear width in metres.");
      const a=point(f[0]),b=point(f[1]),pair=[a,b].sort().join("/");
      requireValue(a!==b,"Use different endpoints.");
      requireValue(!seen.has(pair),"This two-way aisle already exists. Add a junction for a second path.");
      seen.add(pair);
      links.push({id:"L"+(i+1),a,b,gate:false,
        length:bounded(f[2],0.01,100000,"Length (m)"),width:bounded(f[3],0.05,50,"Width (m)")});
    } catch(e) {throw new Error("Aisle "+(i+1)+" · "+e.message);}
  });
  requireValue(ids.size<=MAX_POINTS,"Use at most 48 locations.");
  return {points,stops,links,custom:true};
}
function label(layout,key) {return layout.custom?layout.stops[key].name:titles[key];}
function laneName(layout,e) {
  if(layout.custom) return label(layout,e.a)+" – "+label(layout,e.b);
  return names[e.id]||e.id.replaceAll("_"," ").replace(/^lo /,"South ").replace(/^hi /,"North ")
    .replace(/\b(ej|arcade|court|dock)\b/g,m=>m==="ej"?"junction":m).replace(/\b\w/g,c=>c.toUpperCase());
}
function newJob(from="dispatch",to="shipping",role=0,trips=1) {
  return {from,to,role,trips,width:site.roles[role].width_m,margin:site.roles[role].margin_m};
}
const sampleJobs="from,to,trips,loaded_width_m,gap_m\nReceiving,Packing,6,1.26,0.16\nReceiving,Junction,4,1.86,0.12\nWest,Packing,3,2.01,0.12\n";
function referenceName(value){
  if(value===undefined||value==="")return "";
  requireValue(typeof value==="string"&&value.length<=36,"Use at most 36 characters for the shift name.");
  const name=value.trim().normalize("NFC");
  if(name)try{cleanName(name);}catch{throw Error("Start the shift name with a letter or number. Use plain text without commas.");}
  return name;
}
function preset(i) {
  const c=site.cases[i];
  return {raw:null,layout:site,jobs:[newJob(c.origin_station,c.destination,0,12)],
    blocked:c.closed_edges.concat(c.door_open?[]:["ef_gate"]),age:c.input_age_ms};
}
function customPlan(raw) {
  const layout=parseLayout(raw),first=layout.links[0],last=layout.links.at(-1);
  return {raw,layout,jobs:[newJob(first.a,first.a===last.b?first.b:last.b)],blocked:[],age:0};
}
function validateJob(layout,j) {
  requireValue(j&&typeof j.from==="string"&&typeof j.to==="string"&&Object.hasOwn(layout.stops,j.from)&&
    Object.hasOwn(layout.stops,j.to)&&j.from!==j.to,"Choose two different locations.");
  const role=bounded(j.role,0,site.roles.length-1,"Vehicle index",true);
  requireValue(layout.stops[j.from].vehicles.includes(site.roles[role].id),"Choose a vehicle based at this pickup.");
  return {role,from:j.from,to:j.to,width:bounded(j.width,0.05,6,"Loaded width (m)"),
    margin:bounded(j.margin,0.01,2,"Side gap (m)"),trips:bounded(j.trips,1,100000,"Trips",true)};
}
function restore(value) {
  requireValue(value?.schema===FORMAT&&value.kernel===site.kernel&&value.site===site.sha256,
    "Use a LoadWise plan saved with this survey and route engine.");
  const layout=value.raw===null?site:parseLayout(value.raw);
  requireValue(Array.isArray(value.jobs)&&value.jobs.length>=1&&value.jobs.length<=MAX_JOBS,"Check the job count.");
  requireValue(Array.isArray(value.blocked)&&value.blocked.length<=layout.links.length&&
    new Set(value.blocked).size===value.blocked.length&&value.blocked.every(id=>layout.links.some(e=>e.id===id)),"Check the closed aisles.");
  const reference=referenceName(value.reference);
  return {layout,raw:value.raw,...(reference?{reference}:{}),jobs:value.jobs.map(j=>validateJob(layout,j)),blocked:[...value.blocked],
          age:bounded(value.age,0,60000,"Observation age (ms)",true)};
}
function reasonFromRecord(layout,j,answer,blocked,age) {
  if(layout.custom||j.width!==site.roles[j.role].width_m||j.margin!==site.roles[j.role].margin_m)return null;
  return site.cases.find(c=>{
    const closed=c.closed_edges.concat(c.door_open?[]:["ef_gate"]);
    return c.vehicle===site.roles[j.role].id&&c.origin_station===j.from&&c.destination===j.to&&
      c.input_age_ms===age&&closed.length===blocked.length&&closed.every(id=>blocked.includes(id))&&
      c.reason===answer.reason&&c.waypoints.join(",")===answer.nodes.join(",")&&
      Math.abs(c.distance_m-answer.distance)<1e-8&&Math.abs(c.min_clearance_m-answer.gap)<1e-8;
  })||null;
}
function solve(layout,j,blocked,age) {
  // Invoke the compiled C++ for *every* evaluation. The four recordings
  // annotate exact matches afterwards and are never a source of answers.
  const keys=Object.keys(layout.points),index=new Map(keys.map((key,i)=>[key,i]));
  const a=layout.stops[j.from],b=layout.stops[j.to];
  const accepted=site.roles.reduce((mask,r,i)=>b.vehicles.includes(r.id)?mask|(1<<i):mask,0);
  const fail="The route calculation failed. Check the input before proceeding.";
  requireValue(kernel.reset(keys.length,j.width,j.margin),fail);
  let door=1;
  for(const e of layout.links){
    const closed=blocked.includes(e.id);
    if(e.gate&&closed) door=0;
    requireValue(kernel.aisle(index.get(e.a),index.get(e.b),e.length,e.width,+e.gate,+(closed&&!e.gate)),fail);
  }
  const status=kernel.evaluate(layout.links.length,j.role,index.get(a.node),index.get(b.node),accepted,door,age);
  requireValue(status>=0&&status<site.reasons.length,fail);
  const nodes=Array.from({length:kernel.size()},(_,i)=>keys[kernel.point(i)]);
  const edges=nodes.slice(1).map((v,i)=>layout.links.find(e=>e.a===v&&e.b===nodes[i]||e.a===nodes[i]&&e.b===v));
  const distance=kernel.distance(), gap=kernel.clearance();
  if(status===0){
    requireValue(nodes[0]===a.node&&nodes.at(-1)===b.node&&edges.length>0&&
      edges.every(e=>e&&!blocked.includes(e.id)&&(e.width-j.width)/2+1e-10>=j.margin)&&
      Math.abs(edges.reduce((s,e)=>s+e.length,0)-distance)<1e-7&&
      Math.abs(Math.min(...edges.map(e=>(e.width-j.width)/2))-gap)<1e-8,fail);
  }else requireValue(!nodes.length&&distance===0&&gap===0,fail);
  return {reason:site.reasons[status],ok:status===0,nodes,edges,distance,gap};
}
function calculate(plan) {
  const {layout,age,blocked}=plan;
  let trips=0,held=0,extra=0,planned=0,matched=0;
  const rows=plan.jobs.map(job=>{
    const j=validateJob(layout,job), base=solve(layout,j,[],0),test=solve(layout,j,blocked,age);
    const record=reasonFromRecord(layout,j,test,blocked,age);
    const delta=test.ok&&base.ok?(test.distance-base.distance)*j.trips:null;
    trips+=j.trips;
    if(test.ok) planned+=test.distance*j.trips;
    else held+=j.trips;
    if(delta!==null) {extra+=delta;matched+=j.trips;}
    return {j,test,base,record,delta};
  });
  return {rows,trips,held,extra,planned,matched};
}
const number=(x,d=2)=>x.toLocaleString("en-US",{minimumFractionDigits:d,maximumFractionDigits:d});
const precise=x=>Number(x.toFixed(8));
function routeText(layout,r) {
  return r.nodes.map(key=>layout.custom?label(layout,key):key).join(" → ");
}
function scenarioFile(plan){
  return JSON.stringify({schema:FORMAT,site:site.sha256,kernel:site.kernel,reference:plan.reference||undefined,raw:plan.raw,
    jobs:plan.jobs,blocked:plan.blocked,age:plan.age},null,2)+"\n";
}
function quoteCSV(value) {
  return '"'+String(value).replaceAll('"','""')+'"';
}
// For the selected job, test each single reopening and rank only admitted paths.
// This is a counterfactual total for the same one-way trips, not an actuator.
function alternative(plan,row) {
  if(!plan.blocked.length||plan.age>site.ageLimit||row.test.reason==="INCOMPATIBLE")return null;
  if(row.test.ok&&row.delta<1e-8)return null;
  let best=null;
  for(const id of plan.blocked){
    const route=solve(plan.layout,row.j,plan.blocked.filter(k=>k!==id),plan.age);
    if(!route.ok||row.test.ok&&route.distance>=row.test.distance-1e-8)continue;
    if(!best||route.distance<best.distance-1e-8)
      best={id,name:laneName(plan.layout,plan.layout.links.find(e=>e.id===id)),distance:route.distance};
  }
  return best;
}
// A width diagnostic only. The actual test result always retains the entered gap.
function bottleneck(plan,row) {
  if(row.test.reason!=="INSUFFICIENT_WIDTH")return null;
  const {layout,blocked}=plan, groups=new Map(Object.keys(layout.points).map(k=>[k,k]));
  const from=layout.stops[row.j.from].node,to=layout.stops[row.j.to].node;
  for(const e of [...layout.links].sort((a,b)=>b.width-a.width)){
    if(blocked.includes(e.id))continue;
    const a=groups.get(e.a),b=groups.get(e.b);
    if(a===b)continue;
    for(const [k,v] of groups)if(v===b)groups.set(k,a);
    if(groups.get(from)===groups.get(to))return e.width;
  }
  return null;
}
function editExisting(old,plan){
  if(!old.layout.custom)return plan;
  // Only two-way connections that still exist can inherit a closure.
  const point=new Map(Object.values(plan.layout.stops).map(s=>[s.name,s.id]));
  const rename=id=>point.get(label(old.layout,id));
  const jobs=old.jobs.map(j=>({...j,from:rename(j.from),to:rename(j.to)}));
  const blocked=old.blocked.map(id=>{
    const {a,b}=old.layout.links.find(l=>l.id===id),x=rename(a),y=rename(b);
    return plan.layout.links.find(l=>l.a===x&&l.b===y||l.a===y&&l.b===x)?.id;
  });
  if(jobs.every(j=>j.from&&j.to)&&blocked.every(Boolean))return {...plan,jobs,blocked,age:old.age,reference:old.reference,updated:true};
  return plan;
}

function spreadsheet(plan) {
  const {rows}=calculate(plan),{layout,age,blocked}=plan;
  const list=[["job","layout","from","to","one_way_trips","profile","loaded_width_m","required_gap_per_side_m",
    "input_age_ms","closed_aisles","open_fresh_result","open_m_per_trip","scenario_result","scenario_m_per_trip",
    "min_gap_per_side_m","scenario_m_for_job","extra_m_for_comparable_trips","trips_held","path","narrowest_on_route","opening_m","widest_path_min_m_if_held","single_reopening","m_per_trip_after_reopening",
    "calculation","matching_qnx_run","matching_qnx_seq","kernel_sha256","scope","shift_name"]];
  rows.forEach(({j,test,base,record,delta},i)=>{
    const option=alternative(plan,rows[i]),limit=bottleneck(plan,rows[i]);
    const section=test.edges.reduce((p,e)=>!p||e.width<p.width?e:p,null);
    list.push([i+1,layout.custom?"User aisles":DEMO,label(layout,j.from),label(layout,j.to),j.trips,
      layout.custom?"User vehicle":site.roles[j.role].name,j.width,j.margin,age,
      layout.links.filter(e=>blocked.includes(e.id)).map(e=>laneName(layout,e)).join(" | "),
      base.reason,base.ok?precise(base.distance):"",test.reason,test.ok?precise(test.distance):"",
      test.ok?precise(test.gap):"",test.ok?precise(test.distance*j.trips):"",delta==null?"":precise(delta),
      test.ok?0:j.trips,routeText(layout,test),section?laneName(layout,section):"",section?.width??"",limit??"",
      option?.name??"",option?precise(option.distance):"","Local C++ / WebAssembly",record?site.run:"",record?.seq??"",
      site.kernel,"Geometric comparison only. No turns, traffic, payload dynamics or machine authorization.",plan.reference||""]);
  });
  return csv(list);
}

const JOB_HEADER="from,to,trips,loaded_width_m,gap_m";
function jobSheet(plan) {
  requireValue(plan.layout.custom,"Open an aisle list before importing jobs.");
  return [JOB_HEADER,...plan.jobs.map(j=>[label(plan.layout,j.from),label(plan.layout,j.to),j.trips,
    j.width,j.margin].join(","))].join("\r\n")+"\r\n";
}
function parseJobs(plan,raw) {
  const {layout}=plan;
  requireValue(layout.custom&&typeof raw==="string"&&raw.length<=32768,"Use a smaller job list.");
  const rows=table(raw,JOB_HEADER);
  requireValue(rows.length>=1&&rows.length<=MAX_JOBS,"Enter 1–24 jobs.");
  const ids=new Map(Object.values(layout.stops).map(x=>[x.name,x.id]));
  const jobs=rows.map((row,i)=>{
    try{
      requireValue(row.length===5,"Use two locations, trips, loaded width and gap per side.");
      const [a,b,trips,width,margin]=row;
      for(const key of [a,b])requireValue(ids.has(cleanName(key)),"Use a location from this layout. Check the spelling and case.");
      return validateJob(layout,{from:ids.get(cleanName(a)),to:ids.get(cleanName(b)),role:0,trips,width,margin});
    }catch(e){throw new Error("Job "+(i+1)+" · "+e.message);}
  });
  return {...plan,jobs};
}

// Compare each additional closure to the current condition. An unused link
// cannot improve a positive-length shortest path by disappearing. Held trips
// cannot reappear either, so neither case requires another call to the kernel.
function stress(plan,results=calculate(plan)) {
  const {layout,age,blocked}=plan;
  const open=layout.links.filter(e=>!blocked.includes(e.id));
  return open.map(e=>{
    let held=0,detoured=0,extra=0;
    const affected=[];
    results.rows.forEach(({j,test},i)=>{
      if(!test.ok||!test.edges.includes(e))return;
      const route=solve(layout,j,[...blocked,e.id],age);
      if(!route.ok)held+=j.trips;
      else if(route.distance>test.distance+1e-8){
        extra+=(route.distance-test.distance)*j.trips;
        detoured+=j.trips;
      }else return;
      affected.push(i+1);
    });
    return {id:e.id,name:laneName(layout,e),held,detoured,extra,affected};
  }).sort((a,b)=>b.held-a.held||b.extra-a.extra||b.detoured-a.detoured);
}
function stressSheet(plan) {
  const baseline=calculate(plan),open=stress(plan,baseline);
  const rows=[["aisle_id","additional_closure","already_closed","input_age_ms","current_trips_with_route","currently_held",
    "new_holds","trips_with_longer_route","extra_m_on_routable_trips","affected_job_numbers","kernel_sha256","scope","shift_name"]];
  const blocked=plan.layout.links.filter(e=>plan.blocked.includes(e.id)).map(e=>laneName(plan.layout,e)).join(" | ");
  for(const x of open)rows.push([x.id,x.name,blocked,plan.age,baseline.matched,baseline.held,x.held,x.detoured,
    precise(x.extra),x.affected.join(" | "),site.kernel,"One more closure per row. Local geometry only.",plan.reference||""]);
  return csv(rows);
}
function csv(rows) {
  return "\uFEFF"+rows.map(columns=>columns.map(quoteCSV).join(",")).join("\r\n")+"\r\n";
}
