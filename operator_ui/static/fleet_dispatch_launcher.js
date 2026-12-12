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
    }`;
    document.head.append(style);
    const button = document.createElement("button");
    button.id = "dispatchOpen";
    button.type = "button";
    button.textContent = "AI dispatch";
    button.setAttribute("aria-controls", "dispatchComposer");
    button.setAttribute("aria-expanded", "false");
    button.addEventListener("click", async () => {
      if (button.hasAttribute("aria-busy")) return;
      button.setAttribute("aria-busy", "true");
      if (!window.toggleFleetDispatchComposer) button.textContent = "Opening AI dispatch…";
      try {
        await Promise.all([load("fleet-dispatch.css", "@DISPATCH_CSS_SRI@", "link"),
                           load("fleet-dispatch.js", "@DISPATCH_JS_SRI@", "script")]);
        await ready();
        button.textContent = "AI dispatch";
        button.removeAttribute("title");
        window.toggleFleetDispatchComposer();
      } catch {
        button.textContent = "Retry AI dispatch";
        button.title = "The dispatch tools could not open. Try again.";
      } finally { button.removeAttribute("aria-busy"); }
    });
    launch.append(button);
    return true;
  }
  if (!install()) {
    const pending = new MutationObserver(() => { if (install()) pending.disconnect(); });
    pending.observe(document.documentElement, {childList:true, subtree:true});
  }
})();
