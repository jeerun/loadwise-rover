// Verify every playback selection against its own independent Gazebo pose archive.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {withBrowser,until} from "./chromium.mjs";
const [python,chrome,html="submission/Scout-Transfer.html",out="results/scout-transfer/viewer"]=process.argv.slice(2);
if(!chrome)throw Error("Pass Python and Chrome.");
const hash=b=>createHash("sha256").update(b).digest("hex");
await mkdir(out,{recursive:true});
await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
  await cdp("Network.enable");await cdp("Network.setBlockedURLs",{urls:["http://*","https://*","ws://*","wss://*"]});
  await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  const open=async(width,height,mobile,anchor="")=>{await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile});
    await cdp("Page.navigate",{url:"about:blank"});await until(()=>evaluate("location.href==='about:blank'"),"blank page");
    await cdp("Page.navigate",{url:pathToFileURL(path.resolve(html)).href+anchor});await until(()=>evaluate("Boolean(window.scoutDesk)"),"decoded scout recordings");};
  const state=()=>evaluate("scoutDesk.state()"),click=selector=>evaluate("document.querySelector("+JSON.stringify(selector)+").click();true");
  const goto=async(group,key,ms)=>{await evaluate("scoutDesk.select("+[group,key,ms].map(JSON.stringify).join(",")+");true");return state();};
  const seek=async t=>{await evaluate("scoutDesk.seek("+JSON.stringify(t)+");true");return state();};
  async function pickedReadings(runFolder) {
    const records=(await readFile(path.join(runFolder,"trace.csv"),"utf8")).trim().split(/\r?\n/);
    const fields=records.shift().split(",");
    return records.map(line=>Object.fromEntries(line.split(",").map((v,i)=>[fields[i],fields[i]==="phase"?v:Number(v)])));
  }
  const signed=(z,n)=>{const s=Number(z).toFixed(n);return Number(s)===0?Number(0).toFixed(n):Number(s)>0?"+"+s:s;};
  const wheelChecks={};
  const saved={};
  const snap=async n=>{const b=Buffer.from((await cdp("Page.captureScreenshot",{format:"png"})).data,"base64");
    await writeFile(path.join(out,n+".png"),b);saved[n]=hash(b);};
  await open(1360,850,false);
  const branch=await state();assert.equal(branch.key,"dispatch");assert.ok(branch.t>1 && branch.t<11.5);
  await snap("dispatch");
  const groups=await evaluate("[...document.querySelectorAll('#groups button')].map(b=>b.dataset.group)"),runs={};
  for(const g of groups){
    await click("#groups button[data-group='"+g+"']");
    const options=await evaluate("[...document.getElementById('case').options].map(o=>o.value)");
    for(const k of options)for(const ms of [2,1]){
      const v=await goto(g,k,ms);
      const mission=JSON.parse(await readFile(path.join(v.src,"mission.json")));
      const archive=JSON.parse(gunzipSync(await readFile(path.join(v.src,"poses.json.gz"))));
      assert.equal(mission.step_s,ms/1000);assert.equal(v.id,mission.run_id??mission.name);
      assert.deepEqual(v.links,archive.links??archive.link_order);
      for(const time of [v.range[0],(v.range[0]+v.range[1])*.5+.00057,v.range[1]]){
        const at=await seek(time),expected=archive.frames.filter(f=>f.time_s<=time+1e-9).at(-1);
        assert.equal(at.sample,expected.time_s);assert.equal(at.poses.length,expected.poses.length);
        for(let li=0;li<at.poses.length;li++)for(let j=0;j<7;j++)
          assert.ok(Math.abs(at.poses[li][j]-expected.poses[li][j])<=5.0001e-8);
      }
      runs[k+"-"+ms]={source:v.src,samples:archive.frames.length,outcome:v.outcome};
      if(g==="pick"){
        const rows=await pickedReadings(v.src),plan=JSON.parse(await readFile(path.join(v.src,"..","plan.json")));
        const audit=JSON.parse(await readFile(path.join(v.src,"..","audit.json")));
        const measured=audit.runs[path.basename(v.src)];
        assert.equal(v.outcome==="placed and withdrawn",measured.placed);
        const [from,to]=plan.windows_s.lift_motion;
        const lift=rows.filter(r=>r.time_s>=from && r.time_s<=to);
        const minimum=lift.reduce((a,b)=>a.left_omega_radps<b.left_omega_radps?a:b);
        const maximum=lift.reduce((a,b)=>a.left_omega_radps>b.left_omega_radps?a:b);
        for(const expected of [minimum,maximum,rows.find(r=>r.phase==="transfer"),rows.at(-1)]){
          await seek(expected.time_s);
          const screen=await evaluate(`Object.fromEntries(['encLeft','encRight','currentMotion','leftReading','rightReading'].map(id=>{
            const e=document.getElementById(id);return [id,id.startsWith('enc')?[+e.dataset.rate,+e.dataset.torque,e.querySelector('polygon')?.getAttribute('points')??null]:e.textContent]}))`);
          for(const [side,id] of [["left","encLeft"],["right","encRight"]]){
            const [speed,torque,arrow]=screen[id];
            assert.ok(Math.abs(speed-expected[side+"_omega_radps"])<=5.0001e-9);
            assert.ok(Math.abs(torque-expected[side+"_torque_nm"])<=5.0001e-9);
            assert.equal(screen[side+"Reading"],signed(speed,3)+" rad/s  ·  "+signed(1000*torque,3)+" mN·m");
            if(arrow){const [tip,base]=arrow.split(" ").map(p=>Number(p.split(",")[0]));assert.equal(Math.sign(tip-base),Math.sign(speed));}
          }
          const head=(v)=>+Number(v).toFixed(8);
          assert.equal(screen.currentMotion,"Drive request "+signed(1000*head(expected.target_vx_mps),1)+" mm/s · Measured axle "+
            signed(1000*head(expected.axle_vx_mps),2)+" mm/s · Pitch "+signed(head(expected.pitch_deg),2)+"°");
          assert.ok(await evaluate("['source','receiver','specimen','pad_l','pad_r','left','right'].every(p=>[...document.querySelectorAll('#mainPlot [data-part]')].some(x=>x.dataset.part===p))"));
        }
        wheelChecks[k+"-"+ms]={reverse_sample_s:minimum.time_s,forward_sample_s:maximum.time_s,
          left_encoder_range_radps:[minimum.left_omega_radps,maximum.left_omega_radps],placed:measured.placed};
      }
    }
  }
  const terminal=await goto("recover","active-front",2);await seek(terminal.range[1]-.02);await click("#play");
  await until(async()=>{const s=await state();return !s.play && s.t===terminal.range[1];},"terminal stop");
  await seek(2.1);await snap("righting");
  await goto("grip","lipped-both",2);await seek(6.0);await snap("grip");
  const mainKey=runs["transfer-2"]?"transfer":"short-withdraw";
  await goto("pick",mainKey,2);await seek(wheelChecks[mainKey+"-2"].forward_sample_s);await snap("pick-place");
  await seek(17.0);await snap("placed");
  await open(390,844,true);await goto("passage","forced",2);
  await click("#jumps button[data-t='4.97']");const forced=await state();assert.equal(forced.t,4.97);
  assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth"));await snap("mobile");
  await evaluate("document.querySelector('#time').focus();true");
  await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:"ArrowRight",code:"ArrowRight",windowsVirtualKeyCode:39});
  await cdp("Input.dispatchKeyEvent",{type:"keyUp",key:"ArrowRight",code:"ArrowRight",windowsVirtualKeyCode:39});
  assert.ok((await state()).t>4.97);
  await open(390,844,true,"#pick-place");const arrival=await state();
  if(runs["transfer-2"]){assert.equal(arrival.key,mainKey);assert.equal(arrival.phase,"lift");}
  await goto("pick",mainKey,2);await seek(wheelChecks[mainKey+"-2"].reverse_sample_s);
  assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth && document.getElementById('time').getBoundingClientRect().bottom<=innerHeight"));
  await snap("pick-place-mobile");assert.deepEqual(exceptions,[]);
  const requests=await evaluate("performance.getEntriesByType('resource').filter(r=>/^https?:/.test(r.name)).length");assert.equal(requests,0);
  const receipt={schema:"loadwise-scout-browser/1",browser:info.product,html_sha256:hash(await readFile(html)),http_requests:requests,
    source:"Gazebo Sim 8 / DART on Windows; host control",runs,comparison:"Three true pose samples across every selectable trial and solver step",
    component_tolerance:5.0001e-8,verified_terminal_stop:true,verified_mobile_keyboard_scrub:true,pick_place:wheelChecks,screenshots_sha256:saved};
  await writeFile(path.join(out,"browser.json"),JSON.stringify(receipt,null,2)+"\n");
  console.log(JSON.stringify({html_sha256:receipt.html_sha256,http_requests:requests,runs:Object.keys(runs).length}));
});
