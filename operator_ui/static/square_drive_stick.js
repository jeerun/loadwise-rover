/* Signed analog input only. The pilot owns wheel angle, acceleration, braking and collisions. */
function createSquareDriveStick({dialog,onChange}) {
  const consolePanel=dialog.querySelector(".pilot-console");
  const buttons=dialog.querySelector(".pilot-touch");
  const module=document.createElement("div");
  module.className="pilot-stick-module";
  module.innerHTML='<div id="pilotStick" class="pilot-stick-pad" tabindex="0" role="group" aria-label="Driving joystick" aria-describedby="pilotStickHelp"><span class="stick-track" aria-hidden="true"></span><span class="stick-mark stick-fwd" aria-hidden="true">FWD</span><span class="stick-mark stick-rev" aria-hidden="true">REV</span><span class="stick-side stick-left" aria-hidden="true"></span><span class="stick-side stick-right" aria-hidden="true"></span><span data-stick-knob aria-hidden="true"><i></i></span></div><span class="stick-caption" aria-hidden="true">Drag to drive</span><span id="pilotStickHelp" class="stick-reader">Drag up to drive, down to reverse, and sideways to steer. Drag farther for more input. Release to return to neutral. Arrow keys and alternate buttons also work.</span>';
  consolePanel.prepend(module);
  const pad=module.querySelector("#pilotStick"),knob=pad.querySelector("[data-stick-knob]");
  const toggle=document.createElement("button");
  toggle.type="button";toggle.id="pilotStickButtons";toggle.textContent="Buttons";
  toggle.setAttribute("aria-label","Alternate driving buttons");toggle.setAttribute("aria-expanded","false");
  const alternates=[...buttons.querySelectorAll("[data-drive]:not([data-drive=brake])")];
  for(const b of alternates){b.id||="pilotDrive"+b.dataset.drive;b.hidden=true;}
  toggle.setAttribute("aria-controls",alternates.map(b=>b.id).join(" "));
  buttons.append(toggle);
  dialog.dataset.stickPresent="true";dialog.dataset.stickButtons="false";
  const css=document.createElement("style");
  css.textContent=`
    #pilot[data-stick-present] .pilot-console{--stick-size:110px;display:grid;grid-template-columns:var(--stick-size) minmax(0,1fr);
      grid-template-areas:"stick instruments" "stick hint" "stick touch" "stick keys";width:min(438px,calc(100% - 32px));box-sizing:border-box;
      align-items:center;gap:4px 15px;padding:11px 14px 10px 11px;border:1px solid #72837e80;border-left:3px solid #db9659;
      border-radius:6px;background:linear-gradient(118deg,#1d2a2bf5,#142023f7 75%);box-shadow:0 5px 21px #0910124a}
    #pilot .pilot-stick-module{grid-area:stick;display:grid;justify-items:center;gap:3px}
    #pilot .pilot-stick-pad{--knob:40px;--dx:0px;--dy:0px;width:var(--stick-size);height:var(--stick-size);position:relative;box-sizing:border-box;
      touch-action:none;user-select:none;-webkit-user-select:none;-webkit-tap-highlight-color:transparent;cursor:grab;border-radius:50%;
      border:1px solid #89918a;background:radial-gradient(circle at 48% 45%,#33403d 0%,#1d2929 53%,#131d1e 62%,#131c1d 67%,#485451 69%,#2b3635 72%,#1b2526 75%);
      box-shadow:inset 0 1px 1px #c2c5ac60,0 2px 4px #02080799;isolation:isolate}
    #pilot .pilot-stick-pad:focus-visible{outline:3px solid #ffd294;outline-offset:2px}
    #pilot .pilot-stick-pad[data-active=true]{cursor:grabbing;border-color:#e0aa73}
    #pilot .stick-track{position:absolute;inset:13%;border:1px solid #81918b45;border-radius:50%;
      background:linear-gradient(90deg,transparent calc(50% - .5px),#8c9a8d3b 50%,transparent calc(50% + 1px)),linear-gradient(0deg,transparent calc(50% - .5px),#8c9a8d3b 50%,transparent calc(50% + 1px))}
    #pilot .stick-mark{position:absolute;left:50%;transform:translateX(-50%);line-height:1;font:700 8px/1 ui-monospace,monospace;letter-spacing:.12em;color:#d4ded3}
    #pilot .stick-fwd{top:8%;color:#ffbd7c}#pilot .stick-rev{bottom:8%}
    #pilot .stick-side{position:absolute;top:calc(50% - 2px);width:4px;height:4px;border-top:1px solid #c1cabe;border-right:1px solid #c1cabe}
    #pilot .stick-left{left:9%;transform:rotate(-135deg)}#pilot .stick-right{right:9%;transform:rotate(45deg)}
    #pilot [data-stick-knob]{position:absolute;left:50%;top:50%;width:var(--knob);height:var(--knob);box-sizing:border-box;pointer-events:none;
      transform:translate(calc(-50% + var(--dx)),calc(-50% + var(--dy)));border-radius:50%;border:1px solid #172023;
      background:linear-gradient(145deg,#939990 0%,#52605c 12%,#293735 27%,#192323 77%,#56605b 100%);
      box-shadow:0 3px 4px #040b0ad4,0 1px 1px #1a2523,inset 0 1px 1px #d8dec19c}
    #pilot .pilot-stick-pad[data-active=false] [data-stick-knob]{transition:transform 100ms ease-out}
    #pilot [data-stick-knob] i{position:absolute;inset:5px;border:1px solid #424a44;border-radius:50%;
      background:repeating-linear-gradient(145deg,#35413d 0px,#35413d 1px,#2f3835 1px,#2f3835 3px);box-shadow:inset 0 1px 2px #101714}
    #pilot [data-stick-knob] i:after{content:"";position:absolute;left:32%;right:32%;top:calc(50% - 1px);height:2px;background:#efa263;border-radius:1px}
    #pilot .stick-caption{font:600 10px/1.2 system-ui,sans-serif;color:#cad4cf}
    #pilot .stick-reader{position:absolute;clip-path:inset(50%);overflow:hidden;width:1px;height:1px;white-space:nowrap}
    #pilot[data-stick-present] .pilot-instruments{grid-area:instruments;gap:12px;align-items:center;justify-content:space-between;min-width:0}
    #pilot[data-stick-present] .pilot-instruments small{white-space:nowrap}
    #pilot[data-stick-present] #pilotHint{grid-area:hint;min-height:2.6em;align-content:center;margin:0;color:#dce4de;font:500 12px/1.3 system-ui,sans-serif}
    #pilot[data-stick-present] .pilot-touch{grid-area:touch;display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin:0}
    #pilot[data-stick-present] .pilot-touch button,#pilot[data-stick-present] #resetPilot{box-sizing:border-box;min-height:44px;min-width:44px;padding:5px 11px}
    #pilot[data-stick-present] .pilot-touch [hidden]{display:none}
    #pilot[data-stick-present] .pilot-touch [data-drive=brake]{order:-2;border:1px solid #e2b48a;background:#deb187;color:#1f2420;font-weight:750}
    #pilot[data-stick-present] .pilot-touch [data-drive=brake][aria-pressed=true]{background:#fff1d3}
    #pilot[data-stick-present] #pilotStickButtons{order:-1;color:#d8e1dc;background:transparent;border-color:#60716c}
    #pilot[data-stick-present] #pilotStickButtons[aria-expanded=true]{border-color:#e2b48a;color:#ffe6ca}
    #pilot[data-stick-present] .pilot-keys{grid-area:keys;font-size:9px;line-height:1.3}
    @media(max-width:600px){#pilot[data-stick-present] .pilot-console{--stick-size:116px;width:auto;left:max(8px,env(safe-area-inset-left));
      right:max(8px,env(safe-area-inset-right));gap:4px 12px;grid-template-areas:"stick instruments" "stick hint" "stick touch";padding:8px 10px 7px 8px}
      #pilot .pilot-stick-pad{--knob:42px}#pilot[data-stick-present] .pilot-instruments{gap:5px}
      #pilot[data-stick-present] .pilot-instruments b{font-size:15px}#pilot[data-stick-present] .pilot-instruments small{font-size:9px}
      #pilot[data-stick-present] #resetPilot{font-size:12px;padding:5px 7px}
      #pilot[data-stick-present] .pilot-touch button{flex:none;min-width:44px;font-size:13px;padding:5px 8px}
      #pilot[data-stick-present] .pilot-head{left:8px;right:8px}#pilot[data-stick-present] .pilot-head div{padding:6px 9px}
      #pilot[data-stick-present] .pilot-head h2{font-size:22px}#pilot[data-stick-present] #leavePilot{min-height:44px;white-space:nowrap}
      #pilot[data-stick-present] .pilot-order{left:8px;right:8px;top:103px;gap:4px;align-items:center}
      #pilot[data-stick-present] .pilot-order label{white-space:nowrap;padding-left:7px;gap:3px;font-size:11px}
      #pilot[data-stick-present] .pilot-order button,#pilot[data-stick-present] .pilot-order select{font-size:12px;min-height:44px;white-space:nowrap;padding:5px}
      #pilot[data-stick-present] .pilot-keys{display:none}}
    @media(max-width:359px){#pilot[data-stick-present] .pilot-console{--stick-size:100px;gap:4px 8px;padding-right:7px}
      #pilot[data-stick-present] .pilot-instruments b{font-size:13px}#pilot[data-stick-present] #pilotHint{font-size:11px}
      #pilot[data-stick-present] .pilot-head small{display:none}#pilot[data-stick-present] .pilot-order{top:80px}}
    @media(orientation:landscape) and (max-height:470px) and (min-width:480px){
      #pilot[data-stick-present] .pilot-head{top:6px;left:8px;right:8px}
      #pilot[data-stick-present] .pilot-head div{max-width:145px;padding:5px 8px}
      #pilot[data-stick-present] .pilot-head h2{font-size:18px;white-space:nowrap}
      #pilot[data-stick-present] .pilot-head small{display:none}#pilot[data-stick-present] #leavePilot{font-size:12px;min-height:44px;padding:5px 8px;white-space:nowrap}
      #pilot[data-stick-present] .pilot-order{left:147px;right:98px;top:6px;gap:4px;justify-content:center}
      #pilot[data-stick-present] .pilot-order label{font-size:11px;white-space:nowrap;padding-left:5px;gap:3px}
      #pilot[data-stick-present] .pilot-order button,#pilot[data-stick-present] .pilot-order select{padding:5px;font-size:12px;min-height:44px;white-space:nowrap}
      #pilot[data-stick-present] .pilot-console{--stick-size:92px;left:max(8px,env(safe-area-inset-left));right:max(8px,env(safe-area-inset-right));bottom:max(6px,env(safe-area-inset-bottom));
        width:auto;max-width:none;gap:0;grid-template-columns:104px minmax(8px,1fr) minmax(180px,25vw);
        grid-template-areas:"stick . instruments" "stick . hint" "stick . touch";padding:0;border:0;box-shadow:none;background:transparent;pointer-events:none}
      #pilot[data-stick-present] .pilot-stick-module{padding:4px 5px 5px;border:1px solid #71827b80;border-radius:6px;background:#182323e8;align-self:end;pointer-events:auto}
      #pilot[data-stick-present] .pilot-instruments,#pilot[data-stick-present] #pilotHint,#pilot[data-stick-present] .pilot-touch{background:#182323eb;padding:3px 7px;pointer-events:auto}
      #pilot[data-stick-present] .pilot-instruments{border-radius:5px 5px 0 0;gap:4px}
      #pilot[data-stick-present] .pilot-instruments small{font-size:9px}#pilot[data-stick-present] .pilot-instruments b{font-size:14px}
      #pilot[data-stick-present] #pilotHint{font-size:10px;line-height:1.2;min-height:2.4em;box-sizing:content-box}
      #pilot[data-stick-present] .pilot-touch{border-radius:0 0 5px 5px;gap:4px}
      #pilot[data-stick-present] .pilot-touch button,#pilot[data-stick-present] #resetPilot{font-size:12px;padding:5px 7px}
      #pilot .pilot-stick-pad{--knob:35px}#pilot[data-stick-present] .pilot-keys{display:none}}
    @media(prefers-reduced-motion:reduce){#pilot .pilot-stick-pad[data-active=false] [data-stick-knob]{transition:none}}
  `;
  document.head.append(css);

  const touches=new Set(),deadzone=.10;
  let pointer=null,blocked=false,x=0,y=0,travel=0,cx=0,cy=0;
  function measure() {
    const area=pad.getBoundingClientRect(),cap=knob.getBoundingClientRect();
    cx=area.left+area.width/2;cy=area.top+area.height/2;
    travel=Math.max(1,(Math.min(area.width,area.height)-cap.width)/2-5);
    pad.dataset.travelPx=String(travel);
  }
  function set(xValue,yValue,dx,dy) {
    pad.style.setProperty("--dx",dx.toFixed(2)+"px");pad.style.setProperty("--dy",dy.toFixed(2)+"px");
    pad.dataset.x=xValue.toFixed(4);pad.dataset.y=yValue.toFixed(4);
    if(xValue===x&&yValue===y)return;
    x=xValue;y=yValue;onChange({x,y});
  }
  function neutral() {
    const previous=pointer;pointer=null;pad.dataset.active="false";
    if(previous!==null&&pad.hasPointerCapture(previous))pad.releasePointerCapture(previous);
    set(0,0,0,0);
  }
  function reset(){blocked=false;touches.clear();neutral();}
  function steer(e) {
    if(e.pointerId!==pointer)return;
    const a=(e.clientX-cx)/travel,b=(cy-e.clientY)/travel,length=Math.hypot(a,b);
    const unit=Math.min(1,length),ratio=Math.max(0,(unit-deadzone)/(1-deadzone));
    const magnitude=.66*ratio+.34*ratio*ratio;
    const nx=length?a/length:0,ny=length?b/length:0;
    set(nx*magnitude,ny*magnitude,nx*unit*travel,-ny*unit*travel);
  }
  dialog.addEventListener("pointerdown",e=>{
    if(e.pointerType!=="touch")return;
    touches.add(e.pointerId);
    if(touches.size>1){blocked=true;neutral();}
  },true);
  function lift(e) {
    if(e.pointerId===pointer)neutral();
    touches.delete(e.pointerId);if(!touches.size)blocked=false;
  }
  document.addEventListener("pointerup",lift,true);
  document.addEventListener("pointercancel",lift,true);
  pad.addEventListener("pointerdown",e=>{
    if(blocked||pointer!==null||e.button!==0||!e.isPrimary)return;
    e.preventDefault();measure();
    pad.setPointerCapture(e.pointerId);pointer=e.pointerId;pad.dataset.active="true";steer(e);
  });
  pad.addEventListener("pointermove",steer);
  pad.addEventListener("lostpointercapture",e=>{if(e.pointerId===pointer)neutral();});
  pad.addEventListener("contextmenu",e=>e.preventDefault());
  window.addEventListener("blur",reset);window.addEventListener("pagehide",reset);
  window.addEventListener("orientationchange",reset);
  document.addEventListener("visibilitychange",()=>{if(document.hidden)reset();});
  dialog.addEventListener("close",reset);
  toggle.addEventListener("click",()=>{
    const expanded=toggle.getAttribute("aria-expanded")!=="true";
    reset();toggle.setAttribute("aria-expanded",String(expanded));dialog.dataset.stickButtons=String(expanded);
    for(const b of alternates)b.hidden=!expanded;
  });
  new ResizeObserver(measure).observe(pad);
  pad.dataset.deadzone=String(deadzone);reset();
  return {element:pad,reset,get x(){return x;},get y(){return y;}};
}
