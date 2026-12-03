// Open a fresh shift through the same delivery controls the operator uses.
// This public scenario is available only with the recorded route provider.
(async function runPairedShift() {
  const frame = document.getElementById("pairFloor");
  const status = document.getElementById("pairStatus");
  const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
  const field = id => frame.contentDocument?.getElementById(id);
  const snapshot = () => frame.contentWindow.squareFleetInspection?.();
  const cameras = document.getElementById("pairCameras");
  const panel = document.getElementById("pairLenses");
  const track = document.getElementById("pairTracking"), tracker = document.getElementById("trackingRoom");
  const surface = document.getElementById("trackingCanvas"), vehicle = document.getElementById("trackingVehicle");
  const trackingError = document.getElementById("trackingError");
  const turnReadout = document.getElementById("turnReadout");
  const expandCamera=document.getElementById("trackExpand"), header=document.querySelector("header");
  let cameraRig, layout;
  const views = Array.from(panel.querySelectorAll("canvas"), canvas => ({vehicle:canvas.dataset.vehicle, canvas}));
  let animation = 0, nextPaint = 0, lastCaption = 0;
  function paint(now) {
    if ((panel.hidden && tracker.hidden) || document.hidden) return;
    if (!tracker.hidden) {
      if (now >= nextPaint) {
        let drawn = false;
        try {
          cameraRig ??= window.createForkliftTrackingCamera(frame.contentWindow,surface,layout);
          drawn = cameraRig.draw(vehicle.value,now);
        } catch { /* A missing WebGL context leaves the map and onboard cameras available. */ }
        trackingError.hidden=drawn;
        if (!drawn) trackingError.textContent="Tracking camera unavailable. Open the map or a front camera.";
        if (drawn && now-lastCaption>=120) {
          lastCaption=now;
          const actor=frame.contentWindow.fleetVehicleCameraScene().actors.get(vehicle.value);
          const motion=actor?.turnState;
          let line=actor?.state || "";
          if (motion && line==="Moving") {
            const bend={entry:"Turning in",exit:"Straightening",core:"Radius "+motion.radius?.toFixed(2)+" m"};
            line=(bend[motion.phase] || (motion.gear<0?"Reversing":"Straight"))+" · "+motion.speed.toFixed(2)+" m/s";
          }
          if(turnReadout.textContent!==line)turnReadout.textContent=line;
        }
        nextPaint=now+(drawn?Math.max(1000/30,(performance.now()-now)*1.5):1200);
      }
      animation=requestAnimationFrame(paint);
      return;
    }
    if (now >= nextPaint) {
      for (const {canvas} of views) {
        const width = Math.max(1, Math.round(Math.min(canvas.clientWidth * devicePixelRatio, 900)));
        const height = Math.max(1, Math.round(width * canvas.clientHeight / Math.max(1,canvas.clientWidth)));
        if (canvas.width !== width || canvas.height !== height) { canvas.width = width; canvas.height = height; }
      }
      const render = frame.contentWindow.renderFleetVehicleCameras;
      let sampled = false;
      try { sampled = render?.(views) === views.length; } catch { /* Keep the map available when WebGL is lost. */ }
      if (now - lastCaption >= 200 || !sampled) {
        lastCaption = now;
        for (const {canvas} of views) {
          const sample = sampled && JSON.parse(canvas.dataset.cameraSample || "null");
          const label = sample ? sample.elapsed_s.toFixed(2) + " s · front camera" : "Camera unavailable";
          const output = canvas.parentElement.querySelector("output");
          if (output.textContent !== label) output.textContent = label;
        }
      }
      const cost = performance.now() - now;
      nextPaint = now + (sampled ? Math.max(1000 / 24, 2 * cost) : 900);
    }
    animation = requestAnimationFrame(paint);
  }
  function resume() {
    cancelAnimationFrame(animation);
    if ((!panel.hidden || !tracker.hidden) && !document.hidden) {
      nextPaint = 0;
      animation = requestAnimationFrame(paint);
    }
  }
  function view(mode) {
    if (tracker.hasAttribute("data-large")) resizeCamera(false);
    panel.hidden = mode !== "front";
    tracker.hidden = mode !== "tracking";
    cameras.setAttribute("aria-expanded", String(!panel.hidden));
    cameras.textContent = panel.hidden ? "Two front cameras" : "Full map";
    track.setAttribute("aria-expanded",String(!tracker.hidden));
    track.textContent=tracker.hidden?"Tracking camera":"Full map";
    resume();
  }
  cameras.onclick = () => view(panel.hidden?"front":"map");
  track.onclick = () => view(tracker.hidden?"tracking":"map");
  function resizeCamera(large) {
    tracker.toggleAttribute("data-large",large);
    header.inert=large; frame.inert=large;
    expandCamera.setAttribute("aria-pressed",String(large));
    expandCamera.textContent=large?"Restore split view":"Expand camera ↗";
    resume();
  }
  expandCamera.onclick=()=>resizeCamera(!tracker.hasAttribute("data-large"));
  vehicle.onchange = resume;
  window.addEventListener("pagehide",event=>{if(!event.persisted) cameraRig?.dispose();});
  function escapeCameras(event) {
    if (event.key === "Escape" && !event.defaultPrevented && (!panel.hidden || !tracker.hidden)) {
      if(tracker.hasAttribute("data-large")) {resizeCamera(false);expandCamera.focus();return;}
      const button=panel.hidden?track:cameras; view("map"); button.focus();
    }
  }
  document.addEventListener("keydown", escapeCameras);
  document.addEventListener("visibilitychange", resume);
  function recordedOnly() {
    if (typeof frame.contentWindow.squarePresenterRoute === "function") {
      throw Error("This scenario requires the recorded route desk.");
    }
  }
  async function until(read, timeout, message) {
    const deadline = performance.now() + timeout;
    do {
      const value = read();
      if (value) return value;
      await delay(50);
    } while (performance.now() < deadline);
    throw Error(message);
  }
  function select(id, value) {
    const list = field(id);
    if (!list || list.disabled || !Array.from(list.options).some(option => option.value === value && !option.disabled)) {
      throw Error("The selected shift is unavailable.");
    }
    if (list.value !== value) {
      list.value = value;
      list.dispatchEvent(new Event("change", {bubbles:true}));
    }
  }
  async function send(destination) {
    recordedOnly();
    const previous = snapshot().history.length;
    select("deliveryTo", destination);
    const sendButton = field("deliverySend");
    if (sendButton.disabled) throw Error("The delivery desk held this order.");
    sendButton.click();
    const order = await until(() => !field("deliveryTo").disabled && snapshot().history[previous],
      4000, "The delivery desk did not confirm the order.");
    if (order.decision !== "ADMIT" || order.mode !== "RECORDED_QNX" || order.to !== destination ||
        order.manifest?.cargo_id !== "loaded-pallet") throw Error("Review the route decision on the map.");
    return order;
  }
  try {
    try { sessionStorage.setItem("loadwise.ident.seen","1"); } catch {}
    frame.src = "Fleet-Orders.html?drive=curves";
    await until(() => field("motionSource") && field("fleetMapHandoffs") && snapshot()?.active &&
      field("deliverySend")?.disabled === false && !frame.contentDocument.querySelector("[data-loadwise-intro]"),
      90000, "The factory map is taking longer than expected. Open a new shift to try again.");
    recordedOnly();
    if (snapshot().history.length) throw Error("This shift already has orders.");
    const target=frame.contentWindow;
    if(target.document.documentElement.dataset.driveEdition!=="forklift-corner/1" || !target.fleetCornerMotion)
      throw Error("The forklift driving model did not load. Open a new shift to try again.");
    if (target.fleetVehicleCameraScene?.()?.reg) {
      try {
        const response=await fetch("paired-camera-layout.json");
        if (!response.ok) throw Error("Camera layout unavailable");
        layout=await response.json();
        window.installPairedScene(target);
        window.installPairedMaterials(target);
      } catch { layout=null; }
      if (layout) {
        try { target.installFleetBayLight(target); } catch { /* The cameras also work with base materials. */ }
      }
    }
    select("deliveryLoad", "loaded-pallet");
    const first = await send("shipping");
    const second = await send("packing");
    if (first.vehicle === second.vehicle) throw Error("Review the assigned forklifts on the map.");
    select("fleetRate", "1");
    select("motionSource", "moving");
    const expand = field("mapSizeToggle");
    if (expand.getAttribute("aria-expanded") === "false") expand.click();
    status.textContent = "Shipping F and Packing D · Place each pallet at arrival.";
    cameras.disabled = false;
    track.disabled = !layout;
    if (!track.disabled && !matchMedia("(prefers-reduced-motion: reduce)").matches) view("tracking");
    frame.contentDocument.addEventListener("keydown", escapeCameras);
    document.body.dataset.pair = "ready";
  } catch (error) {
    // Keep any already-issued order and the original operator controls accessible.
    document.body.dataset.pair = "held";
    status.textContent = error.message;
  }
})();
