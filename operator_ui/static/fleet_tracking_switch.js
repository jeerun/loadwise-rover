// The expanded map and the two-truck desk share their tracking renderer and survey.
window.installFleetTrackingSwitch = function installFleetTrackingSwitch(viewer, picture, refresh) {
  const toggle = viewer.querySelector("[data-track-vehicle]");
  const caption = viewer.querySelector(".cameraViewHead span");
  const fallback = picture.nextElementSibling;
  const exterior = document.createElement("canvas");
  exterior.id = "fleetTrackingPicture";
  exterior.setAttribute("aria-label", "Tracking camera");
  exterior.hidden = true;
  exterior.style.display = "none";
  picture.parentElement.prepend(exterior);
  let active = false, camera, previousId, previousTime, previousWidth, previousHeight;
  function select(enabled) {
    active = enabled;
    exterior.hidden = !enabled;
    picture.hidden = enabled;
    // The dock explicitly displays its canvases, including hidden ones.
    exterior.style.display = enabled ? "" : "none";
    picture.style.display = enabled ? "none" : "";
    picture.dataset.frozen = "false";
    previousId = null;
    toggle.setAttribute("aria-pressed", String(enabled));
    toggle.title = enabled ? "Return to the front camera" : "See this vehicle and its load from outside";
    caption.textContent = enabled ? "Tracking camera · Browser simulation" : "Front camera · Browser simulation";
    viewer.setAttribute("aria-label", enabled ? "Vehicle tracking camera" : "Vehicle front camera");
    fallback.textContent = "";
  }
  toggle.onclick = () => { select(!active); refresh(); };
  window.addEventListener("pagehide", event => { if (!event.persisted) camera?.dispose(); });
  return {
    reset() { if (active) select(false); },
    draw(id) {
      toggle.disabled = !window.createForkliftTrackingCamera;
      if (!active) return null;
      const scene = window.fleetVehicleCameraScene();
      const time = scene.clock(), width = exterior.clientWidth, height = exterior.clientHeight;
      if (id === previousId && time === previousTime && width === previousWidth && height === previousHeight) return true;
      try {
        if (!camera) {
          const site = scene.survey;
          camera = window.createForkliftTrackingCamera(window, exterior, {
            banks:site.banks.map(b => b.bounds_xy_m), portals:site.portals,
            fixtures:site.fixtures.map(f => [...f.center_xy_m, ...f.size_m])
          });
        }
        // The shift clock keeps the observation fixed across pauses and frame-rate changes.
        if (camera.draw(id, time * 1000)) {
          previousId = id; previousTime = time; previousWidth = width; previousHeight = height;
          fallback.textContent = "";
          return true;
        }
      } catch { /* An optional WebGL context can be unavailable. */ }
      exterior.dataset.cameraStatus = "unavailable";
      delete exterior.dataset.cameraSample;
      fallback.textContent = "Tracking camera unavailable. Switch off Track vehicle for the front camera.";
      return false;
    }
  };
};
