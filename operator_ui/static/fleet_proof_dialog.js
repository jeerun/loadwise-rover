/* Inspect the QNX records without replacing the document that owns this shift. */
(() => {
  const proofURL = new URL("QNX-Coverage.html", location.href);
  const mapPath = location.pathname;
  const pickup = "fleetPickupProof";
  let viewer;

  // The strip already has the QNX index. Use the duplicate header slot for
  // the recorded comparison, keeping its original Evidence link for new tabs.
  window.addEventListener("loadwise:desk-ready", () => {
    const source = document.getElementById("mapPickupReplay");
    const slot = document.getElementById("qnxCoverageLink");
    if (!source || !slot) return;
    const shortcut = document.createElement("a");
    shortcut.id = pickup;
    shortcut.href = source.href;
    shortcut.innerHTML = '<span>QNX replay</span>Off-center pallet';
    shortcut.setAttribute("aria-label", "Off-center pallet. Compare two recorded forklift pickups on QNX");
    shortcut.setAttribute("aria-haspopup", "dialog");
    slot.replaceWith(shortcut);
    // A judge's bookmark can enter the comparison directly. Keep a genuine
    // map entry underneath it so Back and the return button agree.
    const route = new URL(location.href);
    if (route.searchParams.get("pickup") === "offset" && !route.searchParams.has("tour") &&
        typeof HTMLDialogElement !== "undefined") {
      const restored = history.state?.fleetProof === pickup;
      if (!restored) {
        route.searchParams.delete("pickup");
        history.replaceState(history.state, "", route);
      }
      queueMicrotask(() => { if (!viewer) openProof(shortcut, shortcut.href, !restored); });
    }
  }, {once:true});

  function plainClick(event) {
    return !event.defaultPrevented && event.button === 0 &&
      !event.altKey && !event.ctrlKey && !event.metaKey && !event.shiftKey;
  }

  function openProof(trigger, href, push) {
    const paired = trigger.id === pickup;
    const dialog = document.createElement("dialog");
    dialog.id = "fleetProofDialog";
    dialog.setAttribute("aria-label", paired ? "Recorded forklift comparison" : "QNX evidence");
    dialog.style.cssText = "position:fixed;inset:0;margin:0;width:100%;height:100%;max-width:none;max-height:none;" +
      "padding:0;border:0;background:#142122;color:#f4f3ec;overflow:hidden";
    const returnButton = document.createElement("button");
    returnButton.type = "button";
    returnButton.textContent = paired ? "← Factory map" : "← Factory control room";
    returnButton.style.cssText = "height:48px;margin:0;padding:0 1rem;border:0;color:inherit;background:transparent;" +
      "font:600 1rem system-ui;cursor:pointer;text-decoration:underline";
    const frame = document.createElement("iframe");
    frame.title = paired ? "Two forklifts on QNX and Gazebo" : "Recorded QNX decisions and evidence";
    frame.style.cssText = "display:block;width:100%;height:calc(100% - 48px);border:0";
    const mapEntry = window.navigation?.currentEntry;
    let standalone;

    function closeProof(restoreHistory = true) {
      if (!dialog.open) return;
      dialog.close();
      dialog.remove();
      viewer = null;
      trigger.focus({preventScroll:true});
      if (restoreHistory && history.state?.fleetProof) {
        if (mapEntry && mapEntry.key !== window.navigation.currentEntry.key) {
          window.navigation.traverseTo(mapEntry.key);
        } else {
          history.back();
        }
      }
    }

    returnButton.addEventListener("click", () => closeProof());
    dialog.addEventListener("cancel", event => { event.preventDefault(); closeProof(); });
    frame.addEventListener("load", () => {
      const inner = frame.contentDocument;
      if (!inner) return;
      if (paired && inner.getElementById("recorded")) presentPickupProof(inner, standalone);
      // The proof has its own return link. Keep a return control on linked studies, too.
      const home = inner.getElementById("fleet-link");
      returnButton.hidden = Boolean(home);
      frame.style.height = home ? "100%" : "calc(100% - 48px)";
      if (home) home.focus({preventScroll:true});
      inner.addEventListener("click", event => {
        const link = event.target.closest("a[href]");
        if (plainClick(event) && link?.origin === location.origin && link.pathname === mapPath) {
          event.preventDefault();
          closeProof();
        }
      });
      inner.addEventListener("keydown", event => {
        if (event.key === "Escape" && !event.defaultPrevented) { event.preventDefault(); closeProof(); }
      });
    });
    frame.src = href;
    dialog.append(returnButton, frame);
    if (paired) {
      standalone = document.createElement("a");
      standalone.href = href;
      standalone.textContent = "Open study ↗";
      standalone.target = "_blank";
      standalone.rel = "noopener";
      standalone.className = "pickupTab";
      frame.before(standalone);
    }
    document.body.append(dialog);
    if (push) {
      const route = new URL(location.href);
      if (paired) route.searchParams.set("pickup","offset");
      history.pushState({...history.state, fleetProof:paired ? pickup : true}, "", route);
    }
    viewer = {closeProof};
    dialog.showModal();
  }

  document.addEventListener("click", event => {
    const link = event.target.closest("a[href]");
    if (!plainClick(event) || !link || link.target || link.origin !== location.origin ||
        (link.pathname !== proofURL.pathname && link.id !== pickup) || typeof HTMLDialogElement === "undefined") return;
    event.preventDefault();
    openProof(link, link.href, true);
  });
  window.addEventListener("popstate", () => {
    if (!history.state?.fleetProof) viewer?.closeProof(false);
    else if (!viewer) {
      const paired = history.state.fleetProof === pickup;
      const trigger = document.getElementById(paired ? pickup : "controlRoomProof");
      if (trigger) openProof(trigger, trigger.href, false);
    }
  });
})();
