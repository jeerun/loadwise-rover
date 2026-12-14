// node operator_ui/check_aisle_planner.mjs path-or-url [chromium|webkit] [new-output-directory]
import {createRequire} from "node:module";
import assert from "node:assert/strict";
import {mkdirSync,readFileSync,writeFileSync,mkdtempSync,unlinkSync,rmdirSync} from "node:fs";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";
const engines=createRequire(import.meta.url)("playwright");
const [input,browserName="chromium",dest]=process.argv.slice(2);
assert(input&&["chromium","webkit"].includes(browserName));
const url=/^https?:\/\//.test(input)?input:pathToFileURL(resolve(input)).href;
if(dest)mkdirSync(dest);
const chromium=browserName==="chromium";
const browser=await engines[browserName].launch(chromium?{executablePath:process.env.CHROME_PATH}:{});
const jobs="from,to,trips,loaded_width_m,gap_m\nReceiving,Packing,6,1.26,0.16\nReceiving,Junction,4,1.86,0.12\nWest,Packing,3,2.01,0.12\n";
const fails=[],reports=[];
const widths=[[1440,900],[390,844],[320,650]];
const write=(name,body)=>{if(dest)writeFileSync(join(dest,name),body,{flag:"wx"});};
async function check([width,height]){
  const mobile=width<500,desktop=width===1440;
  const p=await browser.newPage({viewport:{width,height},isMobile:mobile,hasTouch:mobile,
    acceptDownloads:true,reducedMotion:"reduce"});
  const net=[];
  p.on("request",r=>{if(!r.isNavigationRequest()&&/^https?:/.test(r.url()))net.push(r.url())});
  p.on("pageerror",e=>fails.push(e.message));
  p.on("console",m=>{if(m.type()==="error")fails.push(m.text().slice(0,200))});
  p.setDefaultTimeout(4700);
  const el=id=>p.locator("#"+id), click=id=>el(id).click(),txt=id=>el(id).innerText(),set=(id,n)=>el(id).fill(String(n));
  const equal=async(id,val)=>assert.equal(await txt(id),val,id+" at "+width);
  const disabled=async(id,expected=true)=>assert.equal(await el(id).isDisabled(),expected,id+" disabled");
  const screenshot=async(name,all=true)=>{
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth),name+" overflow");
    if(dest)await p.screenshot({path:join(dest,name+"-"+width+".jpg"),fullPage:all,quality:96});
  };
  async function fetchFile(id,asPath=false){
    const [d]=await Promise.all([p.waitForEvent("download"),click(id)]);
    const data=readFileSync(await d.path());
    if(dest&&desktop)write(d.suggestedFilename(),data);
    return asPath?await d.path():data;
  }
  async function attach(id,buffer,ext="csv"){
    await el(id).setInputFiles({name:"check."+ext,mimeType:ext==="csv"?"text/csv":"application/json",buffer:Buffer.from(buffer)});
  }
  const started=performance.now();
  await p.goto(url,{timeout:35000});
  await el("desk").waitFor({state:"visible"});
  const loadMs=Math.round(performance.now()-started);
  await equal("extra","+488.40 m");
  await equal("source","QNX match #2 ↗");
  await equal("planned","568.80 m");
  assert.equal(await el("diagram").locator(".route").count(),1);
  assert.equal(await el("diagram").locator(".closure").count(),1);
  await screenshot("Start");
  await click("sampleShift");await equal("planned","168.00 m");await equal("held","3");
  await click("rankJump");assert(await el("stress").evaluate(e=>e.open));
  await click("demo");await click("source");await el("proof").locator("summary").click();
  assert.match(await txt("packets"),/LWSQ1/);
  assert.equal(await el("comparisons").locator(".record").count(),4);
  await screenshot("Proof",false);
  await p.keyboard.press("Escape");
  assert.equal(await el("proof").isVisible(),false);
  await click("compare");await equal("source","Compare with QNX"); // Age remains 0 ms. Reply #1 was at 1 ms.
  await equal("verdict","Open · 6.70 m per trip");
  assert.equal(await el("diagram").locator(".closure").count(),0);
  await equal("extra","0.00 m");
  const condition=i=>el("presets").locator("button").nth(i).click();
  await condition(0);await equal("source","QNX match #1 ↗");
  await condition(2);await equal("source","QNX match #3 ↗");await equal("planned","—");await equal("held","12");
  await condition(3);await equal("source","QNX match #4 ↗");
  await click("compare");await equal("source","Compare with QNX");
  await condition(0);await equal("source","QNX match #1 ↗");
  await set("width","0.601");await equal("source","Compare with QNX");
  await set("age",250);await equal("held","0");await set("age",251);await equal("held","12");
  await set("age","");for(const id of ["save","export","print","add","source","from"])await disabled(id);
  assert.equal(await el("layers").locator(":scope > *").count(),0);
  await set("age",0);await disabled("export",false);
  await click("useLayout");await set("editorText","=1,D,1,2");await disabled("apply");
  await set("editorText","A,B,2,3\nB,A,1,2");await disabled("apply");
  await click("fill");await disabled("apply",false);
  const layout=await fetchFile("template");
  await set("editorText","X,Y,0,0");await attach("csvFile",layout);
  await el("apply").and(p.locator(":enabled")).waitFor();
  await screenshot("Layout",false);
  await click("apply");await click("cancelReplace");assert(await el("editor").isVisible());
  await click("apply");await click("accept");
  await equal("layoutName","My aisles");await equal("source","Compare with QNX");
  await equal("verdict","Open · 20.00 m per trip");
  await click("useJobs");await set("jobsText","Missing,Junction,12,1,0.1");await disabled("applyJobs");
  await attach("jobsFile",jobs);
  await el("applyJobs").and(p.locator(":enabled")).waitFor();
  await equal("jobsStatus","3 jobs · 13 trips · 3 held");
  await screenshot("Jobs",false);
  if(dest&&desktop)write("Example-jobs.csv",jobs);
  await click("applyJobs");await equal("planned","168.00 m");await equal("feasible","10 / 13");
  await equal("held","3");await click("useJobs");
  assert.match((await fetchFile("saveJobs")).toString(),/West,Packing,3,2.01,0.12/);
  await click("cancelJobs");
  await set("reference","=A2");await disabled("export");
  await set("reference","Example receiving shift");await disabled("export",false);
  await el("stress").locator("summary").click();
  const stressFirst=el("stressRows").locator(".stressRow").first();
  await stressFirst.waitFor();
  assert.match(await stressFirst.innerText(),/4 newly held/);
  assert.match(await stressFirst.innerText(),/6 longer/);
  if(desktop&&dest&&chromium)await p.pdf({path:join(dest,"Before.pdf"),format:"A4"});
  await click("showAll");
  assert.equal(await el("stressRows").locator(".stressRow").count(),4);
  const impactCsv=await fetchFile("exportStress");
  assert.match(impactCsv.toString(),/"10","3","4","6","72","1 \| 2"/);
  assert(await el("viewport").evaluate(e=>e.scrollWidth<=e.clientWidth+1),"The example must fit the map without horizontal panning");
  await screenshot("Rank");
  await stressFirst.locator("button").click();
  await equal("held","7");await equal("extra","+72.00 m");await equal("planned","192.00 m");
  await equal("verdict","Detour · 32.00 m per trip");await equal("closed","Closed · Receiving – Junction");
  if(mobile){await click("jobJump");assert(await el("trips").evaluate(e=>document.activeElement===e));}
  await el("itinerary").locator("summary").click();
  const steps=el("steps").locator("button");
  assert.equal(await steps.count(),2);
  assert.match(await steps.first().innerText(),/Receiving → West/);
  await steps.last().click();assert.equal(await el("aisle").inputValue(),"L4");
  await screenshot("Shift");
  if(desktop&&dest&&chromium)await p.pdf({path:join(dest,"Shift.pdf"),format:"A4",
    margin:{left:"12mm",right:"12mm",top:"12mm",bottom:"12mm"}});
  const saved=await fetchFile("save"),out=await fetchFile("export");
  assert.equal(JSON.parse(saved).jobs.length,3);
  assert.equal(JSON.parse(saved).reference,"Example receiving shift");
  assert.equal(out.toString().trim().split("\n").length,4);
  assert.match(out.toString(),/"192","72","0"/);
  assert.match(out.toString(),/"INSUFFICIENT_WIDTH","","","","","3"/);
  assert(!out.toString().includes("square-live-"));
  await el("rows").locator(".jobRow").nth(2).locator("button").first().click();
  await equal("verdict","Hold · Too narrow");assert.match(await txt("note"),/2\.20 m.*2\.25 m/);
  await screenshot("Width");
  await click("editLayout");
  await set("editorText",layout.toString().replace(",18,2.2",",18,2.25"));
  await click("apply");await equal("held","4");await equal("planned","246.00 m");
  await click("add");await equal("jobTitle","Job 04");
  await el("rows").locator(".remove").last().click();await equal("held","4");
  await attach("planFile",JSON.stringify({...JSON.parse(saved),kernel:"mismatched"}),"json");
  await el("message").waitFor();await equal("planned","246.00 m");
  await attach("planFile",saved,"json");await click("accept");
  await equal("held","7");await equal("extra","+72.00 m");await equal("planned","192.00 m");
  await click("compare");await equal("planned","168.00 m");await equal("held","3");
  await click("editLayout");
  await set("editorText","\u0e42\u0e23\u0e07\u0e07\u0e32\u0e19,CustomerXYZ,4,1.5");
  await click("apply");await click("accept");await equal("planned","4.00 m");
  assert.match(await txt("rows"),/CustomerXYZ/);
  const offlinePath=await fetchFile("offline",true),offline=readFileSync(offlinePath);
  assert(!offline.toString().includes("CustomerXYZ"));
  if(desktop){
    await set("gap",0);await disabled("save");
    await set("gap",.1);
    await click("editLayout");
    const rows=Array.from({length:47},(_,i)=>"Location "+i+",Location "+(i+1)+",3,1.4");
    await set("editorText",rows.join("\n"));await click("apply");await click("accept");
    await equal("planned","141.00 m");
    if(!(await el("itinerary").evaluate(e=>e.open)))await el("itinerary").locator("summary").click();
    await steps.last().click();assert(await el("viewport").evaluate(e=>e.scrollLeft>e.scrollWidth/2));
    await screenshot("Limits",false);
    if(dest&&chromium)await p.pdf({path:join(dest,"Limits.pdf"),format:"A4"});
    await click("demo");await click("accept");await equal("source","QNX match #2 ↗");
  }
  assert.deepEqual(net,[]);
  // On Windows, WebKit rejects even file: navigations in Playwright's offline
  // mode. Abort every HTTP(S) request and fail the test on any attempt.
  const noNetwork=await browser.newPage({viewport:{width,height},offline:chromium,serviceWorkers:"block"});
  await noNetwork.context().route(/^https?:/,r=>{net.push(r.request().url());return r.abort()});
  noNetwork.on("pageerror",err=>fails.push(err.message));
  noNetwork.setDefaultTimeout(3000);
  mkdirSync("build",{recursive:true});
  const folder=mkdtempSync(join(process.cwd(),"build","loadwise-aisles-"));
  const copy=join(folder,"offline.html");
  writeFileSync(copy,offline,{flag:"wx"});
  try{
    await noNetwork.goto(pathToFileURL(copy).href);
    assert.equal(await noNetwork.locator("#extra").innerText(),"+488.40 m");
    await noNetwork.locator("#planFile").setInputFiles({name:"restore.json",mimeType:"application/json",buffer:saved});
    await noNetwork.locator("#held").filter({hasText:"7"}).waitFor();
    assert.equal(await noNetwork.locator("#extra").innerText(),"+72.00 m");
    assert.deepEqual(net,[]);
  }finally{
    await noNetwork.close();
    unlinkSync(copy);
    rmdirSync(folder);
  }
  reports.push({width,loadMs,offlineBytes:offline.length,externalRequests:net.length});
  await p.close();
}
try{
  for(const pair of widths)await check(pair);
  assert.deepEqual(fails,[]);
  const report=JSON.stringify({browser:browserName,version:browser.version(),reports});
  write("checks.json",report+"\n");
  console.log(report);
}finally{
  await browser.close();
}
