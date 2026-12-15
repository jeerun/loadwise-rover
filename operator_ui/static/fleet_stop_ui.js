/* A traffic experiment in the operator map, with an independent simulation
 * clock. Both plots use the registered station and waypoint coordinates. */
(() => {
  "use strict";
  const text = (el,value) => { if (el.textContent!==value) el.textContent=value; };
  const fixed = n => n.toFixed(2);
  const sec = n => fixed(n)+" s";
  const by = (node, name) => node.querySelector(name);
  const cases = ["Before the turn","After the turn"];
  function panel(i) {
    return `<section data-case="${i}">
      <header><h3>${cases[i]}</h3><span class="sc-time"></span></header>
      <div class="sc-camera">
        <canvas width="960" height="400" aria-hidden="true"></canvas>
        <span></span><output aria-live="off"></output>
      </div>
      <div class="sc-lane"><canvas width="1000" height="310" role="img"></canvas></div>
      <div class="sc-gain"><div><b></b><p></p></div><strong></strong></div>
      <div class="sc-graph"><span>02 speed<b></b></span><canvas width="720" height="110" role="img"></canvas></div>
    </section>`;
  }
  function desk() {
    const dialog = document.createElement("dialog");
    dialog.id="stopComparison";
    dialog.setAttribute("aria-labelledby","sc-heading");
    dialog.innerHTML=`<div class="sc-body">
      <div class="sc-top"><span>PACKING D <i></i> Browser simulation</span><button type="button" id="sc-close" autofocus>← Map</button></div>
      <h2 id="sc-heading">Can Forklift 02 keep moving?</h2>
      <p class="sc-intro"><b>01</b> leaves Packing D. <b>02</b> needs the same aisle. Each carries 33&nbsp;kg. Change when 01 brakes.</p>
      <div class="sc-bar">
        <div role="group" aria-label="Track the same truck in both views"><span>Follow</span>
          <button id="sc-one" aria-pressed="false" aria-label="Follow Forklift 01">01</button><button id="sc-two" aria-pressed="true" aria-label="Follow Forklift 02">02</button>
        </div>
        <div class="sc-playback"><button id="sc-play">Play both</button><button id="sc-end">Result</button></div>
      </div>
      <div class="sc-pair">${panel(0)}${panel(1)}</div>
      <div class="sc-ruler" aria-hidden="true"><i></i></div>
      <div class="sc-measure"><span></span><span></span></div>
      <div class="sc-control">
        <label for="sc-delay">Right panel · Brake 01 at <output for="sc-delay"></output></label>
        <input type="range" id="sc-delay" step="1" aria-label="When to start braking Forklift 01 in the right panel">
        <div class="sc-examples"><button id="sc-edge" aria-label="Compare stops 0.04 seconds apart">Try 0.04 s apart</button>
          <button id="sc-reset">Reset</button></div>
      </div>
      <div class="sc-answer" role="status"></div>
      <details><summary>Recorded QNX routes <span></span></summary>
        <p>QNX 8.0 approved these routes in a recorded run. The browser simulates braking, checks the route ahead and measures travel. Each side starts with fresh orders. Your factory orders stay unchanged.</p>
        <p id="sc-method"></p>
        <p>Each graph follows 02 from left to right on the same scale, starting at zero speed on the bottom axis. The dashed line marks the request to brake 01. The route check reserves space for the vehicle and its braking path, so 02 may wait even when the trucks are far apart.</p>
        <div id="sc-wire"></div>
      </details>
    </div>`;
    document.body.append(dialog);
    return dialog;
  }
  // The visible curves come from the simulated wheel model, including the
  // approach, the stop and any restart. Keep the axes identical across runs.
  function graph(canvas,frames,index,zero,max) {
    const ctx=canvas.getContext("2d"), w=canvas.width,h=canvas.height;
    const x=i=>12+(w-24)*i/(frames.length-1), y=i=>h-14-(h-28)*frames[i].two.speed/max;
    ctx.clearRect(0,0,w,h);
    ctx.fillStyle="#304456";
    for(let j=0;j<3;j++) ctx.fillRect(0,14+j*(h-28)/2,w,2);
    for(let j=0;j<h;j+=18)ctx.fillRect(x(zero),j,4,10);
    ctx.lineJoin="round";
    function curve(end,colour) {
      ctx.beginPath();
      for(let j=0;j<=end;j++)ctx.lineTo(x(j),y(j));
      ctx.lineWidth=7;ctx.strokeStyle=colour;ctx.stroke();
    }
    curve(frames.length-1,"#4f7077");curve(index,"#81ead0");
    ctx.fillStyle="#eee";ctx.fillRect(x(index)-2,0,4,h);
    ctx.beginPath();ctx.arc(x(index),y(index),10,0,2*Math.PI);ctx.fill();
  }

  // Draw a rail-free plan of the two admitted routes. Both panels use the
  // same projection. Each truck symbol is centred at its simulated position.
  function plot(canvas,run,frame,start) {
    const ctx=canvas.getContext("2d");
    const small=canvas.clientWidth<300, height=small?440:310;
    if(canvas.height!==height)canvas.height=height;
    const w=canvas.width,h=canvas.height;
    const [a,b]=run.routes;
    const left=b[0][0],right=a[3][0],north=b[0][1],south=a[2][1];
    const r=small?61:32,pad=r+18, scale=(w-2*pad)/(right-left);
    const coord=([x,y])=>[pad+(x-left)*scale,h*.5+((north+south)/2-y)*scale];
    const line=(points,color,width,dash=[])=>{
      ctx.beginPath();ctx.setLineDash(dash);ctx.strokeStyle=color;ctx.lineWidth=width;
      points.forEach((p,i)=>ctx[i?"lineTo":"moveTo"](...coord(p)));
      ctx.stroke();ctx.setLineDash([]);
    };
    ctx.fillStyle="#101d26";ctx.fillRect(0,0,w,h);
    ctx.lineCap="round";ctx.lineJoin="round";
    for(let x=pad;x<w;x+=scale){ctx.fillStyle="#1c2c35";ctx.fillRect(x,0,1,h)}
    for(let y=0;y<h;y+=scale){ctx.fillStyle="#1c2c35";ctx.fillRect(0,y,w,1)}
    const amber="#ffb56a",mint="#75efdb";
    const path=a.slice(0,4);
    for(const points of [b,path]) line(points,"#263d48",small?92:75);
    const dash=small?[20,18]:[12,12];
    line(path,amber,small?9:5,dash);line(b,mint,small?9:5,dash);
    if(frame.distance>0) line(run.frames.slice(start,start+1+frame.t-run.frames[start].t).map(f=>f.two.pos),mint,small?24:14);
    const [x,y]=coord(b.at(-1));
    ctx.fillStyle="#e4f1f3";ctx.font="600 "+(small?66:29)+"px system-ui,sans-serif";ctx.textAlign="left";
    ctx.fillText(small?"D":"Packing D",x+(small?54:32),y+(small?18:9));
    ctx.strokeStyle=mint;ctx.lineWidth=4;
    const square=small?21:14;
    ctx.strokeRect(x-square,y-square,square*2,square*2);
    for(const [truck,num,color] of [[frame.one,"01",amber],[frame.two,"02",mint]]) {
      const [u,v]=coord(truck.pos);
      ctx.save();ctx.translate(u,v);
      ctx.rotate(-truck.angle);ctx.scale(r/32,r/32);
      if(num==="01" && frame.two.phase==="traffic-wait") {
        ctx.beginPath();ctx.arc(0,0,49,0,Math.PI*2);
        ctx.fillStyle="#ff9b482b";ctx.fill();ctx.strokeStyle=amber;ctx.lineWidth=3;ctx.stroke();
      }
      ctx.beginPath();ctx.moveTo(51,0);ctx.lineTo(32,-14);ctx.lineTo(32,14);ctx.closePath();ctx.fillStyle=color;ctx.fill();
      ctx.restore();
      ctx.beginPath();ctx.arc(u,v,r,0,Math.PI*2);
      ctx.strokeStyle="#07141c";ctx.lineWidth=7;ctx.stroke();
      ctx.fillStyle=color;ctx.fill();
      ctx.fillStyle="#101e23";ctx.font="bold "+r+"px system-ui,sans-serif";ctx.textAlign="center";ctx.fillText(num,u,v+r*.34);
    }
  }
  window.createStopComparison=(create,exchange,motion)=>{
    const study=compareForkliftStops(create);
    const {first,last,rest,finish,lead,hz,bend}=study;
    const duration=(finish-rest)/hz;
    const runs=[study.run(first),study.run(last)];
    const d=desk(), get=id=>by(d,"#sc-"+id);
    const views=Array.from(d.querySelectorAll("section"),section=>({
      scene:by(section,".sc-camera canvas"), plan:by(section,".sc-lane canvas"),
      time:by(section,".sc-time"), h:by(section,"h3"),
      graph:by(section,".sc-graph canvas"), readout:by(section,".sc-graph b"),
      truck:by(section,".sc-camera span"), speed:by(section,".sc-camera output"),
      state:by(section,".sc-gain b"), explanation:by(section,".sc-gain p"),
      value:by(section,".sc-gain strong"),section
    }));
    let current=finish, playFrame=0, slideFrame=0, follow="two", camera, recordsLoaded=false;
    const delay=get("delay"), play=get("play"), reduced=matchMedia("(prefers-reduced-motion: reduce)");
    const details=by(d,"details");
    delay.min=first;delay.max=last;delay.value=last;
    by(d,".sc-measure span:last-child").textContent=sec(duration)+" with 01 stopped";
    by(d,"summary span").textContent=runs[0].orders.map(r=>"#"+r.seq+" "+r.decision).join("  /  ");
    get("method").textContent="Clocks align at the brake request. We sample the path of 02 at 25 Hz from "+sec(rest/hz)+
      " to "+sec(finish/hz)+" after each request. Forklift 01 is stationary throughout that interval. "+
      "One step is 0.04 s in this model. These times describe this route and load only.";
    details.addEventListener("toggle", async()=>{
      if (!details.open || recordsLoaded) return;
      recordsLoaded=true;
      const wire=get("wire");
      wire.textContent="Checking the route journal…";
      try {
        const rows=await Promise.all(runs[0].orders.map(o=>exchange(o,"forklift")));
        wire.replaceChildren();
        rows.forEach(({request,reply},i)=>{
          const title=document.createElement("h4");
          title.textContent=i?"02 · Storage A → Packing D":"01 · Packing D → Shipping F";
          wire.append(title);
          for (const [label,value] of [["Host request",request],["QNX reply",reply]]) {
            const code=document.createElement("code");
            code.textContent=value;wire.append(label,code);
          }
        });
      } catch {
        wire.textContent="The route journal could not be verified. Close and reopen this section to retry.";
        recordsLoaded=false;
      }
    });
    function draw(t) {
      current=t;
      const measuring=t>=rest, end=t===finish;
      const max=Math.max(...runs.flatMap(r=>r.frames.map(f=>f.two.speed)));
      views.forEach((v,i)=>{
        const run=runs[i], frame=run.frames[t+lead];
        v.section.dataset.phase=frame.two.phase;
        const name=follow==="one"?"01":"02";
        if (camera) {
          try {camera(v.scene,frame,follow)}
          catch {camera.dispose();camera=null;d.dataset.lens="plan"}
        }
        text(v.truck,"Truck "+name);
        text(v.speed,fixed(frame[follow].speed)+" m/s");
        text(v.time,"Brake at "+sec(run.index/hz));
        text(v.h,run.index===(i?last:first)?cases[i]:i?"Your stop":"At the bend");
        const state=frame.two.phase==="traffic-wait"?"02 waits":
          frame.two.phase==="braking"?"02 brakes":frame.two.speed===0?"02 starts":
          t>0 && run.frames[lead].two.phase==="braking"?"02 resumes":"02 moves";
        text(v.state,state);
        text(v.explanation,t<0?"Before braking":frame.one.phase==="braking"?"01 is braking":
          !measuring?"01 stopped":frame.two.phase==="traffic-wait"?"Route blocked":"Route clear");
        text(v.value,measuring?fixed(frame.distance)+" m":"—");
        text(v.readout,fixed(frame.two.speed)+" m/s");
        graph(v.graph,run.frames,t+lead,lead,max);
        v.graph.setAttribute("aria-label","Forklift 02 speed, 0 to "+fixed(max)+" m/s. "+state+". "+v.readout.textContent);
        plot(v.plan,run,frame,rest+lead);
        v.plan.setAttribute("aria-label",v.h.textContent+". "+v.time.textContent+". "+state+
          ". "+v.explanation.textContent+". Measured travel "+v.value.textContent);
        v.section.dataset.clock=String(frame.clock);
      });
      by(d,".sc-ruler i").style.transform="scaleX("+((t+lead)/(finish+lead))+")";
      text(by(d,".sc-measure span:first-child"), t<0?"Approaching":t<rest?"Stopping 01":
        end?"Distance travelled by 02":"02 travel · "+sec((t-rest)/hz));
      text(get("end"),end?"Rewind":"Finish");
      answer(end);
    }
    function answer(end) {
      const run=runs[1], distance=fixed(run.distance);
      const step=runs[0].index===bend && run.index===bend+1;
      text(by(d,".sc-answer"),!end?"Watch 01 on the map. If it blocks the approach to D, 02 must wait.":
        run.waiting?"Both stops block the route to D. Drag right to give 01 more time to clear the junction.":
        (step?"One step later, ": "On the right, ")+
        (run.frames[lead].two.phase==="braking"?"02 brakes and restarts. ":"02 keeps moving. ")+
        "It travels "+distance+" m while 01 stays still.");
    }
    function pause() {
      cancelAnimationFrame(playFrame);playFrame=0;
      play.textContent=current===finish?"Replay both":"Play both";
    }
    function animate(opening=false) {
      pause();
      if (current===finish) draw(-lead);
      // Hold the first pose while the renderer warms up. If the screen is
      // busy, extend playback instead of skipping a brake or a restart.
      // Every paint advances at most one simulation step in BOTH panels.
      const step=1000/hz;
      let lastPaint=opening?null:performance.now(), elapsed=0;
      function tick(now) {
        if (!d.open || document.hidden) return pause();
        if(lastPaint!==null) elapsed+=Math.max(0,now-lastPaint);
        lastPaint=now;
        if(elapsed>=step) {
          elapsed%=step;
          draw(current+1);
        }
        if (current===finish) pause();
        else playFrame=requestAnimationFrame(tick);
      }
      play.textContent="Pause";
      playFrame=requestAnimationFrame(tick);
    }
    play.onclick=()=>playFrame?pause():animate();
    get("end").onclick=()=>{draw(current===finish?-lead:finish);pause()};
    get("close").onclick=()=>d.close();
    function readSlider() {
      const n=Number(delay.value);
      const label=sec(n/hz);
      text(by(d,".sc-control output"),label);
      delay.setAttribute("aria-valuetext",label);
      get("reset").disabled=runs[0].index===first && n===last;
      return n;
    }
    function change() {
      pause();cancelAnimationFrame(slideFrame);
      const n=readSlider();
      slideFrame=requestAnimationFrame(()=>{
        if(!d.open)return;
        runs[1]=study.run(n);
        draw(finish);pause();
      });
    }
    delay.oninput=change;
    function preset(a,b) {
      runs[0]=study.run(a);delay.value=b;change();delay.focus({preventScroll:true});
    }
    get("reset").onclick=()=>preset(first,last);
    get("edge").onclick=()=>preset(bend,bend+1);
    for(const id of ["one","two"]) get(id).onclick=()=>{
      follow=id;
      for(const n of ["one","two"])get(n).setAttribute("aria-pressed",n===id);
      draw(current);
    };
    function background() {if (document.hidden) pause()}
    d.addEventListener("keydown",event=>event.stopPropagation());
    const resize=new ResizeObserver(()=>{if(d.open)draw(current)});
    const route=by(d,".sc-lane");
    d.addEventListener("close",()=>{
      pause();cancelAnimationFrame(slideFrame);
      resize.disconnect();
      camera?.dispose();camera=undefined;
      document.removeEventListener("visibilitychange",background);
      document.documentElement.classList.remove("comparingStops");
      document.getElementById("compareStops")?.focus({preventScroll:true});
    });
    return ()=>{
      if (d.open) return;
      d.showModal();
      document.documentElement.classList.add("comparingStops");
      document.addEventListener("visibilitychange",background);
      details.open=false;
      d.scrollTop=0;
      runs[1]=study.run(readSlider());
      pause();
      if (camera===undefined) {
        try {camera=stopComparisonCamera(window.fleetVehicleCameraScene?.(),motion)}
        catch {camera=null}
        d.dataset.lens=camera?"tracking":"plan";
      }
      resize.observe(route);
      current=finish;
      if(!reduced.matches) animate(true);
      else {draw(finish);pause()}
    };
  };
})();
