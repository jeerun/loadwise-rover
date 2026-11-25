
/* Inspect the rendered nose at the same sample as the opening QNX decision. */
function installCarrierPortrait(shot) {
  const dialog = document.getElementById("noseInspect");
  const canvas = document.getElementById("noseCanvas");
  const crop = document.getElementById("noseCrop");
  const full = document.getElementById("noseFull");
  const actual = document.getElementById("nosePixels");
  const photo = document.getElementById("heroImage");
  const viewport = document.getElementById("noseViewport");
  let detail = true, source;
  function draw() {
    const [x,y,width,height] = detail ? shot.front_crop_px : [0,0,shot.width,shot.height];
    canvas.width=width;
    canvas.height=height;
    // Decode the whole photograph first. GPU JPEG subset decoders may sample
    // the chroma plane differently at a crop boundary during drawImage().
    const pixels=source.getContext("2d").getImageData(x,y,width,height);
    canvas.getContext("2d").putImageData(pixels,0,0);
    canvas.style.width = actual.checked ? width+"px" : "";
    canvas.style.maxWidth = actual.checked ? "none" : "";
    crop.setAttribute("aria-pressed",String(detail));
    full.setAttribute("aria-pressed",String(!detail));
    viewport.scrollTo(0,0);
    const label = detail ? "Front detail" : "Whole vehicle";
    document.getElementById("noseStamp").textContent=label+" · "+width+" × "+height+" px · QNX command "+shot.command_seq+" · "+shot.time_s.toFixed(2)+" s";
  }
  document.getElementById("inspectNose").onclick=async()=>{
    await photo.decode();
    source=document.createElement("canvas");
    source.width=photo.naturalWidth;source.height=photo.naturalHeight;
    source.getContext("2d").drawImage(photo,0,0);
    detail=true;actual.checked=false;draw();dialog.showModal();
  };
  dialog.addEventListener("close",()=>{source=null;canvas.width=canvas.height=1;});
  document.getElementById("noseClose").onclick=()=>dialog.close();
  crop.onclick=()=>{detail=true;draw();};
  full.onclick=()=>{detail=false;draw();};
  actual.onchange=draw;
}
