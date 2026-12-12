// Exercise the staged map and its real HTTP client against a controlled loopback interpreter.
import assert from "node:assert/strict";
import {once} from "node:events";
import {mkdir, writeFile} from "node:fs/promises";
import {createServer} from "node:http";
import {join, resolve} from "node:path";
import {until, withBrowser} from "./chromium.mjs";

const [python, chrome, stage, output] = process.argv.slice(2);
if (!output) throw Error("Usage: node operator_ui/check_dispatch_api_map.mjs PYTHON CHROME STAGE OUTPUT");
const sentence = "Send a 33 kg pallet to Shipping F and another to Packing D";
const legs = ["shipping", "packing"].map(destination => ({vehicle:null, task:"loaded-pallet", destination}));
const receipt = {scope:"Staged browser map and real cross-origin POST to a loopback fixture. No hosted inference or live QNX trial."};
await mkdir(output,{recursive:true});

await withBrowser(python, chrome, async ({cdp, evaluate, origin, info, exceptions, onEvent}) => {
  assert.equal(new URL(origin).hostname, "127.0.0.1");
  async function click(id) {
    const point = await evaluate(`(() => {
      const element = document.getElementById(${JSON.stringify(id)});
      if (!element?.checkVisibility()) throw Error("Control is hidden: " + ${JSON.stringify(id)});
      element.scrollIntoView({block:"center",behavior:"instant"});
      const box=element.getBoundingClientRect(), x=box.left+box.width/2, y=box.top+box.height/2;
      if (!element.contains(document.elementFromPoint(x,y))) throw Error("Control is covered: "+element.id);
      return {x,y};
    })()`);
    for (const type of ["mousePressed","mouseReleased"])
      await cdp("Input.dispatchMouseEvent",{type,...point,button:"left",clickCount:1});
  }
  const posts = [];
  let preflights = 0;
  const fixture = createServer(async (req, res) => {
    if (req.url !== "/interpret" || req.headers.origin !== origin) { res.writeHead(403).end(); return; }
    res.setHeader("Access-Control-Allow-Origin",origin);
    if (req.method === "OPTIONS") {
      preflights++;
      res.writeHead(204,{"Access-Control-Allow-Methods":"POST", "Access-Control-Allow-Headers":"Content-Type"}).end();
      return;
    }
    if (req.method !== "POST") { res.writeHead(405).end(); return; }
    const chunks=[];
    for await (const chunk of req) chunks.push(chunk);
    posts.push({body:JSON.parse(Buffer.concat(chunks).toString()), res});
  });
  fixture.listen(0,"127.0.0.1");
  await once(fixture,"listening");
  try {
    receipt.browser = info.product;
    const url = `http://127.0.0.1:${fixture.address().port}/interpret`;
    const personalEndpoint = "https://dispatch-fixture.invalid/interpret";
    // Never let a staged production binding or a client regression send an inference from this harness.
    await cdp("Page.addScriptToEvaluateOnNewDocument",{source:`{
      const fixtureURLs = ${JSON.stringify([url,personalEndpoint])};
      const originalFetch = window.fetch.bind(window);
      window.fetch = (input, options) => {
        const target = new URL(input instanceof Request ? input.url : input, location.href);
        if (target.origin !== location.origin && !fixtureURLs.includes(target.href)) {
          throw new Error("Unexpected external fetch during dispatch test");
        }
        return originalFetch(input, options);
      };
    }`});
    const rows = () => evaluate("Array.from(document.querySelectorAll('#dispatchLegs li'),e=>[e.dataset.draftVehicle,e.dataset.draftDestination])");
    const history = () => evaluate("squareFleetInspection().history.map(({order,vehicle,to,seq,decision})=>({order,vehicle,to,seq,decision}))");
    const positions = () => evaluate("squareFleetInspection().vehicles.filter(v=>v.kind==='forklift').map(v=>({id:v.id,xy:v.xy}))");
    async function setDeployment(endpoint, funding, teamExpiresAt) {
      await evaluate(`(() => {
        document.querySelector('meta[name=loadwise-dispatch-api]')?.remove();
        const spec = ${JSON.stringify({endpoint,funding,teamExpiresAt})};
        if (!spec.endpoint) return;
        const meta = document.createElement('meta');
        meta.name = 'loadwise-dispatch-api';
        meta.content = spec.endpoint;
        if (spec.funding) meta.dataset.funding = spec.funding;
        if (spec.teamExpiresAt) meta.dataset.teamExpiresAt = spec.teamExpiresAt;
        document.head.append(meta);
      })()`);
    }
    const enter = async text => {
      await evaluate("dispatchRequest.focus();dispatchRequest.select()");
      await cdp("Input.insertText",{text});
    };
    const send = (post, responseLegs) => post.res.end(JSON.stringify({ok:true,legs:responseLegs}));
    const nextPost = async count => {
      await click("dispatchPreview");
      const post = await until(()=>posts[count-1],"Interpreter POST " + count,5000);
      assert.equal(post.body.text,sentence);
      assert.ok(post.body.catalogue.stations.some(s=>s.id==="shipping"));
      assert.ok(post.body.catalogue.vehicles.some(v=>v.id==="forklift-2"));
      post.res.setHeader("Content-Type","application/json");
      return post;
    };
    async function openSettings() {
      await click("dispatchOpen");
      await until(()=>evaluate("document.getElementById('dispatchSettingsToggle')?.checkVisibility()"),"Composer settings loaded");
      await click("dispatchSettingsToggle");
    }

    await cdp("Page.navigate",{url:origin+"/"});
    await until(()=>evaluate("!!document.getElementById('dispatchOpen') && !!window.squareFleetInspection").catch(()=>false),"Staged map",60000);
    // Set the optional deployment metadata only in this temporary browser document.
    await setDeployment(null);
    await click("dispatchOpen");
    await until(()=>evaluate("document.activeElement.id==='dispatchRequest'"),"Composer");
    assert.ok(await evaluate("dispatchModeLocal.checked"));
    assert.equal(await evaluate("dispatchSettings.open"),false);
    await click("dispatchSettingsToggle");
    assert.ok(await evaluate("dispatchModeApi.disabled && dispatchUseKey.disabled && dispatchModeLocal.checked"));
    assert.equal(await evaluate("dispatchKeyField.getClientRects().length"),0,"Disconnected service never solicits a key");
    assert.deepEqual(await history(),[]);
    await click("dispatchClose");
    const futureExpiry = new Date(Date.now()+90*86400000).toISOString();
    const pastExpiry = new Date(Date.now()-86400000).toISOString();
    await setDeployment(url,"team-or-personal",futureExpiry);
    await openSettings();
    await click("dispatchModeApi");await enter(sentence);
    assert.ok(await evaluate("dispatchModeApi.checked && dispatchKeyEntry.hidden && !dispatchPreview.disabled"));
    assert.equal(posts.length,0);
    const delayed = await nextPost(1);
    await enter("Send FL1 to Shipping F");
    await click("dispatchModeLocal");
    send(delayed,legs);
    await click("dispatchPreview");
    assert.deepEqual(await rows(),[["forklift","shipping"]],"Obsolete API response cannot replace the edited local draft");
    assert.deepEqual(await history(),[]);

    await click("dispatchModeApi");await enter(sentence);
    const wrong = await nextPost(2);
    send(wrong,[...legs].reverse());
    await until(()=>evaluate("dispatchStatus.dataset.state==='error'"),"Mismatch rejected");
    assert.deepEqual(await rows(),[]);
    assert.deepEqual(await history(),[]);

    const before = await positions();
    const valid = await nextPost(3);
    send(valid,legs);
    await until(async()=>(await rows()).length===2,"Grounded API preview");
    assert.deepEqual(await rows(),[["forklift","shipping"],["forklift-2","packing"]]);
    receipt.pins=await evaluate("Array.from(document.querySelectorAll('#fleetLayer [data-dispatch-draft]'),e=>({pin:e.dataset.fleetActor||e.dataset.fleetStation,leg:e.dataset.dispatchDraft,visible:!!e.getClientRects().length}))");
    for (const [pin,leg] of [["forklift","1"],["shipping","1"],["forklift-2","2"],["packing","2"]]) {
      assert.ok(receipt.pins.some(p=>p.pin===pin && p.leg===leg && p.visible),"Visible projected pin " + pin);
    }
    assert.deepEqual(await positions(),before,"Interpreting or previewing cannot move either truck");
    assert.deepEqual(await history(),[]);
    await click("dispatchConfirm");
    receipt.orders=await history();
    assert.deepEqual(receipt.orders.map(r=>[r.vehicle,r.to,r.decision]),[["forklift","shipping","ADMIT"],["forklift-2","packing","ADMIT"]]);
    assert.ok(preflights>=1,"Browser enforced cross-origin JSON preflight");
    assert.equal(posts.length,3);
    // Exercise the optional billing choice with a dummy credential. This HTTPS
    // hostname is reserved and intercepted inside the isolated test browser.
    await cdp("Emulation.setDeviceMetricsOverride",{width:1280,height:820,deviceScaleFactor:1,mobile:false});
    await cdp("Page.navigate",{url:origin+"/"});
    await until(()=>evaluate("!!window.squareFleetInspection && !!document.getElementById('dispatchOpen')").catch(()=>false),"Fresh map");
    const sampleKey = "sk-proj-" + "example".repeat(5);
    const personalPosts = [];
    const teamPosts = [];
    const fixtureErrors = [];
    let intercepted = 0;
    await cdp("Fetch.enable",{patterns:[{urlPattern:personalEndpoint,requestStage:"Request"}]});
    const removeFixture = onEvent("Fetch.requestPaused",async ({requestId,request})=>{
      intercepted++;
      try {
        const headers = new Headers(request.headers);
        const preflight = request.method === "OPTIONS";
        if (!preflight) {
          assert.equal(request.url,personalEndpoint);
          assert.equal(request.method,"POST");
          assert.equal(request.postData.includes(sampleKey),false);
          const payload = JSON.parse(request.postData);
          assert.equal(payload.text,sentence);
          if (payload.credential === "personal") {
            assert.equal(headers.get("authorization")==="Bearer "+sampleKey,true,"Only the chosen visitor credential is forwarded");
            personalPosts.push(true);
          } else {
            assert.equal(payload.credential,undefined);
            assert.equal(headers.has("authorization"),false,"Team preview cannot send a visitor's bearer");
            teamPosts.push(true);
          }
        }
        const responseHeaders = Object.entries({
          "Access-Control-Allow-Origin":origin, "Access-Control-Allow-Methods":"POST, OPTIONS",
          "Access-Control-Allow-Headers":"Content-Type, Authorization", "Content-Type":"application/json"
        }).map(([name,value])=>({name,value}));
        const teamExpired = !headers.has("authorization");
        const reply = teamExpired ? {ok:false,message:"Team preview expired."} : {ok:true,legs};
        await cdp("Fetch.fulfillRequest",{requestId,responseCode:preflight?204:teamExpired?410:200,responseHeaders,
          ...(preflight?{}:{body:Buffer.from(JSON.stringify(reply)).toString("base64")})});
      } catch(error) {
        fixtureErrors.push(error);
        await cdp("Fetch.failRequest",{requestId,errorReason:"Failed"}).catch(()=>{});
      }
    });
    try {
      await setDeployment(personalEndpoint,"personal-only");
      await click("dispatchOpen");
      await until(()=>evaluate("document.activeElement.id==='dispatchRequest'"),"Open optional key controls");
      assert.equal(await evaluate("dispatchSettings.open"),false);
      await enter(sentence);
      await click("dispatchPreview");
      assert.equal((await rows()).length,2,"Local AI still previews both deliveries on personal-only deployments");
      await click("dispatchSettingsToggle");
      assert.ok(await evaluate("dispatchModeLocal.checked && dispatchModeApi.disabled && !dispatchUseKey.disabled"));
      assert.ok(await evaluate("dispatchKeyEntry.hidden && dispatchKeyField.disabled && !dispatchUseKey.checked"));
      await click("dispatchUseKey"); await enter(sentence);
      async function verifyBlockedPreview(reason) {
        assert.equal(await evaluate("dispatchPreview.disabled"),true,reason);
        await evaluate("dispatchRequest.focus()");
        for (const type of ["keyDown","keyUp"]) {
          await cdp("Input.dispatchKeyEvent",{type,key:"Enter",code:"Enter",windowsVirtualKeyCode:13});
        }
        assert.equal(await evaluate("dispatchStatus.dataset.state"),"error",reason);
        assert.equal(await evaluate("dispatchComposeForm.hasAttribute('aria-busy')"),false);
        assert.deepEqual(await rows(),[]);
        assert.deepEqual(await history(),[]);
        assert.equal(intercepted,0,"Blocked preview never issues an HTTP request or CORS preflight");
      }
      assert.equal(await evaluate("dispatchKeyField.type"),"password");
      assert.equal(await evaluate("dispatchKeyNote.textContent.includes('dispatch-fixture.invalid')"),true);
      await evaluate("dispatchKeyField.scrollIntoView({block:'center',behavior:'instant'})");
      const {data} = await cdp("Page.captureScreenshot",{format:"jpeg",quality:88});
      await writeFile(join(output,"personal-key-option.jpg"),Buffer.from(data,"base64"));
      await verifyBlockedPreview("An empty personal key cannot preview using the team account");
      const typeKey = async () => {
        await evaluate("dispatchKeyField.focus()");
        await cdp("Input.insertText",{text:sampleKey});
      };
      await typeKey();
      assert.equal(personalPosts.length,0,"Entering a credential sends nothing");
      await click("dispatchSettingsToggle");
      await until(()=>evaluate("!dispatchSettings.open && dispatchModeLocal.checked && !dispatchUseKey.checked"),"Hiding personal settings returns to Local");
      assert.equal(await evaluate("dispatchKeyField.value.length"),0,"Collapsing settings discards the unsubmitted credential");
      assert.equal(personalPosts.length,0);
      await click("dispatchSettingsToggle");
      await click("dispatchUseKey");
      await typeKey();
      await click("dispatchPreview");
      assert.equal(await evaluate("dispatchKeyField.value.length"),0,"Preview clears the input immediately");
      await until(async()=>{
        if(fixtureErrors.length) throw fixtureErrors[0];
        return (await rows()).length===2;
      },"Personal-key preview with a controlled HTTPS response",10000);
      assert.equal(personalPosts.length,1);
      assert.deepEqual(await history(),[],"Preview is separate from authorizing the two deliveries");
      assert.equal(await evaluate(`[document.documentElement.outerHTML,JSON.stringify(localStorage),JSON.stringify(sessionStorage),location.href].some(v=>v.includes(${JSON.stringify(sampleKey)}))`),false);
      await click("dispatchConfirm");
      assert.equal((await history()).length,2);
      assert.equal(personalPosts.length,1,"Map confirmation does not run another inference");
      receipt.personalKey = {funding:"personal-only",blockedRequestsBeforeKey:0,
        transport:"HTTPS intercepted in Chrome using a dummy credential",previews:1,confirmedOrders:2};
      await cdp("Page.navigate",{url:origin+"/"});
      await until(()=>evaluate("!!window.squareFleetInspection && !!document.getElementById('dispatchOpen')").catch(()=>false),"Fresh team deployment");
      await setDeployment(personalEndpoint,"team-or-personal",futureExpiry);
      await openSettings();await click("dispatchModeApi");await enter(sentence);
      assert.ok(await evaluate("dispatchModeApi.checked && !dispatchUseKey.checked && dispatchKeyEntry.hidden"));
      await click("dispatchPreview");
      await until(()=>evaluate("dispatchStatus.dataset.state==='error'"),"Worker team-expiry refusal");
      const expiryNotice = await evaluate("dispatchStatus.textContent");
      assert.match(expiryNotice,/Local AI/i);
      assert.match(expiryNotice,/My API key/i);
      assert.equal(teamPosts.length,1);
      assert.equal(personalPosts.length,1,"Expired team cannot trigger the visitor account");
      assert.ok(await evaluate("dispatchModeApi.checked && !dispatchModeLocal.checked"));
      assert.deepEqual(await rows(),[]);
      assert.deepEqual(await history(),[]);
      await click("dispatchClose");
      await setDeployment(personalEndpoint,"team-or-personal",pastExpiry);
      await openSettings();
      assert.ok(await evaluate("dispatchModeLocal.checked && dispatchModeApi.disabled && !dispatchUseKey.disabled"));
      await click("dispatchUseKey");
      await enter(sentence);await typeKey();await click("dispatchPreview");
      await until(async()=>(await rows()).length===2,"Personal preview after team expiry");
      assert.equal(teamPosts.length,1);
      assert.equal(personalPosts.length,2);
      assert.deepEqual(await history(),[]);
      assert.deepEqual(fixtureErrors,[]);
      receipt.teamExpiry = {serverStatus:410,teamRequests:teamPosts.length,refusedOrders:0,personalPreviewsAfterExpiry:1};
    } finally {
      removeFixture();
      await cdp("Fetch.disable");
    }
    assert.deepEqual(exceptions,[]);
    receipt.preflights=preflights;receipt.posts=posts.length;
  } finally {
    fixture.closeAllConnections();
    fixture.close();
  }
},["--stage",resolve(stage)],"operator_ui/serve_camera_stage.py");
await writeFile(join(output,"api-map.json"),JSON.stringify(receipt,null,2)+"\n");
console.log("Dispatch modes passed on the staged map, including a one-preview visitor key and two distinct confirmed orders.");
