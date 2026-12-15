/* The operator reviews every vehicle assignment on the map before dispatch. */
(() => {
  "use strict";
  const byId = id => document.getElementById(id);
  const element = tag => document.createElement(tag);
  function makeButton() {
    const button = element("button");
    button.type = "button";
    return button;
  }
  const examples = {
    pallets: "Send a 33 kg pallet to Shipping F and another to Packing D",
    mixed: "Send FL1 to shipping and a 30 kg case to the conveyor"
  };

  function install() {
    if (byId("dispatchComposer")) return true;
    const open = byId("dispatchOpen"), desk = byId("deliveryDesk"), map = byId("map");
    const batch = window.LoadWiseDispatchBatch, language = window.LoadWiseDispatchLanguage;
    if (!open || !desk || !byId("deliveryForm") || !map || !batch || !language) return false;

    const panel = element("section");
    panel.id = "dispatchComposer";
    panel.hidden = true;
    panel.setAttribute("aria-labelledby", "dispatchLabel");
    panel.innerHTML = `<form id="dispatchComposeForm">
      <div class="dispatchComposeHead"><label for="dispatchRequest" id="dispatchLabel">Draft fleet orders</label>
        <button id="dispatchClose" type="button" aria-label="Close AI dispatch">Close</button></div>
      <div class="dispatchInputRow"><textarea id="dispatchRequest" rows="2" maxlength="350" dir="auto"
        aria-describedby="dispatchHint" placeholder="Send a pallet to Shipping F and another to Packing D"></textarea>
        <button id="dispatchPreview" type="submit">Preview on map</button></div>
      <div class="dispatchExtras"><div class="dispatchExamples"><span id="dispatchHint">Try a request</span>
        <button type="button" data-example="pallets">Two pallets</button>
        <button type="button" data-example="mixed">Pallet and parts case</button></div>
      <details id="dispatchSettings"><summary id="dispatchSettingsToggle">AI settings</summary>
      <div class="dispatchModeRow"><div class="dispatchModes" role="radiogroup" aria-label="Dispatch mode" aria-describedby="dispatchModeNote">
        <label><input type="radio" name="dispatchMode" id="dispatchModeLocal" value="local" checked>Local AI</label>
        <label><input type="radio" name="dispatchMode" id="dispatchUseKey" value="personal" aria-controls="dispatchKeyEntry" disabled>My API key</label>
        <label><input type="radio" name="dispatchMode" id="dispatchModeApi" value="team" disabled>Team API</label>
      </div><small id="dispatchModeNote" aria-live="polite"></small></div>
      <div id="dispatchKeyOption" hidden>
        <div id="dispatchKeyEntry" hidden><p id="dispatchKeyNote"></p>
          <label for="dispatchKeyField">Your OpenAI API key</label>
          <input id="dispatchKeyField" type="password" maxlength="512" aria-describedby="dispatchKeyNote" autocomplete="off" spellcheck="false" autocapitalize="none" autocorrect="off" disabled>
        </div></div></details></div>
    </form>
    <p id="dispatchStatus" role="status" aria-live="polite" aria-atomic="true"></p>
    <ol id="dispatchLegs" aria-label="Proposed vehicle destinations" hidden></ol>
    <div id="dispatchActions" hidden><button type="button" id="dispatchShowMap">See map pins</button>
      <button type="button" id="dispatchCancel">Cancel draft</button>
      <button type="button" id="dispatchConfirm">Confirm orders</button></div>`;
    byId("deliveryForm").before(panel);
    const request = byId("dispatchRequest"), status = byId("dispatchStatus");
    const legsList = byId("dispatchLegs"), actions = byId("dispatchActions"), confirm = byId("dispatchConfirm");
    const review = makeButton();
    review.id = "dispatchReview";
    review.hidden = true;
    review.setAttribute("aria-controls", "dispatchLegs dispatchConfirm");
    if (byId("mapNavigation")) byId("mapNavigation").append(review);
    else map.after(review);
    const form = byId("dispatchComposeForm"), preview = byId("dispatchPreview"), apiMode = byId("dispatchModeApi");
    const useKey = byId("dispatchUseKey"), key = byId("dispatchKeyField");
    const settings = byId("dispatchSettings"), settingsToggle = byId("dispatchSettingsToggle");
    const offline = "Online modes are disconnected. Local AI runs in this browser.";
    let trigger = open;
    let draft = null;
    let pending = null;
    let expiryTimer;
    const marked = new Set();
    const instrument = document.querySelector("#motionMonitor .motionPanel");

    function say(message, state = "") {
      status.textContent = message;
      status.dataset.state = state;
    }
    function updateMode() {
      const api = window.LoadWiseDispatchAPI?.configuration();
      apiMode.disabled = !api?.teamAvailable;
      useKey.disabled = !api?.personalAvailable;
      const personal = useKey.checked && !useKey.disabled;
      if (!personal) key.value = "";
      byId("dispatchKeyOption").hidden = !personal;
      byId("dispatchKeyEntry").hidden = !personal;
      key.disabled = !personal || Boolean(pending);
      byId("dispatchKeyNote").textContent = personal
        ? `Preview sends your key to ${api.origin}, which forwards it to OpenAI. Your OpenAI account pays for this preview.` : "";

      let note = "Local AI runs in this browser without a key.";
      if (personal) note = "Your key is cleared after each preview.";
      else if (api?.teamExpired) note = "Team funding has ended. Choose Local AI or My API key.";
      else if (!api?.available) note = offline;
      else if (api.personalRequired) note = "Team API is unavailable. Choose Local AI or My API key.";
      else if (apiMode.checked) {
        note = "The team funds OpenAI previews for judges. No key needed.";
        if (api.teamExpiresAt) {
          const date = new Date(api.teamExpiresAt).toLocaleString("en-US", {dateStyle:"medium", timeStyle:"short", timeZone:"UTC"});
          note += ` Funding ends ${date} UTC.`;
        }
      }
      byId("dispatchModeNote").textContent = note;
      settingsToggle.textContent = apiMode.checked && !settings.open ? "AI settings · Team API" : "AI settings";
      const unavailable = (apiMode.checked && apiMode.disabled) || (useKey.checked && useKey.disabled);
      preview.disabled = unavailable || Boolean(pending) || (personal && !key.value);
      clearTimeout(expiryTimer);
      if (!panel.hidden && api?.teamAvailable && api.teamExpiresAt) {
        const delay = Date.parse(api.teamExpiresAt) - Date.now();
        expiryTimer = setTimeout(updateMode, Math.min(Math.max(0, delay), 2147483647));
      }
      return !unavailable;
    }
    function stopRequest() {
      pending?.abort();
      pending = null;
      form.removeAttribute("aria-busy");
      updateMode();
    }
    // Leave live vehicle selection and its keyboard state alone during a preview.
    function hint(leg) {
      if (!instrument) return;
      for (const row of byId("fleetRoster").children)
        row.classList.toggle("draftMatch", row.dataset.fleetVehicle === leg?.vehicle);
      if (leg) instrument.dataset.planned = "Draft · " + leg.vehicleName + "\n#" + leg.seq + " ADMIT · " + leg.distance.toFixed(2) + " m";
      else delete instrument.dataset.planned;
    }
    function clearDraft() {
      hint();
      if (draft) batch.cancel(draft.token);
      draft = null;
      actions.hidden = true;
      review.hidden = true;
      confirm.disabled = true;
      legsList.hidden = true;
      legsList.replaceChildren();
      for (const pin of marked) {
        pin.classList.remove("draftDim");
        delete pin.dataset.dispatchDraft;
        pin.querySelector(".dispatchPinMarks")?.remove();
      }
      marked.clear();
    }
    function close(focus = true) {
      key.value = "";
      byId("dispatchModeLocal").checked = true;
      settings.open = false;
      stopRequest();
      clearDraft();
      say("");
      panel.hidden = true;
      clearTimeout(expiryTimer);
      desk.removeAttribute("data-composing");
      trigger.setAttribute("aria-expanded", "false");
      if (focus) trigger.focus();
    }
    window.toggleFleetDispatchComposer = (button = open) => {
      if (!panel.hidden) {
        close(false);
        if (trigger === button) return;
      }
      trigger = button;
      trigger.setAttribute("aria-expanded", "true");
      form.hidden = trigger !== open;
      panel.setAttribute("aria-labelledby", form.hidden ? trigger.id : "dispatchLabel");
      byId("dispatchShowMap").hidden = form.hidden;
      confirm.hidden = false;
      byId("dispatchModeLocal").checked = true;
      key.value = "";
      settings.open = false;
      panel.hidden = false;
      updateMode();
      desk.dataset.composing = "";
      if (!form.hidden) return request.focus();

      // Registered routes only. A preset never parses text or uses an API.
      const jobs = [["loaded-pallet","shipping"], ["loaded-pallet","packing"]];
      if (button.id === "dispatchShift") jobs.push(
        ["parts-case","conveyor"], ["parts-case","storage-low"], ["scout-visit","dispatch"]
      );
      const next = batch.preview(jobs.map(([task,destination]) => ({task,destination})));
      if (!next.ok) return quickError(next);
      drawPreview(next);
      panel.scrollIntoView({block:"start", behavior:"instant"});
      // Start keyboard review on the list, before either draft action.
      legsList.querySelector("button").focus({preventScroll:true});
    };
    byId("dispatchClose").addEventListener("click", () => close());
    window.addEventListener("pagehide", () => close(false));
    byId("tourStart")?.addEventListener("click", () => { if (!panel.hidden) close(false); }, true);

    function leavePersonalMode() {
      if (!useKey.checked) return;
      key.value = "";
      byId("dispatchModeLocal").checked = true;
      stopRequest(); clearDraft();
      say("Personal preview cleared. Local AI is selected.");
    }
    settingsToggle.addEventListener("click", () => { if (settings.open) leavePersonalMode(); });
    settings.addEventListener("toggle", () => { if (!settings.open) leavePersonalMode(); updateMode(); });

    function badge(index) {
      const number = element("span");
      number.className = "dispatchNumber";
      number.dataset.number = String(index);
      number.textContent = String(index);
      return number;
    }
    function markPin(attribute, id, index) {
      const pin = byId("fleetLayer")?.querySelector(`[${attribute}="${CSS.escape(id)}"]`);
      if (!pin) return;
      let wrap = pin.querySelector(".dispatchPinMarks");
      if (!wrap) {
        wrap = element("span");
        wrap.className = "dispatchPinMarks";
        wrap.setAttribute("aria-hidden", "true");
        pin.append(wrap);
      }
      wrap.append(badge(index));
      pin.dataset.dispatchDraft = Array.from(wrap.children, mark => mark.textContent).join(",");
      marked.add(pin);
    }
    function fullFloor() {
      if (byId("fleetCameras")?.dataset.view === "camera") byId("fleetCameraBack")?.click();
      byId("whole")?.click();
    }
    byId("dispatchShowMap").addEventListener("click", () => {
      if (!draft) return;
      fullFloor();
      map.scrollIntoView({block:"center", inline:"nearest"});
      const pin = byId("fleetLayer").querySelector(".fleetStationPin[data-dispatch-draft]:not([hidden])");
      pin?.focus({preventScroll:true});
    });
    review.addEventListener("click", () => {
      function returnToDraft() {
        if (!draft) return;
        if (document.documentElement.classList.contains("mapRestoring")) return requestAnimationFrame(returnToDraft);
        legsList.scrollIntoView({block:"center", inline:"nearest"});
        confirm.focus({preventScroll:true});
      }
      if (map.closest(".mapExpanded")) byId("mapSizeToggle")?.click();
      returnToDraft();
    });
    function showFailure(result) {
      say(result.message, "error");
    }

    function quickError(result) {
      showFailure(result);
      if (result.code === "unavailable") status.textContent += " Finish active orders or reset the fleet to start again.";
      actions.hidden = false;
      confirm.hidden = true;
      byId("dispatchCancel").focus();
    }
    // Highlighting changes only the draft display. The same complete token
    // goes to batch.confirm, even when the operator traces just one route.
    function trace(button, leg, number) {
      if (!draft) return;
      const selected = button?.ariaPressed === "false";
      for (const row of legsList.querySelectorAll("button"))
        row.ariaPressed = String(selected && row === button);
      for (const pin of marked)
        pin.classList.toggle("draftDim", selected && !pin.dataset.dispatchDraft.split(",").includes(String(number)));
      for (const line of map.querySelectorAll("[data-draft-route]")) {
        const match = selected && line.dataset.draftRoute === leg.vehicle;
        line.parentElement.classList.toggle("draftDim", selected && !match);
        line.classList.toggle("draftTrace", match);
      }
      const n = draft.legs.length;
      const verb = form.hidden ? "Send" : "Confirm";
      confirm.textContent = verb + (selected && n > 1 ? " all " : " ") + n + (n === 1 ? " order" : " orders");
      hint(selected && leg);
      if (selected) {
        say(leg.originName + " → " + leg.destinationName.split(" · ")[0] + " · QNX #" + leg.seq + " · " + leg.distance.toFixed(2) + " m planned ", "preview");
        if (n > 1) {
          const reset = makeButton();
          reset.textContent = "Show all";
          reset.onclick = () => { trace(); button.focus({preventScroll:true}); };
          status.append(reset);
        }
      } else say("Recorded QNX routes · Select a row to trace it.", "preview");
    }
    function drawPreview(next) {
      draft = next;
      for (const [i, leg] of next.legs.entries()) {
        const item = element("li");
        item.dataset.draftVehicle = leg.vehicle;
        item.dataset.draftDestination = leg.destination;
        const button = makeButton();
        button.onclick = () => trace(button, leg, i + 1);
        const assignment = element("span");
        const title = element("strong");
        title.textContent = leg.vehicleName + " → " + leg.destinationName;
        const detail = element("small");
        detail.textContent = form.hidden
          ? (leg.mass_kg == null ? "Visit" : leg.mass_kg + " kg") + " · #" + leg.seq + " ADMIT"
          : leg.loadName + " · From " + leg.originName;
        assignment.append(title, detail);
        button.append(badge(i + 1), assignment);
        item.append(button);
        legsList.append(item);
        markPin("data-fleet-actor", leg.vehicle, i + 1);
        markPin("data-fleet-station", leg.destination, i + 1);
      }
      fullFloor();
      legsList.hidden = false;
      actions.hidden = false;
      confirm.disabled = false;
      const n = next.legs.length;
      review.textContent = `Review ${n} ${n === 1 ? "order" : "orders"}`;
      review.hidden = false;
      trace();
    }
    form.addEventListener("submit", async event => {
      event.preventDefault();
      if (pending) return;
      clearDraft();
      const personal = useKey.checked;
      let keyForPreview = personal ? key.value : undefined;
      key.value = "";
      if (!updateMode()) return say(byId("dispatchModeNote").textContent, "error");
      if (personal && !keyForPreview) {
        say("Enter your OpenAI API key for this preview.", "error");
        key.focus();
        return;
      }
      if (!request.value.trim()) {
        say("Enter a delivery request or choose an example below.", "error");
        request.focus();
        return;
      }
      let parsed;
      if (apiMode.checked || personal) {
        const job = new AbortController();
        pending = job;
        form.setAttribute("aria-busy", "true");
        preview.disabled = true;
        key.disabled = true;
        say("Preparing your API draft…");
        try {
          const response = window.LoadWiseDispatchAPI.parse(request.value, batch.catalog(),
            personal ? {signal:job.signal, personalKey:keyForPreview} : {signal:job.signal});
          keyForPreview = undefined;
          parsed = await response;
        } catch {
          parsed = {ok:false, message:"The API request failed. Try again or select Local AI."};
        }
        if (pending !== job) return;
        pending = null;
        form.removeAttribute("aria-busy");
        updateMode();
      } else {
        parsed = language.parse(request.value, batch.catalog());
      }
      if (!parsed.ok) return showFailure(parsed);
      const next = batch.preview(parsed.legs);
      if (!next.ok) return showFailure(next);
      drawPreview(next);
    });
    request.addEventListener("input", () => {
      const hadDraft = Boolean(draft || pending);
      stopRequest();
      clearDraft();
      say(hadDraft ? "Request changed. Preview the new assignments." : "");
    });
    for (const radio of panel.querySelectorAll('[name="dispatchMode"]')) {
      radio.addEventListener("change", () => { key.value = ""; stopRequest(); clearDraft(); say(""); });
    }
    key.addEventListener("input", () => {
      clearDraft(); say("");
      preview.disabled = !key.value || Boolean(pending);
    });
    key.addEventListener("keydown", event => {
      if (event.key === "Enter") { event.preventDefault(); if (!preview.disabled) preview.focus(); }
    });
    request.addEventListener("keydown", event => {
      if (event.key !== "Enter" || event.shiftKey || event.isComposing || event.keyCode === 229) return;
      event.preventDefault();
      byId("dispatchComposeForm").requestSubmit();
    });
    for (const button of panel.querySelectorAll("[data-example]")) {
      button.addEventListener("click", () => {
        request.value = examples[button.dataset.example];
        request.dispatchEvent(new Event("input", {bubbles:true}));
        request.focus();
      });
    }
    byId("dispatchCancel").addEventListener("click", () => {
      if (form.hidden) return close();
      clearDraft();
      say("Draft cancelled.");
      request.focus();
    });
    confirm.addEventListener("click", () => {
      if (!draft || confirm.disabled) return;
      const current = draft;
      confirm.disabled = true;
      const result = batch.confirm(current.token);
      draft = null;
      clearDraft();
      if (!result.ok) {
        if (form.hidden) return quickError(result);
        showFailure(result);
        byId("dispatchPreview").focus();
        return;
      }
      if (form.hidden) {
        close(false);
        fullFloor();
        const source = byId("motionSource");
        byId("motionMonitor").open = true;
        source.value = "moving";
        source.dispatchEvent(new Event("change", {bubbles:true}));
        map.scrollIntoView({block:"center"});
        source.focus({preventScroll:true});
        return;
      }
      const sent = result.orders.map(order => {
        const leg = current.legs.find(l => l.vehicle === order.vehicle);
        return "#" + order.order + " " + leg.vehicleName + " → " + leg.destinationName;
      });
      say("Orders sent. " + sent.join(" · "), "sent");
      request.value = "";
      byId("dispatchClose").focus();
    });
    panel.addEventListener("keydown", event => {
      // A held key can follow focus from the preset or review button.
      if (event.repeat && event.key === "Enter" && event.target.matches("button")) event.preventDefault();
      if (event.key === "Escape" && !event.isComposing) { event.preventDefault(); close(); }
    });
    window.dispatchEvent(new Event("loadwise:composer-ready"));
    return true;
  }
  window.installFleetDispatchComposer = install;
  // A signed map may install its delivery controls after the extension script.
  if (!install()) {
    const pending = new MutationObserver(() => { if (install()) pending.disconnect(); });
    pending.observe(document.documentElement, {childList:true, subtree:true});
    window.addEventListener("loadwise:batch-ready", () => { if (install()) pending.disconnect(); }, {once:true});
  }
})();
