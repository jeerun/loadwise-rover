// The annex geometry is local to the north bank. Project it in the dispatch map's survey frame.
window.installPackingFloorPin = function installPackingFloorPin({layer, map, project, site, features}) {
  const bank = site.banks.find(item => item.id === "packing");
  const cable = features.find(item => item.id === "cable-protector");
  const deck = features.find(item => item.id === "receiving-deck");
  if (!bank || !cable || !deck) throw new Error("Missing surveyed Packing D floor features");
  const [east, north] = bank.translation_xy_m;
  const cableProfile = cable.profile_xz_m;
  const worldX = east + (cableProfile[0][0] + cableProfile.at(-1)[0]) / 2;
  const worldY = north + cable.center_y_m;
  const crown = Math.max(...cableProfile.map(point => point[1]));

  const marker = document.createElement("div");
  marker.className = "packingFloorMarker";
  marker.dataset.worldX = worldX;
  marker.dataset.worldY = worldY;
  marker.hidden = true;
  const button = document.createElement("button");
  button.id = "packingFloorPin";
  button.type = "button";
  button.textContent = "Cable & ramp";
  button.setAttribute("aria-label", "Cable & ramp · watch the recorded crossing in Packing D");
  button.setAttribute("aria-haspopup", "dialog");
  button.addEventListener("click", () => window.openPackingFloorCamera("cable", button));
  marker.append(button);
  layer.append(marker);

  let lastX, lastY, lastWidth, lastHeight, pinWidth, pinHeight;
  // A touch breakpoint, text zoom or font change can resize the callout while the map is still.
  const sizeObserver = new ResizeObserver(([entry]) => {
    const size = entry.borderBoxSize?.[0] || entry.borderBoxSize;
    const width = size?.inlineSize ?? button.offsetWidth;
    const height = size?.blockSize ?? button.offsetHeight;
    if (!width || !height) return;
    if (pinWidth !== width || pinHeight !== height) {
      pinWidth = width;
      pinHeight = height;
      lastX = undefined;
    }
  });
  sizeObserver.observe(button, {box: "border-box"});
  function position(sectionId) {
    const xy = (!sectionId || sectionId === "D") && project(worldX, worldY, crown);
    const width = map.clientWidth, height = map.clientHeight;
    if (!xy || xy[0] < 4 || xy[0] > width - 4 || xy[1] < 4 || xy[1] > height - 4) {
      if (!marker.hidden) marker.hidden = true;
      return;
    }
    const [x, y] = xy;
    if (!marker.hidden && x === lastX && y === lastY && width === lastWidth && height === lastHeight) return;
    if (marker.hidden) {
      marker.hidden = false;
      pinWidth = button.offsetWidth;
      pinHeight = button.offsetHeight;
    }
    // Reserve the busy area below the north aisle for destination and vehicle controls.
    const side = x + pinWidth + 16 > width ? "left" : "right";
    const vertical = y < pinHeight + 16 ? "below" : "above";
    if (marker.dataset.side !== side) marker.dataset.side = side;
    if (marker.dataset.vertical !== vertical) marker.dataset.vertical = vertical;
    marker.style.left = x.toFixed(2) + "px";
    marker.style.top = y.toFixed(2) + "px";
    lastX = x;
    lastY = y;
    lastWidth = width;
    lastHeight = height;
  }

  function drawPlan(ctx, projection, scale) {
    ctx.save();
    ctx.setLineDash([]);
    for (const feature of [deck, cable]) {
      const profile = feature.profile_xz_m;
      const yMax = north + feature.center_y_m + feature.width_y_m / 2;
      const [x, y] = projection(east + profile[0][0], yMax);
      const height = feature.width_y_m * scale;
      for (let index = 1; index < profile.length; index++) {
        const [start, z0] = profile[index - 1], [end, z1] = profile[index];
        const [segmentX] = projection(east + start, yMax);
        ctx.fillStyle = feature === cable
          ? (z0 === z1 ? "#ffd074" : "#866739")
          : (z0 === z1 ? "#586f79" : "#83a5a6");
        ctx.fillRect(segmentX, y, (end - start) * scale, height);
      }
      ctx.lineWidth = .9;
      ctx.strokeStyle = feature === cable ? "#f7ce82" : "#a6c4c2";
      ctx.strokeRect(x, y, (profile.at(-1)[0] - profile[0][0]) * scale, height);
    }
    ctx.beginPath();
    cable.power_lead_xy_m.forEach(([x, y], index) => {
      const point = projection(east + x, north + y);
      if (index === 0) ctx.moveTo(...point);
      else ctx.lineTo(...point);
    });
    ctx.lineJoin = "round";
    ctx.lineWidth = 2.8;
    ctx.strokeStyle = "#303b3d";
    ctx.stroke();
    ctx.lineWidth = 1;
    ctx.strokeStyle = "#d1c3a2";
    ctx.stroke();
    ctx.restore();
  }
  return {position, drawPlan};
};
