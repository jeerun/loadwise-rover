// Generate the gallery image from each native trial's measured final pose.
import assert from "node:assert/strict";
import {writeFile} from "node:fs/promises";
import {withBrowser,until} from "./chromium.mjs";

const [python,chrome,output]=process.argv.slice(2);
if(!output)throw Error("Pass Python, Chromium and a new PNG path.");
await withBrowser(python,chrome,async({origin,cdp,evaluate})=>{
  await cdp("Emulation.setDeviceMetricsOverride",{width:1440,height:850,deviceScaleFactor:2,mobile:false});
  await cdp("Page.navigate",{url:origin+"/takeover?paused=1"});
  await until(()=>evaluate("Boolean(window.takeoverReplay)"),"three native runs");
  const uri=await evaluate(`(async()=>{
    const {RobotScene}=await import("/robot_scene.js");
    const pair=await (await fetch("/api/takeover")).json();
    const keys=["early","middle","late"];
    const out=document.createElement("canvas");out.width=1280;out.height=720;
    const ctx=out.getContext("2d");
    const dark="#102d2b", light="#f6f4e7",mint="#abedc7",amber="#ffbc73",coral="#ff9c89";
    ctx.fillStyle=dark;ctx.fillRect(0,0,1280,720);
    function label(value,x,y,size,color,weight=650){
      ctx.fillStyle=color;ctx.font=weight+" "+size+"px 'Segoe UI', Arial, sans-serif";ctx.fillText(value,x,y);
    }
    const gap=Math.round(1000*(pair.late.switch_s-pair.early.switch_s));
    label("LOADWISE ROVER   /   QNX MOTION CONTROL",38,47,25,mint);
    label("Three outcomes in "+gap+" ms",34,134,77,light,730);
    const outcomes=["Docked","Crossed the line","Rolled over"], accents=[mint,amber,coral];
    for(const [i,key] of keys.entries()){
      const scene=pair[key],pack=await (await fetch("/api/takeover-poses?side="+key)).json();
      if(scene.run_id!==pack.run_id||scene.world_sha256!==pair.early.world_sha256)throw Error("Unmatched world or session");
      const canvas=document.createElement("canvas");
      Object.assign(canvas.style,{position:"fixed",top:"900px",left:"0",width:"366px",height:"293px"});
      document.body.append(canvas);
      const render=new RobotScene(canvas);
      render.model(scene,pack);render.azimuth=-52;render.elevation=24;render.zoom=1.15;
      render.draw(pack.frames.at(-1));
      const x=Math.round(i*1280/3), end=Math.round((i+1)*1280/3);
      ctx.drawImage(canvas,x,165,end-x,342);
      ctx.fillStyle=accents[i];ctx.fillRect(x,507,end-x-2,5);
      if(i){ctx.fillStyle=dark;ctx.fillRect(x-2,165,4,342);}
      label("SWITCH AT "+scene.switch_s.toFixed(2)+" s",x+20,556,24,accents[i]);
      label(outcomes[i],x+18,619,47,light,720);
      canvas.remove();
    }
    label("Same 30 kg cargo  /  20 ms control period  /  2 ms physics step",25,688,27,"#bdd2c8",500);
    return out.toDataURL("image/png");
  })()`);
  const bytes=Buffer.from(uri.split(",")[1],"base64");
  assert.equal(bytes.readUInt32BE(16),1280);assert.equal(bytes.readUInt32BE(20),720);
  assert.ok(bytes.length<2_000_000);
  await writeFile(output,bytes,{flag:"wx"});
});
