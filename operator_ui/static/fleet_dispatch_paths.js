/* Ground-plane projection is affine in the map's plan and orthographic orbit views. */
window.loadWiseDraftPaths = function (layer) {
  const svgElement = name => document.createElementNS("http://www.w3.org/2000/svg", name);
  const colors = ["#8de4d1", "#ffc698", "#c7c4f7", "#f2c3d6", "#a7dcf1"];
  const svg = svgElement("svg");
  svg.style.cssText = "position:absolute;inset:0;width:100%;height:100%;pointer-events:none;overflow:hidden";
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("stroke-linecap", "round");
  let traces = [], previous;

  function set(jobs) {
    svg.remove();
    svg.replaceChildren();
    traces = jobs.map(({vehicle, seq, xy}, i) => {
      const casing = svgElement("path"), line = svgElement("path");
      casing.setAttribute("stroke", "#152329");
      casing.setAttribute("stroke-opacity", ".72");
      casing.setAttribute("stroke-width", "4.5");
      line.setAttribute("stroke", colors[i % colors.length]);
      line.setAttribute("stroke-width", "2.2");
      line.setAttribute("data-draft-route", vehicle);
      line.setAttribute("data-route-seq", seq);
      const pair = svgElement("g");
      pair.append(casing, line);
      svg.append(pair);
      return {casing, line, xy};
    });
    previous = null;
    if (traces.length) layer.prepend(svg);
  }

  function draw(project, cameraView) {
    if (!traces.length) return;
    const origin = !cameraView && project(0, 0, .04);
    const east = origin && project(1, 0, .04), north = origin && project(0, 1, .04);
    const visible = east && north;
    if (!visible) {
      if (svg.style.visibility !== "hidden") svg.style.visibility = "hidden";
      return;
    }
    if (svg.style.visibility) svg.style.visibility = "";
    const basis = [...origin, ...east, ...north];
    if (previous && basis.every((n, i) => n === previous[i])) return;
    previous = basis;
    for (const {casing, line, xy} of traces) {
      const d = xy.map(([x,y], i) => {
        const px = origin[0] + x * (east[0]-origin[0]) + y * (north[0]-origin[0]);
        const py = origin[1] + x * (east[1]-origin[1]) + y * (north[1]-origin[1]);
        return (i ? "L" : "M") + px.toFixed(1) + " " + py.toFixed(1);
      }).join(" ");
      casing.setAttribute("d", d);
      line.setAttribute("d", d);
    }
    // Measure together after the writes, only when the projection changes.
    // Two 44 px targets and their selection outlines need roughly 100 px.
    for (const {line} of traces) line.classList.toggle("short",line.getTotalLength()<100);
  }
  return {set, draw};
};
