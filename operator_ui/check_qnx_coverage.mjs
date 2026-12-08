// Open the index from the operator map and check every cited record against the checkout.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {dirname,join,resolve} from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";
import {publishedReleases} from "./published_release.mjs";

const [python,chrome,url,output]=process.argv.slice(2);
const checking=python==="--check"||python==="--check-public";
const remote=python==="--check-public"||url?.startsWith("https://");
const page="submission/QNX-Coverage.html";
// Two linked pages that a hosted site serves in another form than this checkout's file. The stage publishes a
// public reading copy of the factory-control replay (scripts/lwfc_public_sources.py), and it serves the forklift
// page as a transport: a small document that assembles the page from a payload and byte ranges of the fleet
// map, compares its SHA-256 with the declared one and writes it into itself (scripts/judge_shared_pages.py).
const controlPage="submission/Factory-Control.html",forkliftPage="submission/Shipping-Forklift.html";
const target=url||pathToFileURL(resolve(page)).href;
const pageData=await readFile(page);
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const sourceJSON=async path=>JSON.parse(await readFile(path,"utf8"));
// A stored online receipt describes the published release it observed. Its page and fleet identities come
// from that release's record and its edition from the entries it lists, not from the page in this checkout,
// which the offline receipt covers. --check-public [OUT] checks the receipt in OUT, or every registered
// online receipt.
const releases=python==="--check-public"?await publishedReleases():null;
let release=null,published=null,hasShippingPick,hasForklift,hasMatrix,hasRoller,hasWest,fleet,dir,pageHash,fleetHash,receiptPath;
// The entries whose replay this check opens from the index, and the section of each view that records the replay.
const replays={"shipping-pick":"shipping_pick","shipping-forklift":"shipping_forklift","shipping-pallet-matrix":"pallet_rack",
  "rail-roller-zones":"roller_zones","west-freight-transfer":"west_transfer","lwfc-shift":"factory_control"};
const viewFacts=["width","height","fits","opened_groups","evidence_open","arrived_from_fleet","replay_loaded"];
// The index as a page's markup lists it: each group in order, and each entry with the group that holds it.
function pageIndex(bytes){
  // The index as the markup lists it: the groups, the entries, and the sources that each entry cites with the
  // digest the page gives for each.
  const html=bytes.toString("utf8"),groups=[],entries=[],cited=[],digests={};let group=null,open=false;
  for(const [,section,name,entry,source,digest,close] of html.matchAll(/<section class="coverage-group" id="([^"]+)" data-group="([^"]+)"|<article class="coverage-item" data-item="([^"]+)"|<code data-source="([^"]+)" data-sha256="([0-9a-f]{64})">|(<[/]article>)/g)){
    if(section){groups.push(section);group=name;}
    else if(entry){entries.push([entry,group]);cited.push([]);open=true;}
    else if(close)open=false;
    else if(open){
      cited.at(-1).push(source);
      assert.equal(digests[source]??=digest,digest,page+" cites "+source+" with two digests");
    }
  }
  const count=html.match(/id="coverage-count" data-items="(\d+)" data-groups="(\d+)"/);
  assert.deepEqual(count?.slice(1).map(Number),[entries.length,groups.length],"The markup of "+page+" differs from the page's own count");
  return {groups,entries,cited,digests};
}
function edition(receipt,observed,publishedRecord){
  release=observed;published=publishedRecord;
  // A stored online receipt names its edition by the entries it lists. verify() then requires every replay that
  // those entries link, so a receipt cannot leave out a section and have the rules of that section skipped.
  const entry=id=>release?published.items.some(item=>item.id===id):pageData.includes('id="item-'+id+'"');
  hasShippingPick=entry("shipping-pick");
  hasForklift=entry("shipping-forklift");
  hasMatrix=entry("shipping-pallet-matrix");
  hasRoller=entry("rail-roller-zones");
  hasWest=entry("west-freight-transfer");
  fleet=hasMatrix?"submission/Pallet-Fleet.html":"submission/Fleet-Dispatch.html";
  const folder=hasWest?"/west-transfer":hasRoller?"/roller-zones":hasMatrix?"/pallet-rack":hasForklift?"/shipping-forklift":hasShippingPick?"/shipping-pick":"";
  dir=receipt?dirname(receipt):resolve(output||("results/endurance-review/factory-square/"+(remote?"online/":"")+"qnx-coverage"+folder));
  receiptPath=join(dir,"browser.json");
}
edition(null,null,null);
async function identities(){
  pageHash=release?release.application(page):sha(pageData);
  fleetHash=release?release.application(fleet):sha(await readFile(fleet));
}
await identities();
const labels=[["desktop",1440,900],["phone",390,844]];

async function verify(r){
  assert.equal(r.schema,"loadwise-qnx-coverage-browser/1");
  // hosted_pages: what the visit read at those two addresses and from the site's manifest. The bytes it received
  // must be the manifest's entry, and what a transport wrote must be the application the manifest names. A
  // registered receipt is also compared with the manifest entries of its release.
  const hosted=r.hosted_pages??{};
  if(r.hosted_pages!==undefined)assert.ok(remote&&Object.keys(hosted).length>0,"Only a hosted site serves a linked page in another form");
  for(const [file,seen] of Object.entries(hosted)){
    assert.ok([controlPage,forkliftPage].includes(file),file);
    const transport=file===forkliftPage;
    assert.deepEqual(Object.keys(seen).sort(),["manifest_file_sha256","served_sha256",
      ...(transport?["manifest_application_sha256","written_application_sha256"]:[])].sort());
    for(const digest of Object.values(seen))assert.match(digest,/^[0-9a-f]{64}$/);
    assert.equal(seen.served_sha256,seen.manifest_file_sha256,file+": the served bytes differ from the published manifest");
    if(transport){
      assert.equal(seen.written_application_sha256,seen.manifest_application_sha256,file+": the written page differs from the published manifest");
      assert.notEqual(seen.written_application_sha256,seen.served_sha256);
    }
    if(release){
      assert.equal(seen.manifest_file_sha256,release.manifestFile(file));
      if(transport)assert.equal(seen.manifest_application_sha256,release.sharedPageApplication(file));
    }
  }
  assert.equal(r.page_sha256,pageHash);
  assert.equal(r.fleet_sha256,fleetHash);
  if(remote){
    assert.match(r.source,/^https:\/\/.+\/submission\/QNX-Coverage\.html$/);
    if(release)assert.equal(r.source,release.base+page,"Online receipt of another address than the coverage page of release "+release.id);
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
  assert.deepEqual(Object.keys(r.sources).sort(),[...new Set(r.items.flatMap(item=>item.sources))].sort(),"Every recorded source is cited by an entry");
  // The receipt lists the whole index of its page: every group in order and every entry with its group. The page
  // of a stored online receipt is its release's. This checkout holds those bytes until the page next changes;
  // python -m scripts.check_public_release --history reads them at the release's revision at any time.
  if(!release||sha(pageData)===pageHash){
    const listed=pageIndex(pageData);
    assert.deepEqual(r.groups,listed.groups,"The receipt's groups differ from the index");
    assert.deepEqual(r.items.map(item=>[item.id,item.group]),listed.entries,"The receipt's entries differ from the index");
    // Each entry cites exactly the sources that the page cites for it, and the receipt records the page's digest of
    // each: a receipt cannot leave a citation out and have that source go unread.
    assert.deepEqual(r.items.map(item=>item.sources),listed.cited,"An entry of the receipt cites other sources than the page");
    assert.deepEqual(r.sources,listed.digests,"The receipt's source digests differ from the page's citations");
  }
  // Each view records exactly the replays that the listed entries link.
  const linked=Object.entries(replays).filter(([id])=>r.items.some(item=>item.id===id)).map(([,section])=>section).sort();
  assert.deepEqual(Object.keys(r.views).sort(),["desktop","phone"]);
  for(const [label] of labels)assert.deepEqual(Object.keys(r.views[label]).filter(key=>!viewFacts.includes(key)).sort(),linked,
    label+" must record every replay that the listed entries link, and no other");
  const route=await sourceJSON("results/endurance-v2/square-dispatch/report.json");
  const twin=await sourceJSON("results/endurance-v2/twin-forklift/report.json");
  const measures=[["factory-routes",[route.counts.ADMIT,route.counts.HOLD]],
                 ["twin-lifts",[twin.cases.native.longest_simultaneous_loaded_ascent_s]]];
  if(hasWest){
    const folder="results/endurance-v2/west-freight-transfer/";
    const report=await sourceJSON(folder+"report.json"),native=await sourceJSON(folder+"native.json");
    const held=report.cases.restraint_hold.events,clear=report.cases.clear.events;
    const rows=gunzipSync(await readFile(folder+native.journals.restraint_hold.file)).toString().trim().split("\n").map(line=>JSON.parse(line));
    const b=rows[held.companion_received.seq-1],load=rows[held.load_accepted.seq-1];
    assert.equal(b.b[1].split(" ")[9],"OUTBOUND_RECEIVED");
    assert.equal(b.pt[1].split(" ")[5],"RESTRAINT_OPEN");assert.deepEqual(b.pt_state,[0,0]);
    assert.equal(load.pt[1].split(" ")[5],"LOAD_ACCEPTED");
    const expected={run:report.run_id,restraint_open:held.restraint_open.seq,companion_received:b.seq,
      load_accepted:load.seq,held_arrived:held.at_west.seq,clear_arrived:clear.at_west.seq,
      page_sha256:sha(await readFile("submission/West-Transfer.html"))};
    measures.push(["west-freight-transfer",[held.companion_received.time_s,report.gross_kg,held.load_accepted.time_s,
                                         held.at_west.time_s,clear.at_west.time_s]]);
    for(const [label] of labels){
      assert.deepEqual(r.views[label].west_transfer,expected);
      const file=label+"-west-transfer.jpg",bytes=await readFile(join(dir,file));
      assert.equal(bytes.readUInt16BE(0),0xffd8);assert.equal(r.images[file],sha(bytes));
    }
  }
  if(hasRoller){
    const folder="results/endurance-v2/freight-berth/roller-zones/";
    const receipt=await sourceJSON(folder+"native.json");
    const mixed=receipt.cases.three_cartons_on_freight_carriers;
    const audit=(await sourceJSON(folder+"audit.json")).three_cartons_on_freight_carriers;
    const wire=gunzipSync(await readFile(folder+mixed.journal)).toString().trim().split("\n").map(line=>JSON.parse(line));
    const secured=wire.find(([input,reply])=>input.split(" ")[2]==="2"&&reply.split(" ")[2]==="SECURED");
    const expected={command:secured[1],observation:secured[0],journal_sha256:mixed.sha256,
      elf_sha256:receipt.guest_elf_sha256,model:receipt.build.model,back:"Fleet-Orders.html?workcell=receiving",
      page_sha256:sha(await readFile("submission/Roller-Commands.html"))};
    measures.push(["rail-roller-zones",[...audit.secured.map(unit=>unit.gross_kg),wire.length,audit.max_speed_mps,
      Object.values(audit.refusals).reduce((total,count)=>total+count,0)]]);
    for(const [label] of labels)assert.deepEqual(r.views[label].roller_zones,expected);
  }
  if(hasShippingPick){
    const pick=await sourceJSON("results/endurance-v2/shipping-pick/report.json");
    const linkedPageHash=sha(await readFile("submission/Shipping-Pick.html"));
    measures.push(["shipping-pick",[pick.cases.native.carton_mass_kg,Number(pick.cases.native.measured_horizontal_travel_m.toFixed(3)),
                                     pick.cases["native-flat"].phase_counts.CLEARANCE_HOLD]]);
    for(const [label] of labels)assert.deepEqual(r.views[label].shipping_pick,{placed_run:pick.cases.native.run_id,
      held_run:pick.cases["native-flat"].run_id,phase:"CLEARANCE_HOLD",slot:pick.slot,page_sha256:linkedPageHash});
  }
  if(hasForklift){
    const cases=(await sourceJSON("results/endurance-v2/shipping-mobile-pick/report.json")).cases;
    const pallet=(await sourceJSON("results/endurance-v2/shipping-pallet-pick/report.json")).cases;
    const selected=[...Object.values(cases),...Object.values(pallet)].filter(c=>c.mode==="QNX");
    const page_sha256=sha(await readFile("submission/Shipping-Forklift.html"));
    measures.push(["shipping-forklift",[cases.native.carton_mass_kg,Number(cases.native.measured_horizontal_travel_m.toFixed(3)),
                                        Number(cases["native-east"].measured_horizontal_travel_m.toFixed(3))]]);
    measures.push(["shipping-pallet",[pallet.native.carton_mass_kg,pallet.native.pallet_mass_kg,
                                      Number(pallet.native.measured_horizontal_travel_m.toFixed(3))]]);
    for(const [label] of labels)assert.deepEqual(r.views[label].shipping_forklift,
      {run_ids:selected.map(c=>c.run_id).sort(),page_sha256});
    // Where the site served a transport, that digest is the one of the page the transport wrote. A release
    // whose manifest lists the page as a transport cannot have a receipt that read the page whole.
    if(hosted[forkliftPage])assert.equal(hosted[forkliftPage].written_application_sha256,page_sha256);
    else if(release)assert.ok(!release.manifest_observed.shared_page_application_sha256?.[forkliftPage],
      "Release "+release.id+" serves the forklift page as a transport; this receipt records none");
  }
  if(hasMatrix){
    const {cases,completed_addresses}=await sourceJSON("results/endurance-v2/shipping-pallet-matrix/report.json");
    const selected=Object.values(cases);
    const top=cases["F-N2-L3-B5"];
    const shutter=(await sourceJSON("results/endurance-review/pallet-rack/slots/F-N2-L3-B5/camera.json")).photos.carry;
    const commands=JSON.parse(gunzipSync(await readFile("results/endurance-v2/shipping-pallet-matrix/F-N2-L3-B5/wire.json.gz")));
    const expected={slot:top.slot,run:top.run_id,world:top.world_sha256,
      view:"carry",seq:shutter.seq,phase:shutter.phase,command:commands[shutter.seq-1].command,
      records:Object.fromEntries(selected.map(c=>[c.slot,[c.run_id,c.world_sha256]])),
      page_sha256:sha(await readFile("submission/Pallet-Rack.html"))};
    measures.push(["shipping-pallet-matrix",[selected.length,completed_addresses,
      selected.reduce((n,c)=>n+c.samples,0),Number(Math.max(...selected.filter(c=>c.transferred)
        .map(c=>c.maximum_measured_mast_m)).toFixed(3))]]);
    for(const [label] of labels)assert.deepEqual(r.views[label].pallet_rack,expected);
  }
  const lwfc=r.items.find(i=>i.id==="lwfc-shift");
  if(lwfc){
    // The factory-control entry cites the registered run's check.json first; its replay opens at the first incident.
    const check=await sourceJSON(lwfc.sources[0]);
    assert.match(lwfc.sources[0],/^results\/lwfc\/shift-[a-z0-9-]+\/check\.json$/);
    measures.push(["lwfc-shift",[check.checks.orders.done,check.checks.orders.orders,check.checks.separation.min_gap_m,
      check.checks.estop.fleet_at_rest_after_ms]]);
    // A hosted site serves the stage's public reading copy of this page; offline it is the checkout's file.
    // Where a release's manifest lists the page, its receipt must have read exactly those bytes.
    const controlHash=hosted[controlPage]?.served_sha256??sha(await readFile(controlPage));
    if(release&&Object.hasOwn(release.manifest_observed.files,controlPage))assert.equal(controlHash,release.manifestFile(controlPage));
    for(const [label] of labels)assert.deepEqual(r.views[label].factory_control,{href:"Factory-Control.html#incident",run:check.run_id,paused_at_first_incident:true,
      page_sha256:controlHash});
  }
  for(const [id,expected] of measures){
    const row=r.items.find(i=>i.id===id);
    assert.ok(row,id);
    const values=(row.measurement.replaceAll(",","").match(/\d+(?:\.\d+)?/g)||[]).map(Number);
    for(const v of expected)assert.ok(values.includes(v),id+" is missing measured value "+v);
  }
  const revised=[];
  for(const [path,digest] of Object.entries(r.sources)){
    assert.ok(!path.includes("..")&&/^(results|docs|runtime|sim|route_net|gazebo_bridge)\//.test(path),path);
    const content=(await readFile(path,"utf8")).replaceAll("\r\n","\n");
    // The published page cites the sources of its own revision. A source revised since then is reported;
    // python -m scripts.check_public_release --history compares every citation with that revision.
    if(release&&sha(content)!==digest){revised.push(path);continue;}
    assert.equal(sha(content),digest,path);
  }
  if(revised.length)console.log(`NOTE ${revised.length} of ${Object.keys(r.sources).length} sources cited by the published page were revised after it: ${revised.join(", ")}`);
  for(const [label,width] of labels){
    const v=r.views[label];assert.equal(v.width,width);assert.equal(v.fits,true);
    assert.deepEqual(v.opened_groups,r.groups);assert.equal(v.evidence_open,true,label+" evidence disclosure");
    assert.equal(v.replay_loaded,true);assert.equal(v.arrived_from_fleet,true);
    const filename=label+".jpg",img=await readFile(join(dir,filename));
    assert.equal(img.readUInt16BE(0),0xffd8);assert.equal(sha(img),r.images[filename]);
  }
}
if(checking){
  // Every registered online receipt of this check, each against its own release, or only the one given.
  const receipts=!releases?[{receipt:receiptPath}]
    :chrome?[{receipt:resolve(chrome,"browser.json"),release:releases.releaseOf(resolve(chrome,"browser.json"))}]
    :releases.observations("check_qnx_coverage.mjs");
  for(const observation of receipts){
    if(observation.release){
      edition(observation.receipt,observation.release,await sourceJSON(observation.receipt));
      await identities();
      for(const file of [page,fleet])await release.drift(file);
    }
    await verify(JSON.parse(await readFile(observation.receipt)));
    if(release)console.log(`PASS ${receiptPath.replaceAll("\\","/").split("/factory-square/")[1]} (release ${release.id})`);
  }
}else{
  assert.ok(python&&chrome,"Usage: PYTHON CHROME [URL] [OUT], --check or --check-public [OUT]");
  // Any other address would be recorded as this checkout's file, into the offline receipt's folder.
  assert.ok(!url||url.startsWith("https://"),"Give the https address of a hosted site, or no URL to open this checkout's file");
  if(remote)(await publishedReleases()).guardOutput(receiptPath);
  await mkdir(dir,{recursive:true});
  const r={schema:"loadwise-qnx-coverage-browser/1",source:remote?target:page,
    page_sha256:pageHash,fleet_sha256:fleetHash,images:{},views:{}};
  await withBrowser(python,chrome,async({cdp,evaluate,exceptions,info})=>{
    r.browser=info.product;
    // Chrome keeps a transport as its document's resource, so hash the text of each document.write where it
    // happens. document.write still receives the same text.
    if(remote)await cdp("Page.addScriptToEvaluateOnNewDocument",{source:`{
      const write=document.write;
      document.write=function(...pieces){
        (window.coverageWritten??=[]).push(crypto.subtle.digest('SHA-256',new TextEncoder().encode(pieces.join(''))).then(hash=>
          [...new Uint8Array(hash)].map(byte=>byte.toString(16).padStart(2,'0')).join('')));
        return Reflect.apply(write,this,pieces);
      };
    }`});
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
      // Record what the site served at a linked page's address, beside the manifest's entries for that address.
      async function hostedPage(file,seen){
        const manifest=await evaluate(`fetch(new URL('../manifest.json',location.href),{cache:'reload',credentials:'omit'}).then(r=>{if(!r.ok)throw Error('Missing public manifest');return r.json()})`);
        const entry={...seen,manifest_file_sha256:manifest.files[file].sha256};
        if(seen.written_application_sha256)entry.manifest_application_sha256=manifest.shared_page_application_sha256[file];
        if(mobile)assert.deepEqual(r.hosted_pages?.[file],entry,file+" differs between the two visits");
        else (r.hosted_pages??={})[file]=entry;
      }
      await cdp("Page.navigate",{url:new URL(fleet.split("/").at(-1),target).href});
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
      if(r.items.some(i=>i.id==="lwfc-shift")){
        await cdp("Page.navigate",{url:target});
        await until(()=>evaluate("!!document.querySelector('#item-lwfc-shift a.replay')"),"factory control responsibility");
        const href=await evaluate("document.querySelector('#item-lwfc-shift a.replay').getAttribute('href')");
        await activate("#item-lwfc-shift a.replay");
        await until(()=>evaluate("!!window.factoryControl&&document.readyState==='complete'").catch(()=>false),"LWFC replay");
        const fc=await evaluate("({run:factoryControl.run,paused_at_first_incident:!factoryControl.playing&&factoryControl.now===factoryControl.incidents[0]})");
        // Chrome keeps no resource content for this document, so read the bytes it opened: the file itself offline,
        // a fresh fetch of the same address on a served site.
        const opened=(await evaluate("location.href")).split("#")[0];
        const bytes=opened.startsWith("file:")?await readFile(fileURLToPath(opened))
          :Buffer.from(await evaluate("fetch(location.href.split('#')[0],{cache:'no-store'}).then(r=>r.text())"),"utf8");
        const linked=await publicSquareIdentity(bytes);
        if(remote&&linked.application_html_sha256!==sha(await readFile(controlPage)))
          await hostedPage(controlPage,{served_sha256:linked.application_html_sha256});
        r.views[label].factory_control={href,...fc,page_sha256:linked.application_html_sha256};
      }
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
      if(hasForklift){
        await cdp("Page.navigate",{url:target});
        await until(()=>evaluate("!!document.querySelector('#item-shipping-forklift a.replay')"),"wheeled forklift responsibility");
        await activate("#item-shipping-forklift a.replay");
        // While the large page is still being parsed its data block can be incomplete: not ready yet, not a failure.
        await until(()=>evaluate(`(()=>{const source=document.querySelector('#data[type="application/json"]');
          return location.pathname.replace(/\\.html$/, '').endsWith('/Shipping-Forklift') &&
            source && JSON.parse(source.textContent).schema==='loadwise-mobile-shipping-player/2';})()`).catch(()=>false),"registered forklift trials");
        const {frameTree:{frame}}=await cdp("Page.getResourceTree");
        const doc=await cdp("Page.getResourceContent",{frameId:frame.id,url:frame.url});
        const served=Buffer.from(doc.content,doc.base64Encoded?"base64":"utf8");
        const linked=await publicSquareIdentity(served);
        // A transport declares the page's digest in its first tag; a page served whole has no such tag.
        const declared=served.subarray(0,512).toString("latin1").match(/^<!doctype html>\n<html lang="en" data-offline-sha256="([0-9a-f]{64})">/);
        if(remote&&declared){
          const written=await evaluate("Promise.all(window.coverageWritten||[])");
          assert.deepEqual(written,[declared[1]],"The transport must write the page it declares, once");
          await hostedPage(forkliftPage,{served_sha256:linked.application_html_sha256,written_application_sha256:written[0]});
          linked.application_html_sha256=written[0];
        }
        const run_ids=await evaluate(`[...new Set([...document.querySelectorAll('script[type="application/json"]')].flatMap(s=>s.textContent.match(/(?:mobile|pallet)-pick-[0-9a-f]{16}/g)||[]))].sort()`);
        r.views[label].shipping_forklift={run_ids,page_sha256:linked.application_html_sha256};
      }
      if(hasRoller){
        await cdp("Page.navigate",{url:target});
        await until(()=>evaluate("!!document.querySelector('#item-rail-roller-zones a.replay')"),"roller controller entry");
        await activate("#item-rail-roller-zones a.replay");
        await until(()=>evaluate("document.getElementById('reply')?.textContent.startsWith('LWZONE1 ')"),"native roller replay");
        await activate("#moves button[data-bay='2']");
        const {frameTree:{frame}}=await cdp("Page.getResourceTree");
        const doc=await cdp("Page.getResourceContent",{frameId:frame.id,url:frame.url});
        const linked=await publicSquareIdentity(Buffer.from(doc.content,doc.base64Encoded?"base64":"utf8"));
        const selected=await evaluate(`(()=>{const t=id=>document.getElementById(id).textContent;return {
          command:t('reply'),observation:t('request'),journal_sha256:t('journal'),elf_sha256:t('elf'),
          model:t('model'),back:document.getElementById('home').getAttribute('href')};})()`);
        r.views[label].roller_zones={...selected,page_sha256:linked.application_html_sha256};
      }
      if(hasWest){
        await cdp("Page.navigate",{url:target});
        await until(()=>evaluate("!!document.querySelector('#item-west-freight-transfer a.replay')"),"PT1 restraint study link");
        await activate("#item-west-freight-transfer a.replay");
        await until(()=>evaluate("document.querySelector('[data-case=restraint_hold]')?.getAttribute('aria-pressed')==='true'"),"held delivery");
        const observed=await evaluate(`(()=>{
          const seq=id=>Number(document.querySelector('[data-event='+id+']')?.dataset.seq);
          return {run:document.querySelector('main').dataset.run,restraint_open:seq('restraint_open'),
            companion_received:seq('companion_received'),load_accepted:seq('load_accepted'),held_arrived:seq('at_west')};
        })()`);
        const {frameTree:{frame}}=await cdp("Page.getResourceTree");
        const doc=await cdp("Page.getResourceContent",{frameId:frame.id,url:frame.url});
        const linked=await publicSquareIdentity(Buffer.from(doc.content,doc.base64Encoded?"base64":"utf8"));
        const filename=label+"-west-transfer.jpg";
        const photo=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:90})).data,"base64");
        await writeFile(join(dir,filename),photo);r.images[filename]=sha(photo);
        await activate("[data-case=clear]");
        await until(()=>evaluate("document.querySelector('[data-case=clear]')?.getAttribute('aria-pressed')==='true'"),"clear delivery");
        r.views[label].west_transfer={...observed,clear_arrived:await evaluate("Number(document.querySelector('[data-event=at_west]')?.dataset.seq)"),
          page_sha256:linked.application_html_sha256};
      }
      if(hasMatrix){
        await cdp("Page.navigate",{url:target});
        await until(()=>evaluate("!!document.querySelector('#item-shipping-pallet-matrix a.replay')"),"pallet rack native control");
        await activate("#item-shipping-pallet-matrix a.replay");
        await until(()=>evaluate("document.getElementById('rackDesk')?.dataset.view==='carry' && document.getElementById('wire')?.textContent.startsWith('LWPM1 C ')"),"native decision at the loaded upper-tier shutter");
        const {frameTree:{frame}}=await cdp("Page.getResourceTree");
        const doc=await cdp("Page.getResourceContent",{frameId:frame.id,url:frame.url});
        const linked=await publicSquareIdentity(Buffer.from(doc.content,doc.base64Encoded?"base64":"utf8"));
        const selection=await evaluate(`(()=>{const slots=JSON.parse(document.getElementById('index').textContent).slots;
          return {slot:document.getElementById('stock').value,run:document.getElementById('runId').textContent.trim(),
            world:document.getElementById('worldId').textContent.trim(),
            view:document.getElementById('rackDesk').dataset.view,seq:Number(document.getElementById('seq').textContent),
            phase:document.getElementById('phase').textContent.trim(),command:document.getElementById('wire').textContent.trim(),
            records:Object.fromEntries(slots.map(s=>[s.id,[s.run,s.world]]))};})()`);
        r.views[label].pallet_rack={...selection,page_sha256:linked.application_html_sha256};
      }
    }
    assert.deepEqual(exceptions,[]);
  });
  await verify(r);await writeFile(receiptPath,JSON.stringify(r,null,2)+"\n");
}
console.log("PASS QNX control index, archived source identities, group navigation and measured lift replay");
