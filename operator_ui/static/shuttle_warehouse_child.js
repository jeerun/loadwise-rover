// Only the reviewing parent frame can drive the embedded recorded scene.
(() => {
  const cases=JSON.parse(document.getElementById("recordings").textContent);
  const tell=(type,data={})=>parent.postMessage({type,...data},"*");
  let target=null,working=false,previousCamera=null;
  async function render(){
    if(working||!window.studio)return;
    working=true;
    try{
      while(target){
        const command=target;target=null;
        const i=cases.findIndex(c=>c.key===command.caseName),record=cases[i],api=window.studio;
        if(!record||!Number.isInteger(command.frame)||command.frame<0||command.frame>=record.count)continue;
        if(api.state().index!==i){await api.select(i);previousCamera=null;}
        const view={crossing:"follow",overhead:"overview",route:"route"}[command.camera];
        if(view!==previousCamera){api.camera(view);previousCamera=view;}
        api.seek(command.frame);
        const s=api.state();tell("shuttle-painted",{caseName:record.key,run:record.run,frame:s.frame,time_s:s.time,
          camera:s.camera,triangles:s.triangles,links:s.links});
      }
    }catch{tell("shuttle-error");}finally{working=false;}
  }
  addEventListener("message",event=>{
    if(event.source===parent&&event.data?.type==="shuttle-seek"){target=event.data;render();}
  });
  function wait(){
    if(window.studio){tell("shuttle-ready");return;}
    if(document.getElementById("notice").textContent.startsWith("Vehicle view unavailable")){
      tell("shuttle-error");return;
    }
    setTimeout(wait,100);
  }
  wait();
})();
