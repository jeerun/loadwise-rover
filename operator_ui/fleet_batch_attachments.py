"""Connect the public map's sentence composer to the registered fleet scheduler."""


def batch_edits():
    # The scheduler owns the mutable vehicles, receiver inventory and order serial.
    # Commit uses its normal dispatch path. A failed group remains wholly unissued.
    stock_getter = "get stock(){return [...receivers.values()];},get time(){return clock;}"
    transaction = """get receiverStock(){return [...receivers.entries()];},
    dispatchRecordedBatch(jobs, door) {
      const checkpoint = {serial, count:history.length, stock:new Map(receivers)};
      const vehicles = jobs.map(job => [actors.get(job.vehicle), {...actors.get(job.vehicle)}]);
      const orders = [];
      try {
        for (const job of jobs) {
          if (!dispatch(job.vehicle, job.destination, door, null, job.ticket)) {
            throw new Error("The fleet could not accept the group. Preview it again.");
          }
          const row = history.at(-1);
          if (row.decision !== "ADMIT" || row.seq !== job.seq) {
            throw new Error("The route approval has changed. Preview the group again.");
          }
          orders.push({order:row.order, vehicle:row.vehicle, destination:row.to});
        }
      } catch (error) {
        serial = checkpoint.serial;
        history.length = checkpoint.count;
        receivers.clear();
        for (const [key, cargo] of checkpoint.stock) receivers.set(key, cargo);
        for (const [actor, before] of vehicles) {
          for (const key of Object.keys(actor)) if (!(key in before)) delete actor[key];
          Object.assign(actor, before);
        }
        throw error;
      }
      return orders;
    },
    """
    inspection = "  window.squareFleetInspection=info;"
    engine = """
  let draftPaths;
  window.bindLoadWiseBatch = desk => window.createLoadWiseDispatchBatch({
    model, stations, cargo:shipping.fleetCargo, manifest:squareFleetManifest, desk,
    active:() => active, epoch:() => generation, gate:() => $("fleetDoor").value === "open",
    live:() => typeof window.squarePresenterRoute === "function",
    requesting:id => requesting.has(id), roadIssue:(xy,radius) => window.loadWiseFreightRoad?.issue(xy,radius),
    showPaths:jobs => {
      if (!draftPaths && jobs.length) draftPaths = window.loadWiseDraftPaths(layer);
      if (draftPaths) { draftPaths.set(jobs); render(); }
    },
    refresh:() => { paint(true); render(); }
  });"""
    desk_ready = '    window.dispatchEvent(new Event("loadwise:desk-ready"));'
    attach = """    function attachBatch() {
      window.LoadWiseDispatchBatch = window.bindLoadWiseBatch({
        stationOptions, target, manifestCargo, isVisit, vehicleName
      });
      window.dispatchEvent(new Event("loadwise:batch-ready"));
    }
    if (window.createLoadWiseDispatchBatch) attachBatch();
    else window.addEventListener("loadwise:batch-module", attachBatch, {once:true});
"""
    tag = "rackStock?.positionTag();"
    return {stock_getter: transaction + stock_getter, inspection: inspection + engine,
            tag: tag + '\n    draftPaths?.draw(project, perspective || $("fleetCameras")?.dataset.view === "camera");',
            desk_ready: attach + desk_ready}
