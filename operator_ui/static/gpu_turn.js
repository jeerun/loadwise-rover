/* Inspect one physical control batch and the specific GPU proposal used by its native command. */
(() => {
  "use strict";
  const SVG = "http://www.w3.org/2000/svg";
  function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  }
  function shape(tag, attributes, text) {
    const node = document.createElementNS(SVG, tag);
    Object.entries(attributes).forEach(([k, v]) => node.setAttribute(k, v));
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function chart(title, description) {
    const figure = element("figure");
    const heading = element("figcaption", title);
    const svg = shape("svg", {viewBox: "0 0 440 199", role: "img", "aria-label": description});
    figure.append(heading, svg);
    return {figure, svg};
  }
  function grid(svg, x1, y1, x2, y2, label, vertical) {
    svg.append(shape("line", {x1, y1, x2, y2, class: "gt-grid"}),
      shape("text", vertical ? {x:x1, y:y2+17, "text-anchor":"middle"}
        : {x:x1-7, y:y1+4, "text-anchor":"end"}, label));
  }
  function trajectory(frames) {
    const {figure, svg} = chart("Measured path · metres", "Top-down PhysX path in world metres. The arrow shows the selected observed pose.");
    const maxX = Math.ceil(Math.max(...frames.map(f => f.x_m)) * 5) / 5;
    const maxY = Math.ceil(Math.max(...frames.map(f => f.y_m)) * 10) / 10;
    // Equal metres per pixel preserve the physical turn shape.
    const scale = Math.min(355 / maxX, 128 / maxY);
    const x = value => 46 + value * scale, y = value => 158 - value * scale;
    for (let v=0; v < maxX+.001; v+=.2) grid(svg, x(v), 21, x(v), 161, v.toFixed(1), true);
    for (let v=0; v < maxY+.001; v+=.1) grid(svg, 44, y(v), 410, y(v), v.toFixed(1), false);
    const points = frames.map(f => x(f.x_m).toFixed(2)+","+y(f.y_m).toFixed(2));
    svg.append(shape("polyline", {points:points.join(" "), class:"gt-full-path"}));
    const covered = shape("polyline", {class:"gt-path"});
    const arrow = shape("path", {d:"M 8 0 L -5 -5 L -3 0 L -5 5 Z", class:"gt-arrow"});
    svg.append(covered, arrow);
    figure.append(element("small","World X runs right, Y runs up. The arrow marks the measured heading."));
    return {figure, update(index) {
      const frame=frames[index];
      covered.setAttribute("points", points.slice(0, index+1).join(" "));
      arrow.setAttribute("transform", `translate(${x(frame.x_m)} ${y(frame.y_m)}) rotate(${-frame.yaw_rad*180/Math.PI})`);
    }};
  }
  function steering(frames) {
    const {figure, svg} = chart("Steering curvature · m⁻¹", "GPU proposals are dashed. QNX approvals are solid. Missing proposals leave gaps.");
    const end = frames.at(-1).time_s;
    const fields=["approved_curvature_per_m","proposed_curvature_per_m"];
    const high = Math.ceil(Math.max(1, ...frames.flatMap(f => fields.map(k => Math.abs(f[k] || 0)))) * 2) / 2;
    const x = t => 41 + t/end*367, y = k => 159 - k/high*124;
    for (let t = 0; t <= end; t++) grid(svg, x(t), 21, x(t), 161, t+" s", true);
    for (let k = 0; k <= high; k+=.5) grid(svg, 40, y(k), 410, y(k), k.toFixed(1), false);
    const styles=["gt-qnx","gt-gpu"];
    for (const [i, key] of fields.entries()) {
      let previous = null, d = "";
      for (const f of frames) {
        const value = f[key];
        if (value === null) { previous=null; continue; }
        // Applied targets are held between control batches.
        const xx=x(f.time_s).toFixed(2), yy=y(value).toFixed(2);
        d += previous === null ? ` M ${xx} ${yy}` : ` H ${xx} V ${yy}`;
        previous=value;
      }
      svg.append(shape("path", {d,class:styles[i]}));
    }
    const cursor = shape("line", {y1:21,y2:161,class:"gt-cursor"});
    svg.append(cursor);
    figure.append(element("small","Dashed amber = CUDA request. Solid green = native approval."));
    return {figure, update(index) {
      cursor.setAttribute("x1",x(frames[index].time_s));
      cursor.setAttribute("x2",x(frames[index].time_s));
    }};
  }
  const css = `
  .gpu-turn{margin-top:16px;padding:clamp(14px,2vw,24px);background:var(--paper,#fbfaf2);border:1px solid var(--line,#bac3b8);color:var(--ink,#1c2f2c)}
  .gpu-turn h2{font-size:clamp(21px,2.1vw,30px);line-height:1.1;margin:5px 0 7px}.gpu-turn .gt-mode{font:600 11px var(--mono,monospace);letter-spacing:.07em;color:#3e6356}
  .gpu-turn .gt-instrument{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));gap:12px;margin:15px 0}
  .gpu-turn figure{border:1px solid var(--soft,#dfe3d6);background:#f1f4ec;margin:0;padding:9px 10px 8px;min-width:0}.gpu-turn figcaption,.gpu-turn label{font-weight:650;font-size:14px}.gpu-turn figure svg{width:100%;height:auto;display:block}.gpu-turn svg text{fill:#53645b;font:12px var(--mono,monospace)}
  .gpu-turn .gt-grid{stroke:#d2dbcf;stroke-width:1}.gpu-turn .gt-full-path,.gpu-turn .gt-path,.gpu-turn .gt-qnx,.gpu-turn .gt-gpu{fill:none;stroke-linejoin:round}
  .gpu-turn .gt-full-path{stroke:#b2c1b6;stroke-width:4}.gpu-turn .gt-path,.gpu-turn .gt-qnx{stroke:#28704d;stroke-width:3}.gpu-turn .gt-gpu{stroke:#99601a;stroke-width:2;stroke-dasharray:6 3}.gpu-turn .gt-cursor{stroke:#3a4d48;stroke-width:1;stroke-dasharray:2 3}.gpu-turn .gt-arrow{fill:#243e35;stroke:#fff;stroke-width:1.1}
  .gpu-turn input[type=range]{display:block;width:100%;margin:6px 0 13px;accent-color:#28694e;min-height:28px}.gpu-turn input[type=range]:focus-visible{outline:2px solid #975b16;outline-offset:2px}
  .gpu-turn .gt-row{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:4px 18px}.gpu-turn output,.gpu-turn dd,.gpu-turn .gt-join{font-variant-numeric:tabular-nums}
  .gpu-turn .gt-values{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,145px),1fr));gap:8px 18px;margin:0 0 12px}.gpu-turn dt,.gpu-turn small{font-size:12px;color:#526359}.gpu-turn dd{margin:2px 0 0;font-weight:650;font-size:16px}.gpu-turn .gt-join{font:12px/1.6 var(--mono,monospace);overflow-wrap:anywhere}.gpu-turn .gt-note{margin-top:7px;color:#526359;font-size:12px}
  `;
  window.loadwiseGpuTurn = data => {
    const {frames, summary} = data;
    const section = element("section",undefined,"gpu-turn");
    section.id = "gpu-turn";
    section.setAttribute("aria-labelledby","gpu-turn-title");
    const style = element("style", css);
    const title = element("h2","GPU proposal, QNX decision");
    title.id="gpu-turn-title";
    const intro = element("p",`The RTX planner scored ${summary.candidates_per_proposal} candidate arcs per proposal. QNX limited the requested curvature in ${summary.native_curvature_reductions_over_0p05_per_m} moving control samples by more than 0.05 m⁻¹.`);
    const map = trajectory(frames), plot = steering(frames), charts = element("div",undefined,"gt-instrument");
    charts.append(map.figure,plot.figure);
    const label = element("label","Inspect simulation time");
    const slider = element("input");
    slider.id="gpu-turn-timeline"; label.htmlFor=slider.id;
    slider.type="range"; slider.min="0"; slider.max=String(frames.length-1); slider.step="1";
    const clock = element("output"); clock.setAttribute("for",slider.id);
    const row = element("div",undefined,"gt-row"); row.append(label,clock);
    const values = element("dl",undefined,"gt-values");
    function value(label) {
      const field=element("div"), text=element("dd");
      field.append(element("dt",label),text); values.append(field); return text;
    }
    const gpu=value("CUDA request"), approved=value("QNX approval"), speed=value("Measured speed"),
      torque=value("Torque per wheel"), reason=value("Intervention");
    const join=element("p",undefined,"gt-join"); join.dataset.command="";
    const footer=element("p", `PhysX pose and speed were sampled at the start of each ${(data.period_s*1000).toFixed(0)} ms batch. Wheel torque was applied through the next ${Math.round(data.period_s/data.dt_s)} physics steps. Run ${data.run_id}.`,"gt-note");
    function draw() {
      const index=Number(slider.value), f=frames[index];
      const v=(n,d)=>n.toFixed(d);
      section.dataset.authority=f.authority; section.dataset.tick=String(f.tick);
      const timing=`${v(f.time_s,2)} s · batch ${f.tick} / ${frames.length}`;
      clock.textContent=timing; slider.setAttribute("aria-valuetext",timing);
      gpu.textContent=f.proposed_curvature_per_m===null ? "No drive proposal" : `${v(f.proposed_curvature_per_m,3)} m⁻¹ · ${v(f.requested_mps,2)} m/s`;
      approved.textContent=f.authority==="HOST" ? "Host fallback" : `${v(f.approved_curvature_per_m,3)} m⁻¹ · ${v(f.approved_mps,2)} m/s`;
      speed.textContent=`${v(f.speed_mps,3)} m/s`; torque.textContent=`${v(f.wheel_torque_nm,3)} N·m`;
      reason.textContent=f.steer_reason && !["CLEAR","STOP"].includes(f.steer_reason) ? `${f.reason} / ${f.steer_reason}` : f.reason;
      if (f.authority==="HOST") {
        join.textContent=`Host actuator fallback · applied ${v(f.applied_mps,2)} m/s at ${v(f.applied_curvature_per_m,3)} m⁻¹. No active QNX command.`;
      } else {
        const plan=f.gpu_source_tick===null ? "Drive proposal inactive" : `GPU pose #${f.gpu_source_tick} (${v(f.gpu_source_time_s,2)} s)`;
        join.textContent=`${plan} → state #${f.source_seq} / tick ${f.source_tick} (${v(f.source_time_s,2)} s) → QNX command #${f.command_seq} → applied batch ${f.tick}.`;
      }
      map.update(index); plot.update(index);
    }
    slider.value=String(data.focus_index);
    slider.addEventListener("input",draw);
    section.append(style,element("div","RECORDED REPLAY · ISAAC PHYSX","gt-mode"),title,intro,charts,row,slider,values,join,footer);
    draw();
    return section;
  };
})();
