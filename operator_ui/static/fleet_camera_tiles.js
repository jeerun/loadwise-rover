window.sizeFleetCameraTiles = function (views) {
  if (!views.length) return;
  // Read the shared tile width once. Limit the combined render cost as the fleet grows.
  const tileWidth = views[0].canvas.getBoundingClientRect().width;
  const maxWidth = views.length === 1 ? 416 : views.length === 2 ? 352 : 256;
  const sampling = Math.max(2, Math.min(2.5, window.devicePixelRatio || 1));
  const width = 16 * Math.round(Math.min(maxWidth, Math.max(128, tileWidth * sampling)) / 16);
  const height = width * 9 / 16;
  for (const {canvas} of views) {
    if (canvas.width === width && canvas.height === height) continue;
    canvas.width = width;
    canvas.height = height;
    canvas.dataset.frozen = "false";
  }
};
