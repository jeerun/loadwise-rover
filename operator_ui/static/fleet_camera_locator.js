// The return-map button paints the surveyed camera frame and its vehicle together.
// Positions are normalized in the map viewport before the thumbnail adds letterboxing.
function captureCameraLocator(vehicle, project, width, height) {
  const scene = window.fleetVehicleCameraScene?.();
  const actor = scene?.active() && scene.actors.get(vehicle);
  if (!actor || !width || !height) return null;
  const [x, y] = actor.xy;
  const point = project(x, y), ahead = project(x + Math.cos(actor.angle), y + Math.sin(actor.angle));
  if (!point || !ahead) return null;
  return {
    vehicle, xy_m: [x, y], heading_rad: actor.angle, time_s: scene.clock(),
    uv: [point[0] / width, point[1] / height],
    forward: [(ahead[0] - point[0]) / width, (ahead[1] - point[1]) / height]
  };
}

function paintCameraLocator(ctx, sample, x, y, width, height) {
  if (!sample) return null;
  const {vehicle, xy_m, heading_rad, time_s, uv, forward} = sample;
  const point = [x + uv[0] * width, y + uv[1] * height];
  const inside = uv.every(value => value >= 0 && value <= 1);
  const bearing_rad = Math.atan2(forward[1] * height, forward[0] * width);
  if (inside) {
    ctx.save();
    ctx.beginPath();
    ctx.rect(x, y, width, height);
    ctx.clip();
    ctx.translate(...point);
    ctx.rotate(bearing_rad);
    ctx.beginPath();
    ctx.moveTo(10, 0);
    ctx.lineTo(-6, -6.5);
    ctx.lineTo(-3.5, 0);
    ctx.lineTo(-6, 6.5);
    ctx.closePath();
    ctx.lineJoin = "round";
    ctx.lineWidth = 3;
    ctx.strokeStyle = "#102528";
    ctx.stroke();
    ctx.fillStyle = "#71f4d2";
    ctx.fill();
    ctx.restore();
  }
  return {vehicle, xy_m, heading_rad, time_s, inside, point, bearing_rad};
}
