// Open the index from the operator map and check every cited record against the checkout.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";

const [python,chrome,url,output]=process.argv.slice(2);
const checking=python==="--check"||python==="--check-public";
const remote=python==="--check-public"||url?.startsWith("https://");
const page="submission/QNX-Coverage.html";
const fleet="submission/Fleet-Dispatch.html";
const target=url||pathToFileURL(resolve(page)).href;
const pageData=await readFile(page);
const hasShippingPick=pageData.includes('id="item-shipping-pick"');
const dir=resolve(output||("results/endurance-review/factory-square/"+(remote?"online/":"")+"qnx-coverage"+(hasShippingPick?"/shipping-pick":"")));
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const pageHash=sha(pageData),fleetHash=sha(await readFile(fleet));
const labels=[["desktop",1440,900],["phone",390,844]];
const receiptPath=join(dir,"browser.json");
const sourceJSON=async path=>JSON.parse(await readFile(path,"utf8"));

async function verify(r){
  assert.equal(r.schema,"loadwise-qnx-coverage-browser/1");
  assert.equal(r.page_sha256,pageHash);
  assert.equal(r.fleet_sha256,fleetHash);
  if(remote){
    assert.match(r.source,/^https:\/\/.+\/submission\/QNX-Coverage\.html$/);
    assert.equal(r.application_html_sha256,pageHash);
    assert.match(r.served_page_sha256,/^[a-f0-9]{64}$/);
  }else assert.equal(r.source,page);
  assert.ok(r.groups.length>1&&r.items.length>=r.groups.length);
  assert.equal(new Set(r.groups).size,r.groups.length);
  assert.equal(new Set(r.items.map(i=>i.id)).size,r.items.length);
  for(const item of r.items){
    assert.ok(r.groups.includes(item.group)&&item.sources.length>0,item.id);
    for(const file of item.sources)assert.ok(Object.hasOwn(r.sources,file),file);
  }
  const route=await sourceJSON("results/endurance-v2/square-dispatch/report.json");
  const twin=await sourceJSON("results/endurance-v2/twin-forklift/report.json");
  const measures=[["factory-routes",[route.counts.ADMIT,route.counts.HOLD]],
                 ["twin-lifts",[twin.cases.native.longest_simultaneous_loaded_ascent_s]]];
  if(hasShippingPick){
    const pick=await sourceJSON("results/endurance-v2/shipping-pick/report.json");
    const linkedPageHash=sha(await readFile("submission/Shipping-Pick.html"));
    measures.push(["shipping-pick",[pick.cases.native.carton_mass_kg,Number(pick.cases.native.measured_horizontal_travel_m.toFixed(3)),
                                     pick.cases["native-flat"].phase_counts.CLEARANCE_HOLD]]);
    for(const [label] of labels)assert.deepEqual(r.views[label].shipping_pick,{placed_run:pick.cases.native.run_id,
      held_run:pick.cases["native-flat"].run_id,phase:"CLEARANCE_HOLD",slot:pick.slot,page_sha256:linkedPageHash});
  }
  for(const [id,expected] of measures){
    const row=r.items.find(i=>i.id===id);
    assert.ok(row,id);
    const values=(row.measurement.replaceAll(",","").match(/\d+(?:\.\d+)?/g)||[]).map(Number);
    for(const v of expected)assert.ok(values.includes(v),id+" is missing measured value "+v);
  }
  for(const [path,digest] of Object.entries(r.sources)){
    assert.ok(!path.includes("..")&&/^(results|docs|runtime|sim|route_net|gazebo_bridge)\//.test(path),path);
    const content=(await readFile(path,"utf8")).replaceAll("\r\n","\n");
    assert.equal(sha(content),digest,path);
  }
  for(const [label,width] of labels){
    const v=r.views[label];assert.equal(v.width,width);assert.equal(v.fits,true);
    assert.deepEqual(v.opened_groups,r.groups);assert.equal(v.evidence_open,true,label+" evidence disclosure");
    assert.equal(v.replay_loaded,true);assert.equal(v.arrived_from_fleet,true);
    const filename=label+".jpg",img=await readFile(join(dir,filename));
    assert.equal(img.readUInt16BE(0),0xffd8);assert.equal(sha(img),r.images[filename]);
  }
}
if(checking){
  await verify(JSON.parse(await readFile(receiptPath)));
}else{
  assert.ok(python&&chrome,"Usage: PYTHON CHROME [URL] [OUT], --check or --check-public");
  await mkdir(dir,{recursive:true});
  const r={schema:"loadwise-qnx-coverage-browser/1",source:remote?target:page,
    page_sha256:pageHash,fleet_sha256:fleetHash,images:{},views:{}};
  await withBrowser(python,chrome,async({cdp,evaluate,exceptions,info})=>{
    r.browser=info.product;
    for(const [label,width,height] of labels){
      const mobile=label==="phone";
      await cdp("Page.navigate",{url:"about:blank"});
      await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile});
      await cdp("Emulation.setTouchEmulationEnabled",{enabled:mobile,maxTouchPoints:2});
      async function activate(selector){
        const xy=await evaluate(`(()=>{const el=document.querySelector(${JSON.stringify(selector)});
          if(!el)return null;el.scrollIntoView({block:'center',behavior:'instant'});
          const r=el.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;
          return r.width>0&&el.contains(document.elementFromPoint(x,y))?{x,y}:null;})()`);
        assert.ok(xy,"Unreachable "+selector);
        if(mobile){
          await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[xy]});
          await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
        }else for(const type of ["mousePressed","mouseReleased"])
          await cdp("Input.dispatchMouseEvent",{type,button:"left",clickCount:1,...xy});
      }
      await cdp("Page.navigate",{url:new URL("Fleet-Dispatch.html",target).href});
      await until(()=>evaluate("window.squareFleetInspection?.().active"),"factory map");
      await activate('a[href="QNX-Coverage.html"]');
      await until(()=>evaluate("!!document.querySelector('article.coverage-item')"),"QNX coverage index");
      const state=await evaluate(`(()=>{
        const groups=[...document.querySelectorAll('section.coverage-group')];
        const nav=[...document.querySelectorAll('#systems a')].map(el=>el.hash.slice(1));
        const items=[...document.querySelectorAll('article.coverage-item')].map(el=>({
          id:el.dataset.item,group:el.closest('section').dataset.group,
          decision:el.querySelector('.decision')?.textContent.trim(),
          measurement:el.querySelector('.measurement')?.textContent.trim(),
          host:el.querySelector('.host')?.textContent.trim(),
          records:[...el.querySelectorAll('code[data-source]')].map(s=>[s.dataset.source,s.dataset.sha256])
        }));
        const count=document.getElementById('coverage-count');
        return {groups:groups.map(g=>g.id),nav,items,counts:[Number(count.dataset.groups),Number(count.dataset.items)],
          fits:document.documentElement.scrollWidth<=innerWidth+1,title:document.querySelector('h1')?.textContent.trim()};
      })()`);
      assert.deepEqual(state.groups,state.nav);assert.deepEqual(state.counts,[state.groups.length,state.items.length]);
      assert.ok(state.title.includes("QNX"));assert.ok(state.fits,label+" overflow");
      const sourceMap={},items=[];
      for(const item of state.items){
        assert.ok(item.decision&&item.measurement&&item.host&&item.records.length,item.id);
        for(const [path,digest] of item.records){
          assert.match(digest,/^[0-9a-f]{64}$/);if(Object.hasOwn(sourceMap,path))assert.equal(sourceMap[path],digest);
          sourceMap[path]=digest;
        }
        items.push({id:item.id,group:item.group,measurement:item.measurement,sources:item.records.map(pair=>pair[0])});
      }
      if(!mobile){r.groups=state.groups;r.items=items;r.sources=sourceMap;}
      else{assert.deepEqual(state.groups,r.groups);assert.deepEqual(items,r.items);assert.deepEqual(sourceMap,r.sources);}
      if(remote){
        const {frameTree:{frame}}=await cdp("Page.getResourceTree");
        const {content,base64Encoded}=await cdp("Page.getResourceContent",{frameId:frame.id,url:frame.url});
        const identity=await publicSquareIdentity(Buffer.from(content,base64Encoded?"base64":"utf8"));
        assert.equal(identity.application_html_sha256,pageHash);if(!mobile)Object.assign(r,identity);
      }
      const image=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:90})).data,"base64");
      await writeFile(join(dir,label+".jpg"),image);r.images[label+".jpg"]=sha(image);
      const opened=[];
      for(const group of r.groups){
        await activate('#systems a[href="#'+group+'"]');
        await until(()=>evaluate("location.hash==="+JSON.stringify("#"+group)),"group "+group);opened.push(group);
      }
      const detail="#"+r.groups.at(-1)+" details.evidence";
      if(mobile)await activate(detail+" > summary");
      else{
        await evaluate("document.querySelector("+JSON.stringify(detail+" > summary")+").focus()");
        await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:"Enter",code:"Enter",windowsVirtualKeyCode:13,text:"\r"});
        await cdp("Input.dispatchKeyEvent",{type:"keyUp",key:"Enter",code:"Enter",windowsVirtualKeyCode:13});
      }
      const evidence=await until(()=>evaluate(`(()=>{const d=document.querySelector(${JSON.stringify(detail)});return d.open&&d.querySelector('code[data-source]').getClientRects().length>0;})()`),label+" source disclosure",3500);
      await activate("#featured-replay");
      await until(()=>evaluate("!!window.twinLiftInspection"),"real recorded fork replay");
      r.views[label]={width,height,fits:state.fits,opened_groups:opened,evidence_open:evidence,
        arrived_from_fleet:true,replay_loaded:await evaluate("twinLiftInspection().trial==='native'")};
      if(hasShippingPick){
        await cdp("Page.navigate",{url:target});
        await until(()=>evaluate("!!document.querySelector('#item-shipping-pick a.replay')"),"Shipping F responsibility");
        await activate("#item-shipping-pick a.replay");
        await until(()=>evaluate("document.getElementById('desk')?.dataset.case==='native'"),"registered carton workcell");
        const {frameTree:{frame:workcell}}=await cdp("Page.getResourceTree");
        const body=await cdp("Page.getResourceContent",{frameId:workcell.id,url:workcell.url});
        const linked=await publicSquareIdentity(Buffer.from(body.content,body.base64Encoded?"base64":"utf8"));
        const placed_run=await evaluate("document.getElementById('runId').textContent.trim()");
        await activate("#flat");
        await until(()=>evaluate("document.getElementById('desk')?.dataset.case==='native-flat'"),"original shelf clearance hold");
        const held=await evaluate("(()=>({held_run:document.getElementById('runId').textContent.trim(),phase:document.getElementById('phase').textContent.trim(),slot:JSON.parse(document.getElementById('data').textContent).slot}))()");
        r.views[label].shipping_pick={placed_run,...held,page_sha256:linked.application_html_sha256};
      }
    }
    assert.deepEqual(exceptions,[]);
  });
  await verify(r);await writeFile(receiptPath,JSON.stringify(r,null,2)+"\n");
}
console.log("PASS QNX control index, archived source identities, group navigation and measured lift replay");
