/* Human-driven practice in the shipping aisle. The QNX evidence owns its own poses. */
function installSquarePilot({T,world,gl,canvas,site,shipping,dispatch,reg,renderMap,home}) {
  const startButton=document.getElementById("takeControl");
  if(!gl || !reg){
    startButton.disabled=true;
    startButton.title="3D driving needs WebGL. Use the 2D fleet map or watch the recorded drive.";
    const notice=document.createElement("section");
    notice.id="driveFallback";
    notice.setAttribute("aria-labelledby","driveFallbackTitle");
    notice.innerHTML=`<h2 id="driveFallbackTitle" tabindex="-1">Driving view unavailable</h2>
      <p>This browser could not start 3D graphics. You can dispatch vehicles on the 2D plan or watch the onboard cameras drive the same aisle.</p>
      <div><a href="#fleet">Open 2D fleet map</a><a href="../results/endurance-review/factory-square/driver-gallery/onboard-drive.mp4">Watch the recorded drive</a></div>`;
    const style=document.createElement("style");
    style.textContent=`#driveFallback{background:#172422;color:#f4f3ec;padding:clamp(1rem,3vw,1.75rem);border-left:3px solid #f7a56e}
      #driveFallback h2{margin:0;font:600 1.35rem/1.25 system-ui,sans-serif}#driveFallback p{margin:.5rem 0;max-width:65ch}
      #driveFallback div{display:flex;gap:.25rem 1.25rem;flex-wrap:wrap}#driveFallback a{display:inline-flex;align-items:center;min-height:44px;color:#ffc297;text-decoration:underline}
      #driveFallback [tabindex]:focus-visible,#driveFallback a:focus-visible{outline:2px solid #ffc297;outline-offset:2px}`;
    document.head.append(style);
    document.getElementById("drawing").prepend(notice);
    const show=()=>{
      const leaving=notice.contains(document.activeElement);
      notice.hidden=location.hash!=="#drive";
      if(!notice.hidden)notice.querySelector("h2").focus();
      else if(leaving&&location.hash==="#fleet"){
        const plan=document.getElementById("diagram");
        plan.tabIndex=-1;
        plan.focus({preventScroll:true});
      }
    };
    show();
    window.addEventListener("hashchange",show);
    return;
  }
  const dialog=document.createElement("dialog");
  dialog.id="pilot";dialog.tabIndex=-1;dialog.setAttribute("aria-labelledby","pilotTitle");
  dialog.innerHTML=`
    <div class="pilot-view"></div>
    <header class="pilot-head">
      <div class="pilot-title">
        <small>LoadWise Rover <span> / </span> Browser practice</small>
        <h2 id="pilotTitle">Shipping aisle</h2>
      </div>
      <div class="pilot-order">
        <label for="pilotDestination"><small>Destination</small>
          <select id="pilotDestination"><option value="shipping">Shipping F</option><option value="dispatch">Dispatch E</option></select>
        </label>
        <label for="pilotCamera"><small>Camera</small><select id="pilotCamera" aria-label="Driving camera"></select></label>
        <button type="button" id="pilotDispatch">Send carrier</button>
      </div>
      <button type="button" id="leavePilot">Factory map <span aria-hidden="true">↗</span></button>
    </header>
    <footer class="pilot-console" aria-label="Driving instruments">
      <div class="pilot-instruments">
        <div><small>Speed</small><b id="pilotSpeed"><span></span> <em>m/s</em></b></div>
        <div><small>To bay</small><b id="pilotDistance"><span></span> <em>m</em></b></div>
      </div>
      <div class="pilot-context">
        <output id="pilotMission" aria-live="polite"></output>
        <p id="pilotHint" role="status"></p>
        <output id="pilotShot" aria-live="off" aria-label="Current camera"></output>
      </div>
      <div class="pilot-touch" aria-label="Driving controls">
        <button type="button" data-drive="left" aria-label="Steer left">◀</button>
        <button type="button" data-drive="right" aria-label="Steer right">▶</button>
        <button type="button" data-drive="reverse">Reverse</button>
        <button type="button" data-drive="brake">Brake</button>
        <button type="button" data-drive="forward">Drive</button>
      </div>
      <button type="button" id="resetPilot">Restart</button>
      <small class="pilot-keys"><kbd>W</kbd><kbd>S</kbd> drive &nbsp; <kbd>A</kbd><kbd>D</kbd> steer &nbsp; <kbd>Space</kbd> brake</small>
    </footer>`;
  document.body.append(dialog);
  const $=id=>dialog.querySelector("#"+id),view=dialog.querySelector(".pilot-view"),parent=canvas.parentNode,next=canvas.nextSibling;
  const send=$("pilotDispatch"),status=$("pilotMission");
  const links=reg.binds.rover,names=shipping.runs[0].poses.link_order.rover;
  const camera=new T.PerspectiveCamera(44,1,.045,115);camera.up.set(0,0,1);
  const rig=new T.Group(),marker=new T.Group(),zAxis=new T.Vector3(0,0,1),yAxis=new T.Vector3(0,1,0);
  rig.name="Practice carrier";
  const base=links[names.indexOf("base")];world.updateMatrixWorld(true);
  const origin=base.getWorldPosition(new T.Vector3()),pose=base.getWorldQuaternion(new T.Quaternion());
  const front=new T.Vector3(1,0,0).applyQuaternion(pose);
  const undoHeading=new T.Quaternion().setFromAxisAngle(zAxis,-Math.atan2(front.y,front.x));origin.z=0;
  const wheels=links.map((obj,i)=>{
    const part=obj.clone(true);
    // Fleet mode hides its recorded link roots. The independently driven carrier owns its visibility.
    part.visible=true;
    part.position.copy(obj.getWorldPosition(new T.Vector3()).sub(origin).applyQuaternion(undoHeading));
    part.quaternion.copy(obj.getWorldQuaternion(new T.Quaternion()).premultiply(undoHeading));rig.add(part);
    return {part,name:names[i],rest:part.quaternion.clone()};
  });
  // A short-range contact wash keeps the four tyre patches legible in the browser's direct-light renderer.
  // It lies on the practice surface. Its dimensions come from the registered wheel centres and radius.
  const occlusionCanvas=document.createElement("canvas");occlusionCanvas.width=occlusionCanvas.height=128;
  const paint=occlusionCanvas.getContext("2d"),falloff=paint.createRadialGradient(64,64,2,64,64,64);
  for(const [stop,alpha] of [[0,.79],[.34,.68],[.62,.34],[.84,.095],[1,0]])falloff.addColorStop(stop,"rgba(25,27,24,"+alpha+")");
  paint.fillStyle=falloff;paint.fillRect(0,0,128,128);
  const wash=new T.CanvasTexture(occlusionCanvas);wash.colorSpace=T.SRGBColorSpace;
  const quad=new T.PlaneGeometry(1,1);
  function contact(px,py,w,h,opacity){
    const ink=new T.MeshBasicMaterial({map:wash,transparent:true,opacity,depthWrite:false,polygonOffset:true,polygonOffsetFactor:-1});
    const m=new T.Mesh(quad,ink);m.position.set(px,py,.016);m.scale.set(w,h,1);m.renderOrder=1;rig.add(m);
  }
  contact(0,0,shipping.pilotVehicle.contact_half_length_m*3.1,site.vehicles.carrier.width_m*1.32,.67);
  for(const {part,name} of wheels.filter(w=>w.name.startsWith("wheel_"))){
    const radius=shipping.pilotVehicle.wheel_radius_m;contact(part.position.x,part.position.y,radius*2.9,radius*1.7,.86);
  }
  const corners=new T.BufferGeometry().setFromPoints([[-.64,-.43],[.64,-.43],[.64,.43],[-.64,.43]].map(([x,y])=>new T.Vector3(x,y,.023)));
  marker.add(new T.LineLoop(corners,new T.LineBasicMaterial({color:0xffbb54})));
  const mark=new T.Mesh(new T.RingGeometry(.19,.23,48),new T.MeshBasicMaterial({color:0xffae42,side:T.DoubleSide}));
  mark.position.z=.024;marker.add(mark);rig.visible=marker.visible=false;world.add(rig,marker);
  const door=shipping.site.door,centerY=door.center_xy_m[1],aisle=shipping.site.aisle_bounds_xy_m;
  const lane=[door.start_x_m-1.6,door.exit_x_m+1.6,aisle[2],aisle[3]];
  const obstacles=shipping.pilotSolids.filter(([,c,s])=>c[2]-s[2]/2<.8&&c[2]+s[2]/2>.06);
  const keys=new Set(),touch=new Map(),bindings={KeyW:"forward",ArrowUp:"forward",KeyS:"reverse",ArrowDown:"reverse",KeyA:"left",ArrowLeft:"left",KeyD:"right",ArrowRight:"right",Space:"brake"};
  let driveAxis=0,turnAxis=0;
  const stick=createSquareDriveStick({dialog,onChange:({x,y})=>{driveAxis=y;turnAxis=-x;if(x||y)manualInput();}});
  const model=shipping.pilotVehicle,wb=2*model.contact_half_length_m,halfL=model.contact_half_length_m+model.wheel_radius_m,halfW=site.vehicles.carrier.width_m/2;
  const sun=world.children.find(o=>o.isDirectionalLight&&o.castShadow);
  const framing=sun?{position:sun.position.clone(),target:sun.target.position.clone(),camera:sun.shadow.camera.clone(),bias:sun.shadow.normalBias}:null;
  const aim=new T.Vector3(),eye=new T.Vector3();
  const hasCameras=!!shipping.drivePhotography,shot=$("pilotShot");
  const follow=createSquareDriveFollow(T,camera,door),viewer=$("pilotCamera");
  const onboard=createSquareDriveOnboard(T,camera,wheels[names.indexOf("base")].part);
  const optics=createSquareOnboardOptics(T,world,gl,rig,marker,reg.south,links);
  const practiceRoof=createSquarePracticeRoof(T,reg.aisleFinish?.ceiling,site.bounds_xy_m[0]+.12);
  viewer.setAttribute("aria-label","Driving camera");
  viewer.add(new Option("Follow rover","follow"));
  viewer.add(new Option("Onboard front","onboard-front"));
  viewer.add(new Option("Onboard rear","onboard-rear"));
  if(hasCameras)viewer.add(new Option("Floor cameras","floor"));
  viewer.add(new Option("Overhead","overhead"));
  viewer.add(new Option("Front detail","front"));
  const requestedCamera=new URLSearchParams(location.search).get("camera");
  if(Array.from(viewer.options).some(option=>option.value===requestedCamera))viewer.value=requestedCamera;
  // Install after the archived joystick stylesheet. Only this interactive driver uses this instrument panel.
  const panelStyle=document.createElement("style");
  panelStyle.textContent=`
    #pilot{
      --dash:#181a1b;--line:#454747;--muted:#b9bdbb;--signal:#ffb078;--text:#f6f5f0;
      --edge:clamp(14px,2.4vw,38px);--display:"Barlow Condensed","Arial Narrow","Segoe UI",sans-serif;
      position:fixed;inset:0;margin:0;padding:0;border:0;border-radius:0;max-width:none;max-height:none;
      width:100%;height:100dvh;overflow:hidden;background:#828e90;color:var(--text);color-scheme:dark;
      font:500 14px/1.35 "Segoe UI",system-ui,sans-serif
    }
    #pilot::backdrop{background:#181a1b}
    html:has(#pilot[open]),body:has(#pilot[open]){overflow:hidden}
    #pilot .pilot-view,#pilot #world{position:absolute;inset:0;display:block;width:100%;height:100%}
    #pilot .pilot-head,#pilot .pilot-console{z-index:1;box-sizing:border-box}
    #pilot button,#pilot select{
      font:600 14px/1.2 "Segoe UI",system-ui,sans-serif;letter-spacing:0;color:var(--text);
      min-height:44px;padding:0 14px;background:#282a2b;border:1px solid #585a59;border-radius:5px;cursor:pointer
    }
    #pilot :is(button,select,.pilot-stick-pad):focus-visible{outline:3px solid #ffd6a8;outline-offset:2px}
    #pilot button:disabled{background:#343636;color:#b9bab5;border-color:#565957;cursor:default}
    #pilot button:active:enabled,#pilot [data-drive][aria-pressed=true]{background:#eee4ce;color:#202224}
    #pilot small{font:600 10px/1.18 "Segoe UI",system-ui,sans-serif;letter-spacing:.095em;text-transform:uppercase;color:var(--muted)}
    #pilot[data-stick-present] .pilot-head{
      position:absolute;inset:0 0 auto;display:grid;grid-template-columns:minmax(0,1fr) auto auto;
      align-items:center;gap:clamp(16px,2.6vw,46px);width:100%;height:auto;min-height:0;
      padding:max(11px,env(safe-area-inset-top)) max(var(--edge),env(safe-area-inset-right)) 12px max(var(--edge),env(safe-area-inset-left));
      border:0;border-bottom:1px solid #454746;background:var(--dash)
    }
    #pilot[data-stick-present] .pilot-head div{max-width:none;margin:0;padding:0;background:none;border:0}
    #pilot .pilot-title small{display:block;color:#d8d9d3;font-size:10px;letter-spacing:.085em}
    #pilot .pilot-title small span{color:var(--signal);padding:0 5px}
    #pilot[data-stick-present] .pilot-head h2{
      margin:2px 0 0;color:var(--text);font:600 clamp(26px,2.15vw,36px)/.98 var(--display);letter-spacing:.006em;white-space:nowrap
    }
    #pilot[data-stick-present] .pilot-order{position:static;display:flex;align-items:stretch;justify-content:start;gap:8px}
    #pilot[data-stick-present] .pilot-order label{
      position:relative;display:block;min-width:0;border-radius:5px;padding:0;background:#252728
    }
    #pilot[data-stick-present] .pilot-order label small{
      display:block;position:absolute;top:6px;left:12px;font-size:9px;color:#c5c8c3;pointer-events:none
    }
    #pilot[data-stick-present] .pilot-order label::after{
      content:"";position:absolute;right:13px;top:calc(50% - 4px);width:6px;height:6px;
      border:solid #d1d3ce;border-width:0 1.5px 1.5px 0;transform:rotate(45deg);pointer-events:none
    }
    #pilot[data-stick-present] .pilot-order select{
      width:100%;height:46px;min-height:44px;padding:14px 30px 2px 11px;appearance:none;color:var(--text);
      font-size:14px;background:transparent;border:1px solid #515554
    }
    #pilot .pilot-order option{background:#252728;color:#fff}
    #pilot[data-stick-present] .pilot-order #pilotDispatch{
      align-self:stretch;min-width:112px;min-height:44px;padding:0 15px;background:var(--signal);
      border-color:var(--signal);color:#24190f;font-weight:700
    }
    #pilot[data-stick-present] .pilot-order #pilotDispatch:disabled{color:#bfc1bc;background:#373a39;border-color:#565957}
    #pilot[data-stick-present] #leavePilot{background:transparent;border-color:transparent;min-height:44px;padding:0 4px}
    #pilot #leavePilot span{margin-left:5px;color:var(--signal)}
    #pilot[data-stick-present] .pilot-console{
      --stick-size:88px;position:absolute;inset:auto 0 0;display:grid;width:auto;max-width:none;height:auto;min-height:0;
      grid-template-columns:auto auto minmax(140px,1fr) auto auto;grid-template-rows:auto auto;
      grid-template-areas:"stick instruments context touch reset" "stick instruments context keys keys";
      justify-content:stretch;align-items:center;column-gap:clamp(16px,2vw,36px);row-gap:4px;
      padding:10px max(var(--edge),env(safe-area-inset-right)) max(9px,env(safe-area-inset-bottom)) max(var(--edge),env(safe-area-inset-left));
      border:0;border-top:1px solid #50524f;border-radius:0;background:var(--dash);box-shadow:none;pointer-events:auto
    }
    #pilot[data-stick-present] .pilot-stick-module{align-self:center;display:grid;place-items:center;gap:0;padding:0;background:none;border:0}
    #pilot .pilot-stick-pad{
      --knob:33px;border:1px solid #62645f;
      background:radial-gradient(circle,#2b2d2b 0%,#252725 55%,#393c39 56%,#202221 59%,#1d1f1e 69%,#575b56 71%,#252725 73%);
      box-shadow:inset 0 1px 2px #aaa99d3b,0 2px 4px #08090973
    }
    #pilot .stick-track{border-color:#78796f52}
    #pilot .stick-mark{font:700 8px/1 "Segoe UI",sans-serif;color:#d4d7cf}
    #pilot .stick-fwd,#pilot .pilot-stick-pad[data-active=true] .stick-mark{color:var(--signal)}
    #pilot .stick-caption{display:none}
    #pilot .pilot-stick-pad[data-active=true]{border-color:var(--signal)}
    #pilot .pilot-stick-pad [data-stick-knob]{background:linear-gradient(145deg,#8b8d83,#484b47 14%,#272925 47%,#464943)}
    #pilot .pilot-stick-pad [data-stick-knob] i{background:repeating-linear-gradient(145deg,#393c37 0 1px,#30322e 1px 3px)}
    #pilot[data-stick-present] .pilot-instruments{
      display:flex;align-self:center;align-items:start;justify-content:start;gap:clamp(16px,2vw,34px);
      padding:0 clamp(16px,2.4vw,38px) 0 0;border:0;border-right:1px solid var(--line);border-radius:0;background:none
    }
    #pilot[data-stick-present] .pilot-instruments small{display:block;margin:0 0 3px;font-size:10px;color:var(--muted)}
    #pilot[data-stick-present] .pilot-instruments b{
      display:block;font:600 clamp(29px,2.8vw,46px)/1 var(--display);font-variant-numeric:tabular-nums;
      letter-spacing:0;white-space:nowrap;color:var(--text)
    }
    #pilot .pilot-instruments em{font:500 12px/1 "Segoe UI",sans-serif;color:#c3c6c1}
    #pilot .pilot-context{grid-area:context;min-width:0}
    #pilot #pilotMission{display:block;color:#f7f7f2;font:650 15px/1.25 "Segoe UI",sans-serif;letter-spacing:-.01em}
    #pilot #pilotMission::before{content:"";display:inline-block;width:7px;height:7px;margin-right:8px;border-radius:50%;background:var(--signal);vertical-align:.1em}
    #pilot[data-mission=auto] #pilotMission::before,#pilot[data-mission=docked] #pilotMission::before{background:#a5c7aa}
    #pilot[data-stick-present] #pilotHint{
      min-height:0;margin:4px 0 0;padding:0;color:#d5d6d1;background:none;font:400 13px/1.32 "Segoe UI",sans-serif
    }
    #pilot #pilotShot{display:block;margin:4px 0 0;font:500 11px/1.2 "Segoe UI",sans-serif;color:#bec2bf}
    #pilot[data-camera=follow]:not([data-reversing=true]) #pilotShot,
    #pilot:is([data-camera=front],[data-camera=overhead],[data-camera^=onboard-]) #pilotShot{display:none}
    #pilot[data-stick-present] .pilot-touch{justify-content:end;align-self:end;gap:6px;margin:0;padding:0;background:none}
    #pilot[data-stick-present] .pilot-touch button,#pilot[data-stick-present] #resetPilot{
      flex:0 0 auto;min-width:44px;min-height:44px;padding:0 13px;border-radius:5px;font-size:13px
    }
    #pilot[data-stick-present] .pilot-touch [data-drive=brake]{
      background:#e9e6dc;border:1px solid #e9e6dc;color:#252725;font-weight:700
    }
    #pilot[data-stick-present] .pilot-touch [data-drive=brake][aria-pressed=true]{background:var(--signal);border-color:var(--signal)}
    #pilot[data-stick-present] #pilotStickButtons,#pilot[data-stick-present] #resetPilot{
      color:#e5e6df;background:transparent;border-color:#585a59
    }
    #pilot[data-stick-present] #resetPilot{grid-area:reset;align-self:end;justify-self:end}
    #pilot[data-stick-present] #pilotStickButtons[aria-expanded=true]{color:var(--signal);border-color:var(--signal)}
    #pilot[data-stick-present] .pilot-keys{
      display:block;align-self:start;text-align:right;letter-spacing:0;text-transform:none;color:#bfc3bd;font-size:11px;font-weight:400
    }
    #pilot .pilot-keys kbd{font:600 10px/1 "Segoe UI",sans-serif;color:#eeeee8}
    #pilot .pilot-keys kbd+kbd{margin-left:3px}
    @media(hover:hover){
      #pilot button:hover:enabled,#pilot .pilot-order select:hover{border-color:#c6c6b9}
      #pilot[data-stick-present] #leavePilot:hover{color:var(--signal)}
      #pilot[data-stick-present] .pilot-order #pilotDispatch:hover:enabled{background:#ffc095}
    }
    @media(max-width:820px){
      #pilot[data-stick-present] .pilot-console{--stick-size:76px;column-gap:12px}
      #pilot[data-stick-present] .pilot-instruments{gap:12px;padding-right:12px}
      #pilot[data-stick-present] .pilot-keys{display:none}
      #pilot[data-stick-present] .pilot-console{grid-template-rows:auto;grid-template-areas:"stick instruments context touch reset"}
      #pilot[data-stick-present] .pilot-touch,#pilot[data-stick-present] #resetPilot{align-self:center}
    }
    @media(max-width:650px){
      #pilot{--edge:12px}
      #pilot[data-stick-present] .pilot-head{grid-template-columns:1fr auto;row-gap:9px;padding-top:max(9px,env(safe-area-inset-top));padding-bottom:9px}
      #pilot[data-stick-present] .pilot-title small{display:block;font-size:9px}
      #pilot[data-stick-present] .pilot-head h2{font-size:27px}
      #pilot[data-stick-present] #leavePilot{grid-column:2;grid-row:1;min-height:44px;font-size:13px}
      #pilot[data-stick-present] .pilot-order{grid-row:2;grid-column:1/-1;display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.12fr) minmax(86px,.95fr);gap:5px}
      #pilot[data-stick-present] .pilot-order label small{top:5px;left:8px;font-size:9px}
      #pilot[data-stick-present] .pilot-order label::after{right:9px;width:5px;height:5px}
      #pilot[data-stick-present] .pilot-order select{font-size:13px;height:44px;padding:13px 19px 1px 7px}
      #pilot[data-stick-present] .pilot-order #pilotDispatch{min-width:0;padding:0 6px;font-size:13px}
      #pilot[data-stick-present] .pilot-console{
        --stick-size:88px;grid-template-columns:auto minmax(0,1fr) auto;grid-template-rows:auto auto auto;row-gap:0;column-gap:12px;
        grid-template-areas:"context context context" "stick instruments reset" "stick touch touch";
        padding-top:7px;padding-bottom:max(7px,env(safe-area-inset-bottom))
      }
      #pilot .pilot-context{margin:0 0 5px;padding:0 0 6px;border-bottom:1px solid var(--line)}
      #pilot #pilotMission{display:inline;font-size:13px}
      #pilot[data-stick-present] #pilotHint,#pilot #pilotShot{display:inline;margin:0 0 0 5px;font-size:12px;line-height:1.25}
      #pilot[data-stick-present] .pilot-instruments{border:0;padding:0;gap:16px;align-self:center}
      #pilot[data-stick-present] .pilot-instruments small{margin-bottom:1px;font-size:9px}
      #pilot[data-stick-present] .pilot-instruments b{font-size:29px}
      #pilot[data-stick-present] .pilot-touch{align-self:center;justify-content:start;gap:5px}
      #pilot[data-stick-present] #resetPilot{padding:0 6px;font-size:12px;border-color:transparent}
      #pilot[data-stick-present] .pilot-touch button{font-size:13px;padding:0 9px}
    }
    @media(max-width:355px){
      #pilot{--edge:8px}
      #pilot[data-stick-present] .pilot-title small{font-size:8px;letter-spacing:.04em}
      #pilot[data-stick-present] .pilot-console{--stick-size:75px;column-gap:8px}
      #pilot[data-stick-present] .pilot-instruments{gap:8px}
      #pilot[data-stick-present] .pilot-instruments b{font-size:25px}
      #pilot[data-stick-present] .pilot-order select,#pilot[data-stick-present] .pilot-order #pilotDispatch{font-size:12px}
    }
    @media(orientation:landscape) and (max-height:470px) and (min-width:480px){
      #pilot{--edge:10px}
      #pilot[data-stick-present] .pilot-head{grid-template-columns:1fr auto auto;gap:8px;padding-block:3px}
      #pilot[data-stick-present] .pilot-head .pilot-title small{display:none}
      #pilot[data-stick-present] .pilot-head h2{font-size:22px}
      #pilot[data-stick-present] .pilot-order{display:flex;grid-area:auto;gap:4px}
      #pilot[data-stick-present] .pilot-order select{height:44px;font-size:12px;padding-right:20px}
      #pilot[data-stick-present] .pilot-order #pilotDispatch{min-width:0;padding:0 6px;font-size:12px}
      #pilot[data-stick-present] #leavePilot{grid-area:auto;font-size:12px}
      #pilot[data-stick-present] .pilot-console{
        --stick-size:58px;grid-template-columns:auto auto minmax(90px,1fr) auto auto;grid-template-rows:auto;
        grid-template-areas:"stick instruments context touch reset";gap:8px;padding-block:4px
      }
      #pilot .pilot-stick-pad{--knob:23px}
      #pilot .stick-mark{font-size:6px}
      #pilot[data-stick-present] .pilot-instruments{padding:0 8px 0 0;gap:8px;border:0}
      #pilot[data-stick-present] .pilot-instruments b{font-size:23px}
      #pilot .pilot-context{align-self:center;border:0;padding:0;margin:0}
      #pilot #pilotMission{display:block;font-size:12px}
      #pilot[data-stick-present] #pilotHint,#pilot #pilotShot{display:block;margin:2px 0 0;font-size:11px}
      #pilot[data-stick-present] .pilot-touch{justify-content:end;gap:2px}
      #pilot[data-stick-present] .pilot-touch button,#pilot[data-stick-present] #resetPilot{min-width:44px;padding:0 5px;font-size:12px}
      #pilot[data-stick-buttons=true] .pilot-console{grid-template-columns:auto auto minmax(0,1fr) minmax(120px,26vw) auto}
    }
    @media(forced-colors:active){
      #pilot .pilot-stick-pad,#pilot .stick-track,#pilot [data-stick-knob]{border:1px solid ButtonText}
      #pilot .pilot-order label::after{border-color:ButtonText}
    }
  `;
  document.head.append(panelStyle);
  let photo=null,x,y,yaw,speed,steer,spin,goal,arrived,blocked,raf=0,last=0,previous=[],oldRatio,canvasWasHidden,inertRoute=[],live=false;
  let mode="ready",route=null,routeIndex=0,requestNumber=0;
  function manualInput(){if(!arrived){if(mode==="requesting")requestNumber++;mode="manual";}}
  function destinationChanged(){
    requestNumber++;clearControls();route=null;routeIndex=0;blocked=false;
    goal=$("pilotDestination").value==="dispatch"?door.start_x_m:door.exit_x_m;
    arrived=Math.hypot(x-goal,y-centerY)<.08&&Math.abs(speed)<.05;
    mode=arrived?"docked":"ready";marker.position.set(goal,centerY,0);sync();
  }
  async function dispatchMission(){
    if(mode==="auto"||mode==="requesting"){requestNumber++;mode="paused";clearControls();sync();return;}
    const dest=$("pilotDestination").value,origin=dest==="shipping"?"dispatch":"shipping";
    const row=dispatch.cases.find(c=>c.case==="carrier-"+origin+"-"+dest+"-open");
    const ticket=++requestNumber;
    route=row;
    if(row&&window.squarePresenterRoute){
      clearControls();mode="requesting";sync();
      try{
        const reply=await window.squarePresenterRoute(row);if(ticket!==requestNumber)return;route=reply;
      }catch{if(ticket!==requestNumber)return;mode="held";route=null;sync();return;}
    }
    const points=route?.xy_m;
    if(route?.decision!=="ADMIT"||!Array.isArray(points)||points.length<2||
      points.some(p=>Math.abs(p[1]-centerY)>.01)||Math.abs(points.at(-1)[0]-goal)>.01){
      clearControls();mode="held";route=null;sync();return;
    }
    clearControls();blocked=false;routeIndex=1;
    const dir=Math.sign(goal-points[0][0]);
    while(routeIndex<points.length-1&&dir*(points[routeIndex][0]-x)<.18)routeIndex++;
    mode="auto";sync();
  }
  function reset(){
    optics.retryUnavailable();
    x=door.start_x_m;y=centerY;yaw=0;speed=steer=spin=0;arrived=blocked=false;
    $("pilotDestination").value="shipping";follow.reset();photo?.reset();destinationChanged();
  }
  function clearControls(){
    keys.clear();touch.clear();stick.reset();
    for(const b of dialog.querySelectorAll("[data-drive]"))b.setAttribute("aria-pressed","false");
  }
  function pressed(key){return [...keys].some(code=>bindings[code]===key)||[...touch.values()].includes(key);}
  function approach(v,target,max){return v+Math.max(-max,Math.min(max,target-v));}
  function fits(px,py,a){
    const c=Math.abs(Math.cos(a)),s=Math.abs(Math.sin(a)),rx=halfL*c+halfW*s,ry=halfL*s+halfW*c;
    if(px-rx<lane[0]||px+rx>lane[1]||py-ry<lane[2]||py+ry>lane[3])return false;
    return !obstacles.some(([,p,b])=>Math.abs(px-p[0])<rx+b[0]/2&&Math.abs(py-p[1])<ry+b[1]/2);
  }
  function step(dt){
    const forward=pressed("forward"),reverse=pressed("reverse"),left=pressed("left"),right=pressed("right");
    const dir=forward||reverse?Number(forward)-Number(reverse):driveAxis;
    const steering=left||right?Number(left)-Number(right):turnAxis;
    const steerMax=Math.min(.56,model.steer_limit_rad);
    let steeringRequest=steering*steerMax,speedRequest=dir*(dir>0?1.65:.85);
    if(mode==="auto"){
      const pts=route.xy_m,sign=Math.sign(goal-pts[0][0]);
      while(routeIndex<pts.length-1&&sign*(pts[routeIndex][0]-x)<.30)routeIndex++;
      const target=pts[routeIndex],dx=target[0]-x,dy=target[1]-y;
      const desiredYaw=Math.atan2(dy,dx),forward=Math.cos(desiredYaw-yaw)>=0?1:-1;
      const look=desiredYaw-yaw-(forward<0?Math.PI:0);
      steeringRequest=Math.max(-steerMax,Math.min(steerMax,forward*Math.atan2(2*wb*Math.sin(look),Math.max(.48,Math.min(1.4,Math.hypot(dx,dy))))));
      const remaining=Math.hypot(x-goal,y-centerY);
      speedRequest=forward*Math.min(forward>0?1.20:.80,Math.sqrt(2*.78*Math.max(0,remaining-.035)),1.1*remaining);
    }
    const stopping=pressed("brake")||arrived||["paused","ready","held","requesting"].includes(mode);
    steer=approach(steer,steeringRequest,Math.min(2,model.steer_rate_rad_s)*dt);
    speed=approach(speed,stopping?0:speedRequest,(stopping?2.8:speedRequest===0?.9:1.25)*dt);
    const turn=speed*Math.tan(steer)/wb*dt,mid=yaw+turn/2;
    const nx=x+speed*Math.cos(mid)*dt,ny=y+speed*Math.sin(mid)*dt;
    if(fits(nx,ny,yaw+turn)){if(Math.abs(speed)>.015)blocked=false;x=nx;y=ny;yaw+=turn;spin+=speed*dt/model.wheel_radius_m;}
    else{blocked=true;speed=0;if(mode==="auto")mode="paused";}
    if((mode==="auto"||mode==="manual")&&!arrived&&Math.hypot(x-goal,y-centerY)<(mode==="auto"?.09:.42)&&Math.abs(speed)<.05){
      arrived=true;mode="docked";speed=0;clearControls();
    }
  }
  const steerQ=new T.Quaternion(),spinQ=new T.Quaternion();
  function sync(dt=0){
    rig.position.set(x,y,0);rig.rotation.z=yaw;steerQ.setFromAxisAngle(zAxis,steer);spinQ.setFromAxisAngle(yAxis,spin);
    for(const {part,name,rest} of wheels){
      part.quaternion.copy(rest);if(name.startsWith("wheel"))part.quaternion.premultiply(spinQ);
      if(name.endsWith("_fl")||name.endsWith("_fr"))part.quaternion.premultiply(steerQ);
    }
    // At portrait aspect retain both rims and the top of the load between the operator controls.
    const portrait=Math.max(1,Math.min(1.75,.88/camera.aspect)),c=Math.cos(yaw),s=Math.sin(yaw);
    const lens=viewer.value,overhead=lens==="overhead",mounted=lens.startsWith("onboard-");
    if(reg.aisleFinish)reg.aisleFinish.ceiling.visible=!overhead;
    practiceRoof.visible=live&&!overhead&&lens!=="floor";
    const fov=lens==="follow"||lens==="floor"?52:44;
    if(!mounted){camera.up.set(0,0,1);if(camera.fov!==fov){camera.fov=fov;camera.updateProjectionMatrix();}}
    if(mounted){onboard.update(lens);}
    else if(lens==="follow"||lens==="floor"){follow.update(x,y,yaw,speed,dt);}
    else{
      if(overhead){eye.set(x-1.75*c,y-1.75*s,4.8*portrait);aim.set(x,y,.05);}
      else{
        eye.set(x+portrait*(1.34*c+.95*s),y+portrait*(1.34*s-.95*c),.82+.19*(portrait-1));
        aim.set(x,y,.40);
      }
      camera.position.copy(eye);camera.lookAt(aim);
    }
    if(sun){sun.target.position.set(x,y,.35);sun.position.copy(framing.position).sub(framing.target).add(sun.target.position);}
    const dist=Math.hypot(x-goal,y-centerY);
    $("pilotSpeed").firstElementChild.textContent=Math.abs(speed).toFixed(2);
    $("pilotDistance").firstElementChild.textContent=dist.toFixed(2);
    const hint=arrived?"Docked. Select the other bay for a return delivery.":blocked?"Aisle boundary. Use the joystick to move back into the lane.":
      mode==="requesting"?"Waiting for the QNX presenter.":mode==="auto"?(route.mode==="LIVE_QNX"?"Route granted by the local QNX guest.":"Following the recorded QNX route.")+" Steer to take over.":mode==="held"?"No admitted aisle route for this destination.":
      mode==="paused"?"Carrier paused. Send it again or take control.":mode==="ready"?"Choose a bay and send the carrier.":"Use the joystick or keys to drive. Brake at the marked bay.";
    if($("pilotHint").textContent!==hint)$("pilotHint").textContent=hint;
    const labels={ready:"Ready for dispatch",requesting:"Requesting route",auto:"Autonomous delivery",manual:"Manual control",paused:"Paused",docked:"Docked",held:"Route held"};
    if(status.textContent!==labels[mode])status.textContent=labels[mode];
    const action=mode==="auto"?"Pause delivery":mode==="requesting"?"Cancel request":"Send carrier";
    if(send.textContent!==action)send.textContent=action;
    send.disabled=arrived;
    Object.assign(dialog.dataset,{x:x.toFixed(3),y:y.toFixed(3),speed:speed.toFixed(3),steering:steer.toFixed(4),
      heading:yaw.toFixed(4),complete:String(arrived),blocked:String(blocked),mission:mode,route:route?.case||"",routeSeq:String(route?.seq||0),
      routeAuthority:route?(route.mode||"RECORDED_QNX"):"",routeRun:route?(route.run_id||dispatch.run_id):""});
  }
  function frame(now){
    if(!live)return;
    const dt=Math.min(.12,(now-last)/1000);last=now;
    for(let left=dt;left>1e-6;left-=1/60)step(Math.min(left,1/60));
    const w=view.clientWidth,h=view.clientHeight;if(w&&h){if(canvas.width!==Math.floor(w*gl.getPixelRatio())||canvas.height!==Math.floor(h*gl.getPixelRatio()))gl.setSize(w,h,false);
      if(camera.aspect!==w/h){camera.aspect=w/h;camera.updateProjectionMatrix();}sync(dt);
      const travel=Math.sign(speed*Math.cos(yaw))||Math.sign(goal-x)||1;
      optics.update(camera,viewer.value.startsWith("onboard-"));
      const plate=viewer.value==="floor"&&photo?.render(x,y,yaw,travel);
      if(!plate)gl.render(world,camera);
      const id=plate?photo.cameraId:viewer.value==="floor"?"loading":viewer.value;
      const note={start:"Dispatch camera",gate:"Gate camera",dock:"Dock camera",follow:speed<-.06?"Follow camera · reversing":"Follow camera",front:"Front detail camera",overhead:"Overhead camera",
        "onboard-front":"Onboard · facing forward","onboard-rear":"Onboard · facing rearward",
        loading:photo?.error?"Follow camera · floor cameras unavailable":"Preparing floor cameras…"}[id];
      if(shot.textContent!==note)shot.textContent=note||"Floor camera";
      const mounted=optics.inspection;
      Object.assign(dialog.dataset,{camera:id,reversing:String(speed<-.06),cinemaFrames:String(photo?.rendered||0),
        onboardOptics:String(mounted.active),onboardStations:mounted.stations,
        sceneDepth:String(!!plate&&photo.depthOcclusion),shopLighting:String(!!plate&&photo.probeReady),
        subjectSurface:String(!!plate&&photo.subjectReady)});
    }
    raf=requestAnimationFrame(frame);
  }
  function open(){
    if(live)return;home();live=true;previous=links.map(g=>g.visible);links.forEach(g=>g.visible=false);
    inertRoute=world.children.filter(o=>o.isGroup&&o!==rig&&o!==marker&&o!==reg.root).map(o=>[o,o.visible]);inertRoute.forEach(([o])=>o.visible=false);
    canvasWasHidden=canvas.hidden;canvas.hidden=false;oldRatio=gl.getPixelRatio();gl.setPixelRatio(Math.min(devicePixelRatio,1.5));
    if(sun){Object.assign(sun.shadow.camera,{left:-5.2,right:5.2,top:5.2,bottom:-5.2});sun.shadow.camera.updateProjectionMatrix();sun.shadow.normalBias=.004;}
    if(hasCameras&&!photo)photo=createSquareDriveCamera({T,renderer:gl,world,rig,shipping,marker,shoot:shipping.drivePhotography,
      baseURL:new URL("../results/endurance-review/factory-square/drive-plates/",location.href).href});
    view.append(canvas);dialog.showModal();rig.visible=marker.visible=true;reset();last=performance.now();raf=requestAnimationFrame(frame);dialog.focus({preventScroll:true});
    optics.warmStart(()=>live);
  }
  // The fleet closes during the button's capture phase. Remember the workspace that launched practice.
  let returnToFleet=location.hash==="#drive"&&document.body.classList.contains("fleetEdition");
  document.addEventListener("click",event=>{
    if(startButton.contains(event.target))returnToFleet=document.body.dataset.fleet==="true";
  },true);
  function close(restoreWorkspace=true){
    if(!live)return;live=false;requestNumber++;cancelAnimationFrame(raf);clearControls();rig.visible=marker.visible=practiceRoof.visible=false;
    optics.hide();
    links.forEach((l,i)=>l.visible=previous[i]);inertRoute.forEach(([o,v])=>o.visible=v);
    if(sun){sun.position.copy(framing.position);sun.target.position.copy(framing.target);sun.shadow.camera.copy(framing.camera);sun.shadow.normalBias=framing.bias;}
    parent.insertBefore(canvas,next);canvas.hidden=canvasWasHidden;gl.setPixelRatio(oldRatio);if(dialog.open)dialog.close();renderMap();
    if(restoreWorkspace){
      if(location.hash==="#drive")history.replaceState(null,"",location.pathname+location.search);
      if(returnToFleet&&document.body.dataset.fleet!=="true")document.getElementById("fleetMode").click();
      const menu=startButton.closest("details");
      (menu&&!menu.open?menu.querySelector("summary"):startButton).focus({preventScroll:true});
    }
  }
  document.addEventListener("keydown",e=>{if(!live||e.altKey||e.ctrlKey||e.metaKey)return;
    if(e.code==="Escape"){e.preventDefault();close();return;}
    if(e.target.tagName==="BUTTON"&&(e.code==="Space"||e.code==="Enter")){
      const control=e.target.dataset.drive;
      if(control){
        e.preventDefault();manualInput();touch.set(e.code,control);e.target.setAttribute("aria-pressed","true");
      }
      return;
    }
    if(e.target.tagName==="SELECT"&&!(e.target===viewer&&["KeyW","KeyA","KeyS","KeyD"].includes(e.code)))return;
    if(e.code==="KeyR"){e.preventDefault();reset();return;}if(bindings[e.code]){e.preventDefault();e.stopPropagation();manualInput();keys.add(e.code);}
  },true);
  document.addEventListener("keyup",e=>{
    if(!live)return;
    const control=touch.get(e.code);
    if(control){
      touch.delete(e.code);dialog.querySelector('[data-drive="'+control+'"]').setAttribute("aria-pressed",String(pressed(control)));
      e.preventDefault();
    }
    if(keys.delete(e.code))e.preventDefault();
  },true);
  const suspend=()=>{if(live){clearControls();if(mode==="auto"||mode==="requesting"){requestNumber++;mode="paused";}speed=0;sync();last=performance.now();}};
  window.addEventListener("blur",suspend);document.addEventListener("visibilitychange",()=>{if(document.hidden)suspend();});
  for(const b of dialog.querySelectorAll("[data-drive]")){
    b.onpointerdown=e=>{e.preventDefault();manualInput();b.setPointerCapture(e.pointerId);touch.set(e.pointerId,b.dataset.drive);b.setAttribute("aria-pressed","true");};
    b.onlostpointercapture=b.onpointercancel=b.onpointerup=e=>{touch.delete(e.pointerId);b.setAttribute("aria-pressed",String(pressed(b.dataset.drive)));};
  }
  send.onclick=dispatchMission;$("pilotDestination").onchange=destinationChanged;$("resetPilot").onclick=reset;$("leavePilot").onclick=close;dialog.oncancel=e=>{e.preventDefault();close();};
  viewer.onchange=()=>{optics.retryUnavailable();follow.reset();sync();};
  window.squareDriveView=()=>({mode:viewer.value,...(viewer.value==="follow"?follow.inspection:
    viewer.value.startsWith("onboard-")?{...onboard.inspection,optics:optics.inspection}:{})});
  startButton.onclick=open;window.addEventListener("hashchange",()=>{if(location.hash==="#drive")open();else if(live)close(false);});
  if(location.hash==="#drive")open();
}
