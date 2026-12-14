// Save the original, empty application. No worksheet data is embedded in this download.
const offline="<!doctype html>\n"+document.documentElement.outerHTML;
const $=id=>document.getElementById(id);
const on=(id,type,fn)=>$(id).addEventListener(type,fn);
const text=(id,value)=>$(id).textContent=value;
const elem=(kind,cls,value)=>{
  const node=document.createElement(kind);
  if(cls)node.className=cls;
  if(value!==undefined)node.textContent=value;
  return node;
};
const gapText=x=>Number(x.toFixed(8)).toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:8,useGrouping:false})+" m";
const asMetres=x=>number(x)+" m";
const signed=x=>(x>1e-8?"+":"")+asMetres(x);
const choices=(node,options,value)=>{
  node.replaceChildren(...options.map(([key,title])=>new Option(title,key)));
  node.value=value;
};
let state=preset(1),active=0,focusId="ef_gate",dirty=false,invalid=false,replacePlan=null;
const current=()=>state.jobs[active];
const mapFrame=$("viewport");
function announce(msg="",ok=false){
  text("message",msg);$("message").hidden=!msg;$("message").toggleAttribute("data-ok",ok);
}
function download(name,bytes,type){
  const a=elem("a");
  a.href=URL.createObjectURL(new Blob([bytes],{type}));a.download=name;
  document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(a.href),30000);
}
function applyLayout(){
  const {layout}=state;
  $("presets").hidden=!!layout.custom;
  $("sampleShift").hidden=!!layout.custom;
  $("reference").value=state.reference||"";
  $("editLayout").hidden=!layout.custom;
  $("useLayout").hidden=!!layout.custom;
  $("useJobs").hidden=!layout.custom;
  $("profileField").hidden=layout.custom;
  text("layoutName",layout.custom?"My aisles":DEMO);
  text("scale",layout.custom?"Diagram":"Schematic");
  choices($("aisle"),layout.links.map(e=>[e.id,laneName(layout,e)]),focusId);
  mapFrame.scrollTo(0,0);
}
function jobInputs(){
  const {layout}=state,j=current();
  const stops=Object.keys(layout.stops).sort((a,b)=>layout.custom?0:layout.stops[a].department.localeCompare(layout.stops[b].department));
  const names=stops.map(key=>[key,label(layout,key)]);
  text("jobTitle","Job "+String(active+1).padStart(2,"0"));
  choices($("from"),names,j.from);
  choices($("to"),names.filter(([key])=>key!==j.from),j.to);
  choices($("vehicle"),site.roles.map((r,i)=>[i,({carrier:"Carrier",forklift:"Forklift",scout:"Scout"})[r.id]||r.name]).filter(([i])=>layout.stops[j.from].vehicles.includes(site.roles[i].id)),j.role);
  $("width").value=j.width;$("gap").value=j.margin;
  $("trips").value=j.trips;$("age").value=state.age;
}
function showClosures(){
  const {layout,blocked,age}=state;
  const closed=blocked.map(id=>laneName(layout,layout.links.find(l=>l.id===id)));
  const focused=layout.links.find(e=>e.id===focusId);
  $("aisle").value=focusId;
  text("aisleSize",asMetres(focused.length)+" long · "+gapText(focused.width)+" wide");
  text("toggleAisle",blocked.includes(focusId)?"Reopen aisle":"Close aisle");
  $("clear").disabled=blocked.length===0;
  text("closed",closed.length?"Closed · "+closed.join(" / "):"");
  Array.from($("presets").children).forEach((b,i)=>{
    const s=preset(i);
    b.setAttribute("aria-pressed",String(age===s.age&&s.blocked.length===blocked.length&&s.blocked.every(id=>blocked.includes(id))));
  });
}
function recommendation(row){
  const option=alternative(state,row), limit=bottleneck(state,row);
  const {j,test}=row;
  const name=j.from===j.to?"":label(state.layout,j.from)+" → "+label(state.layout,j.to);
  text("mobileJob",name);
  text("mobileImpact",test.ok?(row.delta>1e-8?signed(row.delta)+" over "+number(j.trips,0)+(j.trips===1?" trip":" trips"):asMetres(test.distance)+" / trip"):$("verdict").textContent);
  text("note","");
  if(option){
    text("note","If "+option.name+" reopens, this job has a "+asMetres(option.distance)+" route.");
    text("compare","Try reopening →");
    $("compare").onclick=()=>{
      state.blocked=state.blocked.filter(k=>k!==option.id);
      focusId=option.id;dirty=true;recalculate();$("toggleAisle").focus({preventScroll:true});
    };
  }else if(limit!=null){
    text("note","The widest path narrows to "+gapText(limit)+". Required opening "+gapText(j.width+2*j.margin)+
      ". Width shortfall "+gapText(j.width+2*j.margin-limit)+".");
  }else if(test.reason==="STALE_INPUT"){
    text("note","Entered age "+state.age+" ms. The limit for this scenario is "+site.ageLimit+" ms.");
    text("compare","Test fresh input →");
    $("compare").onclick=()=>{$("age").value=0;dirty=true;recalculate();$("age").focus();};
  }else if(row.test.ok){
    text("note","Narrowest opening "+gapText(Math.min(...test.edges.map(e=>e.width)))+". Required "+gapText(j.width+2*j.margin)+".");
  }
  $("compare").hidden=!option&&test.reason!=="STALE_INPUT";
  $("advice").hidden=!$("note").textContent;
}

function centerAisle(){
  const area=mapFrame.getBoundingClientRect(),node=$("diagram").querySelector(".selected-link");
  if(!node)return;
  const line=node.getBoundingClientRect();
  mapFrame.scrollBy((line.x+line.width/2)-(area.x+area.width/2),(line.y+line.height/2)-(area.y+area.height/2));
}
function inspect(row){
  const {test,j}=row,{layout}=state;
  const list=$("steps");list.replaceChildren();
  $("itinerary").hidden=!test.ok;
  if(!test.ok)return;
  text("pathDescription","Inspect "+test.edges.length+(test.edges.length===1?" aisle":" aisles")+" on this route");
  test.edges.forEach((e,i)=>{
    const name=layout.custom?label(layout,test.nodes[i])+" → "+label(layout,test.nodes[i+1]):laneName(layout,e);
    const pick=elem("button",null,(i+1)+". "+name);
    pick.append(elem("span",null,asMetres(e.length)+" long · "+gapText(e.width)+" wide · "+gapText((e.width-j.width)/2)+" per side"));
    pick.onclick=()=>{
      focusId=e.id;recalculate();centerAisle();
      $("aisle").focus({preventScroll:true});document.querySelector(".map").scrollIntoView({block:"start"});
    };
    list.append(pick);
  });
}

function verdict(row){
  const {j,base,test,record,delta}=row,{layout}=state;
  const required=j.width+2*j.margin;
  text("profileHint","Needs "+gapText(required)+" clear. "+(layout.custom?"Check the settings against your vehicle and its load.":"Include load overhang in the width."));
  const detour=delta>1e-8;
  text("verdict",test.ok?(detour?"Detour · ":"Open · ")+asMetres(test.distance)+" per trip":"Hold · "+({
    DOOR_CLOSED:"No entrance", INCOMPATIBLE:"Wrong vehicle", INSUFFICIENT_WIDTH:"Too narrow",
    STALE_INPUT:"Refresh needed", AISLE_CLOSED:"Aisle closed", NO_CLEAR_ROUTE:"Disconnected"})[test.reason]);
  let why;
  if(test.ok){
    why=detour?"Extra "+asMetres(test.distance-base.distance)+" per trip, "+asMetres(delta)+" over "+number(j.trips,0)+(j.trips===1?" trip.":" trips."):
      "Same distance as the open layout. "+asMetres(test.distance*j.trips)+" for this job.";
  }else why=reasonText[test.reason];
  text("why",why);
  $("desk").dataset.state=test.ok?"ok":"hold";
  const longest=Math.max(test.distance,base.distance,.01);
  for(const [key,answer] of [["old",base],["new",test]]){
    text(key+"Metres",answer.ok?asMetres(answer.distance):"Held");
    $(key+"Bar").style.width=(100*answer.distance/longest)+"%";
  }
  const section=test.edges.reduce((p,e)=>!p||p.width>e.width?e:p,null);
  text("tightest",test.ok?"Tightest · "+laneName(layout,section)+" · "+gapText(test.gap)+" per side":
        "No distance assigned for "+(j.trips===1?"this trip.":"these "+number(j.trips,0)+" trips."));
  text("source",record?"QNX match #"+record.seq+" ↗":"Compare with QNX");
  recommendation(row);inspect(row);
  text("planTitle",label(layout,j.from)+" to "+label(layout,j.to)+". "+$("verdict").textContent+". "+$("closed").textContent);
}
function summarize(results){
  const {layout,jobs}=state;
  const {trips,held,planned,extra,matched,rows}=results;
  text("feasible",number(trips-held,0)+" / "+number(trips,0));
  text("held",number(held,0));$("held").toggleAttribute("data-alert",held>0);
  text("planned",trips>held?asMetres(planned):"—");
  text("extra",matched?signed(extra):"—");
  text("accounting",matched?"Compared with all aisles open and fresh data. Held trips are excluded from both distances.":
       "No trips to compare. Held jobs have no planned distance.");
  const heldOpen=rows.reduce((n,r)=>n+(r.base.ok?0:r.j.trips),0);
  if(held)text("accounting",number(heldOpen,0)+" held with all aisles open and fresh input. "+number(held-heldOpen,0)+
    " more held in this plan. "+(matched?"Distances exclude holds.":"No trips to compare."));
  const list=$("rows");
  list.replaceChildren();
  for(const [i,{j,test}] of rows.entries()){
    const row=elem("div","jobRow"+(i===active?" current":""));
    const pick=elem("button",null,(i+1)+" · "+label(layout,j.from)+" → "+label(layout,j.to));
    if(i===active)pick.setAttribute("aria-current","true");
    pick.onclick=()=>{active=i;jobInputs();recalculate();$("from").focus({preventScroll:true});
      document.querySelector(".mainGrid").scrollIntoView({block:"start"});};
    const remove=elem("button","remove","Remove");
    remove.setAttribute("aria-label","Remove job "+(i+1));remove.disabled=jobs.length<2;
    remove.onclick=()=>{
      jobs.splice(i,1);dirty=true;
      active=Math.min(jobs.length-1,active-(i<active?1:0));jobInputs();recalculate();$("more").focus({preventScroll:true});
    };
    const result=elem("b",null,test.ok?asMetres(j.trips*test.distance):"Held");
    result.toggleAttribute("data-alert",!test.ok);
    const machine=layout.custom?"Loaded "+gapText(j.width)+" · gap "+gapText(j.margin):site.roles[j.role].name;
    row.append(pick,elem("span",null,machine),elem("span",null,number(j.trips,0)+(j.trips===1?" trip":" trips")),
               elem("span",null,test.ok?asMetres(test.distance)+"/trip":test.reason.toLowerCase().replaceAll("_"," ")),result,remove);
    list.append(row);
  }
}
function recalculate(){
  showClosures();
  if(dirty)$("walk").hidden=true;
  try{
    const reference=referenceName($("reference").value);
    const raw={...current(),trips:$("trips").value,width:$("width").value,margin:$("gap").value};
    const job=validateJob(state.layout,raw);
    const age=bounded($("age").value,0,60000,"Observation age (ms)",true);
    const jobs=state.jobs.slice();jobs[active]=job;
    const results=calculate({...state,age,jobs});
    state.jobs=jobs;state.age=age;state.reference=reference;invalid=false;
    showClosures();verdict(results.rows[active]);drawMap(state,results.rows[active],focusId);summarize(results);
  }catch(e){
    invalid=true;
    $("layers").replaceChildren();$("rows").replaceChildren();
    $("desk").dataset.state="hold";
    text("planTitle","Invalid inputs. No plan.");
    $("advice").hidden=true;
    text("mobileJob","Check the input");text("mobileImpact","No plan");text("source","Compare with QNX");
    text("verdict","Check the input");text("why",e.message);
    for(const id of ["feasible","held","planned","extra","profileHint"])text(id,"—");
    text("accounting","Enter valid values before using this plan.");
  }
  $("distances").hidden=invalid;
  if(invalid){$("itinerary").hidden=true;$("steps").replaceChildren();}
  showStress();
  for(const id of ["add","more","export","print","save","keep","source","from","to","vehicle","useJobs","editLayout"])$(id).disabled=invalid;
  if(!$("trail").hidden&&(active!==Number($("trail").dataset.job)||!samePlan()))$("trail").hidden=true;
  $("logTab").disabled=$("logJump").disabled=invalid&&!log;
  if(state.jobs.length===MAX_JOBS)$("add").disabled=$("more").disabled=true;
}
function setPlan(plan,changed,opened){
  fileTicket++;
  $("trail").hidden=true;
  $("walk").hidden=!plan.training;
  $("stress").open=!!plan.training;
  expanded=false;state=plan;dirty=changed;active=0;focusId=state.layout.custom?state.layout.links[0].id:"ef_gate";
  const a=$("editor"),b=$("replace");
  if(b.open)b.close();if(a.open)a.close();
  announce();applyLayout();jobInputs();recalculate();
  if(opened)displayLog(opened);
  window.scrollTo(0,0);
}
function replace(plan,changed,opened){
  replacePlan=()=>setPlan(plan,changed,opened);
  const discard=!!(opened&&log?.dirty);
  $("keepLog").hidden=!discard;
  text("replaceTitle",discard?"Replace this plan and its unsaved log?":"Replace this plan?");
  if(dirty||discard)$("replace").showModal();
  else replacePlan();
}
function addJob(){
  if(invalid||state.jobs.length>=MAX_JOBS)return;
  const j={...current()};
  if(state.layout.stops[j.to].vehicles.includes(site.roles[j.role].id)) [j.from,j.to]=[j.to,j.from];
  state.jobs.push(j);active=state.jobs.length-1;dirty=true;
  jobInputs();recalculate();
  $("from").focus({preventScroll:true});
  document.querySelector(".job").scrollIntoView({block:"nearest"});
}
function showProof(){
  const row=calculate(state).rows[active];
  const list=$("comparisons");list.replaceChildren();
  text("difference",row.record?"Job "+(active+1)+" matches recorded reply #"+row.record.seq+
    " on inputs, result, waypoints, distance and side gap.":"Job "+(active+1)+" is a new local calculation. No exact recorded reply applies.");
  const lines=["Run · "+site.run,"Survey SHA-256 · "+site.sha256,"QNX binary SHA-256 · "+site.guest,"Receipt SHA-256 · "+site.receipt,"Local module SHA-256 · "+site.kernel];
  site.cases.forEach((c,i)=>{
    const r=elem("div","record");
    const output=elem("b",null,c.decision==="ADMIT"?"ADMIT · "+asMetres(c.distance_m):"HOLD · "+c.reason.replaceAll("_"," "));
    output.toggleAttribute("data-alert",c.decision==="HOLD");
    r.append(elem("span",null,"#"+c.seq+" · "+scenarioNames[i]+" · "+c.input_age_ms+" ms"),output);list.append(r);
    lines.push(c.reply);
  });
  text("packets",lines.join("\n\n"));
  $("proof").showModal();
}
function editLayout(){
  fileTicket++;
  $("editorText").value=state.raw??exampleText;
  $("dialogError").hidden=true;
  $("editor").showModal();validateDraft();
}
function validateDraft(){
  try{
    const plan=editExisting(state,customPlan($("editorText").value));
    $("dialogError").hidden=true;
    text("draftStatus",Object.keys(plan.layout.points).length+" locations · "+plan.layout.links.length+" aisles"+(plan.updated?" · Preserves jobs and closures":state.layout.custom?" · New endpoints will reset jobs and closures":""));
    $("apply").disabled=false;
    return plan;
  }catch(e){
    $("dialogError").hidden=false;text("dialogError",e.message);text("draftStatus","");
    $("apply").disabled=true;return null;
  }
}
let fileTicket=0;
async function importLocal(node,editor){
  const file=node.files[0];if(!file)return;
  const reading=++fileTicket;
  if(editor)$("apply").disabled=true;
  node.value="";
  try{
    requireValue(file.size>0&&file.size<=(editor?131072:262144),"Choose a small, non-empty "+(editor?"aisle list.":"plan file."));
    const value=new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer());
    if(reading!==fileTicket)return;
    if(editor){
      if(!$("editor").open)return;
      $("editorText").value=value;validateDraft();
    }else{
      const data=JSON.parse(value);
      const review=data?.schema===REVIEW;
      const plan=restore(review?data.plan:data);
      const opened=review||!$("logView").hidden?await makeLog(plan,review?data:null):null;
      if(reading===fileTicket)replace(plan,false,opened);
    }
  }catch(e){
    if(reading!==fileTicket)return;
    const err=e instanceof SyntaxError||e instanceof TypeError?"Choose a valid "+(editor?"UTF-8 aisle list.":"saved JSON plan."):e.message;
    if(editor){$("dialogError").hidden=false;text("dialogError",err);$("apply").disabled=true;}
    else if(!$("logView").hidden)logError(err);
    else announce(err);
  }
}
function validateJobs(){
  try{
    const plan=parseJobs(state,$("jobsText").value);
    const outcome=calculate(plan);
    const n=plan.jobs.length;
    text("jobsStatus",n+(n===1?" job":" jobs")+" · "+number(outcome.trips,0)+" trips · "+number(outcome.held,0)+" held");
    $("jobsStatus").removeAttribute("data-alert");$("applyJobs").disabled=false;
    return plan;
  }catch(e){jobError(e.message);}
}
function jobError(message){
  text("jobsStatus",message);$("jobsStatus").setAttribute("data-alert","");$("applyJobs").disabled=true;
}
async function readJobs(){
  const file=$("jobsFile").files[0];$("jobsFile").value="";
  if(!file)return;
  const reading=++jobRead;
  $("applyJobs").disabled=true;
  try{
    requireValue(file.size>0&&file.size<=131072,"Choose a small non-empty job list.");
    const value=new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer());
    if(reading!==jobRead||!$("worklist").open)return;
    $("jobsText").value=value;validateJobs();
  }catch(e){
    if(reading===jobRead)jobError(e instanceof TypeError?"Use a UTF-8 job list.":e.message);
  }
}
let expanded=false,jobRead=0;
function showStress(results){
  $("stress").hidden=invalid;
  if(invalid||!$("stress").open)return;
  const baseline=results||calculate(state);
  const lines=baseline.matched?stress(state,baseline):[];
  const count=lines.filter(l=>l.held||l.detoured).length;
  const peak=Math.max(1,...lines.map(l=>l.held+l.detoured));
  text("stressNote",!baseline.matched?"All trips are on hold. Resolve them first.":!lines.length?"All aisles are closed.":
       count+" of "+lines.length+" open aisles would cause a detour or a hold.");
  const root=$("stressRows");root.replaceChildren();
  for(const x of lines.slice(0,expanded?lines.length:3)){
    const row=elem("div","stressRow");
    const bar=elem("div","stack");
    bar.setAttribute("aria-hidden","true");
    for(const value of [x.held,x.detoured]){
      const span=elem("i");span.style.width=(value/peak*100)+"%";bar.append(span);
    }
    const title=elem("div");
    title.append(elem("strong",null,x.name),bar);
    const tryIt=elem("button",null,"Test closure");
    tryIt.setAttribute("aria-label","Test closure of "+x.name);
    tryIt.onclick=()=>{
      focusId=x.id;state.blocked.push(x.id);
      if(x.affected.length){active=x.affected[0]-1;jobInputs();}
      dirty=true;recalculate();centerAisle();$("toggleAisle").focus({preventScroll:true});
      document.querySelector(".map").scrollIntoView({block:"start"});
    };
    row.append(title,elem("span",null,number(x.held,0)+" newly held"),
      elem("span",null,number(x.detoured,0)+" longer"),elem("b",null,signed(x.extra)),tryIt);
    root.append(row);
  }
  $("showAll").hidden=lines.length<=3;
  text("showAll",expanded?"Show top three":"Show all "+lines.length);
  $("showAll").setAttribute("aria-expanded",String(expanded));
  $("exportStress").hidden=!lines.length;
}

function install(){
  const local=location.protocol==="file:";
  if(local)for(const id of ["mapLink","home"])$(id).href="https://loadwiserover.com/";
  for(const id of ["mapLink","home"]){
    $(id).target="_blank";$(id).rel="noopener noreferrer";
  }
  text("ageLimit",site.ageLimit);
  scenarioNames.forEach((label,i)=>{
    const b=elem("button",null,label);
    b.onclick=()=>{
      const data=preset(i);
      state.blocked=data.blocked;$("age").value=data.age;focusId=i===2?"shipping_east":"ef_gate";
      dirty=true;recalculate();
    };
    $("presets").append(b);
  });
  for(const id of ["trips","width","gap","age","reference"])on(id,"input",()=>{dirty=true;announce();recalculate();});
  for(const id of ["from","to","vehicle"])on(id,"change",()=>{
    const j=current(),layout=state.layout;
    if(id==="from"){
      const old=j.from;j.from=$("from").value;
      if(j.to===j.from)j.to=old;
      if(!layout.stops[j.from].vehicles.includes(site.roles[j.role].id))
        j.role=site.roles.findIndex(v=>layout.stops[j.from].vehicles.includes(v.id));
      else {dirty=true;jobInputs();recalculate();return;}
    }
    if(id==="to")j.to=$("to").value;
    else {
      if(id==="vehicle")j.role=Number($("vehicle").value);
      j.width=site.roles[j.role].width_m;j.margin=site.roles[j.role].margin_m;
    }
    dirty=true;jobInputs();recalculate();
  });
  on("clear","click",()=>{state.blocked=[];dirty=true;recalculate();});
  on("aisle","change",()=>{focusId=$("aisle").value;recalculate();centerAisle();});
  on("diagram","click",e=>{
    const hit=e.target.closest("[data-aisle]");
    if(hit){focusId=hit.dataset.aisle;recalculate();}
  });
  on("toggleAisle","click",()=>{
    const set=new Set(state.blocked);
    if(set.has(focusId))set.delete(focusId);else set.add(focusId);
    state.blocked=[...set];dirty=true;recalculate();
  });
  on("jobJump","click",()=>{$("trips").focus({preventScroll:true});document.querySelector(".job").scrollIntoView({block:"start"});});
  on("more","click",addJob);on("add","click",addJob);
  on("source","click",showProof);on("closeProof","click",()=>$("proof").close());
  function receivingShift(){
    const sample=exampleShift();
    const {matched,held}=calculate(sample);
    text("walkText","Example shift · "+held+" trips need a wider path. Compare the other "+matched+" before closing an aisle.");
    sample.training=true;replace(sample,false);
  }
  on("sampleShift","click",receivingShift);
  on("rankJump","click",()=>{
    $("stress").open=true;
    $("stress").querySelector("summary").focus({preventScroll:true});
    $("stress").scrollIntoView({block:"center"});
  });
  on("stress","toggle",()=>showStress());
  on("showAll","click",()=>{expanded=!expanded;showStress();});
  on("exportStress","click",()=>{if(!invalid)download("LoadWise-closures.csv",stressSheet(state),"text/csv;charset=utf-8");});
  on("useJobs","click",()=>{
    jobRead++;$("jobsText").value=jobSheet(state);$("worklist").showModal();validateJobs();
  });
  on("saveJobs","click",()=>download("LoadWise-jobs.csv","\uFEFF"+jobSheet(state),"text/csv;charset=utf-8"));
  on("importJobs","click",()=>$("jobsFile").click());
  on("cancelJobs","click",()=>$("worklist").close());
  on("jobsText","input",()=>{jobRead++;validateJobs();});
  on("jobsFile","change",readJobs);
  on("applyJobs","click",()=>{
    const plan=validateJobs();if(!plan)return;
    $("worklist").close();setPlan(plan,true);
  });
  on("useLayout","click",editLayout);on("editLayout","click",editLayout);
  on("cancelEditor","click",()=>$("editor").close());
  on("fill","click",()=>{fileTicket++;$("editorText").value=exampleText;validateDraft();});
  on("editorText","input",()=>{fileTicket++;validateDraft();});
  on("apply","click",()=>{
    const plan=validateDraft();if(!plan)return;
    if(plan.raw===state.raw){$("editor").close();return;}
    if(plan.updated)setPlan(plan,true);
    else replace(plan,true);
  });
  on("template","click",()=>download("LoadWise-aisles.csv","\uFEFF"+exampleText.replaceAll("\n","\r\n")+"\r\n","text/csv;charset=utf-8"));
  on("importFile","click",()=>$("csvFile").click());
  on("csvFile","change",e=>importLocal(e.target,true));
  on("openPlan","click",()=>$("planFile").click());
  on("planFile","change",e=>importLocal(e.target,false));
  on("demo","click",()=>replace(preset(1),false));
  on("cancelReplace","click",()=>$("replace").close());
  on("accept","click",()=>replacePlan());
  const save=()=>{if(!invalid)download("LoadWise-aisle-plan.json",scenarioFile(state),"application/json");};
  on("save","click",save);on("keep","click",save);
  on("export","click",()=>{if(!invalid)download("LoadWise-shift.csv",spreadsheet(state),"text/csv;charset=utf-8");});
  on("print","click",()=>{if(!invalid)window.print();});
  on("offline","click",()=>download("LoadWise-Aisle-Planner.html",offline,"text/html;charset=utf-8"));
  $("desk").hidden=false;$("boot").hidden=true;$("modes").hidden=false;
  if(location.hash==="#receiving")receivingShift();
  else setPlan(state,false);
  installReview();
  if(location.hash==="#review")practiceLog();
  // Redraw the projection after layout. Never mutate the observed box in
  // its own resize callback or reset the selected job and its return path.
  new ResizeObserver(()=>requestAnimationFrame(()=>{
    if(!invalid&&state.layout.custom&&mapFrame.clientWidth&&
       mapFrame.dataset.compact!==String(mapFrame.clientWidth<560))
      drawMap(state,calculate(state).rows[active],focusId);
  })).observe(mapFrame);
}
