// The signed, optional module supplies sources and sheet together. All
// times and poses come from the lens's existing two-clock crosscheck.
window.mountReachWheels = function(hud, runs) {
  const keys = ["direct-high", "direct-low"];
  const labels = ["Front left", "Front right", "Rear left", "Rear right"];
  const pairs = [...hud.querySelectorAll(".testHalf")];
  if (pairs.length !== 2 || !keys.every((key, i) => {
    const p = sources[i];
    return p.run === runs[key].id && p.dt === runs[key].dt && p.first === 75 &&
      p.newtons.length === 276 && p.newtons.every(row => row.length === 4 &&
        row.every(n => n === null || Number.isFinite(n) && n >= 0 && n <= 1600));
  })) throw new Error("Wrong tire recording");

  const jobs = pairs.map((panel, side) => {
    const scale = document.createElement("span");
    scale.className = "wheelScale";
    scale.textContent = "2 mm";
    scale.setAttribute("aria-hidden", "true");
    panel.querySelector(".testContact > div").append(scale);
    const card = document.createElement("div");
    card.className = "tireSupport";
    card.dataset.run = sources[side].run;
    card.setAttribute("role", "group");
    card.setAttribute("aria-label", (side === 0 ? "Raised" : "Lowered") + " vertical wheel forces in newtons");
    card.innerHTML = `<div class="loadTitle"><span>Wheel loads (N)</span><time></time></div>
      <div class="loadCells">
        <svg viewBox="0 0 90 108" aria-hidden="true">
          <path d="M22.5 27H67.5M22.5 81H67.5M45 27V81" fill="none" stroke="#748d9b" stroke-width="2"/>
          <path d="M45 43l8 18-8-4-8 4Z" fill="#bed1dc"/>
        </svg>
      </div>
      <div class="loadLegend"><span>Dot area = force</span><span>— No reading</span></div>`;
    const clock = card.querySelector("time");
    const grid = card.querySelector(".loadCells");
    const cells = labels.map((name, i) => {
      const cell = document.createElement("div");
      cell.className = "loadCell";
      cell.dataset.wheel = ["fl", "fr", "rl", "rr"][i];
      cell.innerHTML = `<div><span></span><abbr></abbr><b></b></div>
        <svg viewBox="-22 -22 44 44" aria-hidden="true">
          <circle class="loadRing" r="21"/><circle class="loadDot" r="0"/>
        </svg>`;
      cell.querySelector("span").textContent = name;
      const short = cell.querySelector("abbr");
      short.title = name;
      short.textContent = name.split(" ")[0] + (i % 2 ? " R" : " L");
      grid.append(cell);
      const value = cell.querySelector("b");
      const dot = cell.querySelector(".loadDot");
      return n => {
        // A missing packet is not a measurement of zero or evidence of lift.
        cell.classList.toggle("unknown", n === null);
        value.textContent = n === null ? "—" : n > 0 && n < .05 ? "<0.1" : n.toFixed(1);
        dot.setAttribute("r", n === null ? 0 : Math.sqrt(n)/2);
      };
    });
    panel.append(card);
    return sample => {
      const series = sources[side];
      const values = series.newtons[sample.seq - series.first];
      if (!values || Math.abs(sample.t - sample.seq*series.dt) > 1e-8) {
        card.hidden = true;
        return;
      }
      card.hidden = false;
      card.dataset.seq = sample.seq;
      clock.textContent = sample.t.toFixed(2) + " s";
      cells.forEach((paint, j) => paint(values[j]));
    };
  });
  const style = document.createElement("style");
  style.textContent = sheet;
  document.head.append(style);
  hud.classList.add("withLoads");
  return (raised, low) => {
    jobs[0](raised);
    jobs[1](low);
  };
};
