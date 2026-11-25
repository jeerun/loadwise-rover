/* Inspection controls use the selected recording's own clock and observations. */
function factoryFloorTools() {
  const floor=$("floor"), expand=$("mapExpand"), slider=$("mapClock");
  const sample=()=>mapJob==="scout"?data.scout.frames:run.samples;
  let fallback=false,originFocus=null;
  function expanded(){return document.fullscreenElement===floor||fallback;}
  function syncSize(){
    const wide=expanded();floor.toggleAttribute("data-expanded",wide);
    expand.textContent=wide?"Exit full screen":"Full screen";
    expand.setAttribute("aria-expanded",String(wide));
    if(!wide&&originFocus){originFocus.focus({preventScroll:true});originFocus=null;}
  }
  async function leave(){
    if(document.fullscreenElement===floor){await document.exitFullscreen();return;}
    fallback=false;syncSize();
  }
  expand.onclick=async()=>{
    if(expanded()){await leave();return;}
    originFocus=expand;
    if(floor.requestFullscreen){try{await floor.requestFullscreen();return;}catch{/* Standalone mobile browsers may restrict full screen. */}}
    fallback=true;syncSize();expand.focus({preventScroll:true});
  };
  document.addEventListener("fullscreenchange",syncSize);
  floor.addEventListener("keydown",event=>{
    if(!fallback)return;
    if(event.key==="Escape"){event.preventDefault();leave();return;}
    if(event.key==="Tab"){
      const focusable=[...floor.querySelectorAll("a[href],button:not(:disabled),select,input,[tabindex='0']")].filter(e=>e.getClientRects().length);
      const first=focusable[0],last=focusable.at(-1);
      if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus();}
      if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus();}
    }
  });
  floor.addEventListener("click",event=>{if(expanded()&&event.target.closest("a[href]"))leave();},true);
  slider.oninput=()=>{
    stop();stopScout();
    if(mapJob==="scout")scoutTime=slider.valueAsNumber;
    else time=slider.valueAsNumber;
    update();
  };
  $("floorTurn").onclick=()=>{
    stop();time=decisionTime(run);update();
    $("floorMap").focus({preventScroll:true});
  };
  $("floorEnd").onclick=()=>{
    stop();stopScout();
    if(mapJob==="scout")scoutTime=sample().at(-1)[0];
    else time=run.event_s;
    update();
  };
  return ()=>{
    const scout=mapJob==="scout",rows=sample(),i=idx({samples:rows},scout?scoutTime:time),row=rows[i];
    slider.max=rows.at(-1)[0];slider.value=row[0];$("floorClockTime").textContent=secs(row[0]);
    $("floorTurn").hidden=scout||!run.samples.some(s=>s[fields.reason]==="TURN");
    if(scout){
      $("mapReadout").textContent="Scout position  "+row[1][0][0].toFixed(3)+" m";
      $("floorEnd").textContent="Return";
    }else{
      const v=row[fields.approved];
      $("mapReadout").textContent=(v==null?"Host braking":"QNX approved  "+v.toFixed(2)+" m/s")+"   ·   Ground speed  "+row[fields.measured].toFixed(2)+" m/s";
      $("floorEnd").textContent=run.delivery_s===null?"Event":"Dock";
    }
  };
}
