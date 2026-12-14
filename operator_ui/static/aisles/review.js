// A review owns a copy of the job list. Editing a plan never reassigns observations.
const REVIEW="loadwise-shift-review/1";
const causes=["Turn","Traffic","Clearance","Loading","Downtime","Different route","Record mismatch","Other"];
const columns="plan_sha256 source job from to trips completed held reason unreported to_review plan_result shift_name closed_aisles profile loaded_width_m gap_m path snapshot_sha256".split(" ");
let log,only=false,cursor=-1,backTo=0;
const count=n=>number(n,0);
const canonical=p=>scenarioFile({...p,jobs:p.jobs.map(j=>validateJob(p.layout,j))});
const samePlan=()=>!invalid&&log.key===canonical(state);
const viewOpen=()=>!$("logView").hidden;
const totalFor=(r,[a,b,why])=>{
  const valid=s=>typeof s==="string"&&(!s||/^(0|[1-9]\d{0,5})$/.test(s));
  if(!valid(a)||!valid(b)||!(why===""||causes.includes(why))||Number(a)+Number(b)>r.j.trips)return null;
  return {done:+a,held:+b,missing:r.j.trips-a-b,check:r.test.ok?+b:+a};
};
function exampleShift(){
  return {...parseJobs(customPlan(exampleText),sampleJobs),reference:"Example receiving shift"};
}
function logError(msg=""){
  text("logAlert",msg);$("logAlert").hidden=!msg;
  text("logNotice","");
  if(msg)$("logAlert").focus();
}
async function digestOf(value){
  requireValue(window.crypto?.subtle,"Open the secure site or the saved HTML file to verify the plan.");
  const data=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(value));
  return Array.from(new Uint8Array(data),v=>v.toString(16).padStart(2,"0")).join("");
}
function checkLines(rows,lines){
  requireValue(Array.isArray(lines)&&lines.length===rows.length,"Check the job count.");
  lines.forEach((v,i)=>requireValue(Array.isArray(v)&&v.length===3&&totalFor(rows[i],v),
    "Check whole counts and reason for job "+(i+1)+"."));
}
async function makeLog(input,saved,practice=false){
  const key=canonical(input),p=restore(JSON.parse(key)),results=calculate(p);
  const [hash,id]=await Promise.all([digestOf(spreadsheet(p)),digestOf(key)]);
  let lines=results.rows.map(()=>["","",""]);
  if(saved){
    requireValue(saved.plan_sha256===id&&saved.report_sha256===hash&&typeof saved.practice==="boolean",
      "This review does not match its plan. Open the unedited file.");
    practice=saved.practice;
    checkLines(results.rows,saved.counts);
    lines=saved.counts;
  }else if(practice)lines=[["5","1","Traffic"],["4","0",""],["0","2","Clearance"]];
  return {p,key,hash,id,practice,lines,touched:!!saved||practice,dirty:false,...results};
}
async function practiceLog(){
  const ticket=++fileTicket;
  try{
    const sample=exampleShift(); sample.blocked=["L2"];
    const opened=await makeLog(sample,null,true);
    if(ticket===fileTicket)replace(sample,false,opened);
  }catch(e){if(viewOpen())logError(e.message);else announce(e.message);}
}
function mode(review){
  fileTicket++;
  $("planner").hidden=review;$("logView").hidden=!review;
  $("logTab").setAttribute("aria-pressed",String(review));
  $("planTab").setAttribute("aria-pressed",String(!review));
  $("planFile").value="";
  document.title=(review?"Shift review":"Aisle planner")+" · LoadWise Rover";
}
function toPlan(i){
  if(!viewOpen())return;
  mode(false);
  if(i!=null&&samePlan()){
    active=i;jobInputs();recalculate();
    $("from").focus({preventScroll:true});
    const r=log.rows[i],v=r.v;
    text("trailText",(log.practice?"Practice":"Log")+" · Job "+(i+1)+" · "+(v?
      count(v.done)+" complete · "+count(v.held)+" held · "+count(v.missing)+" unreported"+(log.lines[i][2]?" · "+log.lines[i][2]:""):"Check counts"));
    $("trail").dataset.job=String(i);
    $("trail").hidden=false;
    $("trail").scrollIntoView({block:"start"});
  }else{
    $("planTab").focus({preventScroll:true});window.scrollTo(0,backTo);
  }
}
async function toLog(fresh=false){
  if(!fresh&&viewOpen())return;
  if(!fresh)backTo=window.scrollY;
  if(!fresh&&log&&(samePlan()||log.touched||invalid)){displayLog(log);return;}
  if(invalid||fresh&&log.dirty&&!confirm("Replace the unsaved counts with a blank log?"))return;
  const ticket=++fileTicket;
  try{
    const opened=await makeLog(state);
    if(ticket===fileTicket&&opened.key===canonical(state)&&!invalid)displayLog(opened);
  }catch(e){if(viewOpen())logError(e.message);else announce(e.message);}
}
function displayLog(opened){
  const moved=document.activeElement!==document.body;
  mode(true);
  const resume=opened===log;
  log=opened;
  const same=samePlan();
  $("different").hidden=same;$("updateLog").disabled=invalid;
  $("practice").hidden=!log.practice;$("tryLog").hidden=log.practice;
  const {p}=log;
  text("logName",p.reference||"Shift review");
  const closed=p.layout.links.filter(e=>p.blocked.includes(e.id)).map(e=>laneName(p.layout,e)).join(" / ");
  text("logPlan",count(log.trips)+(log.trips===1?" trip · ":" trips · ")+p.age+" ms input · "+(closed?"Closed · "+closed:"All aisles open"));
  text("reportId","Shift CSV · SHA-256 "+log.hash);
  if(!resume){
    logError();only=false;cursor=-1;
    $("logGuide").open=false;
    $("tallies").replaceChildren(...log.rows.map(jobLine));
  }
  log.rows.forEach(r=>r.link.disabled=!same);
  text("logHint",same?"Enter final counts for each job. Select a route to see it on the plan.":"Save these counts before switching to the new plan.");
  updateTotals();
  if(moved)$("logName").focus({preventScroll:true});
  window.scrollTo(0,0);
}
function jobLine(r,i){
  const {j,test}=r,{layout}=log.p;
  const row=elem("section","panel entry"),info=elem("div");
  const link=elem("button","link",(i+1)+" · "+label(layout,j.from)+" → "+label(layout,j.to));
  link.onclick=()=>toPlan(i);link.id="pick"+i;row.setAttribute("aria-labelledby",link.id);
  const status=test.ok?asMetres(test.distance)+"/trip":test.reason.toLowerCase().replaceAll("_"," ");
  const vehicle=layout.custom?"":site.roles[j.role].name+" · ";
  info.append(link,elem("div",null,count(j.trips)+(j.trips===1?" trip":" trips")+" · "+status),
    elem("small",null,vehicle+gapText(j.width)+" loaded · "+gapText(j.margin)+" per side"));
  if(r.record)info.append(elem("div","hint","Route matches recorded QNX reply #"+r.record.seq));
  if(test.ok){
    const path=elem("details");
    path.append(elem("summary",null,"Planned route"),elem("small",null,routeText(layout,test)));
    info.append(path);
  }else if(test.reason==="INSUFFICIENT_WIDTH"){
    info.append(elem("div","hint","Needs "+gapText(j.width+2*j.margin)+" · path limit "+gapText(bottleneck(log.p,r))));
  }
  row.append(info);
  const msg=elem("p");msg.id="result"+i;
  const fields=["Completed","Held","Reason if known"].map((name,k)=>{
    const tag=elem("label",null,name),field=elem(k===2?"select":"input");
    field.setAttribute("aria-label","Job "+(i+1)+" · "+name);field.setAttribute("aria-describedby",msg.id);
    if(k===2)choices(field,[["","Unspecified"],...causes.map(c=>[c,c])],"");
    else{field.inputMode="numeric";field.autocomplete="off";field.placeholder="—";}
    field.value=log.lines[i][k];
    field.addEventListener(k===2?"change":"input",()=>{
      log.lines[i][k]=field.value.trim();log.dirty=log.touched=true;logError();updateTotals();
    });
    tag.append(field);row.append(tag);return field;
  });
  row.append(msg);
  row.onfocusout=()=>setTimeout(()=>{if(viewOpen()&&!row.contains(document.activeElement))updateTotals();},0);
  Object.assign(r,{fields,row,link,msg});
  return row;
}
function updateTotals(){
  let done=0,held=0,missing=0,check=0,bad=false,visible=0;
  for(const [i,r] of log.rows.entries()){
    const v=r.v=totalFor(r,log.lines[i]);
    const flag=!v?"error":v.check?"check":v.missing?"partial":"match";
    r.row.dataset.flag=flag;
    r.row.hidden=only&&flag==="match"&&!r.row.contains(document.activeElement);
    if(!r.row.hidden)visible++;
    for(const field of r.fields.slice(0,2))field.setAttribute("aria-invalid",String(!v));
    if(!v){
      bad=true;r.msg.textContent="Enter whole counts totalling at most "+count(r.j.trips)+".";continue;
    }
    done+=v.done;held+=v.held;missing+=v.missing;check+=v.check;
    r.msg.textContent=(v.check?count(v.check)+(r.test.ok?" held despite a route. Check queues and turns.":" completed despite a hold. Check load and route."):v.missing?"":"Matches the plan.")+
      (v.missing?" "+count(v.missing)+" unreported.":"");
  }
  const first=log.rows.find(r=>r.v?.check);
  $("inspectLog").hidden=bad||!first||first.link.disabled;
  if(first){
    text("inspectLog","Inspect job "+(log.rows.indexOf(first)+1)+" on map →");
    $("inspectLog").onclick=()=>first.link.click();
  }
  log.bad=bad;
  $("allSet").hidden=!!visible;
  $("onlyGaps").setAttribute("aria-pressed",String(only));
  $("jumpGap").disabled=!missing&&!bad;
  for(const name of ["saveReview","keepLog","exportLog","printLog"])$(name).disabled=bad;
  for(const [id,n] of Object.entries({done,stop:held,missing,check}))text(id+"N",bad?"—":count(n));
  $("checkN").toggleAttribute("data-alert",!bad&&check>0);
  const bands=$("bands");
  for(const [k,a,b] of [[1,log.matched,log.held],[4,done,held]]){
    const track=bands.children[k],hide=k===4&&bad;
    track.firstChild.style.width=(hide?0:100*a/log.trips)+"%";
    track.lastChild.style.width=(hide?0:100*b/log.trips)+"%";
    bands.children[k+1].textContent=hide?"—":count(a)+(k===1?" routed":" complete")+" · "+count(b)+" held";
  }
  text("logStatus",bad?"Correct the highlighted counts before saving.":count(done+held)+" of "+count(log.trips)+
    (log.trips===1?" trip":" trips")+" logged. "+(check?
      count(first.v.check)+(first.test.ok?" held with a planned route":" completed despite a hold")+" on job "+(log.rows.indexOf(first)+1)+".":missing===log.trips?
    "Enter counts below or import a tally.":"No differences among logged trips."));
}

function saveReview(){
  if(!log||log.bad)return;
  const file={schema:REVIEW,plan:JSON.parse(log.key),plan_sha256:log.id,report_sha256:log.hash,
              practice:log.practice,counts:log.lines};
  download("LoadWise-"+(log.practice?"Practice-":"")+"review-"+log.hash.slice(0,10)+".json",JSON.stringify(file)+"\n","application/json");
  log.dirty=false;text("logNotice","Open review resumes this plan and its counts from the saved JSON.");
}
function tallyFields(r,i,blank=true){
  const {p,hash,lines}=log,{j,test,v}=r,l=p.layout;
  const loc=id=>label(l,id);
  return [hash,log.practice?"Practice":"Entered by reviewer",String(i+1),loc(j.from),loc(j.to),j.trips,
    ...(blank?["","","","",""]:[...lines[i],v.missing,v.check]),test.reason,p.reference||"",
    l.links.filter(e=>p.blocked.includes(e.id)).map(e=>laneName(l,e)).join(" | "),
    l.custom?"User vehicle":site.roles[j.role].name,j.width,j.margin,routeText(l,test),log.id].map(String);
}
function tallyFile(blank){
  if(log.bad&&!blank)return;
  const file=csv([columns,...log.rows.map((r,i)=>tallyFields(r,i,blank))]);
  download("LoadWise-"+(log.practice?"Practice-":"")+(blank?"tally-":"review-")+log.hash.slice(0,10)+".csv",file,"text/csv;charset=utf-8");
  text("logNotice",blank?"Fill completed, held and reason. Keep all other columns.":"Save review keeps both the plan and counts for next time.");
}
async function readTally(){
  const field=$("logFile"),file=field.files[0];field.value="";if(!file)return;
  const ticket=++fileTicket;logError();
  try{
    requireValue(file.size>0&&file.size<=2097152,"Select a tally CSV up to 2 MB.");
    const raw=new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer());
    if(ticket!==fileTicket)return;
    // None of the exported identifiers, reason choices or route labels can contain a comma or quote.
    const table=raw.replace(/[\r\n]+$/,"").split(/\r\n?|\n/).map(s=>s.split(",").map(c=>c.replace(/^"([^"]*)"$/,"$1")));
    const head=table.shift();
    // Early offline tallies contain only the exact CSV hash, without the full survey hash.
    const legacy=head.length===columns.length-1;
    const labels=legacy?columns.slice(0,-1):columns;
    requireValue(table.length===log.rows.length&&head.length===labels.length&&labels.every((s,i)=>s===head[i]),"Use a tally CSV with all jobs and its original header.");
    const lines=Array(log.rows.length);
    for(const row of table){
      const i=Number(row[2])-1;
      requireValue(Number.isInteger(i)&&i>=0&&i<lines.length&&!lines[i],"Check for missing or repeated job numbers.");
      const match=tallyFields(log.rows[i],i).slice(0,head.length);
      requireValue(row.length===match.length&&match.every((s,k)=>k>=6&&k<=10||s===row[k]),
        "This tally does not match the shift. Check the plan, source and job IDs.");
      lines[i]=row.slice(6,9);
    }
    checkLines(log.rows,lines);
    if(legacy&&!confirm("Older tally. The shift CSV matches, but unused aisles cannot be checked. Import these counts?"))return;
    if(log.dirty&&!confirm("Replace unsaved counts with the imported tally?"))return;
    displayLog({...log,lines,dirty:true,touched:true});
    text("logNotice","Tally matched. Totals recalculated.");
  }catch(e){
    if(ticket===fileTicket)logError(e instanceof TypeError?"Choose a UTF-8 tally CSV.":e.message);
  }
}
function printLog(paper,tableOf){
  if(log.bad){paper.append(elem("h1",null,"Invalid counts. No report."));return;}
  const title=elem("div","context");
  title.append(elem("h1",null,$("logName").textContent),elem("strong",null,log.practice?"Practice · invented log":"Reviewer-entered counts"),
    elem("p",null,$("logPlan").textContent+" / "+count(log.matched)+" routed in plan / "+count(log.held)+" held in plan"));
  paper.append(title,elem("h2",null,["doneN","stopN","missingN","checkN"].map((k,i)=>$(k).textContent+
    [" complete"," held"," unreported"," to check"][i]).join(" · ")),elem("p",null,$("logStatus").textContent));
  paper.append(tableOf(["Job / plan","Trips","Done","Held","Missing","Check"],log.rows.map((r,i)=>{
    const job=elem("div"),v=r.v;
    job.append(elem("strong",null,r.link.textContent),
      elem("p",null,(r.test.ok?asMetres(r.test.distance)+"/trip":"Held · "+r.test.reason.toLowerCase().replaceAll("_"," "))+
        " · "+gapText(r.j.width)+" loaded · "+gapText(r.j.margin)+" per side"+(log.lines[i][2]?" · Log reason · "+log.lines[i][2]:"")));
    if(r.test.ok)job.append(elem("p",null,routeText(log.p.layout,r.test)));
    return [job,...[r.j.trips,v.done,v.held,v.missing,v.check].map(count)];
  })));
  const footer=elem("footer");
  footer.append(elem("p",null,"Width and distance only. No machine authorization."),elem("p",null,$("reportId").textContent));
  paper.append(footer);
}
function installReview(){
  text("reasons",causes.join(", "));
  for(const id of ["logJump","logTab","returnLog"])on(id,"click",()=>toLog());
  for(const id of ["planTab","backPlan"])on(id,"click",()=>toPlan());
  on("updateLog","click",()=>toLog(true));
  on("tryLog","click",practiceLog);
  on("openReview","click",()=>$("planFile").click());
  on("keepLog","click",saveReview);on("saveReview","click",saveReview);
  on("printLog","click",()=>{if(!log.bad)window.print();});
  on("importLog","click",()=>$("logFile").click());on("logFile","change",readTally);
  on("blankLog","click",()=>tallyFile(true));on("exportLog","click",()=>tallyFile(false));
  on("onlyGaps","click",()=>{only=!only;updateTotals();});
  on("jumpGap","click",()=>{
    const rows=log.rows,indices=rows.map((r,i)=>i).filter(i=>!rows[i].v||rows[i].v.missing);
    cursor=indices.find(i=>!rows[i].v)??indices.find(i=>i>cursor)??indices[0];
    if(cursor==null)return;
    const r=rows[cursor],vals=log.lines[cursor];
    r.fields[vals[0]&&!vals[1]?1:0].focus({preventScroll:true});
    r.row.scrollIntoView({block:"center"});
  });
  addEventListener("beforeunload",e=>{if(log?.dirty){e.preventDefault();e.returnValue=true;}});
  addEventListener("keydown",e=>{if(e.key==="Escape"&&viewOpen()&&!$("replace").open&&
    !e.target.matches("select,input"))toPlan();});
}
