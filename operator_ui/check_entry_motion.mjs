// The browser recorder reads visible controls. Expectations come from the original camera
// shutters and native reply journal, independently of the smaller files served to the viewer.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {gunzipSync} from "node:zlib";
import {until} from "./chromium.mjs";

const optics="results/endurance-review/factory-square/ground-optics/";
const opening="results/endurance-review/factory-square/entry-motion/";
export const cinema={clip:opening+"opening.mp4",fullData:opening+"telemetry.json"};
const digest=value=>createHash("sha256").update(value).digest("hex");
const readJSON=async file=>JSON.parse(await readFile(file,"utf8"));
const camera=await readJSON(optics+"camera.json"), guide=await readJSON(optics+"guide/frames.json");
const native=await readFile("results/endurance-v2/ground-freight/wire.jsonl.gz");
assert.equal(digest(native),camera.wire_sha256);
assert.equal(camera.movie.sha256,guide.source_movie_sha256);
const packets=new Map(gunzipSync(native).toString("utf8").trim().split(/\r?\n/).map(line=>JSON.parse(line))
  .filter(row=>row.case===camera.case).map(row=>[row.tick,row]));
const frames=camera.movie.frames;
const events=["brake","stop","restart","delivery"];

// Read the actual two plotted polylines. Store their digest and axes rather than copying up
// to 1,690 coordinate pairs into every sample of the browser receipt.
export async function inspectShutter(evaluate){
  const view=await evaluate(`(()=>{
    const el=id=>document.getElementById(id),txt=id=>el(id)?.textContent.trim()||"";
    const chart=el("motionGraph"),video=el("motionVideo");
    const points=id=>Array.from(el(id).points,p=>[p.x,p.y]);
    const textPoints=id=>el(id).getAttribute("points").trim().split(/\\s+/).map(p=>p.split(",").map(Number));
    const rect=chart.getBoundingClientRect();
    return {mode:document.documentElement.dataset.mode,presented:document.documentElement.dataset.presented,
      frame:Number(chart.dataset.frame),first:Number(chart.dataset.firstFrame),last:Number(chart.dataset.lastFrame),
      clock:txt("motionClock"),command:txt("motionCommand"),speed:txt("motionSpeed"),sequence:txt("motionSequence"),
      reason:txt("motionReason"),wire:txt("motionWire"),request:txt("motionRequest"),
      graph:[points("commandTrace"),points("speedTrace")],specified:[textPoints("commandTrace"),textPoints("speedTrace")],
      cursor:[+el("motionCursor").getAttribute("x1"),+el("motionCursor").getAttribute("x2")],
      width:rect.width,height:rect.height,overflow:document.documentElement.scrollWidth>innerWidth+1,
      presented_media_s:video.dataset.observedMediaTime===undefined?null:Number(video.dataset.observedMediaTime),
      video_time_s:video.currentTime,video_paused:video.paused,
      video_source:video.currentSrc?new URL(video.currentSrc).pathname:null,
      poster_ready:el("motionPoster").complete&&el("motionPoster").naturalWidth>0};
  })()`);
  view.chart_sha256=view.specified.map(line=>digest(JSON.stringify(line)));
  // SVG's decimal parser and JS's Number conversion may round on opposite sides of a
  // float32 ULP. Retain the actual maximum error separately from the exact source values.
  view.svg_error_m_s=view.graph.map((line,i)=>{
    assert.equal(line.length,view.specified[i].length);
    return Math.max(...line.map(([x,y],k)=>{
      assert.equal(x,view.specified[i][k][0]);return Math.abs(y-view.specified[i][k][1]);
    }));
  });
  delete view.graph;delete view.specified;
  return view;
}

export function verifyShutter(v,full,requestedFrame=null){
  assert.ok(Number.isInteger(v.frame)&&v.frame>=0&&v.frame<frames.length,"Source shutter index");
  assert.ok(Number.isInteger(v.first)&&Number.isInteger(v.last)&&v.first<=v.frame&&v.frame<=v.last);
  const frame=frames[v.frame],packet=packets.get(frame.tick);
  assert.equal(v.sequence,"#"+frame.seq);
  assert.equal(v.reason,frame.reason);
  assert.equal(parseFloat(v.clock),Number(frame.time_s.toFixed(2)));
  assert.equal(parseFloat(v.command),Number(frame.command_m_s.toFixed(2)));
  assert.equal(parseFloat(v.speed),Number(frame.v_m_s.toFixed(2)));
  assert.match(v.clock,/s$/); assert.match(v.command,/m\/s$/); assert.match(v.speed,/m\/s$/);
  assert.equal(v.wire,packet.reply);
  if(full)assert.equal(v.request,packet.request);
  assert.deepEqual(v.cursor,[v.frame,v.frame]);
  // All values supplied to SVG match the archive exactly. Check the decoded SVGPoint list too.
  const window=frames.slice(v.first,v.last+1);
  for(const [i,field] of ["command_m_s","v_m_s"].entries()){
    const expected=window.map((row,k)=>[v.first+k,row[field]]);
    assert.equal(v.chart_sha256[i],digest(JSON.stringify(expected)),"Every "+field+" chart point matches the shutter register");
    assert.ok(v.svg_error_m_s[i]<1e-7,"Visible SVG trace precision in m/s");
  }
  // Every shutter records whether the page was wider than the viewport; a record without the value does not pass.
  assert.ok(v.width>=180&&v.height>=25&&v.overflow===false,"Readable instrument at this width");
  if(v.presented==="poster")assert.ok(v.poster_ready,"The numbered poster decoded");
  else if(!v.video_paused){
    const offset=v.presented==="clip"?380:0;
    assert.ok(Number.isFinite(v.presented_media_s)&&Math.abs(v.frame-(offset+Math.round(v.presented_media_s*camera.movie.fps)))<=1,
      "HUD follows a presented optical shutter");
  }
  else {
    const offset=v.presented==="clip"?380:0;
    // Pause may leave currentTime ahead of the last composited picture. The
    // recorder's own frame callback observes the PTS of that actual picture.
    assert.ok(Number.isFinite(v.presented_media_s),"Paused picture has an observed optical PTS");
    assert.equal(v.frame,offset+Math.round(v.presented_media_s*camera.movie.fps),
      `Paused HUD frame ${v.frame}, observedMediaTime ${v.presented_media_s}, currentTime ${v.video_time_s}`);
    if(requestedFrame!==null){
      assert.equal(v.frame,requestedFrame,"Requested shutter is visible");
      assert.ok(Math.abs(requestedFrame-(offset+v.video_time_s*camera.movie.fps))<=1.1,
        "Paused seek landed at the requested optical shutter");
    }
  }
}

const previewFiles=["index.html","entry-motion.js","entry-motion.css",opening+"opening.jpg",cinema.clip,opening+"preview.json"];

// slider: the receipt's edition records the frame that the trusted time slider selected.
export async function verifyReplay(r,screenshots,out,release,mapFirst=false,slider=mapFirst){
  assert.equal(r.run,camera.run_id);assert.equal(r.wire_sha256,camera.wire_sha256);
  assert.equal(r.movie_sha256,camera.movie.sha256);
  assert.equal(r.served[optics+camera.movie.file].sha256,camera.movie.sha256);
  assert.ok(previewFiles.reduce((n,file)=>n+r.served[file].bytes,0)<=384*1024,"Bounded motion preview transfer");
  assert.match(r.manifest_sha256,/^[0-9a-f]{64}$/);
  if(release){
    assert.equal(r.manifest_sha256,release.manifest_sha256,"Measured publication must match the verified release");
  }else{
    for(const [file,source] of [["index.html","factory_entry.html"],["entry-motion.js","entry_motion.js"],["entry-motion.css","entry_motion.css"]]){
      const local=(await readFile("operator_ui/static/"+source,"utf8")).replaceAll("\r\n","\n");
      assert.equal(r.served[file].sha256,digest(local),file+" changed since browser acquisition");
    }
    for(const file of [cinema.clip,opening+"opening.jpg"]){
      assert.equal(r.served[file].sha256,digest(await readFile(file)),file+" changed since browser acquisition");
    }
  }
  // The rules below run for each view the record holds, so the record must hold both.
  assert.deepEqual(Object.keys(r.views).sort(),["desktop","phone"],"The motion record covers the desktop and the phone view");
  for(const [name,v] of Object.entries(r.views)){
    assert.deepEqual(v.viewport,name==="desktop"?[1440,900]:[390,844]);
    if(mapFirst){
      assert.equal(v.preview_opt_in,name==="desktop"?"replay":null);
      assert.equal(v.full_opt_in,"motion");
    }
    verifyShutter(v.opening,true);
    assert.equal(v.opening.presented,"poster");assert.equal(v.opening.frame,380);
    assert.deepEqual(v.initial_movies,[],"Movie download before operator playback");
    for(const key of events){
      const s=v.events[key];
      verifyShutter(s,true,guide.views[key].frame_index);
      assert.equal(s.presented,"movie");assert.equal(s.video_paused,true);
    }
    for(const s of [v.played,v.paused])verifyShutter(s,true);
    // Only a published receipt of the edition before the slider frame was recorded may lack it; the frame shown
    // after the seek then stands for the one requested.
    const requested=v.seek_input_frame??(release&&!slider?v.scrubbed.frame:null);
    assert.ok(Number.isInteger(requested),"Captured trusted slider frame");
    assert.equal(v.scrubbed.video_paused,true);
    verifyShutter(v.scrubbed,true,requested);
    assert.equal(v.scrubbed.presented,"movie");assert.equal(v.disclosed,true);
    assert.equal(v.played.video_paused,false);assert.equal(v.paused.video_paused,true);
    assert.ok(v.played.frame>v.events.restart.frame);
    let previous=v.events.brake.frame;
    const seen=new Set();
    for(const [index,sequence,reason,actual,target] of v.playback.shutters){
      assert.ok(index>previous,"Continuous playback must advance");previous=index;
      const f=frames[index];
      assert.deepEqual([sequence,reason,actual,target],["#"+f.seq,f.reason,f.v_m_s.toFixed(2)+" m/s",f.command_m_s.toFixed(2)+" m/s"]);
      seen.add(f.command_m_s===0 ? f.v_m_s===0 ? "stopped":"braking" : "resumed");
    }
    assert.deepEqual([...seen],["braking","stopped","resumed"]);
    assert.ok(v.playback.displayed>0 && v.playback.dropped>=0);
    assert.notEqual(v.scrubbed.frame,v.events.delivery.frame);
    assert.ok(v.actions.includes("click:stop")&&v.actions.includes("click:restart"));
    assert.ok(v.actions.includes("input:motionSeek"),"Trusted slider input");
    assert.deepEqual(v.movies,[optics+camera.movie.file]);
    assert.equal(v.returned,true);
    const file=name+"-motion.jpg";
    assert.equal(digest(await readFile(join(out,file))),screenshots[file]);
  }
  for(const key of ["save_data","blocked_play"]){
    const v=r[key];
    if(mapFirst)assert.equal(v.preview_opt_in,"replay");
    verifyShutter(v.shutter,false);
    assert.equal(v.shutter.presented,"poster");assert.equal(v.shutter.frame,380);
    assert.equal(v.returned,true);
    if(key==="save_data")assert.deepEqual(v.movies,[]);
    if(key==="blocked_play")assert.ok(v.attempted,"Chrome play rejection was exercised");
  }
}

export async function acquireReplay({cdp,evaluate,onEvent,homepage,screenshot,viewport,motion,key}){
  const r={run:camera.run_id,wire_sha256:camera.wire_sha256,movie_sha256:camera.movie.sha256,views:{}};
  const movies=new Set();
  const root=new URL(".",homepage).pathname;
  const stopWatch=onEvent("Network.requestWillBeSent",({request})=>{
    const url=new URL(request.url);
    if(url.pathname.startsWith(root)&&url.pathname.endsWith(".mp4"))movies.add(url.pathname.slice(root.length));
  });
  const actions=await cdp("Page.addScriptToEvaluateOnNewDocument",{source:`
    window.motionActions=[];
    for(const type of ["input","click"])document.addEventListener(type,e=>{
      if(!e.isTrusted)return;
      const node=e.target.closest("[data-event],button,input,a");
      if(node)motionActions.push(type+":"+(node.dataset.event||node.id));
      if(type==="input"&&node?.id==="motionSeek")window.motionSeekInput=node.valueAsNumber;
    },true);
  `});
  async function navigate(url){
    await cdp("Page.navigate",{url:url.href});
  }
  const ready=()=>until(()=>evaluate("!!window.squareFleetInspection && !!document.getElementById('deliverySend')").catch(()=>false),"map ready",45000);
  async function untilFrame(index){
    return until(()=>evaluate(`(()=>{const f=document.getElementById('motionGraph')?.dataset.frame;
      return f!=null && Number(f)===${index} && !document.getElementById('motionVideo').seeking})()`).catch(()=>false),
      "presented shutter "+index,20000);
  }
  async function press(selector,touch){
    const box=await evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});
      if(!e||e.disabled)return null;e.scrollIntoView({block:'center',behavior:'instant'});
      const b=e.getBoundingClientRect(),x=b.left+b.width/2,y=b.top+b.height/2;
      return b.width&&b.height&&e.contains(document.elementFromPoint(x,y))?{x,y}:null})()`);
    assert.ok(box,"Reachable replay control "+selector);
    if(touch){
      await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[box]});
      await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
    }else{
      await cdp("Input.dispatchMouseEvent",{type:"mousePressed",button:"left",clickCount:1,...box});
      await cdp("Input.dispatchMouseEvent",{type:"mouseReleased",button:"left",clickCount:1,...box});
    }
  }
  try{
    const response=await fetch(new URL("manifest.json",homepage));
    assert.ok(response.ok,"served release manifest");
    const manifestBytes=Buffer.from(await response.arrayBuffer());
    r.manifest_sha256=digest(manifestBytes);
    const manifest=JSON.parse(manifestBytes.toString("utf8"));
    r.served={};
    for(const file of [...previewFiles,cinema.fullData,optics+camera.movie.file]){
      assert.ok(manifest.files[file]?.bytes>0&&/^[a-f0-9]{64}$/.test(manifest.files[file]?.sha256),"release file "+file);
      r.served[file]=manifest.files[file];
    }
    for(const [name,w,h,touch] of [["desktop",1440,900,false],["phone",390,844,true]]){
      const v={viewport:[w,h],input:touch?"touch emulation":"mouse and keyboard",preview_opt_in:null,events:{}};
      r.views[name]=v;
      await viewport(w,h,touch);await motion(touch);movies.clear();
      if(touch)await navigate(new URL("?view=motion",homepage));
      else{
        // Follow the preview's visible replay control after explicitly requesting the preview.
        await navigate(new URL("?intro=replay",homepage));
        // The link is parsed before the preview stylesheet and first shutter arrive.
        // Measure its click point after the actual preview has rendered.
        await until(()=>evaluate("document.documentElement.dataset.mode==='entrance' && " +
          "document.readyState==='complete' && document.fonts.status==='loaded' && " +
          "!!document.getElementById('motionGraph')?.dataset.frame && !!document.getElementById('motionReplay')")
          .catch(()=>false),"opt-in preview shutter and replay control");
        v.preview_opt_in=await evaluate("new URLSearchParams(location.search).get('intro')");
        await press("#motionReplay",false);
        // Preview was allowed on the entrance, but the full film must not start on replay until requested.
        movies.delete(cinema.clip);
      }
      await until(()=>evaluate("document.documentElement.dataset.mode==='replay' && document.getElementById('motionPoster')?.naturalWidth>0").catch(()=>false),"opt-in player opened");
      v.full_opt_in=await evaluate("new URLSearchParams(location.search).get('view')");
      await untilFrame(380);
      v.opening=await inspectShutter(evaluate);v.initial_movies=[...movies].filter(path=>touch||path!==cinema.clip);
      // Each event selection is a real interaction which seeks and pauses the presentation.
      for(const event of events){
        await press("button[data-event='"+event+"']",touch);
        await untilFrame(guide.views[event].frame_index);
        v.events[event]=await inspectShutter(evaluate);
        if(event==="brake"){
          await evaluate("document.querySelector('.theater').scrollIntoView({block:'start',behavior:'instant'})");
          await screenshot(name+"-motion.jpg");
        }
        if(event==="brake"){
          // Watch continuous playback through the original brake, stopped and restart decisions.
          // Mutation callbacks see the finished update of the HUD for each presented frame.
          await evaluate(`(()=>{window.motionShutters=[];window.motionQuality=motionVideo.getVideoPlaybackQuality();
            window.motionWatcher=new MutationObserver(()=>motionShutters.push([+motionGraph.dataset.frame,
              motionSequence.textContent,motionReason.textContent,motionSpeed.textContent,motionCommand.textContent]));
            motionWatcher.observe(motionGraph,{attributes:true,attributeFilter:['data-frame']})})()`);
          await press("#motionPlay",touch);
          await until(()=>evaluate("!motionVideo.paused && Number(motionGraph.dataset.frame)>"+(guide.views.restart.frame_index+2)),"movie advances through restart");
          v.played=await inspectShutter(evaluate);
          await press("#motionPlay",touch);
          await until(()=>evaluate("motionVideo.paused"),"movie paused");
          v.paused=await inspectShutter(evaluate);
          v.playback=await evaluate(`(()=>{motionWatcher.disconnect();const q=motionVideo.getVideoPlaybackQuality();
            const dropped=q.droppedVideoFrames-motionQuality.droppedVideoFrames;
            return {shutters:motionShutters,dropped,displayed:q.totalVideoFrames-motionQuality.totalVideoFrames-dropped}})()`);
        }
      }
      if(touch)await press("#motionSeek",true);
      else{
        await evaluate("motionSeek.focus()");
        await key("ArrowLeft",37);
      }
      v.seek_input_frame=await evaluate("window.motionSeekInput");
      assert.ok(Number.isInteger(v.seek_input_frame),"Trusted time slider selected a frame");
      await untilFrame(v.seek_input_frame);
      v.scrubbed=await inspectShutter(evaluate);v.actions=await evaluate("motionActions");
      await press("details.evidence > summary",touch);
      v.disclosed=await evaluate("document.querySelector('details.evidence').open && motionRequest.getBoundingClientRect().height>0 && !!motionRequest.textContent");
      v.movies=[...movies].filter(path=>path!==cinema.clip);
      await press("#motionMap",touch);await ready();v.returned=true;
    }
    await viewport(1440,900,false);await motion(false);
    for(const [name,source] of [
      ["save_data","Object.defineProperty(navigator.connection,'saveData',{configurable:true,get:()=>true})"],
      ["blocked_play","HTMLMediaElement.prototype.play=function(){window.rejectedMotionPlay=true;return Promise.reject(new DOMException('Autoplay blocked by test','NotAllowedError'))}"]
    ]){
      const init=await cdp("Page.addScriptToEvaluateOnNewDocument",{source});
      try{
        movies.clear();await navigate(new URL("?intro=replay",homepage));
        await until(()=>evaluate("document.documentElement.dataset.mode==='entrance' && document.documentElement.dataset.presented==='poster' && document.getElementById('motionPoster').naturalWidth>0").catch(()=>false),"opt-in preview first frame for "+name);
        if(name==="blocked_play")await until(()=>evaluate("window.rejectedMotionPlay===true"),"autoplay rejected");
        // Inspect a poster after rendering has had time to advance a normally playing film.
        await evaluate("new Promise(done=>setTimeout(done,250))");
        const v=r[name]={shutter:await inspectShutter(evaluate),movies:[...movies],attempted:await evaluate("!!window.rejectedMotionPlay"),
          preview_opt_in:await evaluate("new URLSearchParams(location.search).get('intro')")};
        await ready();v.returned=true;
      }finally{await cdp("Page.removeScriptToEvaluateOnNewDocument",init);}
    }
  }finally{
    stopWatch();await cdp("Page.removeScriptToEvaluateOnNewDocument",actions);
  }
  return r;
}
