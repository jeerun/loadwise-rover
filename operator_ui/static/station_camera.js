/* Associate each camera frame and optional stock/pickup receipt with a measured station sample. */
function stationCamera(records, movies){
  const panel=$("shelftransfer"),details=$("stationCamera"),video=$("stationMovie"),timeline=$("handoffTime");
  let selected=null, event=null, clock=0, seekFromVideo=false;
  function move(t){
    timeline.value=t;timeline.dispatchEvent(new Event("input"));
  }
  function paint(){
    if(!selected||!details.open)return;
    const movie=movies[selected.key],i=Math.min(movie.sequence.length-1,Math.floor(video.currentTime*25+.0000001));
    seekFromVideo=true;move(movie.sequence[i].time_s);seekFromVideo=false;
    if(!video.paused&&!video.ended)clock=requestAnimationFrame(paint);
  }
  video.onplay=()=>{cancelAnimationFrame(clock);clock=requestAnimationFrame(paint);};
  video.onended=()=>paint();
  details.ontoggle=()=>{
    if(!details.open){video.pause();return;}
    if(selected){const clip=movies[selected.key];
      // The recorded film plays from its evidence folder (results/endurance-review/handoff-*).
      if(clip&&!video.getAttribute("src"))video.src=clip.src;
    }
  };
  panel.addEventListener("factory:handoff",e=>{
    event=e.detail;
    const record=records.find(r=>r.run_id===event.run_id);
    if(selected!==record){
      cancelAnimationFrame(clock);video.pause();video.removeAttribute("src");video.load();
      details.open=false;selected=record;details.hidden=!movies[record.key];
      if(movies[record.key])video.poster=$(movies[record.key].element+"Still").textContent.trim();
    }else if(event.playing&&!seekFromVideo&&details.open){details.open=false;video.pause();}
    $("receiverTicket").disabled=!(record.complete&&event.phase==="COMPLETE");
    $("endStation").textContent=record.complete?"Inspect confirmed receipt":"Inspect inhibited outcome";
  });
  $("endStation").onclick=()=>{
    details.open=false;
    if(!selected)return;
    move(selected.complete?selected.complete_s:selected.samples.at(-1)[0]);
  };
  $("receiverTicket").onclick=()=>{
    if(!event?.complete||!selected.complete)return;
    const i=selected.samples.findIndex(row=>row[1]==="COMPLETE"),sample=selected.samples[i],cube=selected.poses[i][1][selected.links.indexOf("case")];
    const payload={schema:"loadwise-receiving-event/1",mode:"RECORDED REPLAY",kind:selected.station==="cell-b"?"ready_for_downstream_pickup":"stored",
      event_id:selected.run_id+"/"+sample[8],station_id:selected.station,arrival_run_id:selected.arrival,station_run_id:selected.run_id,
      native_command_sequence:sample[8],native_reason:sample[2],model_sha256:data.model_sha256,governor_sha256:selected.binary,
      time_sim_s:sample[0],case_mass_kg:30,case_position_world_m:cube.slice(0,3),receiver_contact:sample[5],travel_m:sample[7],
      source:selected.source+"/receipt.json",source_sha256:selected.receipt_sha256};
    const url=URL.createObjectURL(new Blob([JSON.stringify(payload,null,2)],{type:"application/json"}));
    const a=document.createElement("a");a.href=url;a.download="LoadWise-"+payload.kind+"-"+selected.run_id+".json";a.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  };
}
