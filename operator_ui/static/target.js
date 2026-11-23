"use strict";
const el = id => document.getElementById(id);
const names = {hello:"Hello QNX", legacy_decisions:"Braking governor cases", lw1_checks:"LW1 protocol checks",
  lw2_checks:"LW2 protocol checks", route_and_steering:"Route and steering decisions",
  reply_after_receive:"Timeout after server receipt", receiver_supervision:"Receiver failure supervision",
  dock_ready:"Docking service ready", dock_service_log:"Docking service output",
  faults_ready:"Link-fault service ready",faults_service_log:"Link-fault service output",starter_124_checks:"Starter governor checks"};

async function init() {
  const [sessions, library] = await Promise.all(["/api/target-sessions", "/api/catalog"].map(async url => {
    const r = await fetch(url);
    if (!r.ok) throw Error("Could not load the evidence library.");
    return r.json();
  }));
  if (!sessions.length) { el("notice").textContent = "No native proof receipts in this checkout."; el("notice").hidden = false; return; }
  el("sessions").hidden = false;
  const choices = el("session");
  choices.replaceChildren(...sessions.map(r => new Option(r.id.split("/").slice(0,-1).join("/") + " · " + r.status, r.id)));
  const query = new URLSearchParams(location.search);
  if (sessions.some(r => r.id === query.get("receipt"))) choices.value = query.get("receipt");

  function show() {
    const r = sessions.find(s => s.id === choices.value);
    const id = r.identity;
    const fields = [["Trial status", r.status], ["Guest", id ? [id.system,id.release,id.processor].join(" ") : "Identity pending"],
      ["Run ID", r.run_id], ["Started (UTC)", r.started_utc], ["Build revision", r.revision]];
    if (r.failure) fields.push(["Recorded failure", r.failure]);
    el("identity").replaceChildren(...fields.map(([key, value]) => {
      const row = document.createElement("div"), dt = document.createElement("dt"), dd = document.createElement("dd");
      dt.textContent = key; dd.textContent = value; row.append(dt, dd); return row;
    }));
    const program = el("program");
    program.replaceChildren(...r.outputs.map(s => new Option(names[s.step], s.step)));
    if (r.outputs.some(s => s.step === query.get("check"))) program.value = query.get("check");
    function showOutput() {
      const step = r.outputs.find(s => s.step === program.value);
      el("result").textContent = !step ? "No program output recorded." : [
        "Guest process exit " + (step.exit ?? "pending"),
        step.observations_match === true ? "Observed output matched" : step.observations_match === false ? "Observed output differed" : null
      ].filter(Boolean).join(" · ");
      el("stdout").textContent = [step?.stdout?.trimEnd(), step?.stderr?.trimEnd()].filter(Boolean).join("\n");
    }
    program.onchange = showOutput; showOutput();
    const loops = library.records.filter(item => item.target_proof?.receipt === r.id ||
      Object.values(item.native_members || {}).some(member => member.receipt === r.id));
    el("links").replaceChildren(...loops.map(item => {
      const p = document.createElement("p"), a = document.createElement("a");
      a.className = "fixture-link"; a.href = "/?" + new URLSearchParams({record:item.id});
      a.textContent = (item.kind === "runtime" ? (item.target_proof.trial === "dock" ? "LW1 · Finite 1-D dock" : "LW1 · Link-fault trial") : "LW2 · " + item.profile.replaceAll("_"," ") +
                       " · " + Object.keys(item.members).join(", ")) + " →"; p.append(a); return p;
    }));
    if (!loops.length) el("links").textContent = "No matching closed-loop evidence in this checkout.";
  }
  choices.onchange = show; show();
}
init().catch(error => { el("notice").hidden = false; el("notice").textContent = error.message; });
