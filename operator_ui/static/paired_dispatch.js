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
  const views = Array.from(panel.querySelectorAll("canvas"), canvas => ({vehicle:canvas.dataset.vehicle, canvas}));
  let animation = 0, nextPaint = 0, lastCaption = 0;
  function paint(now) {
    if (panel.hidden || document.hidden) return;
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
    if (!panel.hidden && !document.hidden) {
      nextPaint = 0;
      animation = requestAnimationFrame(paint);
    }
  }
  cameras.onclick = () => {
    panel.hidden = !panel.hidden;
    cameras.setAttribute("aria-expanded", String(!panel.hidden));
    cameras.textContent = panel.hidden ? "Two front cameras" : "Full map";
    resume();
  };
  function escapeCameras(event) {
    if (event.key === "Escape" && !event.defaultPrevented && !panel.hidden) { cameras.click(); cameras.focus(); }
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
    frame.src = "Fleet-Orders.html";
    await until(() => field("motionSource") && field("fleetMapHandoffs") && snapshot()?.active &&
      field("deliverySend")?.disabled === false && !frame.contentDocument.querySelector("[data-loadwise-intro]"),
      90000, "The factory map is taking longer than expected. Open a new shift to try again.");
    recordedOnly();
    if (snapshot().history.length) throw Error("This shift already has orders.");
    select("deliveryLoad", "loaded-pallet");
    const first = await send("shipping");
    const second = await send("packing");
    if (first.vehicle === second.vehicle) throw Error("Review the assigned forklifts on the map.");
    select("fleetRate", "4");
    select("motionSource", "moving");
    const expand = field("mapSizeToggle");
    if (expand.getAttribute("aria-expanded") === "false") expand.click();
    status.textContent = "Shipping F and Packing D · Place each pallet at arrival.";
    cameras.disabled = false;
    frame.contentDocument.addEventListener("keydown", escapeCameras);
    document.body.dataset.pair = "ready";
  } catch (error) {
    // Keep any already-issued order and the original operator controls accessible.
    document.body.dataset.pair = "held";
    status.textContent = error.message;
  }
})();
