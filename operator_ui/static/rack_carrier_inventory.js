  // One inventory and one F-RT. A direct relay temporarily uses the empty
  // stand area as a clear turning pad. Keep the original cargo instance.
  function relaySource(id, expected) {
    if (relay || active || freightClaims.size) return deny("busy","Finish the current rack or freight job first.");
    const from=locations.get(id);
    if (from?.kind!=="slot" || !from.cargo_id || from.reserved_by || from.cargo_id!==expected)
      return deny("inventory","This bay has changed. Choose an occupied bay again.");
    if ([...locations.values()].some(p=>p.kind==="stand" && (p.cargo_id||p.reserved_by)))
      return deny("stand","Return the stand loads to a shelf first. Direct transfer needs the clear aisle.");
    const parcel=parcels.get(expected);
    if (!fits(from,parcel)) return deny("clearance","The current pallet cannot leave this bay.");
    return {ok:true, source:describePlace(from), plan:copy(plan), rest:copy(rest), forkOffset, northLane,
      crossoverX, palletHeight, riseSpeed:loadedRaiseSpeed(parcel.load), elevated:policy.elevated_speed_fraction};
  }
  function reserveRelay(id, expected, ticket) {
    const decision=relaySource(id,expected);
    if (!decision.ok || !ticket) return false;
    locations.get(id).reserved_by=ticket;
    relay={ticket,from:id,cargo_id:expected,picked:false,on_forks:false,vehicle_xy_m:[...rest.xy],
      vehicle_heading_rad:Math.PI/2,mast_m:rest.mast,cargo_center_xyz_m:decision.source.cargo_center_xyz_m,cargo_yaw_rad:0};
    revision++;notify();return true;
  }
  function trackRelay(ticket, pose) {
    if (!relay || relay.ticket!==ticket) return false;
    requireValue(pose.vehicle_xy_m.length===2 && pose.cargo_center_xyz_m.length===3 &&
      [...pose.vehicle_xy_m,...pose.cargo_center_xyz_m,pose.mast_m,pose.vehicle_heading_rad,pose.cargo_yaw_rad].every(finite) &&
      pose.mast_m>=0 && pose.mast_m<=plan.maximum_mast_travel_m && (!relay.picked||pose.picked),"Invalid relay pose");
    const changed=relay.picked!==pose.picked || relay.on_forks!==pose.on_forks;
    if (pose.picked) locations.get(relay.from).cargo_id=null;
    Object.assign(relay,{vehicle_xy_m:[...pose.vehicle_xy_m],mast_m:pose.mast_m,vehicle_heading_rad:pose.vehicle_heading_rad,
      steer_rad:[...pose.steer_rad],roll_rad:[...pose.roll_rad],
      cargo_center_xyz_m:[...pose.cargo_center_xyz_m],cargo_yaw_rad:pose.cargo_yaw_rad,picked:pose.picked,on_forks:pose.on_forks});
    if (changed) {revision++;notify();}
    return true;
  }
  function receiveRelay(ticket) {
    if (!relay || relay.ticket!==ticket || !relay.picked || relay.on_forks) return false;
    const from=locations.get(relay.from);
    if (from.cargo_id || from.reserved_by!==ticket) return false;
    from.reserved_by=null;handedOff.add(relay.cargo_id);
    rest={xy:[...relay.vehicle_xy_m],mast:relay.mast_m,roll_rad:[...relay.roll_rad]};
    relay=null;revision++;notify();return true;
  }
