// Exercise live map overlays in the public driving edition on a deterministic fleet clock.
// node operator_ui/check_fleet_map_motion.mjs PYTHON CHROME LOOPBACK_RELEASE_URL [SCREENSHOT_DIR]
import assert from "node:assert/strict";
import {mkdir, writeFile} from "node:fs/promises";
import {join} from "node:path";
import {until, withBrowser} from "./chromium.mjs";
import {testClock} from "./fleet_review_clock.mjs";

const [python, chrome, base, out] = process.argv.slice(2);
const url = new URL("submission/Run-Forklifts.html",base);
assert.ok(["localhost","127.0.0.1","[::1]"].includes(url.hostname));
if (out) await mkdir(out,{recursive:true});

function readMap() {
  const state = squareFleetInspection(), corners = squareInspection().world_corners;
  const [o,x,,y] = corners;
  const axis = (p,i) => p.screen.map((v,j)=>(v-o.screen[j])/(p.xy[i]-o.xy[i]));
  const east = axis(x,0), north = axis(y,1);
  const vehicles = state.vehicles.map(a=>{
    const g = document.querySelector('[data-motion-vehicle="'+a.id+'"]');
    if (!g) return {id:a.id,state:a.state};
    const matrix = g.lastElementChild.transform.baseVal.consolidate().matrix;
    const trail = g.firstElementChild.getAttribute("d");
    const gear = a.turn_motion?.gear ?? 1;
    const heading = a.heading_rad, dx = gear*Math.cos(heading), dy = gear*Math.sin(heading);
    const vx = dx*east[0]+dy*north[0], vy = dx*east[1]+dy*north[1], scale = Math.hypot(vx,vy);
    const lead = Math.max(12,a.radius_m*scale+8);
    const center = o.screen.map((v,i)=>v+(a.xy[0]-o.xy[0])*east[i]+(a.xy[1]-o.xy[1])*north[i]);
    const tipError = Math.hypot(matrix.e-center[0]-lead*vx/scale,matrix.f-center[1]-lead*vy/scale);
    return {id:a.id,state:a.state,phase:a.turn_motion?.phase,gear,
      visible:g.checkVisibility(),tipError,alignment:(vx*matrix.a+vy*matrix.b)/scale,
      wheelTraces:(trail.match(/M/g)||[]).length,segments:(trail.match(/L/g)||[]).length,
      position:[matrix.e,matrix.f],angle:Math.atan2(matrix.b,matrix.a)};
  });
  return {time:state.time_s,mode:state.mode,orders:state.history.map(o=>o.seq),vehicles};
}

await withBrowser(python,chrome,async ({cdp,evaluate,exceptions})=>{
  const inside = code => evaluate("pairFloor.contentWindow.eval("+JSON.stringify(code)+")");
  const paint = () => inside("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))");
  async function reach(t) {
    await inside(`opticsClock.target=1000+${t*1000}`);
    await until(()=>inside(`Math.abs(squareFleetInspection().time_s-${t})<.0001`),"browser shift at "+t);
    await paint();
    return inside("("+readMap.toString()+")()");
  }
  async function photo(name) {
    if (!out) return;
    const {data} = await cdp("Page.captureScreenshot",{format:"jpeg",quality:92});
    await writeFile(join(out,name+".jpg"),Buffer.from(data,"base64"));
  }
  await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"("+testClock.toString()+")()"});
  for (const [name,width,height,touch] of [["desktop",1440,900,false],["phone",390,844,true]]) {
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:touch});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:touch});
    await cdp("Page.navigate",{url:url.href});
    await until(()=>evaluate("document.body?.dataset.pair==='ready'").catch(()=>false),"public pair ready");
    assert.equal(await inside("typeof window.installFleetMapMotion"),"function");
    await evaluate("if(!trackingRoom.hidden) pairTracking.click()");
    const moving = result => result.vehicles.filter(v=>v.state==="Moving");
    const first = await reach(8.5), bend = await reach(10.75);
    await photo(name+"-turn");
    await inside("document.getElementById(\"mapZoomIn\").click()");
    await paint();
    const zoomed = await inside("("+readMap.toString()+")()");
    assert.ok(moving(zoomed).every(v=>v.alignment>.9999));
    assert.notDeepEqual(moving(zoomed)[0].position,moving(bend)[0].position);
    await photo(name+"-turn-zoom");
    await inside("document.getElementById(\"mapZoomOut\").click()");
    const leaving = await reach(12.5);
    for (const sample of [first,bend,leaving]) {
      assert.deepEqual(sample.orders,[99,65]);
      assert.equal(moving(sample).length,2);
      for (const v of moving(sample)) {
        assert.ok(v.visible && v.alignment>.9999,"Travel chevron follows "+v.id);
        assert.ok(v.tipError<1.8,"Chevron anchors to the rendered pose of "+v.id);
        assert.ok(v.wheelTraces===2 && v.segments>=2,"Recent path visible for "+v.id);
      }
      assert.ok(sample.vehicles.filter(v=>v.state!=="Moving").every(v=>v.position===undefined));
    }
    const fork = s=>s.vehicles.find(v=>v.id==="forklift");
    assert.equal(fork(bend).phase,"core");
    assert.ok(Math.abs(fork(first).angle-fork(leaving).angle)>.3,"Map cue swept through the turn");
    await photo(name+"-orbit");
    await inside("document.querySelector('[data-mode=plan]').click()");
    await paint();
    const plan = await inside("("+readMap.toString()+")()");
    assert.equal(plan.mode,"plan");
    assert.ok(moving(plan).every(v=>v.alignment>.9999 && v.wheelTraces===2));
    const paused = await inside("("+readMap.toString()+")()");
    assert.deepEqual(paused,plan,"Fixed simulation time leaves the overlays stationary");
    await photo(name+"-plan");
    await inside("document.querySelector('[data-fleet-actor=forklift]').click();document.getElementById('fleetMapTruckStop').click()");
    const held = await reach(14.5);
    assert.equal(fork(held).state,"Stopped");assert.equal(fork(held).position,undefined);
    const other = held.vehicles.find(v=>v.id==="forklift-2");
    assert.ok(other.visible && other.alignment>.9999,JSON.stringify(other));
    if (out) await writeFile(join(out,name+"-samples.json"),JSON.stringify({viewport:[width,height],first,bend,zoomed,leaving,plan,held},null,2)+"\n");
    console.log(name,JSON.stringify({phase:fork(bend).phase,mode:plan.mode,stop:fork(held).state,
      turn_degrees:Math.round(Math.abs(fork(first).angle-fork(leaving).angle)*180/Math.PI)}));
  }
  // Exercise a reverse-facing pose without modifying or relabelling the recorded shift.
  const reverse = await inside(`(()=>{
    const host=document.createElement("div"), map=installFleetMapMotion({layer:host,project:(x,y)=>[70+20*x,70-20*y]});
    const vehicle={id:"fixture",color:"white",radius:.6,angle:0,xy:[0,0],turnState:{gear:-1,speed:.9},state:"Moving"};
    map.draw(new Map([["fixture",vehicle]]),1,140,140);
    const arrow=host.querySelector("g path:last-child").transform.baseVal.consolidate().matrix;
    map.draw(new Map([["fixture",vehicle]]),1,140,140,true);
    const hidden=host.firstElementChild.style.display==="none";
    map.draw(new Map([["fixture",vehicle]]),1,140,140,false);
    return {x:arrow.e,y:arrow.f,along:arrow.a,hidden,restored:host.firstElementChild.style.display!=="none"};
  })()`);
  assert.ok(reverse.along<-.999 && reverse.x<70 && reverse.y===70,"Reversing points aft");
  assert.ok(reverse.hidden && reverse.restored,"Perspective views exclude the map overlay");
  assert.deepEqual(exceptions,[]);
});
