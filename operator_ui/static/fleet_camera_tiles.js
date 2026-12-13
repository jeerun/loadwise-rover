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

// Windows WebKit can continue rendering to a resized WebGL buffer while its
// compositor shows only the background. Present that same buffer as a bitmap
// on this port after its first resize. Keep #world as the input and lens source.
window.makeMapPresenter = function makeMapPresenter() {
  if (navigator.platform !== "Win32" || navigator.vendor !== "Apple Computer, Inc.") return null;
  let initialWidth, initialHeight, copy;
  return source => {
    const orbit = source.id === "world";
    if (copy) copy.canvas.hidden = !orbit;
    if (!orbit) return;
    const {width, height} = source;
    if (!initialWidth) {
      initialWidth = width;
      initialHeight = height;
    }
    if (!copy) {
      if (initialWidth === width && initialHeight === height) return;
      const surface = document.createElement("canvas");
      surface.setAttribute("aria-hidden", "true");
      surface.dataset.mapBitmap = "";
      surface.style.cssText = "position:absolute;inset:0;width:100%;height:100%;pointer-events:none;";
      copy = surface.getContext("2d");
      if (!copy) return;
      source.after(surface);
    }
    if (copy.canvas.width !== width) copy.canvas.width = width;
    if (copy.canvas.height !== height) copy.canvas.height = height;
    copy.globalCompositeOperation = "copy";
    copy.drawImage(source, 0, 0);
  };
};
