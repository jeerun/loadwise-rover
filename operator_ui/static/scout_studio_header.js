// Open an original inspection photograph at its physical sample in the existing Scout player.
window.loadwiseScoutHeader = function (win, cards, css) {
  "use strict";
  const doc = win.document;
  if (doc.getElementById("scout-studio-header")) return;
  const stage = doc.getElementById("stage");
  const style = doc.createElement("style");
  style.textContent = css;
  doc.head.append(style);
  doc.documentElement.dataset.scoutStudio = "";
  function element(tag, cls, text) {
    const node = doc.createElement(tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;
    return node;
  }
  const section = element("section", "scout-studio");
  section.id = "scout-studio-header";
  section.setAttribute("aria-labelledby", "scout-studio-title");
  const intro = element("div", "scout-studio-intro");
  const title = element("h2", "", "Two-wheel Scout");
  title.id = "scout-studio-title";
  intro.append(element("small", "scout-studio-platform", cards[0].guest + " / RECORDED REPLAY"), title,
    element("p", "", "Select an Isaac Sim portrait to inspect its recorded Gazebo pose in 3D."));
  const choices = element("div", "scout-studio-choices");
  const status = element("p", "scout-studio-message");
  status.setAttribute("role", "status");
  const buttons = [];

  async function inspect(card) {
    for (const button of buttons) button.disabled = true;
    status.textContent = "";
    try {
      const grip = card.key === "grip";
      const settings = grip ? {floorCourse: "handling", sampleMass: String(card.mass_g)}
        : {floorCourse: "recovery", recoveryPolicy: "front-lever", recoveryStep: "1"};
      for (const [id, value] of Object.entries(settings)) {
        const select = doc.getElementById(id);
        select.value = value;
        select.dispatchEvent(new win.Event("change", {bubbles: true}));
      }
      const player = win.scoutFloorRecording;
      await player.request("run", "POST", grip ? {mode: "handling", mass_g: card.mass_g}
        : {mode: "recovery", policy: "front-lever", step_ms: 1});
      await player.request("seek", "POST", {time_s: card.seconds});
      const sample = await player.request("state", "GET");
      if (sample.record_key !== card.recording || sample.run_id !== card.run || sample.seq !== card.seq) {
        throw new Error("Recorded frame differs from the inspection photograph.");
      }
      const camera = doc.querySelector(grip ? '[data-camera="hands"]' : '[data-camera="mechanism"]');
      camera?.click();
      stage.scrollIntoView({block: "start", behavior: "instant"});
      doc.getElementById("floorView").focus({preventScroll: true});
    } catch (error) {
      status.textContent = "Could not open this pose. " + error.message;
    } finally {
      for (const button of buttons) button.disabled = false;
    }
  }

  for (const card of cards) {
    const grip = card.key === "grip";
    const label = grip ? "Specimen lift" : "Front fall";
    const time = card.seconds.toFixed(2) + " s";
    const button = element("button", "scout-studio-shot");
    button.type = "button";
    button.dataset.inspectScout = card.key;
    button.setAttribute("aria-label", "Inspect " + label.toLowerCase() + " at " + time + " in the 3D replay");
    button.title = card.renderer + " replay still · " + card.run + " · observation " + card.seq;
    const photo = element("img");
    photo.src = card.image;
    photo.alt = "";
    photo.width = 3840;
    photo.height = 2160;
    photo.decoding = "async";
    const caption = element("span", "scout-studio-caption");
    caption.append(element("b", "", label), element("small", "", time + " / " + card.mass_g + " g"));
    const arrow = element("span", "scout-studio-arrow", "↗");
    arrow.setAttribute("aria-hidden", "true");
    button.append(photo, caption, arrow);
    button.addEventListener("click", () => inspect(card));
    choices.append(button);
    buttons.push(button);
  }
  section.append(intro, choices, status);
  stage.before(section);
};
