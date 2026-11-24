// The warehouse view shows native recorded trials, with each lens fixed at its own source sample.
window.loadwiseWarehouse = function (host, data, movie, navigate, guest) {
  const make = (tag, css, text) => {
    const node = document.createElement(tag);
    if (css) node.className = css;
    if (text !== undefined) node.textContent = text;
    return node;
  };
  const action = (label, click) => {
    const button = make("button", "", label);
    button.type = "button"; button.addEventListener("click", click); return button;
  };
  const names = {aisle: "Aisle camera", overview: "Warehouse overview", detail: "Chassis detail"};
  const profileName = {low_centered: "Low · centered", raised_offset: "Raised · offset right"};
  const shell = make("div", "wh-layout"), viewer = make("section", "wh-view"), inspector = make("aside", "wh-side");
  const top = make("header", "wh-heading");
  top.append(make("p", "wh-eyebrow", "RECORDED REPLAY  /  " + guest.system + " " + guest.release + "  /  " + guest.processor),
    make("h1", "", "QNX motion governor"),
    make("p", "wh-purpose", "QNX approves speed and steering for the loaded rover. Gazebo applies the command through the wheel actuators."));
  const studio = make("a", "wh-studio", "Open vehicle studio ↗");
  studio.href = "Simulation-Library.html";
  top.append(studio);
  const picture = make("img", "wh-photo"), video = make("video", "wh-movie");
  video.controls = true; video.playsInline = true; video.preload = "none"; video.hidden = true;
  video.setAttribute("aria-label", "Low centered load, complete aisle run with native QNX control");
  const media = make("div", "wh-media"), capture = make("div", "wh-time");
  const decision = make("dl", "wh-decision");
  decision.setAttribute("aria-label", "Motion command at the selected camera sample");
  const selectors = make("div", "wh-select");
  selectors.setAttribute("aria-label", "Recorded warehouse cameras");
  selectors.setAttribute("role", "group");
  const replay = action("▶  Play low-rack run", () => {
    if (!video.hidden) { choose(current); return; }
    picture.hidden = true; capture.hidden = true; video.hidden = false; full.hidden = true;
    if (!video.hasAttribute("src")) video.src = movie;
    selectors.querySelectorAll("[data-camera]").forEach(b => b.setAttribute("aria-pressed", "false"));
    replay.textContent = "Return to camera";
    inspector.hidden = true; shell.classList.add("wh-playing");
    video.play().catch(() => { /* Native video controls remain accessible without autoplay. */ });
  });
  replay.className = "wh-play";
  const zoom = make("dialog", "wh-zoom");
  const zoomTitle = make("h2"), closeZoom = action("Close", () => zoom.close());
  zoomTitle.id = "wh-original-label"; zoom.setAttribute("aria-labelledby", zoomTitle.id);
  const zoomHead = make("header"), zoomPane = make("div", "wh-scroll"), original = make("img");
  zoomHead.append(zoomTitle, closeZoom); zoomPane.append(original); zoom.append(zoomHead, zoomPane);
  const full = action("View at 100%", () => {
    const shot = data.shots[current]; original.src = shot.image; original.alt = picture.alt;
    zoomTitle.textContent = names[current] + " · " + shot.resolution.join(" × ");
    zoom.showModal();
    zoomPane.scrollLeft = (original.clientWidth - zoomPane.clientWidth) / 2;
    zoomPane.scrollTop = (original.clientHeight - zoomPane.clientHeight) / 2;
    closeZoom.focus();
  });
  const toolbar = make("div", "wh-tools"); toolbar.append(selectors, full, replay);
  media.append(picture, video, capture); viewer.append(top, decision, media, toolbar);
  const title = make("h2"), info = make("p", "wh-id"), stats = make("dl", "wh-data");
  const route = make("canvas", "wh-map"); route.width = 580; route.height = 196; route.setAttribute("role", "img");
  const nav = make("div", "wh-nav");
  nav.append(action("Compare payloads →", () => navigate("rack")), action("Inspect GPU steering →", () => {
    navigate("results"); document.getElementById("gpu-turn")?.scrollIntoView({block:"start"});
  }));
  const traffic = make("a", "wh-shuttle", "Inspect shuttle crossing ↗");
  traffic.href = "Shuttle-Crossing.html";
  const bench = make("a", "wh-shuttle", "Inspect axle test stand ↗");
  bench.href = "Simulation-Library.html?view=inspection#leveling-study/active-2ms";
  nav.append(traffic, bench);
  const evidence = make("nav", "wh-evidence");
  evidence.setAttribute("aria-label", "Inspect QNX execution");
  for (const [label, key] of [["Guest terminal", "guest-terminal"], ["Controller loss", "controller-loss"]]) {
    const link = make("a", "", label); link.href = "#qnx-results/" + key; evidence.append(link);
  }
  inspector.append(make("p", "wh-eyebrow", "RUN INSPECTOR"), title, info, route, stats, evidence, nav);
  shell.append(viewer, inspector); host.append(shell, zoom);
  let current = "overview";

  function routeMap(shot) {
    const path = data.tracks[shot.profile], ctx = route.getContext("2d");
    const xs = path.map(p => p[1]), ys = path.map(p => p[2]);
    const xmin = Math.min(...xs), xmax = Math.max(...xs), ymin = Math.min(...ys), ymax = Math.max(...ys);
    const scale = Math.min(515 / Math.max(.1, xmax-xmin), 144 / Math.max(.1, ymax-ymin));
    const sx = x => 290 + (x-(xmin+xmax)/2)*scale, sy = y => 98 - (y-(ymin+ymax)/2)*scale;
    ctx.clearRect(0,0,580,196); ctx.fillStyle = "#15212a"; ctx.fillRect(0,0,580,196);
    ctx.strokeStyle = "#25333d"; ctx.lineWidth = 1;
    ctx.beginPath();
    for(let x=0;x<580;x+=29) {ctx.moveTo(x,0);ctx.lineTo(x,196);}
    for(let y=0;y<196;y+=28) {ctx.moveTo(0,y);ctx.lineTo(580,y);}
    ctx.stroke();
    const line=(points,color,width) => {
      ctx.beginPath(); points.forEach((p,i) => i ? ctx.lineTo(sx(p[1]),sy(p[2])) : ctx.moveTo(sx(p[1]),sy(p[2])));
      ctx.strokeStyle=color; ctx.lineWidth=width; ctx.lineJoin="round"; ctx.stroke();
    };
    line(path,"#82959d",2); line(path.filter(p=>p[0]<=shot.time),"#f1ba58",4);
    for (const [point,label] of [[path[0],"Start"],[path.at(-1),"Dock"]]) {
      const x=sx(point[1]), y=sy(point[2]); ctx.fillStyle="#cfdae0"; ctx.fillRect(x-3,y-3,6,6);
      ctx.font="16px monospace";ctx.fillText(label,Math.max(8,Math.min(520,x+8)),Math.min(186,Math.max(39,y+19)));
    }
    const [x,y]=shot.position;
    ctx.beginPath(); ctx.arc(sx(x),sy(y),6.5,0,2*Math.PI);ctx.fillStyle="#f7c15f";ctx.fill();ctx.strokeStyle="#18242c";ctx.lineWidth=2;ctx.stroke();
    ctx.fillStyle="#acbcc5";ctx.font="16px monospace";ctx.fillText("RECORDED PATH  /  XY",12,23);
    route.setAttribute("aria-label","Recorded floor path. Selected position "+x.toFixed(2)+" m forward, "+y.toFixed(2)+" m left.");
  }
  function choose(key) {
    const shot = data.shots[key]; current = key;
    video.pause(); video.hidden = true; picture.hidden = false; capture.hidden = false; full.hidden = false;
    inspector.hidden = false; shell.classList.remove("wh-playing"); replay.textContent = "▶  Play low-rack run";
    picture.src = shot.image;
    picture.alt = names[key] + " of the four-wheel cargo rover with the " + profileName[shot.profile] + " rack";
    capture.textContent = names[key] + "   /   " + shot.time.toFixed(2) + " s";
    title.textContent = profileName[shot.profile]; info.textContent = shot.run;
    host.dataset.camera = key; host.dataset.run = shot.run;
    decision.replaceChildren();
    const approvedBy = shot.authority === "QNX" ? "QNX approved" : "Host fallback";
    for (const [label, speed] of [["Requested", shot.requested], [approvedBy, shot.approved], ["Measured in Gazebo", shot.speed]]) {
      const cell = make("div"), value = make("dd");
      value.append(make("strong", "", speed.toFixed(3)), make("small", "", "m/s"));
      cell.append(make("dt", "", label), value); decision.append(cell);
    }
    stats.replaceChildren();
    const values = [["Total mass",shot.mass_kg.toFixed(1)+" kg"], ["Center of mass height",shot.com_z_m.toFixed(3)+" m"],
      ["Decision",shot.reason],["Source state",shot.authority==="QNX"?"#"+shot.source:"Expired"],
      ["Applied command",shot.authority==="QNX"?"QNX #"+shot.sequence:"Host brake"],
      ["Requested curvature",shot.requested_curvature.toFixed(3)+" m⁻¹"],["Applied curvature",shot.applied_curvature.toFixed(3)+" m⁻¹"]];
    for(const [name,value] of values) stats.append(make("dt","",name),make("dd","",value));
    selectors.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.camera === key)));
    routeMap(shot);
  }
  for(const key of Object.keys(names)) {
    const b=action(names[key],()=>choose(key)); b.dataset.camera=key;selectors.append(b);
  }
  choose(current);
};
