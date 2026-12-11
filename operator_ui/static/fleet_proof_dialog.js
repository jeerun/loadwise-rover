/* Inspect the QNX records without replacing the document that owns this shift. */
(() => {
  const proofURL = new URL("QNX-Coverage.html", location.href);
  const mapPath = location.pathname;
  let viewer;

  function plainClick(event) {
    return !event.defaultPrevented && event.button === 0 &&
      !event.altKey && !event.ctrlKey && !event.metaKey && !event.shiftKey;
  }

  function openProof(trigger, href, push) {
    const dialog = document.createElement("dialog");
    dialog.id = "fleetProofDialog";
    dialog.setAttribute("aria-label", "QNX evidence");
    dialog.style.cssText = "position:fixed;inset:0;margin:0;width:100%;height:100%;max-width:none;max-height:none;" +
      "padding:0;border:0;background:#142122;color:#f4f3ec;overflow:hidden";
    const returnButton = document.createElement("button");
    returnButton.type = "button";
    returnButton.textContent = "← Factory control room";
    returnButton.style.cssText = "height:48px;margin:0;padding:0 1rem;border:0;color:inherit;background:transparent;" +
      "font:600 1rem system-ui;cursor:pointer;text-decoration:underline";
    const frame = document.createElement("iframe");
    frame.title = "Recorded QNX decisions and evidence";
    frame.style.cssText = "display:block;width:100%;height:calc(100% - 48px);border:0";
    const mapEntry = window.navigation?.currentEntry;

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
    document.body.append(dialog);
    if (push) history.pushState({...history.state, fleetProof:true}, "", location.href);
    viewer = {closeProof};
    dialog.showModal();
  }

  document.addEventListener("click", event => {
    const link = event.target.closest("a[href]");
    if (!plainClick(event) || !link || link.target || link.origin !== location.origin ||
        link.pathname !== proofURL.pathname || typeof HTMLDialogElement === "undefined") return;
    event.preventDefault();
    openProof(link, link.href, true);
  });
  window.addEventListener("popstate", () => {
    if (!history.state?.fleetProof) viewer?.closeProof(false);
    else if (!viewer) {
      const trigger = document.getElementById("controlRoomProof");
      if (trigger) openProof(trigger, proofURL.href, false);
    }
  });
})();
