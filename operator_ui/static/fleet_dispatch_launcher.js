(() => {
  "use strict";
  const assets = new Map();
  function load(file, sri, tag) {
    if (!assets.has(file)) {
      const el = document.createElement(tag);
      if (tag === "link") { el.rel = "stylesheet"; el.href = file; }
      else el.src = file;
      el.integrity = sri;
      el.crossOrigin = "anonymous";
      assets.set(file, new Promise((resolve, reject) => {
        el.onload = resolve;
        el.onerror = () => { el.remove(); assets.delete(file); reject(); };
        document.head.append(el);
      }));
    }
    return assets.get(file);
  }

  // Keep the first paint and route controller independent of the review pane.
  // Only retry a failed download on an explicit click. Never replay an order.
  let report, refresh;
  window.trackLoadWiseShift = (monitor, state, ...helpers) => {
    if (monitor.dataset.mode !== "moving" && monitor.dataset.recent === "true") {
      monitor.dataset.recent = "false";
      monitor.querySelector("#motionSource").options[1].text = "In transit";
    }
    if (report) {
      report.hidden = !state.history.length;
      return refresh?.(state);
    }
    if (!state.history.length) return;
    report = document.createElement("button");
    report.id = "shiftResults";
    report.type = "button";
    report.setAttribute("aria-haspopup", "dialog");
    // The map normally passes pointer events through its panel. Retain retry
    // even when the results stylesheet is missing or fails integrity checks.
    report.style.pointerEvents = "auto";
    monitor.querySelector(".motionSourceBar").append(report);
    const start = async () => {
      report.disabled = true;
      report.textContent = "Loading results…";
      try {
        await Promise.all([load("fleet-results.js", "@RESULTS_JS_SRI@", "script"),
                           load("fleet-results.css", "@RESULTS_CSS_SRI@", "link")]);
        report.onclick = null;
        refresh = window.installShiftResults(monitor, report, ...helpers);
        refresh(window.fleetTelemetrySnapshot());
      } catch {
        report.textContent = "Retry results";
        report.onclick = start;
      } finally {
        report.disabled = false;
      }
    };
    start();
  };

  function ready() {
    if (window.installFleetDispatchComposer?.()) return Promise.resolve();
    return new Promise((resolve, reject) => {
      function installed() { clearTimeout(timeout); resolve(); }
      const timeout = setTimeout(() => {
        window.removeEventListener("loadwise:composer-ready", installed);
        reject();
      }, 10000);
      window.addEventListener("loadwise:composer-ready", installed, {once:true});
    });
  }

  function install() {
    const launch = document.getElementById("fleetLaunch");
    if (!launch) return false;
    if (document.getElementById("dispatchOpen")) return true;
    const style = document.createElement("style");
    style.textContent = `@media(max-width:420px){
      .deliveryEdition[data-fleet=true] #fleetLaunch:has(#dispatchOpen){display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);width:100%;gap:3px}
      .deliveryEdition #fleetLaunch:has(#dispatchOpen)>:is(button,details),.deliveryEdition #fleetLaunch #deliveryScenarios>summary{min-width:0;min-height:44px;padding-inline:3px;font-size:12px;line-height:1.15;white-space:normal}
      .deliveryEdition #fleetLaunch #deliveryScenarios .fleetPresets{left:auto;right:0}
    }
      .deliveryEdition .fleetMast .fleetIntro .fleetDirections[hidden]{display:none}
      #dispatchStarts{display:flex;align-items:center;gap:6px;margin:5px 0;flex-wrap:wrap}
      #dispatchStarts button{min-height:36px;font:650 14px system-ui;padding:4px 10px;background:#172b37;color:#e7f3fa;border:1px solid #507083;border-radius:5px;cursor:pointer}
      #dispatchStarts #dispatchShift{color:#9bf2df;background:#143439;border-color:#497f7c}
      #dispatchStarts button:is(:focus-visible,:hover,[aria-expanded=true]){outline:2px solid #91e8d4;outline-offset:1px}
      @media(max-width:640px),(pointer:coarse){#dispatchStarts button{min-height:44px}}
    `;
    document.head.append(style);
    const button = document.createElement("button");
    button.id = "dispatchOpen";
    button.type = "button";
    button.textContent = "AI dispatch";
    const starts = document.createElement("div");
    starts.id = "dispatchStarts";
    starts.setAttribute("role", "group");
    starts.setAttribute("aria-label", "Preview orders before dispatch");
    starts.innerHTML = '<button type="button" id="dispatchShift">Try all 5 robots</button><button type="button" id="dispatchPair">Try two forklifts</button>';
    const directions = document.querySelector(".fleetDirections");
    directions.hidden = true;
    directions.after(starts);
    let busy = false;
    for (const trigger of [button, ...starts.children]) {
      trigger.setAttribute("aria-controls", "dispatchComposer");
      trigger.setAttribute("aria-expanded", "false");
      const label = trigger.textContent;
      trigger.addEventListener("click", async () => {
        if (busy) return;
        busy = true;
        trigger.setAttribute("aria-busy", "true");
        if (!window.toggleFleetDispatchComposer) trigger.textContent = "Opening…";
        try {
          await Promise.all([load("fleet-dispatch.css", "@DISPATCH_CSS_SRI@", "link"),
                             load("fleet-dispatch.js", "@DISPATCH_JS_SRI@", "script")]);
          await ready();
          trigger.textContent = label;
          trigger.removeAttribute("title");
          window.toggleFleetDispatchComposer(trigger);
        } catch {
          trigger.textContent = "Retry " + label;
          trigger.title = "The dispatch tools could not open. Try again.";
        } finally {
          trigger.removeAttribute("aria-busy");
          busy = false;
        }
      });
    }
    launch.append(button);
    return true;
  }
  if (!install()) {
    const pending = new MutationObserver(() => { if (install()) pending.disconnect(); });
    pending.observe(document.documentElement, {childList:true, subtree:true});
  }
})();
