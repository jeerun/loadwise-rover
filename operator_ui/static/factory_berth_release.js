/* Reposition an empty, idle carrier through the existing fleet dispatch authority. */
function installFactoryBerthRelease({mount, shift = () => window.squareFleetInspection()}) {
  const get = id => document.getElementById(id);
  const catalog = JSON.parse(get("deliveryCatalog").textContent);
  const stations = new Map(catalog.stations.map(s => [s.id, s]));
  const source = "conveyor";
  const parked = new Set(["Ready", "Arrived", "Placed", "QNX hold", "Live hold"]);
  const status = document.createElement("p"), button = document.createElement("button");
  status.id = "workcellBerthStatus";
  status.setAttribute("role", "status");
  button.id = "workcellClearBerth";
  button.type = "button";
  mount.append(status, button);
  function label(id) {
    const name = get("fleetVehicle").querySelector('option[value="' + id + '"]')?.textContent;
    return name || id;
  }
  function choice() {
    const {vehicles} = shift();
    const vehicle = vehicles.find(v => v.kind === "carrier" && v.station === source);
    if (!vehicle) return {message:"The carrier berth is clear."};
    const name = label(vehicle.id);
    if (!parked.has(vehicle.state)) {
      const target = stations.get(vehicle.target);
      return {message: name + " · " + vehicle.state + (target ? " to " + target.name : "") +
        (vehicle.wait_for ? " · waiting for " + label(vehicle.wait_for) : "") + "."};
    }
    if (vehicle.handling || vehicle.cargo_aboard)
      return {message:name + " holds cargo at B. Complete its handoff to release the berth."};
    const open = get("fleetDoor").value === "open";
    const reserved = new Set();
    for (const other of vehicles) if (other.id !== vehicle.id) {
      reserved.add(other.station);
      if (other.target && !parked.has(other.state)) reserved.add(other.target);
    }
    const routes = catalog.routes.filter(([kind, from, to, gate]) =>
      kind === vehicle.kind && from === source && gate === open && !reserved.has(to));
    const to = routes.sort((a,b) => a[4] - b[4])[0]?.[2];
    if (!to) return {message:name + " occupies B. No unoccupied destination has an admitted route."};
    return {id:vehicle.id, to, message:name + " is parked at B. Move it empty so the next carrier can dock.",
      action:"Move " + name + " to " + stations.get(to).name + " · " + stations.get(to).department};
  }
  function refresh() {
    const next = choice();
    if (status.textContent !== next.message) status.textContent = next.message;
    button.hidden = !next.id;
    if (next.id && button.textContent !== next.action) button.textContent = next.action;
  }
  function setControl(id, value) {
    const field = get(id);
    if (field.value === value) return;
    field.value = value;
    if (field.value === value)
      field.dispatchEvent(new Event(id === "fleetLoadReference" ? "input" : "change", {bubbles:true}));
  }
  button.onclick = () => {
    const next = choice();
    if (!next.id || next.action !== button.textContent) {refresh();return;}
    const selected = get("fleetVehicle").value, destination = get("fleetDestination").value;
    setControl("fleetVehicle", next.id);
    const cargo = get("fleetCargo").value, reference = get("fleetLoadReference").value;
    setControl("fleetLoadReference", "");
    setControl("fleetCargo", "travel");
    setControl("fleetDestination", next.to);
    const assign = get("fleetAssign");
    if (!assign.disabled && get("fleetVehicle").value === next.id && get("fleetDestination").value === next.to &&
        get("fleetCargo").value === "travel") assign.click();
    // Restore the two operators' drafts after the existing dispatcher has captured the manifest.
    setControl("fleetCargo", cargo);
    setControl("fleetLoadReference", reference);
    setControl("fleetVehicle", selected);
    setControl("fleetDestination", destination);
    refresh();
  };
  refresh();
  return {refresh};
}
