// This lens is read-only. An open relay is held while inspecting its load.
// Recorded turns are independently clocked and never write to factory state.
window.installReachLens=function({dialog,scene,pause,getStock,getJob,refresh}){
  const viewport=dialog.querySelector(".relayViewport");
  const button=document.createElement("button");
  const panel=document.createElement("section"), hud=document.createElement("div");
  const set=(node,text)=>{if(node.textContent!==text)node.textContent=text;};
  const $=attr=>panel.querySelector("[data-"+attr+"]")||hud.querySelector("[data-"+attr+"]")||button.querySelector("[data-"+attr+"]");
  const fmt=kg=>Number(kg.toFixed(1))+" kg";
  const m=height=>height.toFixed(3)+" m";
  const target='<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="7"/><path d="M12 1v6m0 10v6M1 12h6m10 0h6"/><circle cx="12" cy="12" r="1.6" fill="currentColor"/></svg>';
  button.type="button";button.className="weighOpen";button.setAttribute("aria-controls","reachPanel");
  button.innerHTML=target+'<strong>Balance</strong><span data-balance-summary></span><b>›</b>';
  dialog.querySelector(".relayLoad").append(button);
  panel.id="reachPanel";panel.setAttribute("aria-label","Reach truck balance");
  hud.className="reachHUD";
  panel.hidden=hud.hidden=true;
  dialog.append(panel);viewport.append(hud);
  hud.innerHTML=`
    <div class="balanceTools">
      <button type="button" data-home>← Relay</button>
      <span data-kind>Model estimate</span>
      <button type="button" data-watch hidden>
        <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 1L15 8 3 15Z"/><path d="M2 1h4v14H2ZM10 1h4v14h-4Z"/></svg>
        <span></span><b>0.1×</b>
      </button>
      <button type="button" data-tires aria-pressed="false" hidden>Rear tires</button>
      <button type="button" data-angle aria-label="Change inspection angle">Side view</button>
    </div>
    <div class="twinInk" data-halves hidden>
      <span role="status" data-load-state></span>
      ${["Raised","Lowered"].map((name,i)=>`<div class="testHalf">
        <div class="testName"><strong>${name}</strong><b data-level-${i}></b></div>
        <div class="testSpace"></div>
        <div class="testContact">
          <div data-tread-${i}><svg preserveAspectRatio="none" aria-hidden="true">
            <path data-sphere/><path data-floor/><path data-measure/>
          </svg></div>
          <div>Rear left <b data-lift-${i}></b></div>
        </div>
      </div>`).join("")}
    </div>
    <svg class="reachLines" aria-hidden="true" width="100%" height="100%">
      <g class="modelInk">
        <path data-front-tag-line/><path data-ballast-tag-line/><path data-fork-tag-line/><path data-mass-tag-line/>
        <path data-base/><path data-gravity/>
        <g data-pivot><path d="M0 -6l6 11h-12Z"/></g>
        <g data-mass><circle r="10"/><path d="M-13 0H13M0-13V13"/><circle r="4"/></g>
        <g data-pressure><circle r="5"/></g>
      </g>
      <g class="turnInk"><path data-gap-tag-line/><g data-wheel><circle r="12"/><circle r="2"/></g></g>
    </svg>
    <div class="modelInk"><span data-mass-tag></span><span data-ballast-tag></span>
      <span data-fork-tag></span><span data-front-tag></span></div>
    <div class="turnInk"><span data-gap-tag></span></div>
    <div class="wheelDetail turnInk" data-macro>
      <div>Rear left <b data-macro-number></b></div>
      <div data-macro-frame><svg preserveAspectRatio="none" aria-hidden="true">
        <path data-sphere/><path data-floor/><path data-measure/>
      </svg></div>
      <div><i></i> Tire profile <i></i> Floor</div>
    </div>
    <div data-loading role="status" hidden></div>
    <div class="benchCaption"><small data-scene-name></small><span data-scene-note></span></div>`;
  const high=historySet.runs["direct-high"], low=historySet.runs["direct-low"],
    fine=historySet.runs["direct-high-fine"], native=historySet.runs["native-high"];
  panel.innerHTML=`
    <div class="balanceBody">
      <div class="benchHeading"><small>F-RT &nbsp; / &nbsp; Reach truck</small><h2>Lift balance</h2></div>
      <div class="benchSwitch modeSelect" role="group" aria-label="View">
        <button type="button" data-model aria-pressed="true">Load model</button>
        <button type="button" data-trials aria-pressed="false">Recorded tests</button>
      </div>
      <div data-inspect>
        <div class="benchStock"><strong data-sku></strong><span data-box></span></div>
        <div class="benchSwitch" role="group" aria-label="Compare fork heights">
          <button type="button" data-setting="now">As paused</button>
          <button type="button" data-setting="pick">Pickup</button>
          <button type="button" data-setting="low">Travel</button>
        </div>
        <dl class="benchStats">
          <div><dt>On forks</dt><dd data-forks></dd></div>
          <div><dt>Fork stroke</dt><dd data-stroke></dd></div>
          <div><dt>CG height</dt><dd data-cg></dd></div>
        </dl>
        <div class="forcePanel">
          <div class="supportOverline" data-quantity></div>
          <div class="supportTitle"><strong data-edge></strong><span data-unit></span></div>
          <svg viewBox="0 0 300 60" class="supportPlot" aria-hidden="true">
            <rect x="20" y="20" width="224" height="19" rx="3" fill="#234449"/>
            <path d="M20 12v33M244 12v33" fill="none" stroke="#bcced1" stroke-width="1.5"/>
            <path d="M245 20h43v19H245" fill="#66372f"/>
            <path d="M20 29.5H287" stroke="#889ca7" stroke-dasharray="2 4"/>
            <path data-support-span d="" fill="none" stroke="#89ebd4" stroke-width="3"/>
            <g data-load-point><circle cy="29.5" r="6"/><path d="M-4 12h8L0 17Z"/></g>
            <path data-beyond d="M292 24l6 5.5-6 5.5Z" fill="#ff967b"/>
            <text x="3" y="57">Rear</text><text x="245" y="57" text-anchor="middle">Front axle</text>
          </svg>
          <p data-cause></p>
        </div>
        <label class="ballastToggle"><span>Rear ballast</span>
          <span data-ballast-label></span><input type="checkbox" role="switch" data-ballast checked></label>
        <label class="benchCaptionRow" for="brakingForce">Forward travel · braking <output data-n></output></label>
        <input id="brakingForce" data-brake type="range" value="0" min="0" max="${rig.brake}" step="1"/>
        <div class="quickBrake"><button type="button" data-zero>At rest</button>
          <button type="button" data-max>Try ${rig.brake} N</button></div>
        <button type="button" class="stopLink" data-compare>Compare two recorded stops →</button>
        <p data-withdrawal></p>
        <p class="basis">Level floor · Centered load. This estimate changes no vehicle commands.</p>
        <details class="balanceSources"><summary>How the estimate works</summary>
          <p>CG is the center of gravity of the truck and the load on its forks. The fixed guides stay ${rig.length} m long. Only the carriage and its load rise. The ${rig.frame[0]} kg truck includes ${rig.ballast[0]} kg of ballast.</p>
          <p data-moments></p>
          <p>The dot shows where the vertical support force would act. A braking force F shifts it forward by F × CG height ÷ total weight. The CG stays in place. An arrow means the dot is off scale. Outside the wheelbase the model cannot balance. This rigid, straight-line estimate excludes sliding, load restraint, pitch dynamics, turns and uneven floors.</p>
          <p>The housing stays visible when its ballast mass is excluded. No fall is simulated. The ${rig.brake} N ceiling comes from the modeled force limit, not a measured stop or a hardware rating.</p>
          <code>${rig.model}</code>
        </details>
      </div>
      <div data-tests hidden>
        <p class="basis"><span data-method></span> · ${rig.donor.id}<br>${fmt(rig.donor.net)} carton + ${fmt(rig.pallet)} pallet · Level pad</p>
        <div class="benchSwitch cases" role="group" aria-label="Recorded turn">
          <button type="button" data-study="compare">Compare</button>
          <button type="button" data-study="direct-high">Raised</button>
          <button type="button" data-study="direct-low">Lowered</button>
          <button type="button" data-study="native-high">QNX</button>
        </div>
        <div data-observer>
          <div class="benchCue" role="status"><strong data-action></strong><span data-limit></span></div>
          <div class="benchCaptionRow">
            <strong data-metric></strong>
            <select data-trace aria-label="Compare measurements">
              <option value="gap">Rear-left gap</option><option value="pallet">Pallet shift</option>
              <option value="box">Carton shift</option><option value="roll">Body roll</option>
            </select>
            <div class="traceValues">
              <span>Raised <b data-value-0></b></span><span>Low <b data-value-1></b></span>
            </div>
            <output data-observed></output>
          </div>
          <svg viewBox="0 0 300 94" class="brakePlot" aria-hidden="true">
            <path d="M4 8H296M4 48H296M4 88H296" stroke="#2b4350" />
            <path data-ref-line stroke="#c6d1db" stroke-dasharray="3 4"/>
            <text data-ref-label x="5" fill="#c6d1db" font-size="11"></text>
            <path data-curve fill="none" stroke-width="2.3" stroke-linejoin="round"/>
            <path data-low-curve fill="none" stroke-width="2.2" stroke-dasharray="6 3"/>
            <path data-brake-line stroke="#a9bac8" stroke-dasharray="2 2"/>
            <path data-mark stroke="#fff" stroke-width="1.2"/>
            <circle data-low-dot r="4.5" stroke="#0a151e" stroke-width="2"/>
            <circle data-current-dot r="4.5" fill="currentColor" stroke="#0a151e" stroke-width="2"/>
          </svg>
          <div class="graphLegend"><span data-tmin></span><span data-reference></span><span data-tmax></span></div>
          <input type="range" min="0" max="1" step="1" data-scrub aria-label="Trial time"/>
          <div class="quickBrake transport">
            <button type="button" data-play>Play</button>
            <strong data-t></strong><button type="button" data-jump>Peak gap</button>
          </div>
          <button type="button" class="stopLink" data-slow>Watch the stop · ¼ speed</button>
          <table class="benchPair">
            <thead><tr><th scope="col">At cursor</th><th scope="col">Raised</th><th scope="col">Lowered</th></tr></thead>
            <tbody>
              <tr><th scope="row">Rear left</th><td data-gap-0></td><td data-gap-1></td></tr>
              <tr><th scope="row">Speed</th><td data-velocity-0></td><td data-velocity-1></td></tr>
              <tr><th scope="row">Fork stroke</th><td data-fork-0></td><td data-fork-1></td></tr>
            </tbody>
          </table>
          <dl class="benchStats" data-solo>
            <div><dt data-speed-label></dt><dd data-speed></dd></div>
            <div><dt data-command-label></dt><dd data-command></dd></div>
            <div><dt data-third-label></dt><dd data-third></dd></div>
          </dl>
          <code class="benchCommand" data-packet></code>
          <p data-outcome></p>
        </div>
        <div data-failed hidden><p>Could not verify this recording. The factory order is unchanged.</p>
          <button type="button" data-retry>Retry recording</button></div>
        <div class="runSummary">
          <strong>Rear-left gap at its peak</strong>
          ${[["Raised",high],["Lowered",low],["QNX",native]].map(([label,run])=>`
            <div><span>${label}</span><i style="width:${(run.peak/high.peak*100).toFixed(3)}%"></i><b>${gapText(run.peak)}</b></div>`).join("")}
          <p>The truck stopped upright in all three runs. With the forks raised, the gap exceeded ${historySet.threshold} mm at ${high.count} samples. It did not last the ${historySet.sustained*1000} ms required to count as sustained lift.</p>
        </div>
        <details class="balanceSources"><summary>Evidence and limitations</summary>
          <p>In Compare, change the chart to track the pallet on the forks, the carton on its pallet or the magnitude of body roll. Each shift is horizontal in the rotating frame underneath, relative to the first turn request at 1.50 s. Peak in view checks both traces in the displayed interval. A small wheel gap can coincide with a larger pallet shift.</p>
          <p>Raised and Lowered are host-controlled comparisons. During the ${historySet.yaw.join("–")}° left turn, the two inside tires carried ${high.inside.toFixed(1)} N on average when raised and ${low.inside.toFixed(1)} N when lowered. Tire gap is wheel center height minus collision radius. The ${fine.step*1000} ms raised repeat peaked at ${fine.peak.toFixed(2)} mm.</p>
          <p>The QNX 8 guest issued setpoints in a separate run. Gazebo measured motion. The replay uses the original truck, pallet and carton poses. In the wheel close-up the teal arc traces the collision sphere, not the tread mesh. Slight negative gaps indicate solver penetration. A gap alone does not show a rollover.</p>
          <p>In the separate straight rack pickup, all four contact flags were present in ${rig.donor.maskCount}/${rig.donor.samples} withdrawal observations (${rig.donor.memory*1000} ms memory). Those flags do not measure individual wheel loads.</p>
          <code>${rig.donor.run}</code>
          <code data-run-id></code>
          <code data-low-id hidden></code>
          <a href="Shipping-Turn-Evidence.html" target="_blank" rel="noopener">Full turn evidence ↗</a>
          <a data-journal download>Selected trace ↓</a>
          <a data-low-journal download hidden>Lowered trace ↓</a>
        </details>
      </div>
    </div>
    <div class="balanceFooter"><button type="button" data-exit>Return to relay</button></div>`;
  const clearances=document.createElement("table");
  clearances.className="tireReadings turnInk";
  clearances.innerHTML=`<caption>Wheel gap · mm</caption>
    <thead><tr><th></th><th>Left</th><th>Right</th></tr></thead>
    <tbody><tr><th scope="row">Front</th><td></td><td></td></tr>
    <tr><th scope="row">Rear</th><td></td><td></td></tr></tbody>`;
  const gaps=[...clearances.querySelectorAll("td")];
  const roomy=matchMedia("(min-width: 1100px) and (min-height: 620px)");
  const placeTable=()=>(roomy.matches&&!document.getElementById("world").hidden?hud:$("observer")).append(clearances);
  roomy.addEventListener("change",placeTable);
  const view={angle:0,reading:null,turn:null,row:null,second:null,tires:false,stock:null,message:""};
  let detail=false;
  const saved=new Map();
  const settings=Array.from(panel.querySelectorAll("[data-setting]"));
  const cases=Array.from(panel.querySelectorAll("[data-study]"));
  const scroll=panel.querySelector(".balanceBody");
  let bench=null,job=null,mode="",setting="",resume=false,chosenRun="",pending=null,marked=false;
  let playing=false,started=0,origin=0,rate=1,until=0;
  const frame=$("scrub"),force=$("brake"),ballast=$("ballast");
  const measure=$("trace");
  const names={gap:"Rear-left gap",pallet:"Pallet on forks",box:"Carton on pallet",roll:"Body roll"};
  const notes={
    gap:"Both runs ended upright. The raised truck briefly lifted a rear wheel. Change the graph to see what moved on the forks.",
    pallet:"The pallet moved further on the low truck. Shift is measured on the forks from 1.50 s. Neither truck tipped.",
    box:"The carton and pallet moved independently. This is the carton’s shift on its pallet since 1.50 s.",
    roll:"Absolute side tilt of the truck. Peak tilt and peak tire gap occur at different times. Both trucks stopped upright."
  };
  const reading=(value,key)=>key==="roll"?value.toFixed(3)+"°":gapText(value);
  // Keep the channel, both readings and the cursor time together when
  // jumping on a short screen. Do not chase the scrubber during playback.
  function revealPlot(){
    if(!view.second)return;
    const panel=scroll.getBoundingClientRect();
    const end=$("jump").getBoundingClientRect().bottom;
    const tabs=cases[0].parentNode.getBoundingClientRect().top;
    const start=end-tabs+12<=panel.height?tabs:measure.getBoundingClientRect().top;
    scroll.scrollTop+=Math.min(start-panel.top-6,Math.max(0,end-panel.bottom+6));
  }
  measure.onchange=()=>{
    if(!view.second)return;
    stop();
    graph(view.turn,view.row.t);
    revealPlot();
  };
  function sync(s,ok,limit=s?.withdrawal){
    if(!marked){
      const truck=scene.world.getObjectByName("F-RT/mast_assembly");
      if(truck){guideScale(scene.T,truck);marked=true;}
    }
    button.hidden=!ok;
    if(!ok||!panel.hidden)return;
    const stock=getStock();
    const loaded=s?s.cart.on_forks:true;
    const sample=reachEquilibrium(rig,stock,s?s.cart.mast_m:stock.height_m+rig.lift,loaded,true,0);
    const label=!s?"Pickup":loaded?"On forks":s.seated?"F-RT empty":"Empty forks";
    set($("balance-summary"),label+" · CG "+m(sample.z));
    if(limit&&!s)set($("withdrawal"),"Planned withdrawal · "+limit.speed_cap_mps.toFixed(3)+
      " m/s limit. Starting in reverse at "+limit.acceleration_mps2.toFixed(2)+" m/s² needs an estimated "+
      limit.drive_estimate_n.toFixed(1)+" N. With ballast, support stays "+
      (limit.front_margin_at_start_m*1000).toFixed(1)+" mm behind the front axle.");
    for(const [i,part] of dialog.querySelectorAll(".relayLoad dl>div").entries()){
      const current=!!s && (i===1?s.cart.on_forks:i===2?s.owner==="PT1":false);
      if(part.classList.contains("taking")!==current)part.classList.toggle("taking",current);
    }
  }
  function draw(){
    const {stock}=view, now=setting==="now";
    const z=now?job.cart.mast_m:setting==="low"?rig.travel:stock.height_m+rig.lift;
    const loaded=now?job.cart.on_forks:true;
    const q=reachEquilibrium(rig,stock,z,loaded,ballast.checked,Number(force.value));
    view.reading=q;view.current=now?job.cart:null;
    set($("sku"),stock.contents);
    set($("box"),stock.id+" · "+fmt(stock.net_mass_kg)+" box + "+fmt(rig.pallet)+" pallet");
    set($("forks"),fmt(q.load));set($("stroke"),m(z));set($("cg"),m(q.z));
    const gap=Math.abs(q.gap)*1000;
    const value=(gap<.05?"< 0.1":gap.toFixed(1))+" mm";
    set($("edge"),value+(q.gap<0?" past":" behind"));
    set($("unit"),"front axle");
    set($("quantity"),q.force?"Support point under braking":"Center of gravity at rest");
    panel.classList.toggle("braking",q.force>0);
    set($("n"),q.force+" N");
    set($("ballast-label"),q.ballast?fmt(rig.ballast[0]):"Excluded");
    const p=20+224*(q.pressure-rig.rear)/(rig.front-rig.rear);
    const marker=Math.min(287,Math.max(7,p));
    $("beyond").style.display=p>287?"":"none";
    $("support-span").setAttribute("d","M244 29.5H"+marker);
    $("load-point").setAttribute("transform","translate("+marker+" 0)");
    panel.classList.toggle("outside",!q.supported);
    const withLoad=stock.gross_mass_kg+rig.frame[0]-(q.ballast?0:rig.ballast[0]);
    const delta=(stock.height_m+rig.lift-rig.travel)*(stock.gross_mass_kg+rig.fork[0])/withLoad;
    const text=!q.supported?"No balance about the front axle. The rear wheels would need a downward pull.":
      !loaded?(job.seated?"The load has left F-RT. Its tall rails stay in place.":"The empty forks lift only the carriage."):
      q.force?"The support point moves forward by "+((q.staticGap-q.gap)*1000).toFixed(1)+" mm. Estimated rear axle load is "+(q.moment/(rig.front-rig.rear)).toFixed(1)+" N.":
      !q.ballast?"Removing the rear mass moves the center of gravity toward the front.":
      delta>.0001?"Lowering to travel height drops the combined center of gravity by "+Math.round(delta*1000)+" mm.":
      "The pickup is at or below travel height. The front axle is the forward tipping edge.";
    set($("cause"),text);
    set($("moments"),"Total mass "+fmt(q.mass)+". CG "+Math.abs(q.staticGap*1000).toFixed(1)+" mm "+
      (q.staticGap<0?"ahead of":"behind")+" the front axle. Restoring moment after braking "+q.moment.toFixed(1)+" N·m.");
    set($("scene-name"),now?"F-RT · At "+job.elapsed_s.toFixed(2)+" s":setting==="pick"?"F-RT · Tier "+stock.level+" pickup":"F-RT · Travel height");
    set($("scene-note"),!q.ballast?"Ballast mass excluded · Housing shown":
      q.force?"Straight braking · "+q.force+" N":!loaded?"Empty truck · "+fmt(q.mass):fmt(q.mass)+" combined · At rest");
    set($("kind"),!q.ballast||q.force?"What if?":"Model estimate");
    for(const el of settings)el.setAttribute("aria-pressed",String(el.dataset.setting===setting));
  }
  for(const el of settings)el.onclick=()=>{setting=el.dataset.setting;draw();};
  force.oninput=ballast.onchange=draw;
  $("max").onclick=()=>{force.value=rig.brake;draw();};
  $("zero").onclick=()=>{force.value=0;draw();};
  function stop(){
    playing=false;
    watchLabel();
    set($("play"),"Play");
    $("slow").setAttribute("aria-pressed","false");
  }
  function watchLabel(){
    const btn=$("watch");
    btn.setAttribute("aria-label",playing?"Pause recorded trials":"Watch both stops to peak at one tenth speed");
    btn.setAttribute("aria-pressed",String(playing));
    set(btn.querySelector("span"),playing?"Pause":"Play stop");
    set(btn.querySelector("b"),playing&&rate===1?"1×":"0.1×");
  }
  function renderSample(i){
    const {turn}=view,{meta,values,native}=turn;
    frame.value=i;
    const r=view.row=values[i];
    const x=turn.chartX(i), y=turn.chartY(r);
    $("mark").setAttribute("d","M"+x+" 7V89");
    $("current-dot").setAttribute("cx",x);
    $("current-dot").setAttribute("cy",y);
    const sec=r.t.toFixed(2)+" s";
    frame.setAttribute("aria-valuetext",sec);
    set($("t"),sec);
    set($("scene-name"),(native?"QNX 8":turn.key==="direct-high"?"Raised":"Lowered")+" · "+sec);
    set($("scene-note"),"Gazebo · #"+r.seq+" · "+r.reason.replaceAll("_"," "));
    set($("observed"),native?m(r.stroke):gapText(r.gap));
    set($("macro-number"),gapText(r.gap));
    gaps.forEach((cell,i)=>{
      set(cell,gapText(r.clearance[i]).split(" ")[0]);
      cell.classList.toggle("above",r.clearance[i]>historySet.threshold);
    });
    const speed=n=>(Math.abs(n)<.005?"0.00":n.toFixed(2))+" m/s";
    // The native cue is the command at this cursor. The host summaries
    // describe the end of their own runs, independent of the selected trace.
    set($("action"),native?
      (r.reason==="SET_TRAVEL_HEIGHT"?"Travel held · Lowering forks":
        r.reason==="ADMIT"?"Forks low · Travel allowed":r.reason==="STOP"?"Stop requested":"Awaiting turn"):
      view.second?"Brief wheel lift when raised":meta.count?"Rear wheel lifted briefly":"Lowered load");
    set($("limit"),native?"QNX "+speed(r.approved):view.second?"Both upright":"Stopped upright");
    if(view.second){
      const other=view.second.values[i], dt=r.t-meta.stop, key=measure.value;
      if(view.tires)view.reactions?.(r,other);
      $("low-dot").setAttribute("cx",x);
      $("low-dot").setAttribute("cy",turn.chartY(other));
      for(const [id,s] of [r,other].entries()){
        set($("value-"+id),reading(s[key],key));
        set($("gap-"+id),gapText(s.gap));
        set($("lift-"+id),gapText(s.gap));
        set($("velocity-"+id),speed(s.speed));
        set($("fork-"+id),m(s.stroke));
        set($("level-"+id),m(s.stroke));
      }
      const relation=dt===0?"Brake request":Math.abs(dt).toFixed(2)+" s "+(dt<0?"before":"after")+" brake";
      set($("observed"),relation);
      set($("reference"),relation);
      set($("kind"),"Host tests · "+sec);
      frame.setAttribute("aria-valuetext",sec+". "+names[key]+". Raised "+reading(r[key],key)+", lowered "+reading(other[key],key));
      set($("packet"),"Host · #"+r.seq+"   "+r.reason+"   "+speed(r.request));
      set($("outcome"),notes[key]+" Select QNX to see the lowering command.");
      return;
    }
    set($("speed"),native?speed(r.request):m(r.stroke));
    set($("command"),native?speed(r.approved):speed(r.request));
    set($("third"),speed(r.speed));
    set($("packet"),native?r.wire.command:"#"+r.seq+"   "+r.reason);
    const result=native?(r.reason==="SET_TRAVEL_HEIGHT"?"QNX holds travel at zero while the carriage descends.":
      r.reason==="ADMIT"?"QNX allows the turn at travel height. Measured speed may lag the setpoint.":
      r.reason==="STOP"?"QNX requested a stop. Gazebo measured the response.":"Waiting for the turn request."):
      r.gap>historySet.threshold?"The left rear tire briefly cleared the floor by over "+historySet.threshold+" mm. The truck stayed upright.":
      r.t>=meta.stop?"Stop requested at "+meta.stop.toFixed(2)+" s. Observe the gap as the truck brakes.":
      "Host-controlled turn. Watch the left rear wheel as the truck slows.";
    set($("outcome"),result);
  }
  function tick(){
    if(!playing)return;
    const i=Math.min(until,origin+Math.floor(rate*(performance.now()-started)/1000/view.turn.meta.dt));
    if(+frame.value!==i)renderSample(i);
    if(i===until)stop();
  }
  frame.oninput=()=>{stop();renderSample(+frame.value);};
  function roll(from,to,speed){
    renderSample(from);
    rate=speed;origin=from;until=to;started=performance.now();playing=true;
    watchLabel();
    set($("play"),speed===1?"Pause":speed===.25?"Pause · ¼×":"Pause · 0.1×");
    if(!view.second)$("slow").setAttribute("aria-pressed",String(speed!==1));
  }
  $("play").onclick=()=>{
    if(playing){stop();return;}
    const rewind=+frame.value>=+frame.max||$("play").textContent==="Replay";
    roll(rewind?+frame.min:+frame.value,+frame.max,1);
  };
  $("watch").onclick=()=>{
    if(playing){stop();return;}
    const {index,meta}=view.turn;
    roll(Math.min(index(meta.stop-.26),view.turn.jump),view.turn.jump,.1);
    revealPlot();
  };
  $("slow").onclick=()=>{
    const {index,meta}=view.turn;
    if(view.second){stop();renderSample(index(meta.stop));}
    else roll(index(meta.stop-.4),index(meta.stop+1.2),.25);
  };
  $("jump").onclick=()=>{
    stop();
    renderSample(view.turn.jump);
    revealPlot();
  };
  function graph(turn,matchedTime){
    const {meta,values,index,native}=turn;
    const a=index(meta.request), b=Math.min(values.length-1,index(meta.stop+1.5));
    frame.min=a;frame.max=b;
    const key=view.second?measure.value:"gap", cargo=key!=="gap";
    const series=r=>native?r.stroke:r[key];
    const samples=values.slice(a,b+1);
    const paired=view.second, match=paired?.values.slice(a,b+1);
    const lo=Math.min(0,...samples.map(series),...(match||[]).map(series));
    const maximum=cargo?Math.max(...samples.map(series),...match.map(series)):0;
    const hi=cargo?maximum*1.14:native?rig.limit:Math.ceil(high.peak*2)/2;
    turn.jump=cargo?a+samples.findIndex((r,i)=>Math.max(series(r),series(match[i]))===maximum):
      index(native?meta.admit:meta.peakTime);
    const x=turn.chartX=i=>4+292*(i-a)/(b-a);
    const yi=n=>88-80*(n-lo)/(hi-lo);
    const y=turn.chartY=r=>yi(series(r));
    const ref=cargo?maximum:native?rig.travel:historySet.threshold;
    const trace=rows=>rows.map((r,i)=>(i?"L":"M")+x(a+i).toFixed(2)+" "+y(r).toFixed(2)).join("");
    $("curve").setAttribute("d",trace(samples));
    if(paired){
      $("low-curve").setAttribute("d",trace(match));
      $("brake-line").setAttribute("d","M"+x(index(meta.stop))+" 7V89");
      $("low-journal").href=turnFiles+paired.key+"/trace.csv";
      set($("low-id"),"Lowered · "+paired.meta.id);
    }
    $("ref-line").setAttribute("d","M4 "+yi(ref)+"H296");
    set($("reference"),native?"Travel · "+m(ref):paired?"Brake at "+meta.stop.toFixed(2)+" s":ref+" mm reference");
    set($("ref-label"),cargo?reading(ref,key):paired?ref+" mm":"");
    $("ref-label").setAttribute("y",yi(ref)-5);
    set($("metric"),native?"Fork stroke":"Rear-left gap");
    set($("tmin"),values[a].t.toFixed(2)+" s");set($("tmax"),values[b].t.toFixed(2)+" s");
    set($("speed-label"),native?"Asked":"Fork stroke");
    set($("command-label"),native?"QNX":"Asked");
    set($("third-label"),"Measured");
    set($("jump"),cargo?"Peak in view":native?"First grant":"Peak gap");
    set($("slow"),paired?"Jump to brake request":"Watch the stop · ¼ speed");
    if(paired)$("slow").removeAttribute("aria-pressed");
    set($("journal"),paired?"Raised trace ↓":"Selected trace ↓");
    set($("run-id"),(paired?"Raised · ":"")+meta.id);
    $("journal").href=turnFiles+turn.key+"/trace.csv";
    $("observer").hidden=false;
    renderSample(matchedTime!=null?index(matchedTime):native?index(meta.request):turn.jump);
    if(!native&&matchedTime==null)set($("play"),"Replay");
  }
  function clearTurn(){
    stop();pending?.abort();pending=null;
    view.floor?.hide();bench?.invalidate();
    view.row=view.turn=view.second=null;view.message="";
    hud.classList.remove("paired","tireZoom");
    panel.classList.remove("paired");
    $("halves").hidden=$("watch").hidden=$("tires").hidden=$("low-id").hidden=$("low-journal").hidden=true;
    $("solo").hidden=false;
    view.tires=false;set($("tires"),"Rear tires");$("tires").setAttribute("aria-pressed","false");
    $("angle").hidden=document.getElementById("world").hidden;
  }
  async function study(key){
    const matchedTime=view.row&&!view.turn.native&&key!==chosenRun&&key!=="native-high"?view.row.t:null;
    clearTurn();view.reading=null;
    chosenRun=key;
    for(const el of cases)el.setAttribute("aria-pressed",String(el.dataset.study===key));
    $("failed").hidden=$("observer").hidden=true;
    clearances.hidden=true;
    $("journal").hidden=true;set($("run-id"),"");
    const paired=key==="compare";
    set($("method"),key==="native-high"?"QNX 8 · Gazebo":"Host control · Gazebo");
    set($("kind"),paired?"Host tests":"Recorded test");
    set($("scene-note"),"");set($("scene-name"),"");
    view.message="Checking recording…";
    const signal=(pending=new AbortController()).signal;
    try{
      const load=async id=>{
        if(saved.has(id))return saved.get(id);
        const turn=await readBalanceTurn(id,signal);
        if(!signal.aborted)saved.set(id,turn);
        return turn;
      };
      const [turn,other]=await Promise.all(paired?[load("direct-high"),load("direct-low")]:[load(key)]);
      if(signal.aborted)return;
      if(paired)view.second=matchedStops(turn,other);
      view.turn=turn;
      hud.classList.toggle("paired",paired);
      panel.classList.toggle("paired",paired);
      $("tires").hidden=!paired||$("angle").hidden;
      $("halves").hidden=$("watch").hidden=$("low-id").hidden=$("low-journal").hidden=!paired;
      $("solo").hidden=paired;
      $("journal").hidden=false;
      view.message="";
      graph(view.turn,matchedTime);
      clearances.hidden=paired;
      if(paired&&detail&&!$("tires").hidden)$("tires").click();
      detail=false;
      if(turn.native&&!$("angle").hidden&&!view.floor){
        try{
          const mount=await window.loadReachFloor();
          if(signal.aborted)return;
          view.floor=mount(hud,turn,rig);
          bench.invalidate();
        }catch{
          if(!signal.aborted)set($("kind"),"Floor view unavailable");
        }
      }
    }catch{
      if(signal.aborted)return;
      clearTurn();$("journal").hidden=true;set($("run-id"),"");
      view.message="Recording unavailable";
      $("observer").hidden=true;$("failed").hidden=false;
    }
  }
  for(const el of cases)el.onclick=()=>study(el.dataset.study);
  $("retry").onclick=()=>study(chosenRun);
  function changeMode(tests,key="direct-high"){
    mode=tests?"record":"inspect";
    panel.classList.remove("outside");
    $("model").setAttribute("aria-pressed",String(!tests));
    $("trials").setAttribute("aria-pressed",String(tests));
    $("inspect").hidden=tests;$("tests").hidden=!tests;
    scroll.scrollTop=0;
    if(tests)study(key);
    else{clearTurn();draw();}
  }
  $("model").onclick=()=>changeMode(false);
  $("trials").onclick=()=>changeMode(true);
  $("compare").onclick=()=>{
    changeMode(true,"compare");
    panel.querySelector('[data-study="compare"]').focus({preventScroll:true});
  };
  $("tires").onclick=async()=>{
    view.tires=!view.tires;
    hud.classList.toggle("tireZoom",view.tires);
    $("tires").setAttribute("aria-pressed",String(view.tires));
    set($("tires"),view.tires?"Whole trucks":"Rear tires");
    $("angle").hidden=view.tires;
    if(view.tires)revealPlot();
    if(!view.tires||view.loading)return;
    try{
      view.loading=true;
      if(!view.reactions){
        set($("load-state"),"Loading wheel forces…");
        const mount=await window.loadReachWheels();
        view.reactions=mount(hud,historySet.runs);
        set($("load-state"),"");
        if(view.tires)revealPlot();
        bench.invalidate();
      }
      if(view.tires&&view.second)view.reactions(view.row,view.second.values[view.row.seq-1]);
    }catch{
      set($("load-state"),"Wheel loads unavailable · reopen to retry");
    }finally{view.loading=false;}
  };
  $("angle").onclick=()=>{
    view.angle=(view.angle+1)%3;
    set($("angle"),["Side view","Front ¾","Rear ¾"][view.angle]);
  };
  function enter(tab="balance",metric=null){
    if(!panel.hidden||button.hidden)return;
    view.stock=getStock();job=getJob();
    resume=!!job && !["delivered","check"].includes(job.phase) && pause.textContent!=="Resume";
    if(resume)pause.click();
    job=getJob();
    bench??=reachBench(scene,hud);
    bench.invalidate();
    settings[0].hidden=!job;
    setting=job?"now":"pick";ballast.checked=true;force.value=0;
    measure.value=tab==="compare"&&Object.hasOwn(names,metric)?metric:"gap";
    view.angle=0;set($("angle"),"Side view");
    set($("exit"),resume?"Resume factory":"Return to relay");
    set($("home"),resume?"← Resume":"← Relay");
    dialog.classList.add("hasBench");
    panel.hidden=hud.hidden=false;
    placeTable();
    panel.querySelectorAll("details").forEach(el=>el.open=false);
    changeMode(tab!=="balance",tab==="qnx"?"native-high":tab==="compare"?"compare":"direct-high");
    const flat=document.getElementById("world").hidden;
    hud.classList.toggle("noPose",flat);
    $("angle").hidden=flat;
    $("loading").hidden=!flat;
    if(flat)set($("loading"),"3D inspection requires WebGL");
    $("home").focus({preventScroll:true});
  }
  function exit(){
    if(panel.hidden)return;
    clearTurn();
    dialog.classList.remove("hasBench");
    panel.hidden=hud.hidden=true;
    if(resume && pause.textContent==="Resume" && getJob()?.ticket===job?.ticket)pause.click();
    resume=false;refresh();button.focus({preventScroll:true});
  }
  button.onclick=()=>enter();
  $("home").onclick=$("exit").onclick=exit;
  let initial=true;
  function linked(id){
    if(!initial)return;
    initial=false;
    const p=new URLSearchParams(location.search),tab=p.get("view");
    detail=id===p.get("relay")&&tab==="compare"&&p.get("detail")==="tires";
    if(id&&id===getStock().id&&id===p.get("relay")&&!getJob()&&["balance","brake","qnx","compare"].includes(tab))enter(tab,p.get("metric"));
  }
  return {sync,exit,linked,tick,get open(){return !panel.hidden;},
    camera(w,h){if(mode==="record")tick();return bench.camera(w,h,view);},
    render(renderer){bench.render(renderer);}};
};
