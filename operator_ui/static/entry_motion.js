// The video presentation clock selects a camera shutter and its original native exchange.
(() => {
  const root = document.documentElement;
  if (root.hasAttribute("data-redirect")) return;
  const byId = id => document.getElementById(id);
  const video = byId("motionVideo");
  const poster = byId("motionPoster");
  const graph = byId("motionGraph");
  const cursor = byId("motionCursor");
  const play = byId("motionPlay");
  const seek = byId("motionSeek");
  const buttons = [...document.querySelectorAll("#motionEvents button")];
  const isReplay = root.dataset.mode === "replay";
  const directory = "results/endurance-review/factory-square/entry-motion/";
  const prefersStill = matchMedia("(prefers-reduced-motion: reduce)").matches ||
    navigator.connection?.saveData === true;
  const hasFrameCallback = typeof video.requestVideoFrameCallback === "function";
  let data, lastFrame, shown, seekingFrame = null;
  let loadingMovie = null, movieObjectURL = null, wantsPlayback = false;

  function notice(text) {
    const element = byId("motionNotice");
    element.textContent = text;
    element.hidden = !text;
  }

  function chart() {
    const first = data.first_frame;
    const peak = Math.max(0.1, ...data.frames.map(row => Math.max(row[2],row[3])));
    // Small vertical margins preserve both strokes at zero speed and peak speed.
    const top = peak * 1.05;
    const bottom = -peak * .04;
    graph.setAttribute("viewBox", [first,-top,lastFrame-first,top-bottom].join(" "));
    graph.dataset.firstFrame = first;
    graph.dataset.lastFrame = lastFrame;
    for (const [id,column] of [["speedTrace",2],["commandTrace",3]]) {
      byId(id).setAttribute("points", data.frames.map((row,i) => (i+first)+","+row[column]).join(" "));
    }
    const band = byId("motionHoldBand");
    const brake = Math.max(first, data.events.brake);
    band.setAttribute("x", brake);
    band.setAttribute("y", bottom);
    band.setAttribute("height", top-bottom);
    band.setAttribute("width", Math.max(0,Math.min(lastFrame,data.events.restart)-brake));
    cursor.setAttribute("y1", bottom);
    cursor.setAttribute("y2", top);
    byId("motionYMax").textContent = peak.toFixed(2);
    byId("motionXMin").textContent = (first/data.fps).toFixed(2) + " s";
    byId("motionXMax").textContent = (lastFrame/data.fps).toFixed(2) + " s";
  }

  function showFrame(absolute, presentation) {
    if (shown === absolute && root.dataset.presented === presentation) return;
    const row = data.frames[absolute - data.first_frame];
    if (!row) return;
    shown = absolute;
    root.dataset.presented = presentation;
    graph.dataset.frame = absolute;
    cursor.setAttribute("x1", absolute);
    cursor.setAttribute("x2", absolute);
    const time = (absolute / data.fps).toFixed(2) + " s";
    byId("motionClock").textContent = time;
    byId("motionFrame").textContent = "Frame " + absolute;
    byId("motionSequence").textContent = "#" + row[0];
    byId("motionReason").textContent = row[1];
    const action = {
      AWAIT_LOAD: "Waiting for the pallet", LOAD_ACCEPTED: "Pallet accepted", TRAVEL: "Travelling to shipping",
      CROSSING_OCCUPIED: row[2] > 0 ? "Braking for the crossing" : "Holding at the crossing",
      APPROACH: "Approaching the receiver", ARRIVED: "At the receiver"
    };
    byId("motionAction").textContent = action[row[1]] || "";
    byId("motionSpeed").textContent = row[2].toFixed(2) + " m/s";
    byId("motionCommand").textContent = row[3].toFixed(2) + " m/s";
    byId("motionWire").textContent = row[5];
    if (isReplay) {
      byId("motionRequest").textContent = row[4];
      seek.value = absolute;
      seek.setAttribute("aria-valuetext", time);
      for (const button of buttons) {
        button.setAttribute("aria-pressed", String(data.events[button.dataset.event] === absolute));
      }
    }
  }

  function presented(mediaTime) {
    if (!data || !video.getAttribute("src")) return;
    const offset = Math.min(data.frames.length - 1, Math.max(0,Math.round(mediaTime * data.fps)));
    const absolute = data.first_frame + offset;
    if (seekingFrame !== null) {
      if (absolute !== seekingFrame && (video.paused || video.seeking || absolute < seekingFrame)) return;
      seekingFrame = null;
    }
    showFrame(absolute, isReplay ? "movie" : "clip");
  }
  function watchFrame(_now,metadata) {
    presented(metadata.mediaTime);
    video.requestVideoFrameCallback(watchFrame);
  }
  if (hasFrameCallback) {
    video.requestVideoFrameCallback(watchFrame);
  } else {
    for (const event of ["loadeddata","timeupdate","seeked","ended"]) {
      video.addEventListener(event, () => {
        if (video.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA) {
          // currentTime may fall between shutters on browsers without a presentation callback.
          presented(Math.floor(video.currentTime * data.fps + .00001) / data.fps);
        }
      });
    }
  }

  function buttonState() {
    const running = wantsPlayback || (!video.paused && !video.ended);
    play.textContent = running ? "Pause" : video.ended ? "Replay" : "Play";
    play.setAttribute("aria-pressed", String(running));
  }
  video.addEventListener("play",buttonState);
  for (const event of ["pause","ended"]) video.addEventListener(event, () => {
    wantsPlayback = false;
    buttonState();
  });

  function releaseMovieURL() {
    if (movieObjectURL) URL.revokeObjectURL(movieObjectURL);
    movieObjectURL = null;
  }
  window.addEventListener("pagehide", event => { if (!event.persisted) releaseMovieURL(); });

  function resetToPoster(message) {
    wantsPlayback = false;
    video.pause();
    video.removeAttribute("src");
    video.load();
    releaseMovieURL();
    seekingFrame = null;
    showFrame(data.poster_frame, "poster");
    buttonState();
    notice(message);
  }
  video.addEventListener("error", () => {
    if (data && video.getAttribute("src")) {
      resetToPoster("The film could not be opened. Showing its recorded preview frame.");
    }
  });

  function seekTo(frame) {
    seekingFrame = frame;
    // Land just inside the requested shutter even with a browser's rounded media timescale.
    video.currentTime = (frame - data.first_frame + .12) / data.fps;
  }

  async function loadSeekableMovie() {
    // Pages can stream byte ranges. A plain local HTTP server may instead return the entire
    // file for the first range. Use that response directly as a seekable Blob in that case.
    const response = await fetch(data.movie, {headers:{Range:"bytes=0-0"}});
    if (!response.ok) throw Error("Replay unavailable");
    let source = data.movie;
    if (response.status === 206) {
      await response.body?.cancel();
    } else {
      movieObjectURL = URL.createObjectURL(await response.blob());
      source = movieObjectURL;
    }
    video.preload = "auto";
    video.src = source;
    video.load();
  }
  function openAt(frame) {
    notice("");
    if (!video.getAttribute("src")) {
      seekingFrame = frame;
      loadingMovie ??= loadSeekableMovie().finally(() => { loadingMovie = null; });
      return loadingMovie;
    } else if (shown !== frame || seekingFrame !== null) {
      seekTo(frame);
    }
  }
  video.addEventListener("loadedmetadata", () => {
    if (seekingFrame !== null) seekTo(seekingFrame);
  });
  async function playMovie() {
    wantsPlayback = true;
    buttonState();
    try {
      if (isReplay) {
        await openAt(video.ended ? data.first_frame : seekingFrame ?? shown);
        if (!wantsPlayback) return;
      } else video.src = data.movie;
      await video.play();
    } catch (error) {
      if (error.name === "AbortError") return;
      resetToPoster(isReplay ? "Playback could not start. Press Play to try again." : "");
    }
  }
  play.disabled = true;
  for (const button of buttons) button.disabled = true;
  play.addEventListener("click", () => {
    if (wantsPlayback || !video.paused) {
      wantsPlayback = false;
      video.pause();
      buttonState();
    } else playMovie();
  });
  async function inspectFrame(frame) {
    wantsPlayback = false;
    video.pause();
    buttonState();
    try {
      await openAt(frame);
    } catch {
      resetToPoster("The film could not be opened. Showing its recorded preview frame.");
    }
  }
  seek.addEventListener("input", () => inspectFrame(seek.valueAsNumber));
  for (const button of buttons) {
    button.addEventListener("click", () => inspectFrame(data.events[button.dataset.event]));
  }

  async function initialize() {
    const response = await fetch(directory + (isReplay ? "telemetry.json" : "preview.json"));
    if (!response.ok) throw Error("Missing motion record");
    data = await response.json();
    if (data.schema !== "loadwise-entry-motion/1" || !data.frames.length) throw Error("Invalid motion record");
    lastFrame = data.first_frame + data.frames.length - 1;
    chart();
    byId("motionLoad").textContent = data.payload_kg + " kg";
    byId("motionRun").textContent = data.run_id;
    byId("motionGuest").textContent = data.guest;
    seek.min = data.first_frame;
    seek.max = lastFrame;
    byId("motionEnd").textContent = (lastFrame/data.fps).toFixed(2) + " s";
    showFrame(data.poster_frame, "poster");
    if (isReplay) {
      seek.disabled = false;
      play.disabled = false;
      for (const button of buttons) button.disabled = !Number.isInteger(data.events[button.dataset.event]);
    } else if (!prefersStill) {
      playMovie();
    }
  }
  poster.src = directory + "opening.jpg";
  initialize().catch(() => notice("The motion record could not be opened. The factory map is available."));
})();
