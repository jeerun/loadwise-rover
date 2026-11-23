// Ground-fixed side view for the four-wheel QNX replay. The single-page site adds it to the unmodified
// Simulation desk. It decodes the same embedded Gazebo recordings as the plan view and projects world X
// and Z directly, so only measured link poses move against the floor ruler.
(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const TONE = {early: {ink: "#007b71", tire: "#274942", cargo: "#82a99a", name: "Early turn"},
    late: {ink: "#b44a2c", tire: "#703e2d", cargo: "#db9e7c", name: "Late turn"}};
  const STYLE = `#sideStrip{display:grid;grid-template-columns:minmax(250px,470px) minmax(0,1fr);border-top:1px solid #c2cec1;background:#fffefa}
#sideStrip .sideDraw{position:relative;border-right:1px solid #d5ddd2;background:#eef1e7}
#sideStrip canvas{display:block;width:100%;height:196px}
.sideHead{position:absolute;left:10px;right:10px;top:5px;display:flex;justify-content:space-between;align-items:baseline;pointer-events:none;color:#1e3e35}
.sideHead b{font:650 13px/1.2 "Segoe UI",Arial,sans-serif}
.sideHead span{font:10px/1.2 monospace;color:#52655a}
.sideInfo{display:flex;flex-direction:column;justify-content:center;gap:8px;padding:9px 16px 10px;min-width:0}
.sideInfo dl{display:flex;flex-wrap:wrap;gap:6px 24px;margin:0}
.sideInfo dt{font-size:11px;color:#52655a;white-space:nowrap}
.sideInfo dd{margin:0;font:600 15px/1.35 monospace;font-variant-numeric:tabular-nums;white-space:nowrap}
.sideActions{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.sideActions .pick{display:flex;margin-right:4px}
.sideActions .pick button{border-radius:0;padding:5px 10px;font-size:12px}
.sideActions .pick button:first-child{border-radius:3px 0 0 3px;border-right:0}
.sideActions .pick button:last-child{border-radius:0 3px 3px 0}
#watchStrike{background:#244f42;color:#fff;border-color:#244f42;font-weight:650}
#watchStrike:hover{background:#346452}
#watchPass{font-weight:650}
.sideInfo small{font-size:11.5px;line-height:1.35;color:#55695d;max-width:70ch}
@media(max-width:720px){#sideStrip{grid-template-columns:minmax(0,1fr)}#sideStrip .sideDraw{border-right:0;border-bottom:1px solid #d5ddd2}
#sideStrip canvas{height:156px}.sideInfo{padding:7px 9px 9px;gap:6px}.sideInfo dl{gap:4px 16px}.sideInfo dd{font-size:13px}
.sideActions button{font-size:11px;padding:5px 8px}.sideInfo small{font-size:10.5px}}`;
  let data, chosen = null, watch = null, drawn = "", metrics = null, hatch = null;
  const rows = k => data.runs[k].rows, end = k => rows(k).at(-1).values[0];
  const active = (k, s) => rows(k)[Math.max(0, Math.min(rows(k).length - 1, Math.floor((s + 1e-9) / .02) - 1))];
  const fmt = (v, n, signed = false) => { const t = Number(v).toFixed(n); return Number(t) === 0 ? (0).toFixed(n) : signed && v > 0 ? "+" + t : t; };
  function point(pose, [u, v, w]) {
    const [x, y, z, qx, qy, qz, qw] = pose;
    return [x + (1 - 2 * (qy * qy + qz * qz)) * u + 2 * (qx * qy - qz * qw) * v + 2 * (qx * qz + qy * qw) * w,
      y + 2 * (qx * qy + qz * qw) * u + (1 - 2 * (qx * qx + qz * qz)) * v + 2 * (qy * qz - qx * qw) * w,
      z + 2 * (qx * qz - qy * qw) * u + 2 * (qy * qz + qx * qw) * v + (1 - 2 * (qx * qx + qy * qy)) * w];
  }
  function hull(points) {
    points.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    const half = list => { const out = [];
      for (const p of list) { while (out.length > 1) { const a = out.at(-2), b = out.at(-1);
        if ((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) > 0) break; out.pop(); } out.push(p); }
      return out.slice(0, -1); };
    return half(points).concat(half([...points].reverse()));
  }
  function stripes(k) {
    if (hatch) return hatch;
    const tile = document.createElement("canvas"); tile.width = tile.height = 9;
    const t = tile.getContext("2d"); t.fillStyle = "#826c4a"; t.fillRect(0, 0, 9, 9); t.strokeStyle = "#d5ad68"; t.lineWidth = 2.6;
    for (const o of [-9, 0, 9]) { t.beginPath(); t.moveTo(o, 9); t.lineTo(o + 9, 0); t.stroke(); }
    return hatch = k.createPattern(tile, "repeat");
  }
  const shown = t => chosen ?? (t <= end("late") + 1e-9 ? "late" : "early");

  function draw(s) {
    const c = $("sideCanvas"), w = c.clientWidth, h = c.clientHeight;
    if (!w || !h) return;
    const run = shown(s.t), key = [s.t, run, w, h, s.playing, Boolean(watch)].join();
    if (key === drawn) return;
    drawn = key;
    const k = c.getContext("2d"), dpr = Math.min(devicePixelRatio || 1, 2);
    if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) { c.width = Math.round(w * dpr); c.height = Math.round(h * dpr); }
    k.setTransform(dpr, 0, 0, dpr, 0, 0); k.clearRect(0, 0, w, h);
    const tone = TONE[run], row = active(run, s.t), parts = data.runs[run].parts, base = row.poses[0];
    const ground = h - 16, scale = Math.min((w - 8) / 2.35, (ground - 24) / 1.07), mid = base[0] + .34;
    const X = x => w / 2 + (x - mid) * scale, Z = z => ground - z * scale;
    // Floor and a ruler in world metres along the aisle. The ruler never moves with the rover.
    k.fillStyle = "#e1e6da"; k.fillRect(0, ground, w, h - ground);
    k.strokeStyle = "#76887e"; k.lineWidth = .8; k.beginPath(); k.moveTo(0, ground); k.lineTo(w, ground); k.stroke();
    k.font = "9px Consolas,monospace"; k.textAlign = "center"; k.textBaseline = "alphabetic";
    const every = scale < 62 ? 10 : 5;
    for (let n = Math.ceil((mid - w / 2 / scale) * 10); n <= (mid + w / 2 / scale) * 10; n++) {
      const x = X(n / 10), major = n % 5 === 0;
      k.strokeStyle = major ? "#7f9086" : "#aab6ab"; k.beginPath(); k.moveTo(x, ground - (major ? 4 : 1.5)); k.lineTo(x, ground + (major ? 4 : 2)); k.stroke();
      if (n % every === 0 && x > 14 && x < w - 14) { k.fillStyle = "#56655b"; k.fillText((n / 10).toFixed(every === 10 ? 0 : 1) + " m", x, h - 3); }
    }
    const corners = [];
    for (const part of parts) {
      const pose = row.poses[part.link];
      if (part.radius) corners.push(point(pose, part.center));
      else for (const a of [-.5, .5]) for (const b of [-.5, .5]) corners.push(point(pose, [part.center[0] + part.size[0] * a, part.center[1] + part.size[1] * b, part.center[2]]));
    }
    const lateral = [Math.min(...corners.map(p => p[1])) - .04, Math.max(...corners.map(p => p[1])) + .04];
    const blocks = data.runs[run].barriers.map((b, i) => {
      const [cx, cy, cz] = b.center_m, [sx, sy, sz] = b.size_m;
      return {name: "Barrier " + "AB"[i], x0: cx - sx / 2, x1: cx + sx / 2, top: cz + sz / 2, far: cy > base[1],
        inPath: !(lateral[1] < cy - sy / 2 || lateral[0] > cy + sy / 2)};
    });
    function barrier(b) {
      const x0 = X(b.x0), x1 = X(b.x1), top = Z(b.top);
      if (x1 < -4 || x0 > w + 4) return;
      k.save(); k.globalAlpha = b.inPath ? .95 : .3; k.fillStyle = stripes(k); k.fillRect(x0, top, x1 - x0, ground - top); k.restore();
      k.save(); k.strokeStyle = "#725f43"; k.lineWidth = 1; if (!b.inPath) k.setLineDash([3, 2]); k.strokeRect(x0, top, x1 - x0, ground - top); k.restore();
      k.fillStyle = "#5f5038"; k.font = "600 10px Segoe UI,Arial,sans-serif"; k.textAlign = "center";
      k.fillText(b.name + (b.inPath ? "" : " · beside the path"), Math.max(52, Math.min(w - 52, (x0 + x1) / 2)), top - 4);
    }
    function poly(points, fill, stroke, alpha = 1) {
      const outline = hull(points); if (!outline.length) return;
      k.beginPath(); k.moveTo(...outline[0]); for (const p of outline.slice(1)) k.lineTo(...p); k.closePath();
      k.save(); k.globalAlpha = alpha; k.fillStyle = fill; k.fill(); k.restore(); k.strokeStyle = stroke; k.lineWidth = 1.3; k.stroke();
    }
    function box(part, fill, alpha) {
      const pose = row.poses[part.link], pts = [];
      for (const a of [-.5, .5]) for (const b of [-.5, .5]) for (const d of [-.5, .5]) {
        const q = point(pose, [part.center[0] + part.size[0] * a, part.center[1] + part.size[1] * b, part.center[2] + part.size[2] * d]);
        pts.push([X(q[0]), Z(q[2])]);
      }
      poly(pts, fill, tone.ink, alpha);
    }
    const wheels = [];
    function tire(part, alpha) {
      const pose = row.poses[part.link], q = point(pose, part.center), spoke = point(pose, [part.radius * .78, 0, 0]);
      k.save(); k.globalAlpha = alpha; k.fillStyle = tone.tire; k.beginPath(); k.arc(X(q[0]), Z(q[2]), part.radius * scale, 0, Math.PI * 2); k.fill(); k.restore();
      k.strokeStyle = tone.ink; k.lineWidth = 1; k.beginPath(); k.arc(X(q[0]), Z(q[2]), part.radius * scale, 0, Math.PI * 2); k.stroke();
      k.strokeStyle = "#f1ebcb"; k.lineWidth = 1.1; k.globalAlpha = alpha; k.beginPath(); k.moveTo(X(q[0]), Z(q[2])); k.lineTo(X(spoke[0]), Z(spoke[2])); k.stroke(); k.globalAlpha = 1;
      wheels[part.link - 1] = {x_m: q[0], z_m: q[2], px: [X(q[0]), Z(q[2])], radius_m: part.radius};
    }
    for (const b of blocks) if (b.far) barrier(b);
    const tires = parts.filter(p => p.radius), deck = parts.find(p => p.name === "deck"), cargo = parts.find(p => p.name === "cargo");
    // The viewer stands on the rover's right. Left wheels are behind the deck, right wheels in front.
    for (const part of tires) if (point(row.poses[part.link], part.center)[1] > base[1]) tire(part, .5);
    box(deck, tone.ink, .3);
    const foot = point(base, [0, 0, deck.center[2] + deck.size[2] / 2]), head = point(base, [0, 0, cargo.center[2] - cargo.size[2] / 2]);
    k.save(); k.strokeStyle = tone.ink; k.lineWidth = 1; k.setLineDash([3, 3]); k.beginPath(); k.moveTo(X(foot[0]), Z(foot[2])); k.lineTo(X(head[0]), Z(head[2])); k.stroke(); k.restore();
    box(cargo, tone.cargo, .95);
    for (const part of tires) if (point(row.poses[part.link], part.center)[1] <= base[1]) tire(part, .96);
    for (const b of blocks) if (!b.far) barrier(b);
    const lift = pair => (pair.reduce((sum, i) => sum + wheels[i].z_m - wheels[i].radius_m, 0) / pair.length) * 1000;
    const front = lift([0, 1]), rear = lift([2, 3]), pitch = row.values[8];
    for (const [value, index] of [[front, 1], [rear, 3]]) {
      if (value < 1.5) continue;
      // Dimension the gap under a lifted wheel pair.
      const x = wheels[index].px[0], under = Z(wheels[index].z_m - wheels[index].radius_m);
      k.strokeStyle = "#8c3a1c"; k.lineWidth = 1.4; k.beginPath(); k.moveTo(x - 5, under); k.lineTo(x + 5, under); k.moveTo(x, under); k.lineTo(x, ground); k.stroke();
      k.fillStyle = "#8c3a1c"; k.font = "600 10px Consolas,monospace"; k.textAlign = "right"; k.fillText("+" + value.toFixed(0) + " mm", x - 8, ground - 3);
    }
    $("sideRun").textContent = tone.name + (chosen ? "" : " · auto") + " · " + fmt(row.values[0], 2) + " s";
    $("sidePitch").textContent = fmt(pitch, 1, true) + "°" + (pitch > .05 ? " nose down" : pitch < -.05 ? " nose up" : "");
    $("sideLift").textContent = fmt(front, 0) + " / " + fmt(rear, 0) + " mm";
    $("sideSpeed").textContent = fmt(row.values[1], 2) + " m/s";
    for (const button of document.querySelectorAll("[data-side]")) button.setAttribute("aria-pressed", String(button.dataset.side === run));
    metrics = {run, auto: !chosen, run_id: data.runs[run].run_id, t: s.t, sample_s: row.values[0], pitch_deg: pitch, roll_deg: row.values[7],
      speed_mps: row.values[1], front_lift_mm: front, rear_lift_mm: rear, px_per_m: scale, mid_m: mid, ground_px: ground,
      base_px: [X(base[0]), Z(base[2])], wheels, barriers: blocks.map(b => ({name: b.name, in_path: b.inPath, x0_px: X(b.x0), x1_px: X(b.x1)})),
      watching: watch ? {...watch} : null};
  }

  function play(run, from, until, rate) {
    const select = $("rate"), restore = watch ? watch.restore : select.value;
    chosen = run; select.value = rate;
    window.simDesk.seek(from); $("play").click();
    watch = {run, from, until, rate: Number(rate), restore};
  }
  function tick() {
    const s = window.simDesk.state();
    if (watch && (!s.playing || s.t >= watch.until - 1e-9)) {
      // The slow passage is over, or the reviewer took the transport. Hand the normal rate back.
      if (s.playing) window.simDesk.seek(watch.until);
      $("rate").value = watch.restore; watch = null;
    }
    draw(window.simDesk.state());
    requestAnimationFrame(tick);
  }
  async function start() {
    for (let i = 0; !window.simDesk && i < 400; i++) await new Promise(r => setTimeout(r, 50));
    if (!window.simDesk) return;
    const packed = Uint8Array.from(atob($("records").textContent), ch => ch.charCodeAt(0));
    data = await new Response(new Blob([packed]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
    document.head.append(Object.assign(document.createElement("style"), {id: "sideStyle", textContent: STYLE}));
    const strip = document.createElement("section");
    strip.id = "sideStrip"; strip.setAttribute("aria-label", "Ground-fixed side view of the measured rover");
    strip.innerHTML = `<div class="sideDraw"><div class="sideHead"><b>Side view</b><span id="sideRun"></span></div>
<canvas id="sideCanvas" role="img" aria-label="Measured side elevation of the selected rover, its four wheels, raised cargo, the barriers and a stationary floor ruler"></canvas></div>
<div class="sideInfo"><dl><div><dt>Deck pitch</dt><dd id="sidePitch">—</dd></div><div><dt>Wheel lift · front / rear</dt><dd id="sideLift">—</dd></div><div><dt>Speed</dt><dd id="sideSpeed">—</dd></div></dl>
<div class="sideActions" role="group" aria-label="Side view run and measured sequences"><span class="pick"><button type="button" data-side="early" aria-pressed="false">Early</button><button type="button" data-side="late" aria-pressed="false">Late</button></span>
<button type="button" id="watchStrike">▶ Watch tire strike</button><button type="button" id="watchPass">▶ Watch clean pass</button></div>
<small>World X–Z projection of the recorded Gazebo collision shapes. The floor ruler is fixed. The dashed line joins the deck and the raised 30 kg cargo, which are one rigid link.</small></div>`;
    document.querySelector(".sheet .caption").after(strip);
    const late = data.runs.late.events, early = data.runs.early.events, snap = t => Math.max(.02, Math.round(t / .02) * .02);
    $("watchStrike").onclick = () => play("late", snap(late.contact_s - .12), snap(late.contact_s + .64), ".25");
    $("watchPass").onclick = () => play("early", snap(early.gate_a_s - .6), snap(early.gate_a_s + .6), ".5");
    $("watchStrike").disabled = !Number.isFinite(late.contact_s); $("watchPass").disabled = !Number.isFinite(early.gate_a_s);
    for (const button of document.querySelectorAll("[data-side]")) button.onclick = () => { chosen = button.dataset.side; drawn = ""; };
    new ResizeObserver(() => { drawn = ""; }).observe($("sideCanvas"));
    Object.defineProperty(window, "simDeskSide", {value: Object.freeze({state: () => metrics && structuredClone(metrics),
      windows: () => ({strike: [snap(late.contact_s - .12), snap(late.contact_s + .64)], pass: [snap(early.gate_a_s - .6), snap(early.gate_a_s + .6)]})})});
    requestAnimationFrame(tick);
  }
  start().catch(error => console.error("Side view unavailable", error));
})();
