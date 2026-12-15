/* A compact roll-up of the existing dispatcher. Neither an ETA model nor
 * a command source. The original handoff and journal controls keep authority. */
(() => {
  "use strict";
  const id = name => document.getElementById(name);
  const narrow = matchMedia("(max-width: 800px)");
  const names = {
    stop: "stopped", brake: "braking", blocked: "blocked", unload: "to unload",
    place: "placing", load: "picking up", move: "moving", wait: "waiting",
    request: "requesting", aboard: "loaded", idle: "ready"
  };
  const job = a => a.id + "/" + a.order_id;
  const say = (el,value) => { if (el.textContent !== value) el.textContent = value; };
  const handoffs = () => [...document.querySelectorAll("#deliveryHandoffs button[data-handoff-order]")];
  const key = b => b.dataset.handoffVehicle + "/" + b.dataset.handoffOrder;

  function phase(a,ready) {
    if (a.operator_stop?.phase === "braking") return "brake";
    if (a.operator_stop?.manual) return "stop";
    if (a.handling?.phase === "place") return "place";
    if (a.handling?.phase === "pickup") return "load";
    if (a.place_option) return ready.has(job(a)) ? "unload" : "blocked";
    if (a.state === "Waiting" || a.wait_for || a.operator_stop) return "wait";
    if (a.state === "Moving") return "move";
    if (a.state === "Requesting") return "request";
    if (a.state === "Live hold" || a.state === "QNX hold") return "blocked";
    if (a.cargo_aboard) return "aboard";
    return "idle";
  }

  function install() {
    const strip = document.createElement("section");
    strip.id = "shiftStrip";
    strip.setAttribute("aria-label","Vehicle status");
    strip.innerHTML = `<div class="shiftLine"><strong></strong>
        <button type="button" class="shiftTimeline" aria-haspopup="dialog">
          <svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true">
            <path d="M1 3h9M5 8h10M2 13h8"/>
          </svg>Timeline</button></div>
      <div class="shiftLineBar" aria-hidden="true"></div>
      <button type="button" class="shiftReview" hidden>Review unload</button>`;
    const summary = strip.querySelector("strong");
    const bar = strip.querySelector(".shiftLineBar");
    const review = strip.querySelector(".shiftReview");
    const timeline = strip.querySelector(".shiftTimeline");
    let waiting;
    const segments = Object.keys(names).map(status => {
      const node = document.createElement("i");
      node.dataset.activity = status;
      bar.append(node);
      return [status,node];
    });
    function dock() {
      const focus = strip.contains(document.activeElement) && document.activeElement;
      (narrow.matches ? id("map") : id("deliveryTotals")).after(strip);
      if (focus) focus.focus({preventScroll:true});
    }
    narrow.addEventListener("change",dock);
    dock();

    // Locate a ready handoff without clicking it. Check the current order and
    // receiver again after the queue has moved between camera and map.
    review.onclick = () => {
      const target = review.dataset.target;
      const panel = id("deliveryHandoffs");
      for (let el = panel.parentElement; el; el=el.parentElement)
        if (el.tagName === "DETAILS") el.open = true;
      requestAnimationFrame(() => {
        const b = handoffs().find(b=>key(b)===target);
        if (!b || b.disabled || !b.getClientRects().length) return;
        b.focus({preventScroll:true});
        b.scrollIntoView({block:"center",inline:"nearest"});
      });
    };
    timeline.onclick = () => {
      const monitor = id("motionMonitor");
      monitor.open = true;
      // With ETA collapsed since startup, the signed timeline can still be
      // loading. Never replay an earlier click after focus or orders change.
      timeline.focus({preventScroll:true});
      clearTimeout(waiting);
      const expiry = performance.now()+5000;
      function show() {
        if (strip.hidden || document.activeElement!==timeline || !monitor.open) return;
        const results = id("shiftResults");
        if (!results || results.hidden || results.disabled) {
          if (performance.now()<expiry) waiting=setTimeout(show,100);
          else monitor.querySelector("summary").focus();
          return;
        }
        results.click();
        if (id("shiftReport")?.open) {
          id("shiftReport").addEventListener("close",() => {
            if (!strip.hidden) timeline.focus({preventScroll:true});
          },{once:true});
        } else results.focus();
      }
      show();
    };

    let last;
    return state => {
      const queue = handoffs().filter(b => !b.disabled);
      const ready = new Set(queue.map(key));
      const fleet = state.vehicles.map(a => phase(a,ready));
      const first = queue.find(b => state.vehicles.some((a,i)=>job(a)===key(b)&&fleet[i]==="unload"));
      const token = [state.paused,!!state.history.length,first && key(first),...fleet].join("/");
      if (last===token) return;
      last=token;
      strip.hidden=!state.history.length && fleet.every(x=>x==="idle");
      if (strip.hidden) return;
      const labels=[];
      for (const [status,node] of segments) {
        const count=fleet.filter(p=>p===status).length;
        node.hidden=!count;
        if (count) {
          node.style.flexGrow=count;
          labels.push(count+" "+names[status]);
        }
      }
      strip.dataset.paused=String(state.paused);
      say(summary,(state.paused?"Paused · ":"")+labels.join(" · "));
      review.hidden=!first;
      review.dataset.target=first?key(first):"";
      if(first) say(review,"Review unload · Order "+first.dataset.handoffOrder);
      timeline.hidden=!state.history.length;
    };
  }
  let refresh;
  window.showShiftStrip = state => {
    if (!id("deliveryTotals")) return;
    if (!refresh) refresh=install();
    refresh(state);
  };
})();
