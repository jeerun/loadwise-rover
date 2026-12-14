// The printed copy uses the complete location names and the same result object
// as the worksheet. Don't print clipped selects or substitute zeros for holds.
function printPlan(){
  const paper=$("report");
  paper.replaceChildren();
  const head=elem("div","mast");
  head.append(elem("strong",null,"LoadWise Rover"),elem("span",null,$("logView").hidden?"AISLE PLANNER  /  SHIFT ROUTES":"SHIFT REVIEW  /  PLAN VS. LOG"));
  paper.append(head);
  if(!$("logView").hidden&&!$("replace").open){
    printLog(paper,tableOf);
    return;
  }
  if(invalid||$("editor").open||$("worklist").open||$("replace").open){
    paper.append(elem("h1",null,"No report"),elem("p",null,"Finish editing and resolve any input errors before printing."));
    return;
  }
  const {layout,jobs}=state,baseline=calculate(state);
  const {rows,held,matched,planned,extra,trips}=baseline;
  const openHeld=rows.reduce((n,r)=>n+(r.base.ok?0:r.j.trips),0);
  const context=elem("div","context");
  context.append(elem("h1",null,state.reference||"Shift route review"),
    elem("p",null,$("layoutName").textContent+"  /  "+jobs.length+(jobs.length===1?" job":" jobs")+
      "  /  Observation age "+state.age+" ms  /  "+($("closed").textContent||"All aisles open")));
  paper.append(context);
  const totals=elem("div","totals");
  for(const [name,value] of [["Trips with a route",number(matched,0)+" / "+number(trips,0)],
    ["On hold",number(held,0)],["Planned distance",matched?asMetres(planned):"N/A"],
    ["Extra distance",matched?signed(extra):"N/A"]]){
    const block=elem("div");block.append(elem("span",null,name),elem("b",null,value));totals.append(block);
  }
  paper.append(totals,elem("p",null,number(openHeld,0)+" held with all aisles open and fresh input. "+
    number(held-openHeld,0)+" additional holds in this plan. Distance comparisons include only trips with a route in both cases."));
  function tableOf(labels,items){
    const table=elem("table"),row=table.createTHead().insertRow(),body=table.createTBody();
    labels.forEach(label=>row.append(elem("th",null,label)));
    for(const item of items){
      const tr=body.insertRow();
      item.forEach(field=>{
        const cell=tr.insertCell();
        if(typeof field==="string")cell.textContent=field;
        else cell.append(field);
      });
    }
    return table;
  }
  const fmt=r=>r.ok?asMetres(r.distance):"Held";
  paper.append(elem("h2",null,"Job list"),tableOf(["Pickup / destination","Trips","Open / trip","Plan / trip","Total"],rows.map(({j,base,test,record},i)=>{
    const job=elem("div");
    job.append(elem("strong",null,(i+1)+". "+label(layout,j.from)+" to "+label(layout,j.to)),
      elem("p",null,(layout.custom?"":site.roles[j.role].name+" / ")+gapText(j.width)+" loaded / "+gapText(j.margin)+" gap per side"));
    job.append(elem("p",null,test.ok?"Via "+routeText(layout,test).replaceAll(" → "," > ")+". Minimum gap "+gapText(test.gap)+" per side.":
      test.reason[0]+test.reason.slice(1).toLowerCase().replaceAll("_"," ")+". "+(test.reason==="INSUFFICIENT_WIDTH"?
        "Needs "+gapText(j.width+j.margin*2)+" clear. Widest path narrows to "+gapText(bottleneck(state,rows[i]))+".":reasonText[test.reason])));
    if(record)job.append(elem("p",null,"Exact route match with archived QNX reply #"+record.seq+"."));
    return [job,number(j.trips,0),fmt(base),fmt(test),test.ok?asMetres(j.trips*test.distance):"Held"];
  })));
  if(matched){
    const worst=stress(state,baseline).filter(x=>x.held||x.detoured);
    const box=elem("section","summaryBox");
    box.append(elem("h2",null,"What if one more aisle closes?"));
    if(worst.length){
      box.append(elem("p",null,"Showing "+Math.min(worst.length,3)+" of "+worst.length+" closures with an impact. Each row tests one change to this plan."),
        tableOf(["Aisle","New holds","Longer trips","Extra distance"],worst.slice(0,3).map(
          x=>[x.name,number(x.held,0),number(x.detoured,0),signed(x.extra)])));
    }else box.append(elem("p",null,"No single additional closure changes the hold count or distance."));
    paper.append(box);
  }
  const end=elem("footer");
  end.append(elem("strong",null,"Review before use"),
    elem("p",null,"One-way trips on two-way aisles. Local width and distance calculations only. Check turns, traffic, load stability and site constraints separately. No vehicle command or operating authorization."),
    elem("p",null,"Local C++ route engine "+site.kernel.slice(0,12)+(layout.custom?" / User-entered layout":" / Survey "+site.sha256.slice(0,12))+
    (rows.some(row=>row.record)?" / QNX reference "+site.run:"")));
  paper.append(end);
}
window.addEventListener("beforeprint",printPlan);
window.addEventListener("afterprint",()=>$("report").replaceChildren());
install();
