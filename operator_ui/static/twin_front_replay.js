(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const video = $("picture"), buttons = {a: $("cab-a"), b: $("cab-b")};
  const namespace = "http://www.w3.org/2000/svg";
  let data, selected = "a", index = 0, changing = false, generation = 0, resume = false;
  let frameToken, animation, seekListener, metadataListener, request, objectURL;
  const marks = {};
  const plot = ([x, y]) => [133 + 56*x, 130 - 56*y];
  function svg(parent, kind, attrs, value) {
    const element = document.createElementNS(namespace, kind);
    for (const [key, item] of Object.entries(attrs)) element.setAttribute(key, item);
    if (value !== undefined) element.textContent = value;
    parent.append(element);
    return element;
  }
  function makePlan() {
    const plan = $("plan");
    for (const id of ["a", "b"]) {
      const lane = data.frames[0][id], [,y] = plot(lane.xy_m);
      svg(plan,"rect",{x:13,y:y-29,width:284,height:58,rx:3,fill:"#1d2b31"});
      const points = data.frames.map(frame => plot(frame[id].xy_m).join(",")).join(" ");
      svg(plan,"polyline",{points,fill:"none",stroke:"#768e96","stroke-width":2});
      const load = svg(plan,"rect",{x:-9,y:-7,width:18,height:14,rx:1,fill:"#e4a872",stroke:"#152126","stroke-width":1});
      const body = svg(plan,"g",{});
      svg(body,"path",{d:"M-12 -7H5L12 0 5 7H-12Z",stroke:"#0b151a","stroke-width":2});
      const label = svg(plan,"text",{fill:"#dce7e8","font-family":"system-ui","font-weight":"650","font-size":12});
      label.textContent = "Forklift " + id.toUpperCase();
      marks[id] = {body,load,label};
    }
    svg(plan,"path",{d:"M17 250v-5m0 3h56m0 2v-5",stroke:"#9dafb3",fill:"none"});
    svg(plan,"text",{x:82,y:251,fill:"#9dafb3","font-family":"system-ui","font-size":10},"1 m");
    svg(plan,"rect",{x:205,y:241,width:12,height:9,fill:"#e4a872"});
    svg(plan,"text",{x:223,y:250,fill:"#b8c7ca","font-family":"system-ui","font-size":11},"Pallet");
  }
  function sampleAt(time) {
    return Math.max(0, Math.min(data.frames.length - 1, Math.floor(time * data.fps + .0001)));
  }
  function display(i) {
    index = i;
    const frame = data.frames[index], cab = frame[selected];
    $("clock").textContent = frame.time_s.toFixed(2) + " s";
    $("phase").textContent = cab.phase.replaceAll("_", " ").toLowerCase();
    $("seq").textContent = "#" + frame.seq;
    $("drive").textContent = cab.drive_n.toFixed(1) + " N";
    $("mast").textContent = cab.mast_n.toFixed(1) + " N";
    $("speed").textContent = cab.measured_mps.toFixed(2) + " m/s";
    $("height").textContent = cab.bottom_m.toFixed(3) + " m";
    $("packet").textContent = frame.native_reply;
    for (const id of ["a", "b"]) {
      const pose = frame[id], point = plot(pose.xy_m), load = plot(pose.pallet_xy_m);
      const {body, label} = marks[id];
      body.setAttribute("transform","translate("+point+") rotate("+(-pose.yaw_rad*180/Math.PI)+")");
      body.setAttribute("fill", id === selected ? "#67dfc5" : "#a4b7c1");
      marks[id].load.setAttribute("transform","translate("+load+")");
      label.setAttribute("x",point[0]-15); label.setAttribute("y",point[1]-14);
    }
    $("plan").dataset.shutter = String(index);
    $("plan").dataset.seq = String(frame.seq);
  }
  function stopClock() {
    if (frameToken !== undefined) video.cancelVideoFrameCallback?.(frameToken);
    cancelAnimationFrame(animation);
    frameToken = animation = undefined;
  }
  function watch() {
    stopClock();
    const token = generation;
    if (video.requestVideoFrameCallback) {
      const present = (_, metadata) => {
        if (token !== generation || changing) return;
        const i = sampleAt(metadata.mediaTime);
        if (i !== index) display(i);
        frameToken = video.requestVideoFrameCallback(present);
      };
      frameToken = video.requestVideoFrameCallback(present);
    } else {
      const present = () => {
        if (token !== generation || changing) return;
        const i = sampleAt(video.currentTime);
        if (!video.seeking && i !== index) display(i);
        animation = requestAnimationFrame(present);
      };
      animation = requestAnimationFrame(present);
    }
  }
  function message(value) {
    $("load").textContent = value;
    $("load").hidden = !value;
  }
  async function select(id) {
    if (id === selected && (changing || (video.dataset.recording && !video.error))) return;
    if (!changing) resume = !video.paused && !video.ended;
    if (video.seeking && !changing) index = sampleAt(video.currentTime);
    const target = index, token = ++generation;
    changing = true;
    request?.abort();
    const controller = new AbortController();
    request = controller;
    stopClock();
    video.pause();
    if (metadataListener) video.removeEventListener("loadedmetadata", metadataListener);
    if (seekListener) video.removeEventListener("seeked", seekListener);
    selected = id;
    for (const [lane, button] of Object.entries(buttons)) {
      button.setAttribute("aria-pressed", String(lane === selected));
    }
    $("cameraName").textContent = "Forklift " + selected.toUpperCase() + " · Front camera";
    message("Opening forklift " + selected.toUpperCase() + "…");
    const view = data.views[id];
    const ready = () => {
      if (token !== generation || !changing) return;
      if (video.seeking || sampleAt(video.currentTime) !== target) return;
      changing = false;
      display(target);
      message("");
      watch();
      if (resume) video.play().catch(() => { /* The native Play control remains available. */ });
    };
    seekListener = ready;
    metadataListener = () => {
      if (token !== generation) return;
      if (target === 0) ready();
      // Aim inside the exposure so container timescale rounding cannot select
      // the preceding image at an exact frame boundary.
      else video.currentTime = (target + .12) / data.fps;
    };
    video.addEventListener("loadedmetadata", metadataListener, {once:true});
    video.addEventListener("seeked", seekListener);
    video.poster = view.poster;
    delete video.dataset.recording;
    try {
      // Pages supports byte ranges. The same film must also scrub when a
      // simple local HTTP server returns its full body for a range request.
      const response = await fetch(view.file, {headers:{Range:"bytes=0-0"},signal:controller.signal});
      if (!response.ok) throw Error("Camera unavailable");
      let blob;
      if (response.status === 206) await response.body?.cancel();
      else blob = await response.blob();
      if (token !== generation) return;
      const previous = objectURL;
      objectURL = blob ? URL.createObjectURL(blob) : null;
      video.preload = "auto";
      video.src = objectURL || view.file;
      video.dataset.recording = view.file;
      video.load();
      if (previous) URL.revokeObjectURL(previous);
    } catch {
      if (token !== generation) return;
      changing = false;
      message("Camera unavailable. Select a camera to retry.");
    }
  }
  video.addEventListener("seeked", () => {
    if (data && !changing && video.paused) display(sampleAt(video.currentTime));
  });
  video.addEventListener("ended", () => {
    if (data && !changing) display(data.frames.length-1);
  });
  video.addEventListener("error", () => {
    if (!data || !video.dataset.recording || !video.error) return;
    changing = false;
    stopClock();
    message("Camera unavailable. Select a camera to retry.");
  });
  window.addEventListener("pagehide", event => {
    if (event.persisted) return;
    request?.abort();
    if (objectURL) URL.revokeObjectURL(objectURL);
  }, {once:true});
  $("back").addEventListener("click", event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    // The map creates a separate tab using noopener. A closeable tab returns
    // to that live shift; a directly opened bookmark still has a map link.
    if (document.referrer && new URL(document.referrer).origin === location.origin &&
        document.referrer.includes("/Fleet-Orders.html")) {
      event.preventDefault();
      window.close();
      setTimeout(() => { if (!window.closed) location.assign($("back").href); }, 120);
    }
  });
  fetch("twin-front.json").then(response => {
    if (!response.ok) throw Error("Timeline unavailable");
    return response.json();
  }).then(record => {
    data = record;
    $("run").textContent = data.run_id;
    makePlan();
    for (const [id,button] of Object.entries(buttons)) {
      button.disabled = false;
      button.addEventListener("click", () => select(id));
    }
    select(location.hash === "#forklift-2" ? "b" : "a");
  }).catch(() => message("The recorded camera timeline could not be loaded. Reload to retry."));
})();
