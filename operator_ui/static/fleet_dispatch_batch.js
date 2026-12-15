/* Plan against the current map. Only confirm() can issue recorded fleet orders. */
(() => {
  "use strict";
  const idleStates = new Set(["Ready", "Arrived", "Placed", "QNX hold", "Live hold"]);
  const failure = (code, message) => ({ok:false, code, message});

  function createBatch({model, stations, cargo, manifest, desk, active, epoch, gate, live, requesting, roadIssue, refresh, showPaths}) {
    const loads = new Map(cargo.loads.map(load => [load.id, load]));
    const tasks = new Map(Object.entries(desk.stationOptions).map(([id, destinations]) => {
      const load = loads.get(desk.manifestCargo(id));
      return [id, {
        id, label:desk.isVisit(id) ? "Scout visit" : load.name, mass_kg:load.mass_kg,
        destinations, kinds:desk.isVisit(id) ? ["scout"] : load.vehicles, cargoId:load.id
      }];
    }));
    let pending = null;
    let revision = 0;

    function available(actor) {
      return idleStates.has(actor.state) && !actor.plan && !actor.handling && !actor.load &&
        !actor.operatorStop && !requesting(actor.id);
    }

    function catalog() {
      return {
        stations:Array.from(stations.values(), ({id, name, department}) => ({id, name, department})),
        vehicles:Array.from(model.actors.values(), actor => ({
          id:actor.id, name:actor.name, code:actor.code, kind:actor.kind, station:actor.station,
          available:available(actor)
        })),
        tasks:Array.from(tasks.values(), task => ({
          id:task.id, label:task.label, mass_kg:task.mass_kg, destinations:[...task.destinations]
        }))
      };
    }

    function modeIssue() {
      if (!active()) return failure("inactive", "Open the fleet map to preview these deliveries.");
      if (live()) return failure("live", "The live QNX bridge admits one order at a time. Use New delivery for this shift.");
      return null;
    }

    function candidate(task, dest, actor, opened) {
      if (!actor || !task.kinds.includes(actor.kind) || !available(actor) || actor.station === dest.station) return null;
      const route = model.record(actor.id, dest.station, opened);
      if (route?.decision !== "ADMIT" || !Number.isInteger(route.seq) ||
          !Number.isFinite(route.distance_m) || !Array.isArray(route.xy_m) || route.xy_m.length < 2 ||
          route.xy_m.length !== route.waypoints?.length || roadIssue(route.xy_m, actor.radius)) return null;
      const ticket = manifest(cargo, actor, stations.get(dest.station), {
        cargo_id:task.cargoId, shelf_level:dest.shelf || "approach", reference:""
      });
      if (!ticket.ok || model.cargoIssue(actor, ticket)) return null;
      return {
        vehicle:actor.id, vehicleName:actor.name, origin:actor.station, originName:desk.target(actor.station).label,
        destination:dest.station, destinationName:dest.label, target:dest.shelf ? dest.station + "-" + dest.shelf : dest.station,
        loadName:task.label, mass_kg:ticket.mass_kg, task:task.id, ticket, seq:route.seq, distance:route.distance_m,
        previousOrder:actor.job?.ordinal, xy:route.xy_m
      };
    }

    function receiverIssue(jobs) {
      const destinations = new Set(), stock = new Map(model.receiverStock);
      for (const actor of model.actors.values()) {
        if (actor.job && (actor.plan || actor.load || actor.handling || actor.state === "Waiting")) {
          destinations.add(actor.job.route.destination);
        }
      }
      // Canonical pickup consumes the first matching load at the origin.
      // Apply the same reservations on a copy so simultaneous returns can free their receivers.
      for (const job of jobs) {
        if (destinations.has(job.destination)) {
          return failure("receiver", job.destinationName + " is already assigned. Choose a separate destination for each vehicle.");
        }
        destinations.add(job.destination);
        if (!job.ticket.mass_kg) continue;
        for (const [key, item] of stock) {
          if (item.station === job.origin && item.cargo_id === job.ticket.cargo_id) { stock.delete(key); break; }
        }
      }
      for (const job of jobs) {
        const ticket = job.ticket;
        if (ticket.mass_kg && stock.has(job.destination + "/" + (ticket.shelf_level || ticket.target_kind))) {
          return failure("receiver", job.destinationName + " already holds cargo. Move it or choose another receiver.");
        }
      }
      return null;
    }

    function discard() {
      if (pending) showPaths?.([]);
      pending = null;
    }

    // Take the closest eligible truck that still leaves a valid truck for every
    // subsequent job. A generic first request must not consume an explicitly named second truck.
    function assign(options, chosen, result) {
      if (chosen.length === options.length) {
        result.issue = receiverIssue(chosen);
        return result.issue ? null : chosen;
      }
      for (const job of options[chosen.length]) {
        if (chosen.some(current => current.vehicle === job.vehicle)) continue;
        const group = assign(options, [...chosen, job], result);
        if (group) return group;
      }
      return null;
    }

    function preview(legs) {
      discard();
      const issue = modeIssue();
      if (issue) return issue;
      if (!Array.isArray(legs) || !legs.length || legs.length > model.actors.size) {
        return failure("unsupported", "Use one destination per vehicle, up to " + model.actors.size + " vehicles.");
      }
      const options = [];
      const opened = gate();
      for (const leg of legs) {
        const task = tasks.get(leg?.task);
        if (!task || !task.destinations.includes(leg.destination) ||
            (leg.mass_kg != null && leg.mass_kg !== task.mass_kg)) {
          return failure("unsupported", "Choose a registered load and one of its receiving stations.");
        }
        const dest = desk.target(leg.destination);
        const actors = leg.vehicle != null ? [model.actors.get(leg.vehicle)] : [...model.actors.values()];
        const choices = actors.map(actor => candidate(task, dest, actor, opened)).filter(Boolean)
          .sort((a,b) => a.distance - b.distance);
        if (!choices.length) {
          const name = leg.vehicle ? model.actors.get(leg.vehicle)?.name || "That vehicle" : "No available vehicle";
          return failure("unavailable", name + (leg.vehicle ? " cannot take " : " can take ") +
            task.label + " to " + dest.label + " on an admitted route.");
        }
        options.push(choices);
      }
      const result = {};
      const jobs = assign(options, [], result);
      if (!jobs) return result.issue || failure("unavailable", "These jobs need the same available vehicle. Change a job or send a smaller group.");
      const token = ++revision;
      pending = {jobs, token, opened, generation:epoch()};
      showPaths?.(jobs.map(({vehicle, seq, xy}) => ({vehicle, seq, xy})));
      // Return fresh view objects. Editing the preview cannot change the accepted order.
      return {ok:true, token, legs:jobs.map(({vehicle,vehicleName,origin,originName,destination,destinationName,
        task,loadName,mass_kg,seq,distance}) => ({vehicle,vehicleName,origin,originName,destination,destinationName,task,loadName,mass_kg,seq,distance}))};
    }

    function confirm(token) {
      const plan = pending;
      if (!plan || token !== plan.token) return failure("stale", "Preview the orders again before sending.");
      discard();
      const issue = modeIssue();
      if (issue) return issue;
      const stale = () => failure("stale", "The fleet or gate changed. Preview again to see which vehicles can go.");
      if (plan.generation !== epoch() || plan.opened !== gate()) return stale();
      const checked = [];
      for (const job of plan.jobs) {
        const next = candidate(tasks.get(job.task), desk.target(job.target), model.actors.get(job.vehicle), plan.opened);
        if (!next || next.origin !== job.origin || next.previousOrder !== job.previousOrder || next.seq !== job.seq) return stale();
        checked.push(next);
      }
      const occupied = receiverIssue(checked);
      if (occupied) return occupied;
      let orders;
      try { orders = model.dispatchRecordedBatch(checked, plan.opened); }
      catch { return failure("route", "A route changed before dispatch. Preview the group again."); }
      refresh();
      return {ok:true, orders, message:orders.length === 1 ? "1 order sent." : orders.length + " orders sent."};
    }

    function cancel(token) {
      if (!pending || token !== pending.token) return false;
      discard();
      return true;
    }

    return Object.freeze({catalog, preview, confirm, cancel});
  }

  window.createLoadWiseDispatchBatch = createBatch;
  window.dispatchEvent(new Event("loadwise:batch-module"));
})();
