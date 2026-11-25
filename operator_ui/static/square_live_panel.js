/* Loopback-only operator controls. File and published HTTP(S) pages never request a QNX session. */
function installSquareLiveDesk({siteHash,selected,isLive,accept,restore}){
  if(location.protocol!=="http:"||!["localhost","127.0.0.1","[::1]"].includes(location.hostname))return;
  const panel=document.getElementById("liveDesk"),button=document.getElementById("liveSubmit"),status=document.getElementById("liveStatus");
  panel.hidden=false;let connection=null,pending=false,checking=false,observed=null,lastCase=null;
  const message=text=>{status.textContent=text;};const enable=()=>button.disabled=!connection||pending||!selected();
  // One native request/reply pipe is shared by the dispatch desk and the mobile units.
  let tail=Promise.resolve();
  function requestRoute(c){
    const session=connection,observedAt=Date.now();
    const request=async()=>{
      if(!session||connection?.run_id!==session.run_id)throw Error("QNX_DISCONNECTED");
      const body={site_sha256:siteHash,vehicle:c.vehicle,origin_station:c.origin_station,destination:c.destination,door_open:c.door_open,
        closed_edges:[...c.closed_edges],observed_at_ms:observedAt};
      const resp=await fetch("/api/square/route",{method:"POST",headers:{"Content-Type":"application/json","X-LoadWise-Session":session.session_token},
        cache:"no-store",body:JSON.stringify(body),signal:AbortSignal.timeout(6500)});
      const result=await resp.json();if(!resp.ok)throw Error(result.reason||"REQUEST_FAILED");
      if(connection?.run_id!==session.run_id||result.site_sha256!==siteHash||result.run_id!==session.run_id||
        result.guest_identity?.system!=="QNX"||result.guest_identity?.release!=="8.0.0"||result.mode!=="LIVE_QNX"||
        !["ADMIT","HOLD"].includes(result.decision)||!Number.isInteger(result.seq)||result.vehicle!==c.vehicle||
        result.destination!==c.destination||result.origin_station!==c.origin_station||result.door_open!==c.door_open||
        JSON.stringify(result.closed_edges)!==JSON.stringify(c.closed_edges)||!Array.isArray(result.waypoints)||
        result.xy_m?.length!==result.waypoints.length||result.edge_ids?.length!==Math.max(0,result.waypoints.length-1))throw Error("REPLY_MISMATCH");
      return {...result,case:c.case};
    };
    const answer=tail.then(request);tail=answer.catch(()=>{});return answer;
  }
  function disconnected(note){connection=null;observed=null;if(isLive())restore();message(note);enable();}
  const acceptStatus=s=>s?.ready&&s.mode==="LIVE_QNX"&&s.site_sha256===siteHash&&s.guest_identity?.system==="QNX"&&s.guest_identity?.release==="8.0.0"&&typeof s.session_token==="string";
  async function refresh(){
    if(checking||pending||document.hidden)return;checking=true;
    try{
      const resp=await fetch("/api/square/status",{cache:"no-store",signal:AbortSignal.timeout(3500)});
      if(!resp.ok)throw Error("QNX unavailable");const s=await resp.json();
      if(!acceptStatus(s))throw Error("Native session or survey unavailable");
      if(connection&&connection.run_id!==s.run_id&&isLive())restore();connection=s;
      window.squarePresenterRoute=requestRoute;
      if(!isLive())message("QNX 8.0 connected · submit the selected door and aisle inputs.");enable();
    }catch(e){disconnected("QNX disconnected · recorded decisions available.");}finally{checking=false;}
  }
  for(const id of ["vehicle","origin","destination","condition"])document.getElementById(id).addEventListener("change",()=>{
    observed=null;lastCase=null;if(connection)message("Inputs changed · submit to request a new QNX decision.");});
  button.onclick=async()=>{
    if(!connection||pending)return;
    const c=selected();if(!c)return;
    const choice=c.case;pending=true;button.disabled=true;message("Waiting for the native planner…");
    try{
      const result=await requestRoute(c);
      if(selected()?.case!==choice){message("Inputs changed · submit to request a new QNX decision.");return;}
      observed=result;lastCase=choice;accept({...result,case:"live-"+result.seq},true);
      message("Native reply "+result.seq+" · "+(result.host_roundtrip_ns/1e6).toFixed(2)+" ms host round trip.");
    }catch(e){disconnected("Live request unavailable · "+(e.message||"connection lost")+". Showing recorded decisions.");}
    finally{pending=false;enable();}
  };
  window.squareLiveInspection=()=>({ready:!!connection,pending,case:lastCase,reply:isLive()?observed:null});
  refresh();setInterval(refresh,2500);document.addEventListener("visibilitychange",()=>{if(!document.hidden)refresh();});
}
