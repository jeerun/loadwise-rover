"""Connect the public map's sentence composer to the registered fleet scheduler."""


def batch_edits():
    # The scheduler owns the mutable vehicles, receiver inventory and order serial.
    # Commit uses its normal dispatch path. A failed group remains wholly unissued.
    stock_getter = "get stock(){return [...receivers.values()];},get time(){return clock;}"
    transaction = """get receiverStock(){return [...receivers.entries()];},
    dispatchRecordedBatch(jobs, door) {
      const start=serial, count=history.length, stock=new Map(receivers);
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
        serial = start;
        history.length = count;
        receivers.clear();
        for (const [key, cargo] of stock) receivers.set(key, cargo);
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
    # Preserve newlines and the exact anchors in the signed application. Only
    # remove indentation and spaces around plain arrows in the three blocks.
    transaction, engine, attach = (
        "\n".join(line.lstrip().replace(" => ", "=>") for line in block.split("\n"))
        for block in (transaction, engine, attach)
    )
    tag = "rackStock?.positionTag();"
    return {stock_getter: transaction + stock_getter, inspection: inspection + engine,
            tag: tag + '\n    draftPaths?.draw(project, perspective || $("fleetCameras")?.dataset.view === "camera");',
            desk_ready: attach + desk_ready}


def shift_result_edits():
    # Preserve the archived all-moving view. In the public driving edition,
    # idle fleet tracking switches to the last five *orders*, including holds.
    # The verified request/reply resolver is shared with the original wire log.
    mode = 'monitor.dataset.mode = mode;'
    vehicle = 'monitor.dataset.vehicle = actor.id;'
    context = 'const context = movingOrders ? "moving" : "vehicle";'
    # Gecko gives ESC to native fullscreen before it reaches a modal. Allow
    # the browser to exit native fullscreen, but return to the expanded desk.
    resize = 'if (workspace.classList.contains("mapExpanded")) resize(false);'
    return {
        resize: 'if ($("shiftReport")?.open) $("shiftReport").close(); else ' + resize,
        # A scrolled fleet list becomes a single instrument in the cab.
        # Reveal the new subject once, then leave the operator's scroll alone.
        vehicle: ('if(cameraVehicle&&monitor.dataset.vehicle!==actor.id){'
                  'monitor.parentElement.scrollTop=0;'
                  'monitor.querySelector(".wireEntries")?.scrollTo(0,0);}'
                  + vehicle),
        # The recap reads data-recent. Commit that flag before filling the
        # results so command buttons cannot move on the next telemetry tick.
        mode: (mode + 'const recap=()=>window.trackLoadWiseShift?.(monitor,state,'
               'vehicleName,stationLabel,readFleetExchange,fleetRouteReplyLabel,jobProgress);'
               'if(mode!=="moving")recap();'),
        'const replies = moving.map(record => record.row).filter(fleetRouteReplyLabel);':
            ('const recent=!moving.length&&state.history.length>0;'
             'if(monitor.dataset.recent!==String(recent)){'
             'monitor.dataset.recent=recent;'
             'source.options[1].text=recent?"Latest orders":"In transit";}'
             'recap();const replies=(recent?state.history.slice(-5).reverse():moving.map(r=>r.row)).filter(fleetRouteReplyLabel);'),
        context: 'const context=movingOrders?(container.closest("#motionMonitor").dataset.recent==="true"?"recent":"moving"):"vehicle";',
        'const selectedLabel = movingOrders ?': 'const selectedLabel=context==="recent"?"Latest orders":movingOrders?',
        'Route decisions for vehicles in transit': 'Tracked route decisions',
        'No route replies for vehicles in transit.': 'No matching replies.',
        'fleet.history.slice(-4)': 'fleet.history.slice(-5)',
        'rows.length + " vehicle replies"': 'rows.length + " route replies"',
    }
