/* Use only host observations and replies already received at their host time. */
(() => {
  "use strict";
  const el = id => document.getElementById(id);
  const trace = JSON.parse(el("trace").textContent);
  const {host, guest, commands, samples, site} = trace;
  const pictures = JSON.parse(el("atlas").textContent);
  const text = (id, value) => { el(id).textContent = value; };
  const sec = (ms, precision = 2) => (ms / 1000).toFixed(precision) + " s";
  const rx = seq => commands[seq].rx_ns / 1e6;
  const clock = row => sec(row.t);
  const first = samples.findIndex(row => row.expired);
  const lead = samples.findIndex(row => row.t * 1e6 >= host.request_ns);
  const stops = [
    ["GO", lead], ["Braking", first],
    ["HOLD", samples.findIndex(row => row.seq === host.first_hold)],
    ["Stopped", samples.findIndex(row => row.t === host.stopped_ms)],
    ["New GO", samples.findIndex(row => row.seq === host.new_go)]
  ];
  const seek = el("seek"), chart = el("chart"), floor = el("floor");
  const ns = "http://www.w3.org/2000/svg";
  const from = samples[0].t, last = samples.length - 1, span = samples[last].t - from;
  let current = first, revision = 0, pending = first, playing = false, initial = true, timer;
  const info = (id, pairs) => {
    const list = pairs.map(([key, value]) => {
      const group = document.createElement("div");
      const label = document.createElement("dt"), data = document.createElement("dd");
      label.textContent = key;
      data.textContent = value;
      group.append(label, data);
      return group;
    });
    el(id).replaceChildren(...list);
  };

  function draw(parent, name, attrs, content) {
    const node = document.createElementNS(ns, name);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
    if (content != null) node.textContent = content;
    parent.append(node);
    return node;
  }

  const px = t => 28 + (t - from) * 324 / span;
  const py = v => 90 - 65*v;
  function speedChart() {
    const curve = samples.map(s => [px(s.t), py(s.plant.v)]);
    const x0 = px(host.expiry_ns / 1e6), x1 = px(rx(host.first_hold));
    const defs = draw(chart, "defs", {});
    const gradient = draw(defs, "linearGradient", {id:"ink", x1:0, y1:0, x2:0, y2:1});
    draw(gradient, "stop", {offset:0, "stop-color":"#59e5ce", "stop-opacity":.28});
    draw(gradient, "stop", {offset:1, "stop-color":"#59e5ce", "stop-opacity":.02});
    draw(chart, "rect", {x:x0, y:5, width:x1-x0, height:85, fill:"#533d2c"});
    for (const x of [x0,x1]) draw(chart, "path", {d:`M${x} 5v85`,stroke:"#eea069","stroke-dasharray":"3 3"});
    for (const v of [0, .4, .8, 1.2]) {
      draw(chart, "path", {d:`M28 ${py(v)}H352`, stroke:"#49616a", "stroke-width":.75});
      draw(chart, "text", {x:0,y:py(v)+4,fill:"#b6cbd0","font-size":11},v.toFixed(1));
    }
    for (const i of [0,5,10,15,20]) {
      const s = samples[i];
      draw(chart, "text", {x:px(s.t), y:109, "text-anchor":i===last?"end":i?"middle":"start",
        fill:"#b6cbd0","font-size":11},sec(s.t,1));
    }
    draw(chart, "polygon", {points:`28,90 ${curve.join(" ")} 352,90`,fill:"url(#ink)"});
    draw(chart, "polyline", {points:curve.join(" "), stroke:"#70e5d0", "stroke-width":2.25, fill:"none"});
    for (const [cx,cy] of curve) draw(chart, "circle", {cx,cy,r:2.2,fill:"#95efdf"});
    draw(chart, "path", {id:"hairline",d:"M0 3V92",stroke:"#fff4db","stroke-width":1.25});
    draw(chart, "circle", {id:"cursor",r:5.6, fill:"#ffb673",stroke:"#10232c","stroke-width":2});
    function pick(event) {
      const pt = new DOMPoint(event.clientX, event.clientY).matrixTransform(chart.getScreenCTM().inverse());
      choose(Math.round((pt.x - 28) * last / 324));
    }
    chart.addEventListener("pointerdown", event => {
      if (event.button !== 0) return;
      chart.setPointerCapture(event.pointerId);
      pick(event);
    });
    chart.addEventListener("pointermove", e => { if (chart.hasPointerCapture(e.pointerId)) pick(e); });
  }

  // Same plant XY coordinates as the registered lane graph, north up.
  const [west, east, south, north] = site.bounds;
  const scale = 328 / Math.max(east - west, north - south);
  const plan = (x,y) => [320 + (x - (east+west)/2)*scale, 180 - (y - (north+south)/2)*scale];
  function planBase() {
    function block([l,r,b,t],fill) {
      const [x,y] = plan(l,t);
      draw(floor, "rect", {x,y,width:(r-l)*scale,height:(t-b)*scale,fill,stroke:"#46616d"});
    }
    block(site.bounds, "#122029");
    block(site.court, "#293c43");
    site.halls.forEach(box => block(box, "#192e39"));
    for (const [start,end] of site.lanes) {
      draw(floor,"path",{d:`M${plan(...site.nodes[start])} L${plan(...site.nodes[end])}`,
        stroke:"#4d6975","stroke-width":3});
    }
    for (const [id,xy] of Object.entries(site.departments)) {
      const [x,y] = plan(...xy);
      draw(floor, "text", {x,y:y+7,fill:"#9fb1ba","font-weight":700,"font-size":21,
        "text-anchor":"middle",stroke:"#142932","stroke-width":4,"paint-order":"stroke"},id);
    }
    const trip = trace.trip_ms_x_y_line;
    const points = trip.map(([,x,y]) => plan(x,y));
    draw(floor, "polyline", {points:points.join(" "), stroke:"#f2ca96", "stroke-width":3, fill:"none",
      "stroke-dasharray":"4 4"});
    draw(floor, "polyline", {id:"travelled",stroke:"#ffb673","stroke-width":4,fill:"none"});
    for (const [cx,cy] of [points[0],points[points.length-1]]) {
      draw(floor, "circle", {cx,cy,r:5,fill:"#1b282c",stroke:"#f2ca96","stroke-width":2});
    }
    draw(floor, "g", {id:"pins"});
  }
  function vehiclePlan(s) {
    const covered = trace.trip_ms_x_y_line.filter(([t]) => t <= s.t);
    el("travelled").setAttribute("points",covered.map(([,x,y]) => plan(x,y)).join(" "));
    const pins = el("pins");
    pins.replaceChildren();
    const spots = {SC1:[16,121], FL2:[16,217], FL1:[510,91], CV2:[510,190], CV1:[510,286]};
    for (const [name,[lx,ly]] of Object.entries(spots)) {
      const p = name === "CV2" ? s.plant : s.others[name];
      const [x,y] = plan(p.x,p.y);
      const color = name==="CV2"?"#ffb673":"#82daca";
      const end = lx < 320 ? lx+114 : lx;
      draw(pins, "path", {d:`M${x} ${y}L${end} ${ly}`, stroke:color, "stroke-width":1.4, fill:"none"});
      draw(pins, "rect", {x:lx,y:ly-31,width:114,height:62,rx:6,fill:"#11252f",stroke:color});
      draw(pins, "text", {x:lx+57,y:ly-4,fill:color,"text-anchor":"middle","font-size":23,"font-weight":700},name);
      draw(pins, "text", {x:lx+57,y:ly+19,fill:"#e3f3fa","text-anchor":"middle","font-size":19},p.v.toFixed(2)+" m/s");
      draw(pins, "circle", {cx:x, cy:y, r:11, stroke:"#0e1921","stroke-width":3,fill:color});
      draw(pins, "path", {d:"M-4 -5L7 0L-4 5Z", fill:"#0b1b22",transform:`translate(${x},${y}) rotate(${-p.yaw*180/Math.PI})`});
    }
    floor.setAttribute("aria-label", Object.entries({CV2:s.plant, ...s.others}).map(
      ([id,p]) => id+" at "+p.v.toFixed(2)+" m/s").join(", "));
  }
  function setView(wide) {
    el("camera").hidden = wide;
    floor.toggleAttribute("hidden", !wide);
    el("future").hidden = !wide;
    el("case").hidden = wide;
    el("fleet").setAttribute("aria-pressed", wide);
    el("lens").setAttribute("aria-pressed", !wide);
    if (wide) vehiclePlan(samples[current]);
  }

  function describe(s) {
    const cmd = commands[s.seq];
    if (s.t >= rx(host.new_go)) return ["CV2 moves again", "QNX issued a new GO after resynchronizing. The host can now accelerate along the next permitted segment."];
    if (s.t >= host.stopped_ms) return ["All five are stationary", "The fleet has stopped. CV2 still has its case and needs a fresh GO before it can continue."];
    if (s.t >= rx(host.first_hold)) return ["HOLD reaches the host", "The restarted traffic process is rebuilding its view of the fleet. CV2 was already slowing when the first HOLD arrived."];
    if (s.expired) return ["The host brakes first", `GO expired ${Math.round(-s.plant.lease_ms)} ms ago. CV2 is slowing and no HOLD has reached the host yet.`];
    if (s.t*1e6 >= host.request_ns) return ["The last GO still counts", `The host requested a traffic process kill. Command #${cmd.seq} still has ${Math.round(s.plant.lease_ms)} ms left.`];
    return ["A valid GO", "CV2 is moving a case from the conveyor to dispatch. The latest QNX permit still allows travel."];
  }
  function paint(index, img) {
    const s = samples[index], p = s.plant, cmd = commands[s.seq];
    current = index;
    if (img) el("camera").replaceChildren(img);
    if (!floor.hasAttribute("hidden")) vehiclePlan(s);
    el("fault").dataset.t = s.t;
    seek.value = index;
    seek.setAttribute("aria-valuetext", clock(s)+" · "+p.v.toFixed(2)+" metres per second");
    el("prev").disabled = !index;
    el("next").disabled = index === last;
    el("hairline").setAttribute("transform",`translate(${px(s.t)} 0)`);
    el("cursor").setAttribute("cx",px(s.t));
    el("cursor").setAttribute("cy",py(p.v));
    text("speed",p.v.toFixed(2));
    text("mode",cmd.motion);
    text("seq","#"+cmd.seq);
    text("valid",s.expired?"expired":cmd.motion==="HOLD"?"active":Math.round(p.lease_ms)+" ms left");
    el("permit").classList.toggle("warn",s.expired || cmd.motion === "HOLD");
    text("command", cmd.raw);
    text("hostTime", clock(s));
    text("sourceTime", clock(s));
    text("received", "RX "+sec(rx(cmd.seq),3));
    const [state, explanation] = describe(s);
    text("state",state);
    text("why",explanation);
    if (!playing) text("announce",clock(s)+". "+state+". "+explanation);
    const group = stops.reduce((active,[,step],i) => index>=step ? i:active, 0);
    [...el("moments").children].forEach((button,i) => button.setAttribute("aria-pressed",i===group));
    info("hostData", [
      ["Kill request · action "+host.fault_line, sec(host.request_ns/1e6,6)],
      ["Final GO #"+host.last_go+" expires", sec(host.expiry_ns/1e6,7)],
      ["First HOLD #"+host.first_hold+" received", sec(rx(host.first_hold),7)],
      ["Sample · plant line "+p.line, clock(s)],
      ["Position X / Y (m)",p.x+" / "+p.y],
      ["Heading",p.yaw+" rad"],
      ["Plant state",p.state],
      ["Reply · frames line "+cmd.line,sec(rx(cmd.seq),7)],
      [s.expired?"Expired by":"Permit time left",Math.abs(p.lease_ms).toFixed(3)+" ms"]
    ]);
    el("fault").hidden = false;
  }

  // Commit the image and ledger together. A slower decode cannot overwrite a
  // later scrub, and playback never advances an independent video element.
  function controls() {
    el("play").querySelector("b").textContent = playing ? "Pause" : current === last ? "Replay" : "Play";
    el("play").classList.toggle("running", playing);
  }
  function pause() {
    playing = false;
    clearTimeout(timer);
    controls();
  }
  async function load(index) {
    const ticket = ++revision;
    pending = index;
    const s = samples[index];
    const old = el("camera").firstElementChild;
    let img;
    if (old?.dataset.file !== s.image) {
      img = new Image();
      img.alt = "CV2 carrying a case past Outbound E, rendered from its recorded pose";
      img.dataset.file = s.image;
      img.src = "data:image/webp;base64," + pictures[s.image];
      try {
        await img.decode();
      } catch {
        if (ticket !== revision) return;
        pause();
        el("problem").hidden = false;
        text("problem","This browser could not decode the recorded view. Try reopening the page in a browser with WebP support.");
        return;
      }
    }
    if (ticket !== revision) return;
    paint(index, img);
    if (index === last) pause();
    if (playing) timer = setTimeout(() => load(index + 1), (samples[index+1].t - s.t)/Number(el("rate").value));
    controls();
  }
  function choose(index) {
    initial = false;
    pause();
    load(Math.max(0,Math.min(last,index)));
  }

  for (const [label,idx] of stops) {
    const button = document.createElement("button");
    button.textContent = label;
    const time = document.createElement("span");
    time.textContent = clock(samples[idx]);
    button.append(time);
    button.addEventListener("click", () => choose(idx));
    el("moments").append(button);
  }
  el("lens").addEventListener("click", () => setView(false));
  el("fleet").addEventListener("click", () => setView(true));
  el("prev").addEventListener("click", () => choose(pending-1));
  el("next").addEventListener("click", () => choose(pending+1));
  seek.max = last;
  seek.addEventListener("input", () => choose(seek.valueAsNumber));
  el("play").addEventListener("click", () => {
    if (playing) {
      ++revision;
      pending = current;
      pause();
      return;
    }
    playing = true;
    const start = initial || current === last ? lead-1 : current;
    initial = false;
    controls();
    load(start);
  });
  document.addEventListener("visibilitychange", () => {if (document.hidden) pause();});
  el("download").addEventListener("click", () => {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([JSON.stringify(trace,null,2)+"\n"], {type:"application/json"}));
    link.download = trace.run + "-cv2.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 10000);
  });
  if (location.protocol === "file:") {
    el("fleet-link").hidden = true;
    el("other").hidden = true;
  }
  text("run","results/lwfc/" + trace.run);
  text("case","Case · "+trace.delivery.id);
  text("stopInterval",sec(host.stopped_ms - host.request_ns / 1e6,3));
  text("restart",guest.ready_ms+" ms");
  text("recovery",`From process death to ready. The new traffic process read ${guest.restored.toLocaleString("en-US")} journal entries.`);
  text("completed",trace.completed+" / "+trace.orders+" delivered");
  text("outcome",`CV2 was moving again by ${sec(samples[stops[4][1]].t)}. It placed the case for order ${trace.delivery.id} at ${sec(trace.delivery.evidence.place_ms)}.`);
  info("guestData", guest.events.flatMap(e => [
    [e.event+" · super line "+e.line, "PID "+e.pid],
    ["Since process death", "+"+(e.guest_ms-guest.events[0].guest_ms)+" ms"]
  ]));
  speedChart();
  planBase();
  load(first);
})();
