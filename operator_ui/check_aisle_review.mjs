// node operator_ui/check_aisle_review.mjs PAGE chromium|webkit [NEW_DIRECTORY]
// Only synthetic checkouts. No fleet, API, simulator or guest is used.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {createRequire} from "node:module";
import {mkdirSync,readFileSync,writeFileSync,mkdtempSync,unlinkSync,rmdirSync} from "node:fs";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";

const [page,engine,output]=process.argv.slice(2);
assert(page&&["chromium","webkit"].includes(engine));
const publicPage=/^https?:\/\//.test(page);
const url=publicPage?page.split("#")[0]:pathToFileURL(resolve(page)).href;
const sha=data=>createHash("sha256").update(data).digest("hex");
const errors=[],traffic=[],cases=[];
const write=(file,data)=>{if(output)writeFileSync(join(output,file),data,{flag:"wx"});};
if(output)mkdirSync(output);
const chromium=engine==="chromium",tool=createRequire(import.meta.url)("playwright")[engine];
const browser=await tool.launch(chromium?{executablePath:process.env.CHROME_PATH}:{});
const checks={columns:["completed","held","unreported","trips_to_check"],scope:"Synthetic counts. No site observations or vehicle commands.",browser:engine,
  version:browser.version(),cases,traffic,errors};
const aisles="รับเข้า,G7,14,2.2\nG7,Pack D,8,1.7\nรับเข้า,Q,10,1.9\nQ,Pack D,20,1.9";
const jobs="รับเข้า,Pack D,5,1.5,0.1\nรับเข้า,G7,3,1.7,0.15\nรับเข้า,Pack D,2,1.8,0.1";
const numbers=["doneN","stopN","missingN","checkN"];
async function exercise(width,height,offlineCopy=null){
  const mobile=width<500,desktop=width===1440;
  const ctx=await browser.newContext({viewport:{width,height},serviceWorkers:"block",acceptDownloads:true,
    offline:!!offlineCopy&&chromium,isMobile:mobile,hasTouch:mobile,reducedMotion:"reduce"});
  const p=await ctx.newPage();
  p.setDefaultTimeout(7500);
  let allowed=publicPage&&!offlineCopy?url:null;
  await ctx.route(/^https?:/i,route=>{
    const r=route.request();
    if(r.url().split("#")[0]===allowed&&r.isNavigationRequest()){
      allowed=null;return route.continue();
    }
    traffic.push(r.url());return route.abort();
  });
  p.on("pageerror",e=>errors.push(e.message));
  p.on("console",m=>{if(m.type()==="error")errors.push(m.text().slice(0,160));});
  const id=name=>p.locator("#"+name);
  const press=name=>mobile?id(name).tap():id(name).click();
  const value=name=>id(name).innerText();
  const job=i=>p.locator(".entry").nth(i);
  const field=(i,k)=>job(i).locator("input, select").nth(k);
  const waitValue=(name,expected)=>p.waitForFunction(([key,s])=>document.getElementById(key).textContent===s,[name,expected]);
  const result=async(...expected)=>assert.deepEqual(await Promise.all(numbers.map(value)),expected.map(String));
  const has=async(name,expected)=>assert((await value(name)).includes(expected),name+" missing "+expected);
  const get=async(name)=>{
    const [d]=await Promise.all([p.waitForEvent("download"),press(name)]);
    const data=readFileSync(await d.path());
    return data;
  };
  async function upload(name,contents,extension="csv"){
    const [picker]=await Promise.all([p.waitForEvent("filechooser"),press(name)]);
    await picker.setFiles({name:"synthetic."+extension,buffer:Buffer.from(contents),
      mimeType:extension==="csv"?"text/csv":"application/json"});
  }
  async function shot(name){
    const scroll=await p.evaluate(()=>document.documentElement.scrollWidth-document.documentElement.clientWidth);
    assert(scroll<=0,name+" overflow "+scroll);
    if(output&&!offlineCopy)await p.screenshot({path:join(output,name+"-"+width+".jpg"),fullPage:true,quality:94});
  }
  async function printRows(){
    return p.evaluate(()=>{
      dispatchEvent(new Event("beforeprint"));
      const report=document.getElementById("report");
      const proof=[report.textContent,report.querySelectorAll("tbody tr").length];
      dispatchEvent(new Event("afterprint"));
      return proof;
    });
  }
  let copy;
  try{
    const response=await p.goto((offlineCopy||url)+"#review",{timeout:45000});
    const hash=offlineCopy?checks.offline:publicPage?sha(await response.body()):sha(readFileSync(page));
    if(!offlineCopy){if(checks.page)assert.equal(checks.page,hash);checks.page=hash;}
    await id("practice").waitFor();
    assert.equal(await p.evaluate(()=>window.scrollY),0);
    await result(9,3,1,1);
    await has("logPlan","Junction – Packing");
    assert(!(await value("tallies")).includes("recorded QNX"));
    assert.equal(await p.title(),"Shift review · LoadWise Rover");
    await has("result0","1 held despite a route");
    await has("result2","1 unreported");
    assert.equal(await p.locator(".entry").count(),3);
    assert.equal(await field(0,2).inputValue(),"Traffic");
    await shot("Review");
    const practice=JSON.parse(await get("saveReview"));
    assert.equal(practice.practice,true);
    assert.deepEqual(practice.counts,[["5","1","Traffic"],["4","0",""],["0","2","Clearance"]]);
    assert.equal(practice.report_sha256,"d6be099154dc66f8cfdc2785bd8d1140cd97a97b03565098263a6ebcc44c75cc");
    const sample=await get("exportLog");
    assert(sample.toString().includes('"Practice","1","Receiving","Packing","6","5","1","Traffic","0","1"'));
    await press("inspectLog");
    if(desktop){
      // Force a compact projection and back while inspecting the job.
      for(const target of [480,width]){
        await p.setViewportSize({width:target,height});
        await p.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done()))));
        assert(await id("returnLog").isVisible());
      }
    }
    await has("trailText","Traffic");
    await has("verdict","32.00 m");
    assert.equal(await value("extra"),"+72.00 m");
    assert.equal(sha(await get("export")),practice.report_sha256);
    await id("aisle").selectOption("L2");
    assert(await id("returnLog").isVisible());
    await shot("Route");
    await press("returnLog");
    await result(9,3,1,1);
    if(offlineCopy){
      await press("planTab");
      await press("demo");
      await press("logTab");await id("different").waitFor();
      await press("updateLog");await waitValue("missingN","12");
      await has("tallies","recorded QNX reply #2");
      await press("planTab");await id("width").fill(".61");await press("logTab");
      await id("logView").waitFor();
      assert(!(await value("tallies")).includes("recorded QNX"));
      await press("planTab");await press("demo");await press("accept");
      await press("logTab");await id("logView").waitFor();
      const custom=readFileSync(new URL("../results/endurance-review/factory-square/aisle-capacity/Warehouse-24.json",import.meta.url));
      await upload("openReview",custom,"json");
      await waitValue("missingN","295");await result(0,0,295,0);
      assert.equal(await p.locator(".entry").count(),24);
      await shot("Large");
      const blank=(await get("blankLog")).toString().trim().split(/\r?\n/);
      // Every trip with a route is reported complete. Fill rows in reverse order.
      const actual=blank.slice(1).reverse().map(row=>{
        const cols=row.split(",");
        const n=cols[5],ok=cols[11]==='"ADMITTED"';
        cols[6]=ok?n:'"0"';cols[7]=ok?'"0"':n;
        return cols.join(",");
      });
      await upload("importLog",[blank[0],...actual].join("\r\n"));
      await waitValue("doneN","244");await result(244,51,0,0);
      await press("onlyGaps");await id("allSet").waitFor();
      assert.equal((await printRows())[1],24);
      if(output&&chromium)await p.pdf({path:join(output,"Warehouse.pdf"),format:"A4",preferCSSPageSize:true});
      cases.push({width,offline:true,practice:[9,3,1,1],large:[244,51,0,0],rows:24});
      return;
    }
    await press("onlyGaps");
    assert.equal(await p.locator(".entry:visible").count(),2);
    const [printed,rows]=await printRows();
    assert.equal(rows,3);
    assert.match(printed,/Practice.*invented log/);
    assert(printed.includes("Traffic")&&printed.includes(practice.report_sha256));
    await press("jumpGap");
    assert(await field(2,0).evaluate(n=>document.activeElement===n));
    await field(2,0).fill("1");await result(10,3,0,2);
    await has("result2","completed despite a hold");
    await field(2,0).fill("2");
    await result("—","—","—","—");
    for(const item of ["saveReview","printLog","exportLog"])assert(await id(item).isDisabled());
    assert.match((await printRows())[0],/Invalid counts/);
    await field(2,0).fill("0");
    await press("pick2");await has("verdict","Hold");
    assert.equal(await value("jobTitle"),"Job 03");
    await id("width").fill("1.96");
    await press("logTab");
    await id("different").waitFor();
    assert(await id("pick2").isDisabled()&&await id("inspectLog").isHidden());
    await result(9,3,1,1);
    p.once("dialog",d=>d.dismiss());
    await press("updateLog");
    await result(9,3,1,1);
    p.once("dialog",d=>d.accept());
    await press("updateLog");
    await waitValue("missingN","13");await result(0,0,13,0);
    assert(await id("practice").isHidden());
    await upload("importLog",sample);await id("logAlert").waitFor();await has("logAlert","does not match");
    await result(0,0,13,0);
    await press("planTab");
    await press("editLayout");await id("editorText").fill(aisles);await press("apply");await press("accept");
    await press("useJobs");await id("jobsText").fill(jobs);await press("applyJobs");
    await id("reference").fill("Pilot QA 7441");
    await has("feasible","8 / 10");await has("planned","152.00 m");
    await id("age").fill("251");await has("held","10");
    await press("logJump");await waitValue("missingN","10");
    assert.equal(await p.locator(".entry").filter({hasText:"stale input"}).count(),3);
    const stale=await get("blankLog");
    await press("backPlan");await id("age").fill("0");
    await id("aisle").selectOption("L1");await press("toggleAisle");
    await has("feasible","5 / 10");await has("planned","150.00 m");
    const expectedPlan=await get("export");
    copy=await get("offline");
    assert(!copy.includes("Pilot QA")&&!copy.includes("รับเข้า"));
    await press("logTab");await id("logView").waitFor();await waitValue("missingN","10");
    await has("logPlan","รับเข้า – G7");
    const details=p.locator("#logGuide summary");
    await details.click();
    await has("reportId",sha(expectedPlan));
    await details.click();
    await upload("importLog",stale);await id("logAlert").waitFor();await result(0,0,10,0);
    await field(0,0).fill("4");await field(0,1).fill("1");await field(0,2).selectOption("Traffic");
    await field(1,1).fill("3");await field(2,1).fill("1");
    await result(4,5,1,1);
    await shot("Survey");
    const saved=await get("saveReview"),report=await get("exportLog");
    const data=JSON.parse(saved);
    assert.equal(data.practice,false);
    assert.equal(data.report_sha256,sha(expectedPlan));
    assert(data.plan.raw.includes("รับเข้า")&&!report.toString().includes("Practice"));
    if(desktop){
      write("Survey.json",saved);write("Tally.csv",report);write("Planning.csv",expectedPlan);
      if(output&&chromium)await p.pdf({path:join(output,"Survey.pdf"),format:"A4",preferCSSPageSize:true});
    }
    const lines=report.toString().trim().split(/\r?\n/);
    const invalidTally=[
      [lines[0],lines[1],lines[1],lines[3]],
      [lines[0],lines[1].replace(data.plan_sha256,"a".repeat(64)),...lines.slice(2)],
      [lines[0],lines[1].replace('"4","1","Traffic"','"6","1","Traffic"'),...lines.slice(2)],
      [lines[0],lines[1].replace('"Traffic"','"=1+1"'),...lines.slice(2)],
      [lines[0],lines[1].replace('"Traffic"','"Traffic",""'),...lines.slice(2)],
      [lines[0],lines[1].replace('"4","1","Traffic"','"0.5","0","Traffic"'),...lines.slice(2)],
      [lines[0],lines[1].replace('"Entered by reviewer"','"Practice"'),...lines.slice(2)]
    ];
    for(const bad of invalidTally){
      await upload("importLog",bad.join("\n"));await id("logAlert").waitFor();
      assert.deepEqual(await get("saveReview"),saved);
    }
    // The older offline tally has no snapshot ID. Require the operator to opt in.
    const legacy=lines.map(line=>line.slice(0,line.lastIndexOf(","))).join("\n");
    const older=async accept=>{
      const notice=p.waitForEvent("dialog");
      const loading=upload("importLog",legacy);
      const prompt=await notice;
      assert.match(prompt.message(),/unused aisles/);
      if(accept)await prompt.accept();else await prompt.dismiss();
      await loading;
    };
    await older(false);await result(4,5,1,1);
    await older(true);await waitValue("logNotice","Tally matched. Totals recalculated.");
    assert.deepEqual(await get("saveReview"),saved);
    await field(0,1).fill("0");await result(4,4,2,0);
    const wrong={...data,plan:{...data.plan,blocked:[]}};
    await upload("openReview",JSON.stringify(wrong),"json");await id("logAlert").waitFor();
    await result(4,4,2,0);
    await upload("openReview",saved,"json");await id("replace").waitFor();
    await press("cancelReplace");await result(4,4,2,0);
    await upload("openReview",saved,"json");await press("accept");
    await result(4,5,1,1);assert.deepEqual(await get("saveReview"),saved);
    const changed=lines.slice(1).reverse().map(row=>row.replace(/"Traffic","0","1"/,'"Loading","999","999"'));
    await upload("importLog",[lines[0],...changed].join("\n"));
    await waitValue("logNotice","Tally matched. Totals recalculated.");
    assert.equal(await field(0,2).inputValue(),"Loading");
    await result(4,5,1,1);
    const updated=await get("exportLog");
    assert(updated.includes('"Loading","0","1"')&&!updated.includes('"999"'));
    await press("planTab");
    assert.deepEqual(await get("offline"),copy);
    if(!mobile){
      await id("logTab").focus();await p.keyboard.press("Enter");await id("logView").waitFor();
      await p.keyboard.press("Escape");await id("planner").waitFor();
      assert(await id("planTab").evaluate(n=>document.activeElement===n));
    }
    assert(await p.evaluate(()=>!window.name&&location.hash==="#review"&&!location.search));
    cases.push({width,practice:[9,3,1,1],custom:[4,5,1,1],rejected:invalidTally.length+3,review:sha(saved),report:sha(report)});
    return copy;
  }finally{await ctx.close();}
}
try{
  for(const [w,h] of [[1440,900],[390,844],[320,650]]){
    const copy=await exercise(w,h);
    if(checks.offline)assert.equal(sha(copy),checks.offline);
    else checks.offline=sha(copy);
    if(w===1440){
      mkdirSync("build",{recursive:true});
      const folder=mkdtempSync(resolve("build","shift-log-")),path=join(folder,"tool.html");
      writeFileSync(path,copy,{flag:"wx"});
      try{await exercise(w,h,pathToFileURL(path).href);}
      finally{unlinkSync(path);rmdirSync(folder);}
    }
  }
  assert.deepEqual(traffic,[]);
  assert.deepEqual(errors,[]);
  write("audit.json",JSON.stringify(checks,null,2)+"\n");
  console.log(engine,browser.version(),"PASS",checks.page,"review, CSV, plan, print and offline",cases.length,"checks, zero network calls after navigation");
}finally{await browser.close();}
