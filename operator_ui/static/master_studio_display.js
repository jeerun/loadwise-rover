// Optional presentation controls in the screening-room copy of the recorded 3D studio.
function installStudioDisplay(renderer, redraw) {
  const stage = document.getElementById("stage");
  const label = document.createElement("label");
  label.textContent = "Orbit image ";
  const select = document.createElement("select");
  select.id = "studio-resolution";
  select.append(new Option("Match screen", "screen"), new Option("UHD detail", "uhd"));
  label.append(select);
  const readout = document.createElement("output");
  readout.id = "studio-raster";
  readout.style.cssText = "display:block;margin:4px 0 12px;font:12px ui-monospace,monospace";
  const details = document.querySelector("aside details");
  details.before(label, readout);

  const gl = renderer.getContext();
  const limit = gl.getParameter(gl.MAX_RENDERBUFFER_SIZE);
  const viewport = gl.getParameter(gl.MAX_VIEWPORT_DIMS);
  function resize() {
    const width = stage.clientWidth, height = stage.clientHeight;
    if (!width || !height) return;
    const ceiling = Math.min(limit / width, limit / height, viewport[0] / width, viewport[1] / height);
    const requested = select.value === "uhd" ? Math.min(3840 / width, 2160 / height) : Math.min(devicePixelRatio, 2);
    const scale = Math.min(ceiling, requested);
    if (Math.abs(renderer.getPixelRatio() - scale) > 1e-6) renderer.setPixelRatio(scale);
    redraw();
    readout.textContent = gl.drawingBufferWidth + " × " + gl.drawingBufferHeight + " px";
  }
  select.addEventListener("change", resize);
  new ResizeObserver(resize).observe(stage);
  resize();
}
