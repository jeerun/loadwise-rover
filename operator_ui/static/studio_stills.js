/* Attach the completed Isaac captures to their originating Gazebo sample. */
(() => {
  const shots=JSON.parse(document.getElementById("atlas-shots").textContent);
  const stage=document.getElementById("stage"),controls=stage.querySelector(".camera-controls");
  const toggle=document.createElement("button");toggle.id="rtx-still";toggle.textContent="RTX still";toggle.setAttribute("aria-pressed","false");controls.append(toggle);
  const view=document.createElement("div");view.className="capture-view";view.hidden=true;
  const photo=document.createElement("img");photo.id="atlas-photo";const info=document.createElement("div");info.className="capture-source";
  const label=document.createElement("span"),download=document.createElement("a");download.textContent="Save original";info.append(label,download);view.append(photo,info);stage.insertBefore(view,controls);
  let shown=null;
  function close(){view.hidden=true;shown=null;toggle.textContent="RTX still";toggle.setAttribute("aria-pressed","false");}
  toggle.onclick=()=>{
    if(!view.hidden){close();return;}
    const state=window.studio?.state();if(!state)return;const shot=shots[state.index];
    if(state.playing)document.getElementById("play").click();
    const geo=document.getElementById("engineering");if(geo.checked){geo.checked=false;geo.dispatchEvent(new Event("change"));}
    window.studio.camera(shot.camera);window.studio.seek(shot.frame);
    shown=shot.index;view.hidden=false;photo.src=shot.image;photo.alt=shot.title+" · recorded physical pose, path-traced by Isaac Sim";
    download.href=shot.image;download.download="LoadWise-"+shot.file;
    label.textContent="Isaac RTX  ·  "+shot.time.toFixed(2)+" s  ·  1920 × 1080";
    toggle.textContent="Return to 3D";toggle.setAttribute("aria-pressed","true");
  };
  for(const key of ["family","trial","frame","engineering"])document.getElementById(key).addEventListener("input",close);
  for(const key of ["camera-follow","camera-detail","camera-overview","play"])document.getElementById(key).addEventListener("click",close);
  // A bookmarked recording may load through the page API as well as through the controls.
  new MutationObserver(()=>{if(shown!==null && window.studio?.state().index!==shown)close();}).observe(document.getElementById("title"),{childList:true});
  const intent=new URLSearchParams(location.search).get("view");
  if(intent==="inspection"||intent==="rtx"){
    function openPose(){
      if(!window.studio){if(document.getElementById("notice").textContent.startsWith("Vehicle view unavailable"))return;requestAnimationFrame(openPose);return;}
      const shot=shots[window.studio.state().index];
      if(intent==="rtx"){toggle.click();return;}
      window.studio.seek(shot.frame);window.studio.camera("detail");
    } requestAnimationFrame(openPose);
  }
})();