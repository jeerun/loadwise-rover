window.installFleetTouchCamera = function (map, names, selectCamera) {
  const button = document.createElement("button");
  button.type = "button";
  button.dataset.touchVehicleCamera = "";
  button.setAttribute("aria-controls", "fleetCameraView");
  button.innerHTML = '<span aria-hidden="true" class="touchCameraIcon"></span><span>Front camera<small></small></span>';
  const caption = button.querySelector("small");
  const selected = () => window.fleetVehicleCameraScene?.()?.selected() || document.getElementById("fleetVehicle").value;
  const updateCaption = () => { caption.textContent = names.get(selected()) || ""; };
  updateCaption();
  new MutationObserver(updateCaption).observe(document.getElementById("fleetMapUnit"), {childList:true});
  button.onclick = () => {
    const vehicle = selected();
    if (!names.has(vehicle)) return;
    document.getElementById("mapSizeToggle").click();
    selectCamera(vehicle, button);
  };
  map.append(button);
  return button;
};
