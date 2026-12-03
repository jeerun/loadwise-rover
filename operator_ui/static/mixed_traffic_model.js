// A local kinematic study on the surveyed Packing approach. Metres, seconds,
// +X east, +Y north. All dimensions and motion limits are design assumptions.
globalThis.LoadWiseMixedTraffic = (() => {
  const robot = Object.freeze({lengthM: 1.10, widthM: .60, heightM: .76,
    startY: 10.85, endY: 16.12, cruiseMps: .72, accelMps2: .56, brakeMps2: .64});
  const truck = Object.freeze({lengthM: 3.60, widthM: 1.50, heightM: 2.00,
    startX: 44, endX: 56.50, cruiseMps: 1.25, brakeMps2: .80});
  const config = Object.freeze({version: "mixed-traffic/1", crossingX: 49.50, laneY: 13.80,
    stopBarY: 12.65, stopMarginM: .10, clearanceM: .35, confirmS: .35,
    detectionX: 46.60, robot, truck});
  const durationS = 16;
  const modes = Object.freeze(["crossing", "clear", "blind"]);
  const stoppingDistance = (v, decel) => v * v / (2 * decel);
  const stopY = config.stopBarY - config.stopMarginM - robot.lengthM / 2;
  const robotBrakeDistance = stoppingDistance(robot.cruiseMps, robot.brakeMps2);
  const brakeAtS = (stopY - robotBrakeDistance - robot.startY) / robot.cruiseMps;
  const brakeDurationS = robot.cruiseMps / robot.brakeMps2;
  const stoppedAtS = brakeAtS + brakeDurationS;
  const truckBrakeAtS = (truck.endX - truck.startX -
    stoppingDistance(truck.cruiseMps, truck.brakeMps2)) / truck.cruiseMps;

  // The sensor occupies the crossing when the truck nose enters the approach
  // beam. Release requires the rear to clear the carrier's far side plus buffer.
  const tailLimitX = config.crossingX + robot.widthM / 2 + config.clearanceM;
  const tailClearAtS = (tailLimitX + truck.lengthM / 2 - truck.startX) / truck.cruiseMps;
  const detectedAtS = (config.detectionX - truck.lengthM / 2 - truck.startX) / truck.cruiseMps;

  function checkMode(mode) {
    if (!modes.includes(mode)) throw new RangeError("Unknown mixed-traffic mode");
  }
  function signalAt(t, mode) {
    if (mode === "blind") return "unknown";
    if (mode === "clear" || t < detectedAtS) return "clear";
    if (t < tailClearAtS) return "occupied";
    return t < tailClearAtS + config.confirmS ? "confirming" : "clear";
  }
  function summary(mode = "crossing") {
    checkMode(mode);
    const yieldRequired = signalAt(brakeAtS, mode) !== "clear";
    const releaseAtS = mode === "crossing" ? tailClearAtS + config.confirmS : null;
    // Without an occupied or unknown observation the carrier maintains cruise.
    // After a hold it must regain speed before finishing the same dock approach.
    const clearDockBrakeS = (robot.endY - robotBrakeDistance - robot.startY) / robot.cruiseMps;
    const regainS = robot.cruiseMps / robot.accelMps2;
    const regainM = .5 * robot.accelMps2 * regainS * regainS;
    let dockBrakeAtS = clearDockBrakeS;
    if (yieldRequired) {
      dockBrakeAtS = releaseAtS === null ? null : releaseAtS + regainS +
        (robot.endY - robotBrakeDistance - stopY - regainM) / robot.cruiseMps;
    }
    return {mode, detectedAtS: mode === "crossing" ? detectedAtS : null,
      brakeAtS: yieldRequired ? brakeAtS : null, stopAtS: yieldRequired ? stoppedAtS : null,
      tailClearAtS: mode === "crossing" ? tailClearAtS : null, releaseAtS, dockBrakeAtS,
      waitS: yieldRequired ? (releaseAtS === null ? null : releaseAtS - stoppedAtS) : 0,
      arrivalS: dockBrakeAtS === null ? null : dockBrakeAtS + brakeDurationS};
  }
  const schedules = Object.fromEntries(modes.map(mode => [mode, summary(mode)]));

  // Continuous position and velocity at each boundary, including the delivery dock.
  function carrierAt(t, schedule) {
    const v = robot.cruiseMps, a = robot.brakeMps2;
    if (schedule.arrivalS !== null && t >= schedule.arrivalS)
      return {y: robot.endY, speedMps: 0, phase: "arrived"};
    if (schedule.dockBrakeAtS !== null && t >= schedule.dockBrakeAtS) {
      const left = schedule.arrivalS - t;
      return {y: robot.endY - .5 * a * left * left, speedMps: a * left, phase: "docking"};
    }
    if (schedule.releaseAtS !== null && t >= schedule.releaseAtS) {
      const elapsed = t - schedule.releaseAtS, ramp = Math.min(elapsed, v / robot.accelMps2);
      return {y: stopY + .5 * robot.accelMps2 * ramp * ramp + v * (elapsed - ramp),
        speedMps: robot.accelMps2 * ramp, phase: "crossing"};
    }
    if (schedule.stopAtS !== null && t >= schedule.stopAtS)
      return {y: stopY, speedMps: 0, phase: "holding"};
    if (schedule.brakeAtS !== null && t >= schedule.brakeAtS) {
      const left = schedule.stopAtS - t;
      return {y: stopY - .5 * a * left * left, speedMps: a * left, phase: "braking"};
    }
    const y = robot.startY + v * t;
    return {y, speedMps: v, phase: y + robot.lengthM / 2 >= config.stopBarY ? "crossing" : "approach"};
  }
  function truckAt(t) {
    const left = Math.max(0, truckBrakeAtS + truck.cruiseMps / truck.brakeMps2 - t);
    const cruise = t < truckBrakeAtS;
    return {x: cruise ? truck.startX + truck.cruiseMps * t : truck.endX - .5 * truck.brakeMps2 * left * left,
      y: config.laneY, yaw: 0, speedMps: cruise ? truck.cruiseMps : truck.brakeMps2 * left,
      lengthM: truck.lengthM, widthM: truck.widthM, heightM: truck.heightM};
  }
  function reason(phase, signal) {
    if ((phase === "braking" || phase === "holding") && signal === "unknown")
      return "Crossing observation unavailable. Hold behind the stop bar.";
    if (signal === "confirming") return "Truck tail clear. Confirming the empty crossing.";
    switch (phase) {
      case "braking": return "Truck on approach. Brake to the stop bar.";
      case "holding": return "Hold while the truck clears the carrier path.";
      case "crossing": return "Crossing clear. Proceed to Packing.";
      case "docking": return "Brake for the Packing handoff.";
      case "arrived": return "Carrier stopped at Packing.";
      default: return "Approaching the Packing crossing.";
    }
  }
  function sample(time, mode = "crossing") {
    checkMode(mode);
    if (!Number.isFinite(time)) throw new RangeError("Simulation time must be finite");
    const timeS = Math.max(0, Math.min(durationS, time)), signal = signalAt(timeS, mode);
    const {phase, y, speedMps} = carrierAt(timeS, schedules[mode]);
    const carrier = {x: config.crossingX, y, yaw: Math.PI / 2, speedMps,
      lengthM: robot.lengthM, widthM: robot.widthM, heightM: robot.heightM};
    const cab = mode === "clear" ? null : truckAt(timeS);
    let clearanceM = null;
    if (cab) {
      const dx = Math.abs(cab.x - carrier.x) - (cab.lengthM + carrier.widthM) / 2;
      const dy = Math.abs(cab.y - carrier.y) - (cab.widthM + carrier.lengthM) / 2;
      clearanceM = dx > 0 || dy > 0 ? Math.hypot(Math.max(0, dx), Math.max(0, dy)) : Math.max(dx, dy);
    }
    return {timeS, mode, phase, reason: reason(phase, signal), signal, mayEnter: signal === "clear",
      gapToBarM: config.stopBarY - (carrier.y + robot.lengthM / 2), clearanceM,
      robot: carrier, truck: cab};
  }
  return Object.freeze({config, modes, durationS, sample, summary});
})();
