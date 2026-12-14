// Four transparent on-camera titles and two replacement chapter headers.
// Use project type for the new close-up, like the adjacent conveyor shot.
"use strict";
const {createCanvas, GlobalFonts} = require("@napi-rs/canvas");
const {writeFileSync, mkdirSync} = require("node:fs");
const {join} = require("node:path");
const assert = require("node:assert/strict");
const out = process.argv[2];
mkdirSync(out);
assert(GlobalFonts.registerFromPath("operator_ui/vendor/barlow-condensed/BarlowCondensed-SemiBold.ttf", "Display"));
const w=1920, h=1080, paper="#f9f9f3", amber="#ffbd75", aqua="#90f0de";
const canvas=createCanvas(w,h), g=canvas.getContext("2d");
function rect(x,y,width,height,c){g.fillStyle=c;g.fillRect(x,y,width,height)}
function type(s,x,y,size,c,opts={}){
  g.fillStyle=c;
  g.font="600 "+size+"px "+(opts.body||"Consolas");
  g.textBaseline="alphabetic";
  g.textAlign=opts.right?"right":"left";
  assert(g.measureText(s).width<(opts.limit||1700),s);
  g.fillText(s,x,y);
}
function save(key){
  writeFileSync(join(out,key+".png"),canvas.toBuffer("image/png"),{flag:"wx"});
  g.clearRect(0,0,w,h);
}
function header(name,line,shade){
  const band=g.createLinearGradient(0,0,w,h);
  band.addColorStop(0,"#13232d");band.addColorStop(1,"#060d14");
  rect(597,4,w-597,104,band);
  type(line,1844,79,27,shade,{right:true,limit:1232});
  save(name);
}
function location(name,slug,title,detail,top=false){
  const x=74;
  const gradient=g.createLinearGradient(0,top?0:1080,0,top?264:785);
  gradient.addColorStop(0,"rgba(4,16,19,.91)");
  gradient.addColorStop(.55,"rgba(4,16,19,.68)");
  gradient.addColorStop(1,"rgba(4,16,19,0)");
  rect(0,top?0:785,w,top?264:295,gradient);
  const y=top?79:932;
  rect(x,y-19,9,24,amber);
  type(slug,x+26,y,26,aqua,{limit:1060});
  type(title,x-2,y+73,64,paper,{body:"Display",limit:1220});
  type(detail,w-74,y+67,29,paper,{right:true,limit:505});
  type("MAP MOTION   /   ISAAC RTX   /   3.33×",w-74,y,24,paper,{right:true,limit:580});
  save(name);
}
rect(60,817,871,191,"rgba(6,19,22,.88)");
rect(60,817,8,191,amber);
type("SHIPPING F    /    N2   ·   L3   ·   B5",100,864,26,aqua);
type("Turn with the forks up?",99,932,65,paper,{body:"Display",limit:812});
type("16 kg with pallet   /   Map motion   /   Isaac RTX   /   3.33×",100,978,23,paper,{limit:810});
save("rack");
header("lift","HOST BRAKE TEST    /    MATCHED GAZEBO RUNS",amber);
header("hold","NATIVE QNX 8.0    /    SEPARATE GAZEBO RUN",aqua);
location("board","SHIPPING F    /    F-RT   →   PT1","One carton, two robots","F-N2-L3-B5",true);
location("road","AFTER OPERATOR RELEASE    /    PT1","Across the factory","Shipping F  →  West",true);
location("west","WEST RECEIVING    /    PT1","At the receiving pad","F-N2-L3-B5",true);
