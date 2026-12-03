/* The factory clock and the governor's route reply are recorded separately. */
function fleetShiftLog(state, sourceMapHash) {
  function phase(row) {
    if (row.cancelled_at != null) return "cancelled";
    if (row.decision === "HOLD") return "held";
    if (row.placed_at != null) return "placed";
    if (row.placement_started_at != null) return "placing";
    if (row.arrived_at != null) return "arrived";
    return "in_progress";
  }
  return {
    schema: "loadwise-shift-log/1",
    source_map_sha256: sourceMapHash,
    clock: "browser_simulation_seconds",
    captured_sim_s: state.time_s,
    orders: state.history.map(row => ({
      order: row.order,
      vehicle: row.vehicle,
      from: row.from,
      to: row.to,
      phase: phase(row),
      qnx: {mode: row.mode, sequence: row.seq, decision: row.decision, run_id: row.run_id,
        ...(row.route_evidence ? {evidence: row.route_evidence} : {})},
      manifest: row.manifest,
      timeline: {
        requested_s: row.requested_at,
        loaded_s: row.loaded_at ?? null,
        arrived_s: row.arrived_at ?? null,
        placement_started_s: row.placement_started_at ?? null,
        placed_s: row.placed_at ?? null,
        cancelled_s: row.cancelled_at ?? null
      },
      placed_height_m: row.placed_height_m ?? null
    })),
    station_inventory: state.station_inventory,
    rack_workcell: state.rack_workcell
  };
}

function installFleetShiftLog(panel, snapshot) {
  const button = document.createElement("button");
  button.type = "button";
  button.id = "saveShiftLog";
  button.textContent = "Save shift log";
  button.addEventListener("click", () => {
    const sourceMapHash = document.getElementById("deliveryEdition").dataset.palletSha256;
    const log = fleetShiftLog(snapshot(), sourceMapHash);
    if (window.factoryWorkcells) log.placement_workcells = window.factoryWorkcells.inspection();
    const file = new Blob([JSON.stringify(log, null, 2) + "\n"], {type: "application/json"});
    const link = document.createElement("a");
    link.href = URL.createObjectURL(file);
    link.download = "loadwise-shift-log.json";
    link.hidden = true;
    panel.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 10000);
  });
  panel.append(button);
}
