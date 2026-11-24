// The warehouse view shows native recorded trials, with each lens fixed at its own source sample.
window.loadwiseWarehouse = function (host, data, movie, navigate, guest, openInstrument) {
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
  const hero = data.shots.overview.hero;
  const lenses = hero
    ? {overview: ["Turn camera", "Turn"], overhead: ["Warehouse overview", "Overhead"], aisle: ["Aisle camera", "Aisle"], detail: ["Chassis detail", "Chassis"]}
    : {overview: ["Warehouse overview", "Overhead"], aisle: ["Aisle camera", "Aisle"], detail: ["Chassis detail", "Chassis"]};
  const shotFor = key => data.shots[key === "overhead" ? "overview" : key];
  const imageFor = key => key === "overview" && hero ? hero : shotFor(key);
  const profileName = {low_centered: "Low · centered", raised_offset: "Raised · offset right"};
  const shell = make("div", "wh-layout"), viewer = make("section", "wh-view"), inspector = make("aside", "wh-side");
  const top = make("header", "wh-heading"), mode = make("p", "wh-eyebrow"), purpose = make("p", "wh-purpose");
  mode.append(make("span", "wh-recorded", "RECORDED REPLAY"), " ", make("span", "", guest.system + " " + guest.release + " / " + guest.processor));
  top.append(mode, make("h1", "", "QNX motion governor"), purpose);
  const lift = action("Lift & compare", () => openInstrument("platform"));
  lift.className = "wh-lift";
  lift.setAttribute("aria-haspopup", "dialog");
  const floor = action("Floor monitor", () => openInstrument("floor")); floor.className = "wh-floor";
  floor.setAttribute("aria-haspopup","dialog");
  const instruments=make("div","wh-instruments"); instruments.append(lift,floor); top.append(instruments);
  const studio = make("a", "wh-studio", "Open vehicle studio ↗");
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
    inspector.hidden = true; top.hidden = true; shell.classList.add("wh-playing");
    video.play().catch(() => { /* Native video controls remain accessible without autoplay. */ });
  });
  replay.className = "wh-play";
  const zoom = make("dialog", "wh-zoom");
  const zoomTitle = make("h2"), closeZoom = action("Close", () => zoom.close());
  zoomTitle.id = "wh-original-label"; zoom.setAttribute("aria-labelledby", zoomTitle.id);
  const zoomHead = make("header"), zoomPane = make("div", "wh-scroll"), original = make("img");
  zoomHead.append(zoomTitle, closeZoom); zoomPane.append(original); zoom.append(zoomHead, zoomPane);
  const full = action("View at 100%", () => {
    const image = imageFor(current); original.src = image.image; original.alt = picture.alt;
    zoomTitle.textContent = lenses[current][0] + " · " + image.resolution.join(" × ");
    zoom.showModal();
    zoomPane.scrollLeft = (original.clientWidth - zoomPane.clientWidth) / 2;
    zoomPane.scrollTop = (original.clientHeight - zoomPane.clientHeight) / 2;
    closeZoom.focus();
  });
  const comparison = make("dialog", "wh-compare");
  const compareTitle = make("h2", "", "Rack design comparison"), compareHead = make("header");
  compareTitle.id = "wh-compare-label"; comparison.setAttribute("aria-labelledby", compareTitle.id);
  const closeComparison = action("Close", () => comparison.close());
  compareHead.append(compareTitle, closeComparison);
  const board = make("div", "wh-compare-board");
  const revisedFrame = make("img"), originalFrame = make("img");
  const originalLayer = make("div", "wh-compare-original"); originalLayer.append(originalFrame);
  const divider = make("span", "wh-compare-divider");
  divider.setAttribute("aria-hidden", "true");
  board.append(revisedFrame, originalLayer, divider);
  const slider = make("input");
  slider.type = "range"; slider.min = "0"; slider.max = "100";
  slider.setAttribute("aria-label", "Original frame visible");
  function split(value) {
    board.style.setProperty("--wh-split", value + "%");
    slider.setAttribute("aria-valuetext", value + "% original frame");
  }
  slider.addEventListener("input", () => split(slider.value));
  const controls = make("div", "wh-compare-controls");
  controls.append(make("span", "", "Original frame"), slider, make("span", "", "Revised frame"));
  const compareNote = make("p", "wh-compare-note");
  comparison.append(compareHead, board, controls, compareNote);
  const compareRacks = action("Compare rack designs", () => {
    const field = current === "overhead" ? "overview" : "turn";
    const shot = shotFor(current), label = lenses[current][0];
    board.dataset.lens = field;
    revisedFrame.src = imageFor(current).image;
    originalFrame.src = shot.original[field];
    originalFrame.alt = label + " with the original rack"; revisedFrame.alt = label + " with the revised rack";
    compareNote.textContent = label + " · " + shot.time.toFixed(2) + " s. Both renderings use the same recorded pose and payload. The revised mount is visual geometry.";
    slider.value = field === "turn" ? "45" : "50"; split(slider.value); comparison.showModal(); slider.focus();
  });
  compareRacks.className = "wh-compare-trigger";
  const toolbar = make("div", "wh-tools"), options = make("div", "wh-options");
  options.append(full, replay); toolbar.append(selectors, options);
  media.append(picture, video, capture); viewer.append(media, toolbar);
  const title = make("h2"), payload = make("div", "wh-payload"), physical = make("p", "wh-physical");
  payload.append(make("p", "wh-label", "Selected payload"), title, physical);
  const info = make("p", "wh-id"), stats = make("dl", "wh-data"), technical = make("details", "wh-technical");
  technical.append(make("summary", "", "Command & payload details"), stats, info, compareRacks);
  const route = make("canvas", "wh-map"); route.width = 580; route.height = 196; route.setAttribute("role", "img");
  const nav = make("div", "wh-nav");
  nav.append(action("Compare payloads →", () => navigate("rack")), action("Inspect GPU steering →", () => {
    navigate("results"); document.getElementById("gpu-turn")?.scrollIntoView({block:"start"});
  }));
  const traffic = make("a", "wh-shuttle", "Inspect shuttle crossing ↗");
  traffic.href = "Shuttle-Crossing.html";
  const bench = make("a", "wh-shuttle", "Inspect axle test stand ↗");
  bench.href = "Simulation-Library.html?view=inspection#leveling-study/active-2ms";
  nav.append(traffic, bench, studio);
  const evidence = make("nav", "wh-evidence");
  evidence.setAttribute("aria-label", "Inspect QNX execution");
  for (const [label, key] of [["Guest terminal", "guest-terminal"], ["Controller loss", "controller-loss"]]) {
    const link = make("a", "", label); link.href = "#qnx-results/" + key; evidence.append(link);
  }
  const routeFigure = make("figure", "wh-route");
  routeFigure.append(make("figcaption", "wh-label", "Recorded floor path"), route);
  const trend = make("canvas","wh-trend-chart"); trend.setAttribute("role","img");
  trend.width=640; trend.height=100;
  const chart = make("figure","wh-trend"), legend=make("figcaption");
  legend.append(make("span","wh-label","Speed trace"), make("span","wh-series-target","Target"),make("span","wh-series-speed","Measured"));
  chart.append(legend,trend);
  inspector.append(decision, chart, payload, evidence, routeFigure, technical, nav);
  shell.append(top, viewer, inspector); host.append(shell, zoom, comparison);
  let current = "overview";

  function routeMap(shot) {
    const path = data.tracks[shot.profile], ctx = route.getContext("2d");
    const xs = path.map(p => p[1]), ys = path.map(p => p[2]);
    const xmin = Math.min(...xs), xmax = Math.max(...xs), ymin = Math.min(...ys), ymax = Math.max(...ys);
    const scale = Math.min(460 / Math.max(.1, xmax-xmin), 127 / Math.max(.1, ymax-ymin));
    const sx = x => 280 + (x-(xmin+xmax)/2)*scale, sy = y => 98 - (y-(ymin+ymax)/2)*scale;
    ctx.clearRect(0,0,580,196); ctx.fillStyle = "#111e27"; ctx.fillRect(0,0,580,196);
    ctx.strokeStyle = "#23333d"; ctx.lineWidth = 1;
    ctx.beginPath();
    for(let x=0;x<580;x+=29) {ctx.moveTo(x,0);ctx.lineTo(x,196);}
    for(let y=0;y<196;y+=28) {ctx.moveTo(0,y);ctx.lineTo(580,y);}
    ctx.stroke();
    const line=(points,color,width) => {
      ctx.beginPath(); points.forEach((p,i) => i ? ctx.lineTo(sx(p[1]),sy(p[2])) : ctx.moveTo(sx(p[1]),sy(p[2])));
      ctx.strokeStyle=color; ctx.lineWidth=width; ctx.lineJoin="round"; ctx.stroke();
    };
    line(path,"#546b76",3); line(path.filter(p=>p[0]<=shot.time),"#71d8dc",4);
    for (const [point,label] of [[path[0],"Start"],[path.at(-1),"Dock"]]) {
      const x=sx(point[1]), y=sy(point[2]); ctx.fillStyle="#b8cbd1"; ctx.fillRect(x-3,y-3,6,6);
      ctx.font="600 18px sans-serif";ctx.fillText(label,Math.max(8,Math.min(510,x+9)),Math.min(188,Math.max(24,y+16)));
    }
    const [x,y]=shot.position;
    ctx.beginPath(); ctx.arc(sx(x),sy(y),9,0,2*Math.PI);ctx.fillStyle="#ecaa64";ctx.fill();ctx.strokeStyle="#121e23";ctx.lineWidth=3;ctx.stroke();
    route.setAttribute("aria-label","Recorded floor path. Selected position "+x.toFixed(2)+" m forward, "+y.toFixed(2)+" m left.");
  }
  function speeds(shot) {
    const rows=data.speeds[shot.profile],ctx=trend.getContext("2d"),w=trend.width,h=trend.height;
    const last=rows.at(-1)[0], peak=Math.max(.01,...rows.map(row=>Math.max(row[1],row[2])));
    const x=t=>4+t/last*(w-8), y=v=>h-8-(v/peak)*(h-16);
    ctx.clearRect(0,0,w,h); ctx.strokeStyle="#293b46"; ctx.lineWidth=1;
    ctx.beginPath(); for(const v of [0,.5,1]){ctx.moveTo(0,y(peak*v));ctx.lineTo(w,y(peak*v));} ctx.stroke();
    for(const [i,color] of [[1,"#efa75f"],[2,"#71dbe0"]]) {
      ctx.strokeStyle=color;ctx.lineWidth=2.6;ctx.beginPath();
      rows.forEach((r,k)=>k?ctx.lineTo(x(r[0]),y(r[i])):ctx.moveTo(x(r[0]),y(r[i])));ctx.stroke();
    }
    ctx.strokeStyle="#c6d7da";ctx.lineWidth=1.5;ctx.setLineDash([3,3]);ctx.beginPath();
    ctx.moveTo(x(shot.time),0);ctx.lineTo(x(shot.time),h);ctx.stroke();ctx.setLineDash([]);
    trend.dataset.run=shot.run;trend.dataset.sampleTime=shot.time;
    trend.setAttribute("aria-label","Target and measured speed from 0 to "+last.toFixed(2)+" simulation seconds. At "+shot.time.toFixed(2)+" seconds, target "+shot.approved.toFixed(3)+" and measured "+shot.speed.toFixed(3)+" metres per second.");
  }
  function choose(key) {
    const shot = shotFor(key), [lens] = lenses[key]; current = key;
    video.pause(); video.hidden = true; picture.hidden = false; capture.hidden = false; full.hidden = false;
    inspector.hidden = false; top.hidden = false; shell.classList.remove("wh-playing"); replay.textContent = "▶  Play low-rack run";
    picture.src = imageFor(key).image;
    picture.alt = lens + " of the four-wheel cargo rover with the " + profileName[shot.profile] + " rack";
    compareRacks.hidden = !shot.original;
    studio.href = "Simulation-Library.html?view=inspection#robot_motion/" + shot.profile + "_adaptive";
    capture.replaceChildren(make("span", "wh-timecode", shot.time.toFixed(2) + " s"), make("span", "", lens));
    title.textContent = profileName[shot.profile]; info.textContent = shot.run;
    physical.textContent = shot.mass_kg.toFixed(1) + " kg gross   /   " + shot.com_z_m.toFixed(3) + " m COM height";
    if (shot.profile === "raised_offset" && shot.reason === "TURN") {
      purpose.textContent = "The raised rack is offset to the right. QNX limits the rover’s speed as it enters the turn.";
    } else if (shot.profile === "low_centered" && shot.reason === "CLEAR" && shot.requested === shot.approved) {
      purpose.textContent = "The load sits low over the chassis. QNX approves the requested speed on this stretch of aisle.";
    } else {
      purpose.textContent = "QNX checks the requested motion against the selected payload. Gazebo measures how the rover responds.";
    }
    host.dataset.camera = key; host.dataset.run = shot.run;
    decision.replaceChildren();
    const approvedBy = shot.authority === "QNX" ? "QNX approved" : "Host fallback";
    for (const [label, speed] of [["Requested", shot.requested], [approvedBy, shot.approved], ["Measured in Gazebo", shot.speed]]) {
      const cell = make("div"), value = make("dd");
      value.append(make("strong", "", speed.toFixed(3)), make("small", "", "m/s"));
      const term = make("dt", "", label);
      if (label === approvedBy) term.append(make("span", "wh-reason", shot.reason +
        (shot.authority === "QNX" ? " · CMD " + shot.sequence : "")));
      cell.append(term, value); decision.append(cell);
    }
    stats.replaceChildren();
    const values = [["Total mass",shot.mass_kg.toFixed(1)+" kg"], ["Center of mass height",shot.com_z_m.toFixed(3)+" m"],
      ["Decision",shot.reason],["Source state",shot.authority==="QNX"?"#"+shot.source:"Expired"],
      ["Applied command",shot.authority==="QNX"?"QNX #"+shot.sequence:"Host brake"],
      ["Requested curvature",shot.requested_curvature.toFixed(3)+" m⁻¹"],["Applied curvature",shot.applied_curvature.toFixed(3)+" m⁻¹"]];
    for(const [name,value] of values) stats.append(make("dt","",name),make("dd","",value));
    selectors.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.camera === key)));
    routeMap(shot); speeds(shot);
  }
  for(const [key,[label,short]] of Object.entries(lenses)) {
    const b=action("",()=>choose(key)); b.dataset.camera=key; b.setAttribute("aria-label",label); b.title=label;
    const thumb = make("img","wh-thumb");
    thumb.src=imageFor(key).image; thumb.alt="";
    b.append(thumb,make("span","",short)); selectors.append(b);
  }
  choose(current);
};
