/* The five-vehicle map stays mounted when a judge inspects an independently recorded pickup. */
(() => {
  "use strict";
  const byId = id => document.getElementById(id);
  const valid = id => /^F-N[12]-L[123]-B[1-5]$/.test(id);
  const css = document.createElement("style");
  css.textContent = `
    #palletPanel{border-top:1px solid #496155;margin:9px 0 6px;padding-top:9px}
    #palletPanel p{line-height:1.45;letter-spacing:normal;margin:5px 0;color:#c4cdc3}
    #palletWorkcell{background:#edb678;color:#22271e;border:1px solid #d8a26a;
      width:100%;min-height:40px;font-weight:680;text-align:center}
    #palletWorkcell:disabled{opacity:.56}
    #fleetStockReach{display:none}
    #palletWorkcellDialog{box-sizing:border-box;width:min(1350px,96vw);height:94dvh;
      max-width:none;max-height:none;margin:auto;padding:0;border:1px solid #63766b;
      background:#f1f2eb;color:#edf2e9;box-shadow:0 18px 80px #000b}
    #palletWorkcellDialog[open]{display:grid;grid-template-rows:auto minmax(0,1fr)}
    #palletWorkcellDialog::backdrop{background:rgba(8,18,15,.72)}
    #palletWorkcellDialog>header{position:static;display:flex;align-items:center;
      justify-content:space-between;gap:12px;padding:8px 13px;background:#172b23}
    #palletWorkcellDialog h2{font:600 14px/1.4 system-ui,sans-serif;color:#f0f3eb;margin:0}
    #palletClose{border:1px solid #688578;border-radius:3px;padding:7px 12px;
      min-height:38px;background:#263d32;color:white;font:600 13px/1.25 system-ui,sans-serif}
    #palletWorkcellFrame{border:0;width:100%;height:100%;background:#eef0e7}
    @media(max-width:650px){#palletWorkcellDialog{width:100vw;height:100dvh;border:none}
      #palletWorkcellDialog>header{padding:max(7px,env(safe-area-inset-top)) 10px 7px}}
  `;
  document.head.append(css);
  function install() {
    const field = byId("fleetStockItem");
    if (!field) return false;
    const panel = document.createElement("div");
    panel.id = "palletPanel";
    panel.innerHTML = '<button type="button" id="palletWorkcell" aria-haspopup="dialog">View pallet pickup</button>' +
      '<p>Inspect this address on the upgraded pallet rack. Dispatch requests stay on this map.</p>';
    byId("fleetStockLocation").after(panel);
    const button = byId("palletWorkcell");
    const dialog = document.createElement("dialog");
    dialog.id = "palletWorkcellDialog";
    dialog.setAttribute("aria-labelledby", "palletWorkcellTitle");
    dialog.innerHTML = '<header><h2 id="palletWorkcellTitle"></h2><button type="button" id="palletClose" autofocus>Return to map</button></header>' +
      '<iframe id="palletWorkcellFrame" title="Recorded QNX pallet pickup"></iframe>';
    document.body.append(dialog);
    const frame = byId("palletWorkcellFrame");
    function sync() {
      const slot = field.value;
      if (button.dataset.slot === slot) return;
      button.dataset.slot = slot;
      button.disabled = !valid(slot);
      button.textContent = valid(slot) ? "View pallet pickup · " + slot : "Choose a carton to view its pickup";
    }
    function close() { if (dialog.open) dialog.close(); }
    button.onclick = () => {
      const slot = field.value;
      if (!valid(slot) || dialog.open) return;
      Object.assign(dialog.dataset, {slot, ready:"false", run:"", world:""});
      byId("palletWorkcellTitle").textContent = "Shipping F · " + slot;
      frame.src = "Pallet-Rack.html?" + new URLSearchParams({carton:slot, view:"entry", embedded:"1"});
      dialog.showModal();
    };
    byId("palletClose").onclick = close;
    dialog.addEventListener("close", () => {
      frame.src = "about:blank";
      dialog.dataset.ready = "false";
      button.focus({preventScroll:true});
    });
    window.addEventListener("message", event => {
      const localFile = location.protocol === "file:" && ["file://", "null"].includes(event.origin);
      if (!dialog.open || event.source !== frame.contentWindow || !(localFile || event.origin === location.origin)) return;
      const m = event.data;
      if (m?.type === "loadwise-workcell-close") close();
      if (m?.type === "loadwise-workcell-ready" && valid(m.slot) &&
          /^matrix-pick-[0-9a-f]{16}$/.test(m.run) && /^[0-9a-f]{64}$/.test(m.world)) {
        Object.assign(dialog.dataset, {ready:"true", slot:m.slot, run:m.run, world:m.world});
        byId("palletWorkcellTitle").textContent = "Shipping F · " + m.slot;
      }
    });
    new MutationObserver(sync).observe(byId("fleetStockLocation"), {childList:true});
    field.addEventListener("change", sync);
    sync();
    return true;
  }
  if (!install()) {
    const observer = new MutationObserver(() => { if (install()) observer.disconnect(); });
    observer.observe(document.body, {childList:true, subtree:true});
  }
})();
