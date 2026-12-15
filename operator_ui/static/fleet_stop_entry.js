/* Only the signed map receives this hook. Load the comparison on demand.
 * No reference to the operator's dispatcher is passed to the experiment. */
window.installStopComparison=(monitor,readExchange)=>{
  if (typeof window.squarePresenterRoute==="function") return;
  const button=document.createElement("button");
  button.id="compareStops";
  button.type="button";
  button.textContent="Compare stops";
  button.setAttribute("aria-haspopup","dialog");
  button.setAttribute("aria-label","Compare stops for two forklifts");
  const style=document.createElement("style");
  style.textContent=`#motionMonitor #compareStops{position:absolute;inset:0;padding:0 4px;color:#a2f4de;background:#183b3b;
    font:600 12px system-ui;border:1px solid #49837b;border-radius:4px;cursor:pointer;pointer-events:auto}
    #motionMonitor #compareStops:not([hidden]){display:block}
    #motionMonitor #compareStops:focus-visible{outline:2px solid #ffbd7d;outline-offset:1px}
    .workspace:not(.mapExpanded) #motionMonitor[data-context=map]:has(#compareStops:not([hidden])) {
      & .motionChart {min-height:44px}
      & :is(.motionMetric,.motionTime) {display:none}
    }
    #motionMonitor #compareStops:hover{background:#1c514c}
    #motionMonitor #compareStops:before{content:"▶";font-size:10px;margin-right:6px}
    #motionMonitor:not([data-context=map]) #compareStops,.mapExpanded #compareStops{display:none!important}
    @media(max-width:360px){#motionMonitor #compareStops{font-size:11px}}`;
  document.head.append(style);
  monitor.querySelector(".motionChart").append(button);

  const ready = new Map();
  function load(tag,name,integrity) {
    if (!ready.has(name)) ready.set(name,new Promise((resolve,reject)=>{
      const el=document.createElement(tag);
      if (tag==="link") {el.rel="stylesheet";el.href=name}
      else el.src=name;
      el.integrity=integrity;
      el.crossOrigin="anonymous";
      el.onload=resolve;
      el.onerror=()=>{el.remove();ready.delete(name);reject()};
      document.head.append(el);
    }));
    return ready.get(name);
  }
  let open;
  button.onclick=async()=>{
    if (button.ariaBusy==="true" || button.hidden || document.querySelector("dialog[open]")) return;
    button.ariaBusy="true";
    button.textContent="Loading…";
    try {
      if (!open) {
        await Promise.all([load("link","compare-stops.css","@STOP_STYLE@"),
                           load("script","compare-stops.js","@STOP_JS@")]);
      }
      // A cold deep link can beat the optional surface finishes. Cap this
      // wait so that a failed detail download cannot prevent the plan view.
      const until=performance.now()+1400;
      while(!document.documentElement.dataset.serviceBanks && performance.now()<until)
        await new Promise(r=>setTimeout(r,40));
      button.textContent="Compare stops";
      if(button.hidden || document.querySelector("dialog[open]"))return;
      if (!open) {
        const [create,motion]=window.newStopModel();
        open=window.createStopComparison(create,readExchange,motion);
      }
      open();
    } catch {
      button.textContent="Retry stop test";
    } finally {button.ariaBusy="false"}
  };
  const params=new URLSearchParams(location.search);
  if (params.get("compare")==="stops" && !["tour","relay","pickup","rack","workcell","shelf"].some(k=>params.has(k)))
    window.addEventListener("loadwise:desk-ready",()=>requestAnimationFrame(()=>button.click()),{once:true});
};
