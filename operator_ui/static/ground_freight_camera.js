// A displayed video frame names one native journal sample. Only that trial can use this camera.
function createGroundFreightCamera(optics, onSample, onPlayback, onError) {
  const $=id=>document.getElementById(id), image=$("cameraStill"), movie=$("cameraMovie");
  const buttons=[...document.querySelectorAll("[data-camera]")];
  let active=false, kind="still", key="approach", current=0, generation=0, callback=null, pending=null, localFilm=null;
  if(!optics)return null;
  const ticks=optics.movie.ticks, fps=optics.movie.fps;
  const asset=file=>new URL(optics.base+file,document.baseURI).href;
  function nearest(tick){
    let lo=0,hi=ticks.length-1;
    while(lo<hi){const mid=(lo+hi)>>1;if(ticks[mid]<tick)lo=mid+1;else hi=mid;}
    return lo>0 && tick-ticks[lo-1]<=ticks[lo]-tick?lo-1:lo;
  }
  function stop(){
    ++generation;movie.pause();
    if(callback!==null){
      if(movie.cancelVideoFrameCallback)movie.cancelVideoFrameCallback(callback);else cancelAnimationFrame(callback);
      callback=null;
    }
    onPlayback(false);
  }
  function showOriginal(){
    $("original").hidden=kind!=="still";
    if(kind==="still")$("original").href=asset(optics.views[key].file);
    for(const b of buttons)b.setAttribute("aria-pressed",kind==="still"&&b.dataset.camera===key);
  }
  function still(name){
    if(!active)return;
    stop();key=name;kind="still";
    const row=optics.views[key];
    movie.hidden=true;image.alt="Recorded freight vehicle · "+name.replace("hold","stopped at the doorway");
    image.src=asset(row.file);image.hidden=false;showOriginal();onSample(row.tick);
  }
  function guide(name){
    if(!active)return;
    stop();kind="guide";key=name;
    const shot=optics.guide.views[name];current=shot.frame_index;
    movie.hidden=true;image.alt="Recorded delivery · "+name;image.src=shot.src;image.hidden=false;
    showOriginal();onSample(shot.tick);
  }
  async function loadFilm(){
    const url=asset(optics.movie.file);
    // Some static hosts deliver an MP4 without byte ranges or a content length.
    // A complete local media object gives the decoder a seekable timeline on those hosts.
    if(/^https?:/.test(url)&&!localFilm){
      const response=await fetch(url,{credentials:"omit"});
      if(!response.ok)throw Error("Camera film unavailable");
      const bytes=await response.arrayBuffer();
      if(crypto.subtle){
        const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),n=>n.toString(16).padStart(2,"0")).join("");
        if(hash!==optics.movie.sha256)throw Error("Camera film differs from the recorded run");
      }
      localFilm=URL.createObjectURL(new Blob([bytes],{type:"video/mp4"}));
    }
    await new Promise((resolve,reject)=>{
      const failed=()=>{movie.removeEventListener("loadedmetadata",loaded);reject(Error("Could not decode the camera film"));};
      const loaded=()=>{movie.removeEventListener("error",failed);resolve();};
      movie.addEventListener("loadedmetadata",loaded,{once:true});movie.addEventListener("error",failed,{once:true});
      movie.src=localFilm||url;movie.load();
    });
  }
  function ready(){
    if(movie.readyState>=1)return Promise.resolve();
    if(!pending)pending=loadFilm().finally(()=>{pending=null;});
    return pending;
  }
  function displayed(seconds){
    // H.264 frames are uniformly spaced. Map presentation timestamps, including a repeated final frame, to the archive.
    current=Math.max(0,Math.min(ticks.length-1,Math.floor(seconds*fps+0.0001)));
    if(active&&kind==="movie")onSample(ticks[current]);
  }
  function watch(){
    if(!active||kind!=="movie"||movie.paused)return;
    if(movie.requestVideoFrameCallback)callback=movie.requestVideoFrameCallback((_,m)=>{callback=null;displayed(m.mediaTime);watch();});
    else callback=requestAnimationFrame(()=>{callback=null;displayed(movie.currentTime);watch();});
  }
  async function film(tick,play){
    stop();const id=generation;
    try{
      if(movie.readyState<1)$("play").textContent="Loading film…";
      await ready();if(id!==generation||!active)return;
      onPlayback(false);
      let n=nearest(tick);
      if(play&&(n===ticks.length-1||tick<ticks[0]||tick>ticks.at(-1)))n=0;
      kind="movie";current=n;showOriginal();
      const t=(n+.08)/fps;
      const reveal=()=>{
        if(id!==generation||!active||kind!=="movie")return;
        movie.hidden=false;image.hidden=true;displayed(movie.currentTime);
      };
      if(Math.abs(movie.currentTime-t)>1e-6 || movie.readyState<2){
        movie.addEventListener("seeked",reveal,{once:true});movie.currentTime=t;
      }else reveal();
      if(play){await movie.play();if(id!==generation||!active)return;onPlayback(true);watch();}
    }catch(error){if(id===generation&&active){onPlayback(false);onError(error.message);}}
  }
  movie.addEventListener("ended",()=>{if(active&&kind==="movie"){displayed(movie.duration);stop();}});
  image.addEventListener("error",()=>{if(active&&kind!=="movie")onError("Recorded photograph unavailable");});
  window.addEventListener("pagehide",e=>{if(localFilm&&!e.persisted){URL.revokeObjectURL(localFilm);localFilm=null;}});
  buttons.forEach(b=>b.onclick=()=>still(b.dataset.camera));
  return {still,stop,film,guide,
    enable(value){
      active=value;$("filmbar").hidden=!value;
      image.parentElement.classList.toggle("rtx",value);
      if(!value){stop();image.hidden=true;movie.hidden=true;}
    },
    inspect:()=>({active,kind,view:kind==="movie"?null:key,source_tick:kind==="still"?optics.views[key].tick:ticks[current],
      video_frame:kind==="still"?null:current,camera_sha256:optics.camera_sha256})
  };
}
