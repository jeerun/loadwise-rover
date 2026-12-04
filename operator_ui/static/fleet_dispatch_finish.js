// The factory loader requests this signed fittings bundle once the fleet rigs
// exist. Fit the same trucks as the two-camera desk before the loader continues
// with its final room lighting and metal reflections.
(() => {
  if (window.frameElement?.id === "pairFloor") return;
  function fitTrucks(event) {
    const script = event.target;
    if (!(script instanceof HTMLScriptElement) || script.getAttribute("src") !== "paired-optics.min.js") return;
    document.removeEventListener("load", fitTrucks, true);
    if (!window.fleetVehicleCameraScene?.()?.reg) return;
    // Remove the provisional bare-room reflections. The factory loader binds
    // them again after it has installed the facade, floor and fixtures.
    window.installFleetBayLight?.(window)?.dispose?.();
    window.installPairedScene(window);
    window.installPairedMaterials(window);
    const detail=document.createElement("script");
    detail.src="fleet-dock-surfaces.js";detail.integrity="@DOCK_INTEGRITY@";detail.crossOrigin="anonymous";
    detail.onload=()=>{
      const {T, reg, world}=window.fleetVehicleCameraScene();
      window.finishDockSurfaces(T, reg, world);
    };
    document.head.append(detail);
  }
  document.addEventListener("load", fitTrucks, true);
})();
