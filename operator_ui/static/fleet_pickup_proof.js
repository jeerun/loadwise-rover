// The standalone study owns the shutter, playback clock, measurements and command journal.
// Add the map's compact layout to this document only. No second clock or trace fetch.
function presentPickupProof(doc, standalone) {
  const get = id => doc.getElementById(id);
  const style = document.querySelector('link[href="fleet-tour.css"]');
  if (!style || !get("commandJump") || !get("decisionB")) return;
  doc.head.append(style.cloneNode());
  doc.body.classList.add("pickupProof");
  get("aligned").textContent = "Both aligned";
  get("offset").textContent = "B off center";
  get("sampleLink").target = "_blank";
  get("sampleLink").rel = "noopener";

  // Bring the study's measured height plot alongside the trucks.
  const plot = get("chart"), chart = plot.parentElement;
  chart.className = "pickupHeight";
  chart.querySelector("h2").textContent = "Pallet clearance · mm";
  get("explain").after(chart);
  plot.setAttribute("viewBox", "-14 -4 725 186");
  plot.addEventListener("click", event => {
    const points = plot.querySelector("polyline").points;
    const x = new DOMPoint(event.clientX, event.clientY).matrixTransform(plot.getScreenCTM().inverse()).x;
    const start = points.getItem(0).x, end = points.getItem(points.numberOfItems - 1).x;
    const seek = get("seek");
    seek.value = Math.round(seek.max * (x - start) / (end - start));
    seek.dispatchEvent(new Event("input"));
  });
  const hint = doc.createElement("small");
  hint.textContent = "Select a time";
  chart.querySelector(".legend").append(hint);

  const details = doc.createElement("details");
  details.id = "pickupReply";
  details.hidden = true;
  details.innerHTML = '<summary><b></b><span></span><span></span></summary><pre class="source"></pre>';
  const [stamp, a, b, line] = details.querySelectorAll("b,span,pre");
  get("decisionB").parentElement.after(details);
  const result = get("outcome").parentElement;
  const compact = doc.defaultView.matchMedia("(max-width:680px)");
  const positionResult = () => (compact.matches ? details : chart).after(result);
  compact.addEventListener("change", positionResult);
  positionResult();
  details.addEventListener("toggle", () => {
    if (details.open && doc.defaultView.twinMobileInspection?.().playing) get("play").click();
  });

  // Use the native LWTM1 line verbatim. A five-field command per truck starts at
  // fields 4 and 9. Never leave a previous decision visible on a bad sample.
  const motion = document.querySelector('meta[name="pickup-motion"]');
  let requested = false;
  function refresh() {
    const sample = doc.defaultView.twinMobileInspection?.();
    const wire = get("recorded").textContent.split("\n", 2)[1] || "";
    const fields = wire.split(" ");
    if (!sample || fields.length !== 14 || fields[0] !== "LWTM1" || fields[1] !== "C" ||
        fields[2] !== sample.run || Number(fields[3]) !== sample.seq) {
      details.hidden = true;
      return;
    }
    details.hidden = false;
    standalone.href = get("sampleLink").href.split("#")[0];
    stamp.textContent = "QNX reply #" + sample.seq;
    a.textContent = "A " + fields[4];
    b.textContent = "B " + fields[9];
    b.classList.toggle("hold", fields[9] === "OFFSET_HOLD");
    line.textContent = wire;
    // Frame load can precede the study's asynchronous gzip decode. A warm
    // renderer must never try to read a clock the study hasn't created yet.
    if (!requested && motion && window.fleetVehicleCameraScene?.()?.T) {
      requested = true;
      const script = doc.createElement("script");
      script.src = "pickup-scene.js";
      script.integrity = motion.content;
      script.crossOrigin = "anonymous";
      script.dataset.poses = motion.dataset.poses;
      doc.head.append(script);
    }
  }
  new MutationObserver(refresh).observe(get("recorded"), {childList:true});
  refresh();
}
