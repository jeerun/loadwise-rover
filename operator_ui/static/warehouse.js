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
  const studio = make("a", "wh-studio", "Open vehicle studio ↗");
  studio.href = "Simulation-Library.html";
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
  const toolbar = make("div", "wh-tools"), options = make("div", "wh-options");
  options.append(full, replay); toolbar.append(selectors, options);
  media.append(picture, video, capture); viewer.append(media, toolbar);
  const title = make("h2"), payload = make("div", "wh-payload"), physical = make("p", "wh-physical");
  payload.append(make("p", "wh-label", "Selected payload"), title, physical);
  const info = make("p", "wh-id"), stats = make("dl", "wh-data"), technical = make("details", "wh-technical");
  technical.append(make("summary", "", "Command & payload details"), stats, info);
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
  inspector.append(decision, payload, evidence, routeFigure, technical, nav);
  shell.append(top, viewer, inspector); host.append(shell, zoom);
  let current = "overview";

  function routeMap(shot) {
    const path = data.tracks[shot.profile], ctx = route.getContext("2d");
    const xs = path.map(p => p[1]), ys = path.map(p => p[2]);
    const xmin = Math.min(...xs), xmax = Math.max(...xs), ymin = Math.min(...ys), ymax = Math.max(...ys);
    const scale = Math.min(460 / Math.max(.1, xmax-xmin), 127 / Math.max(.1, ymax-ymin));
    const sx = x => 280 + (x-(xmin+xmax)/2)*scale, sy = y => 98 - (y-(ymin+ymax)/2)*scale;
    ctx.clearRect(0,0,580,196); ctx.fillStyle = "#eeece1"; ctx.fillRect(0,0,580,196);
    ctx.strokeStyle = "#d9d8ca"; ctx.lineWidth = 1;
    ctx.beginPath();
    for(let x=0;x<580;x+=29) {ctx.moveTo(x,0);ctx.lineTo(x,196);}
    for(let y=0;y<196;y+=28) {ctx.moveTo(0,y);ctx.lineTo(580,y);}
    ctx.stroke();
    const line=(points,color,width) => {
      ctx.beginPath(); points.forEach((p,i) => i ? ctx.lineTo(sx(p[1]),sy(p[2])) : ctx.moveTo(sx(p[1]),sy(p[2])));
      ctx.strokeStyle=color; ctx.lineWidth=width; ctx.lineJoin="round"; ctx.stroke();
    };
    line(path,"#9b9d8c",3); line(path.filter(p=>p[0]<=shot.time),"#293d31",4);
    for (const [point,label] of [[path[0],"Start"],[path.at(-1),"Dock"]]) {
      const x=sx(point[1]), y=sy(point[2]); ctx.fillStyle="#48554c"; ctx.fillRect(x-3,y-3,6,6);
      ctx.font="600 18px sans-serif";ctx.fillText(label,Math.max(8,Math.min(510,x+9)),Math.min(188,Math.max(24,y+16)));
    }
    const [x,y]=shot.position;
    ctx.beginPath(); ctx.arc(sx(x),sy(y),9,0,2*Math.PI);ctx.fillStyle="#c44820";ctx.fill();ctx.strokeStyle="#fffaf0";ctx.lineWidth=3;ctx.stroke();
    route.setAttribute("aria-label","Recorded floor path. Selected position "+x.toFixed(2)+" m forward, "+y.toFixed(2)+" m left.");
  }
  function choose(key) {
    const shot = shotFor(key), [lens] = lenses[key]; current = key;
    video.pause(); video.hidden = true; picture.hidden = false; capture.hidden = false; full.hidden = false;
    inspector.hidden = false; top.hidden = false; shell.classList.remove("wh-playing"); replay.textContent = "▶  Play low-rack run";
    picture.src = imageFor(key).image;
    picture.alt = lens + " of the four-wheel cargo rover with the " + profileName[shot.profile] + " rack";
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
    routeMap(shot);
  }
  for(const [key,[label,short]] of Object.entries(lenses)) {
    const b=action("",()=>choose(key)); b.dataset.camera=key; b.setAttribute("aria-label",label); b.title=label;
    const thumb = make("img","wh-thumb");
    thumb.src=imageFor(key).image; thumb.alt="";
    b.append(thumb,make("span","",short)); selectors.append(b);
  }
  choose(current);
};
