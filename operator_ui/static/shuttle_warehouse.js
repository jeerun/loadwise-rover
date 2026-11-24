// The recorded engineering view remains usable when the embedded WebGL renderer is unavailable.
const warehouseFrame=field("warehouse"),warehouseButton=field("warehouse-mode"),diagramButton=field("diagram-mode");
let warehouseReady=false,warehouseChoice="warehouse",lastMessage="",lastPaint=null,warehouseUrl;
function warehouseMode(choice){
  warehouseChoice=choice;
  const enabled=choice==="warehouse"&&warehouseReady;
  warehouseFrame.hidden=!enabled;field("scene").style.visibility=enabled?"hidden":"visible";
  warehouseButton.setAttribute("aria-pressed",String(enabled));diagramButton.setAttribute("aria-pressed",String(!enabled));
  lastMessage="";draw();
}
function synchronize(caseName,frame,camera){
  if(!warehouseReady||warehouseChoice!=="warehouse")return;
  const key=[caseName,frame,camera].join("/");
  if(lastMessage===key)return;
  lastMessage=key;
  warehouseFrame.contentWindow.postMessage({type:"shuttle-seek",caseName,frame,camera},"*");
}
window.shuttleWarehouse={get displayed(){return warehouseReady&&warehouseChoice==="warehouse";},
  get ready(){return warehouseReady;},get painted(){return lastPaint;},synchronize};
warehouseButton.onclick=()=>warehouseMode("warehouse");diagramButton.onclick=()=>warehouseMode("diagram");
window.addEventListener("message",event=>{
  if(event.source!==warehouseFrame.contentWindow)return;
  if(event.data?.type==="shuttle-ready"){warehouseReady=true;warehouseButton.disabled=false;warehouseMode(warehouseChoice);}
  else if(event.data?.type==="shuttle-painted"){lastPaint=event.data;}
  else if(event.data?.type==="shuttle-error"){warehouseReady=false;warehouseButton.disabled=true;
    warehouseButton.title="WebGL rendering is unavailable";warehouseMode("diagram");}
});
async function compressedSamples(record){
  const frames=record.poses.frames,stride=1+record.poses.link_order.length*7;
  const bytes=new ArrayBuffer(frames.length*stride*4),out=new DataView(bytes);
  frames.forEach((frame,i)=>{
    [frame.time_s,...frame.poses.flat()].forEach((v,j)=>out.setFloat32((i*stride+j)*4,v,true));
  });
  const stream=new Blob([bytes]).stream().pipeThrough(new CompressionStream("gzip"));
  const gz=new Uint8Array(await new Response(stream).arrayBuffer());let binary="";
  for(let i=0;i<gz.length;i+=16384)binary+=String.fromCharCode(...gz.subarray(i,i+16384));
  return btoa(binary);
}
ready.then(async()=>{
  const cases=[];
  for(const [key,record] of Object.entries(trials)){
    const poses=record.poses,frames=poses.frames,directory=record.source_dir.replace(/^results\//,"");
    cases.push({family:"Transfer shuttle",title:caseNames[key],key,directory,anchor:"base",
      analysis:"Shuttle-Crossing.html",run:poses.run_id,links:poses.link_order,shapes:record.studio_shapes,
      inputs:{"poses.json.gz":record.hashes["poses.json.gz"],"world.sdf":record.hashes["world.sdf"]},
      first:frames[0].time_s,last:frames.at(-1).time_s,count:frames.length,raw_count:frames.length,
      motion:await compressedSamples(record)});
  }
  const shell=new TextDecoder().decode(Uint8Array.from(atob(field("warehouse-shell").textContent),c=>c.charCodeAt(0)));
  const html=shell.replace("__SHUTTLE_CASES__",()=>JSON.stringify(cases).replaceAll("<","\\u003c"));
  warehouseUrl=URL.createObjectURL(new Blob([html],{type:"text/html"}));
  warehouseFrame.src=warehouseUrl;
}).catch(()=>{warehouseButton.title="Warehouse 3D is unavailable in this browser";});
addEventListener("pagehide",()=>{if(warehouseUrl)URL.revokeObjectURL(warehouseUrl);},{once:true});
