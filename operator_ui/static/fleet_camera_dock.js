// These views follow the browser fleet's current poses. Changing a camera never selects or dispatches a vehicle.
window.installFleetCameraDock = function installFleetCameraDock() {
  const map = document.getElementById("map");
  if (!map || document.getElementById("fleetCameras")) return;
  const desktop = matchMedia("(min-width: 1080px) and (any-hover: hover)");
  const names = new Map(Array.from(document.getElementById("fleetVehicle").options, o => [o.value, o.text]));
  const dock = document.createElement("section");
  dock.id = "fleetCameras";
  dock.dataset.view = "map";
  dock.dataset.vehicle = "";
  dock.setAttribute("aria-label", "Vehicle cameras");
  dock.innerHTML = `<div class="cameraDockStrip">
    <button id="fleetCameraBrowse" type="button" aria-controls="fleetCameraView" aria-expanded="false"><i aria-hidden="true"></i>Vehicle cameras</button>
    <div id="fleetCameraPreviews" aria-label="Moving vehicle previews"></div>
  </div>
  <section id="fleetCameraView" hidden aria-label="Vehicle front camera">
    <header class="cameraViewHead">
      <div><strong id="fleetCameraName"></strong><span>Front camera · Browser simulation</span></div>
      <button id="fleetCameraRestore" type="button">Restore map</button>
    </header>
    <div class="cameraViewBody">
      <div class="cameraPicture"><canvas id="fleetCameraPicture" aria-labelledby="fleetCameraName"></canvas><span class="cameraFallback" role="status"></span></div>
      <div id="fleetCameraMonitor"></div>
    </div>
    <div class="cameraViewBar">
      <button id="fleetCameraBack" type="button" aria-label="Return to factory map" title="Return to factory map">
        <canvas id="fleetCameraMapPreview" width="192" height="108" aria-hidden="true"></canvas>
        <span class="cameraMapCaption"><span aria-hidden="true">←</span> Map</span>
      </button>
      <div id="fleetCameraVehicles" role="group" aria-label="Choose a vehicle camera"></div>
    </div>
  </section>`;
  map.append(dock);
  const strip = dock.querySelector(".cameraDockStrip");
  const browse = dock.querySelector("#fleetCameraBrowse");
  const previews = dock.querySelector("#fleetCameraPreviews");
  const viewer = dock.querySelector("#fleetCameraView");
  const picture = dock.querySelector("#fleetCameraPicture");
  const header = dock.querySelector("#fleetCameraName");
  const back = dock.querySelector("#fleetCameraBack");
  const overhead = dock.querySelector("#fleetCameraMapPreview");
  const switcher = dock.querySelector("#fleetCameraVehicles");
  const switches = new Map();
  const tiles = new Map();
  const covered = new Set();
  let viewed = "", opener = null, timer, nextPaint, visible = false;
  let lensDeadline = 0;
  let mapSampleAt = -Infinity, frozenMap = "";
  const movingCount = document.getElementById("shiftMoving");
  function text(node, value) {
    if (node.textContent !== value) node.textContent = value;
  }
  function status(actor, paused) {
    if (paused && actor.state === "Moving") return "Paused";
    if (actor.state === "Ready") return "Idle";
    return actor.state;
  }
  function selectCamera(id, trigger) {
    if (!names.has(id) || !desktop.matches) return;
    if (!viewed) {
      opener = trigger;
      for (const el of map.children) {
        if (el !== dock && el.id !== "motionMonitor" && !el.inert) { el.inert = true; covered.add(el); }
      }
      strip.hidden = true;
      viewer.hidden = false;
      browse.setAttribute("aria-expanded", "true");
      dock.dataset.view = "camera";
      mapSampleAt = -Infinity;
      frozenMap = "";
      overhead.dataset.mapStatus = "pending";
    }
    viewed = id;
    dock.dataset.vehicle = id;
    picture.dataset.cameraVehicle = id;
    // An old actor's frame cannot stand in for the newly requested view.
    picture.dataset.cameraStatus = "pending";
    text(header, names.get(id));
    switches.forEach((button, vehicle) => button.setAttribute("aria-pressed", String(vehicle === id)));
    document.dispatchEvent(new CustomEvent("loadwise:camera-vehicle", {detail:{vehicle:id}}));
    if (trigger && !switcher.contains(trigger)) back.focus({preventScroll:true});
    refresh();
  }
  function returnToMap(restoreFocus) {
    viewed = "";
    dock.dataset.vehicle = "";
    dock.dataset.view = "map";
    viewer.hidden = true;
    strip.hidden = false;
    browse.setAttribute("aria-expanded", "false");
    covered.forEach(el => { el.inert = false; });
    covered.clear();
    document.dispatchEvent(new CustomEvent("loadwise:camera-vehicle", {detail:{vehicle:null}}));
    if (restoreFocus) {
      const target = opener?.isConnected && desktop.matches ? opener : desktop.matches ? browse : document.getElementById("whole");
      target?.focus({preventScroll:true});
    }
    opener = null;
  }
  for (const [id, name] of names) {
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.cameraSwitch = id;
    button.setAttribute("aria-pressed", "false");
    button.innerHTML = "<strong></strong><small></small>";
    text(button.firstElementChild, name);
    button.onclick = () => selectCamera(id, button);
    switcher.append(button);
    switches.set(id, button);
  }
  function addTile(actor) {
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.cameraPreview = actor.id;
    button.setAttribute("aria-label", "Open " + names.get(actor.id) + " front camera");
    button.setAttribute("aria-controls", viewer.id);
    button.innerHTML = '<div class="cameraPicture"><canvas width="208" height="117" aria-hidden="true"></canvas><span class="cameraFallback"></span><small class="cameraTileState" hidden>Paused</small></div><span class="cameraTileName"></span>';
    button.querySelector("canvas").dataset.cameraVehicle = actor.id;
    text(button.lastElementChild, names.get(actor.id));
    button.onclick = () => selectCamera(actor.id, button);
    previews.append(button);
    tiles.set(actor.id, button);
    return button;
  }
  function render(views, paused) {
    if (!views.length) return true;
    const pending = views.filter(({canvas}) => !paused || canvas.dataset.frozen !== "true" || canvas.dataset.cameraStatus !== "ready");
    if (pending.length) {
      try {
        window.renderFleetVehicleCameras?.(pending);
      } catch {
        // The map and its controls remain usable if drawing a secondary view fails.
        for (const {canvas} of pending) {
          canvas.dataset.cameraStatus = "unavailable";
          delete canvas.dataset.cameraSample;
        }
      }
    }
    for (const {canvas} of pending) {
      const ready = canvas.dataset.cameraStatus === "ready";
      canvas.dataset.frozen = String(ready && paused);
      text(canvas.nextElementSibling, ready ? "" : "Camera unavailable");
    }
    return views.every(({canvas}) => canvas.dataset.cameraStatus === "ready");
  }
  function animateLens(now) {
    if (now + 1 >= lensDeadline) refresh();
    else nextPaint = requestAnimationFrame(animateLens);
  }
  function refresh() {
    clearTimeout(timer);
    cancelAnimationFrame(nextPaint);
    const active = desktop.matches && document.body.matches('[data-fleet="true"]:not([data-photo="true"])');
    if (!active && viewed) returnToMap(dock.contains(document.activeElement));
    if (!active || !visible || document.hidden) return;
    // The existing fleet counter wakes this dock when the first vehicle departs.
    if (!viewed && !tiles.size && movingCount?.textContent === "0") return;
    const scene = window.fleetVehicleCameraScene?.();
    const paused = Boolean(scene?.paused());
    const views = [];
    for (const actor of scene?.actors.values() || []) {
      const vehicle = actor.id;
      const moving = actor.state === "Moving";
      const tile = tiles.get(vehicle);
      if (moving && !viewed) {
        const button = tile || addTile(actor);
        button.querySelector(".cameraTileState").hidden = !paused;
        views.push({vehicle, canvas:button.querySelector("canvas")});
      } else if (!moving && tile) {
        if (tile.contains(document.activeElement)) browse.focus({preventScroll:true});
        tile.remove();
        tiles.delete(vehicle);
      }
      if (viewed) {
        const button = switches.get(vehicle);
        if (button) {
          text(button.lastElementChild, status(actor, paused));
          button.dataset.moving = String(moving && !paused);
        }
      }
    }
    if (viewed) {
      const timestamp = performance.now();
      const mapView = paused ? [scene?.selected(), document.getElementById("fleetSection")?.value,
        document.getElementById("diagram").hidden, map.clientWidth, map.clientHeight].join("/") : "";
      if (timestamp - mapSampleAt >= 250 && (!paused || mapView !== frozenMap || overhead.dataset.mapStatus !== "ready")) {
        mapSampleAt = timestamp;
        frozenMap = mapView;
        try {
          if (!window.renderFleetMapThumbnail?.(overhead)) overhead.dataset.mapStatus = "unavailable";
        } catch {
          overhead.dataset.mapStatus = "unavailable";
        }
      }
      const rect = picture.getBoundingClientRect();
      const scale = Math.min(devicePixelRatio || 1, 1440 / Math.max(1,rect.width), 810 / Math.max(1,rect.height));
      const width = Math.max(1, Math.round(rect.width * scale));
      const height = Math.max(1, Math.round(rect.height * scale));
      if (picture.width !== width || picture.height !== height) {
        picture.width = width;
        picture.height = height;
        picture.dataset.frozen = "false";
      }
      views.push({vehicle:viewed, canvas:picture});
    }
    const ready = render(views, paused);
    if (ready && viewed && !paused) {
      // Preserve frame phase on fast displays and drop missed frames. The rig
      // always supplies the current pose, even after a slow frame or tab switch.
      lensDeadline = Math.max(performance.now(), lensDeadline + 1000 / 60);
      nextPaint = requestAnimationFrame(animateLens);
    } else {
      lensDeadline = 0;
      timer = setTimeout(refresh, !ready ? 900 : paused || !views.length ? 350 : 170);
    }
  }
  browse.onclick = () => selectCamera(window.fleetVehicleCameraScene?.()?.selected() || document.getElementById("fleetVehicle").value, browse);
  back.onclick = () => { returnToMap(true); refresh(); };
  dock.querySelector("#fleetCameraRestore").onclick = () => {
    returnToMap(false);
    document.getElementById("mapSizeToggle").click();
    refresh();
  };
  document.addEventListener("keydown", event => {
    if (viewed && event.key === "Escape" && !event.defaultPrevented && !event.target.closest("select") && !document.querySelector("dialog[open]")) {
      event.preventDefault();
      event.stopImmediatePropagation();
      returnToMap(true);
      refresh();
    }
  }, true);
  new IntersectionObserver(entries => {
    visible = entries[0].isIntersecting;
    refresh();
  }).observe(map);
  // A fleet can be entered again in the same document after a visit to another map mode.
  new MutationObserver(refresh).observe(document.body, {attributes:true, attributeFilter:["data-fleet","data-photo"]});
  if (movingCount) new MutationObserver(refresh).observe(movingCount, {childList:true,characterData:true,subtree:true});
  document.addEventListener("visibilitychange", refresh);
  desktop.addEventListener("change", refresh);
  dock.dataset.ready = "true";
};

