// Short silent phone inspection. One exposure per recorded pose.
// No camera interpolation and no invented force for a missing wheel packet.
"use strict";
const {createCanvas,loadImage,GlobalFonts}=require("@napi-rs/canvas");
const {readFileSync:read,writeFileSync:write,mkdirSync}=require("node:fs");
const {createHash}=require("node:crypto");
const {gunzipSync}=require("node:zlib");
const {spawn}=require("node:child_process");
const {once}=require("node:events");
const {join}=require("node:path");
const assert=require("node:assert/strict");

const [input,output,...preview]=process.argv.slice(2);
const layout=input==="--layout";
assert.ok(input&&output&&(!layout||preview.length));
const sha=b=>createHash("sha256").update(b).digest("hex");
const filename="LoadWise-Four-Wheels.mp4",width=1080,height=1920;
const font="operator_ui/vendor/barlow-condensed/BarlowCondensed-SemiBold.ttf";
assert.ok(GlobalFonts.registerFromPath(font,"LW"));
const tape=read(join(__dirname,"motion.json.gz")),sweep=JSON.parse(gunzipSync(tape));
const exposure=layout?null:read(join(__dirname,"exposures.json"));
const shots=layout?[]:JSON.parse(exposure).groups;
const turns=["direct-high","direct-low"].map(k=>sweep.jobs[k]);
assert.deepEqual(sweep.axis,["fl","fr","rl","rr"]);
assert.notEqual(turns[0].run,turns[1].run);
assert.ok(turns.every(t=>t.frames.length===46));
const canvas=createCanvas(width,height),g=canvas.getContext("2d");
const pale="#edf3f1",dark="#08121b",line="#304658",dim="#acbfcc",orange="#ffb672",mint="#82ecd1";
const mono='"Consolas",monospace',display='"LW"',sans='"Segoe UI",Arial';
// One 20 ms sample occupies six frames at 30 fps (0.1x).
// Frozen callouts have their own labels. No time advances within a hold.
const holds=new Map([[267,33],[275,33],[281,45],[289,72],[312,51]]);
const count=n=>holds.get(n)||6;
const total=Array.from({length:46},(_,i)=>count(i+267)).reduce((a,b)=>a+b);
assert.equal(total,480);
function rect(fill,x,y,w,h){g.fillStyle=fill;g.fillRect(x,y,w,h)}
function label(t,x,y,p,c,face,span,align="left",weight=600){
  g.fillStyle=c;g.textAlign=align;g.font=weight+" "+p+"px "+face;
  const w=g.measureText(t).width;
  assert.ok(w<=span,t+" needs "+w+" px, available "+span);
  g.fillText(t,x,y);
}
function dot(x,y,r,c,empty=false){
  g.beginPath();g.arc(x,y,r,0,2*Math.PI);g.fillStyle=c;g.fill();
  if(empty){g.setLineDash([6,6]);g.strokeStyle=dim;g.lineWidth=2;g.stroke();g.setLineDash([])}
}
function reading(v){
  if(Math.abs(v)<.001&&v!==0)return v<0?">−0.001":"<0.001";
  return v.toFixed(3).replace("-","−");
}
function under(frame,x,y,tint){
  const dots=[];
  rect(line,x-64,y-42,128,4);rect(line,x-64,y+38,128,4);
  rect("#233745",x-47,y-37,94,74);
  rect(dim,x+47,y-17,55,4);rect(dim,x+47,y+13,55,4);
  for(let i=0;i<4;i++){
    const force=frame.forces[i],a=x+(i<2?62:-62),b=y+(i%2?40:-40);
    const r=force==null?0:.75*Math.sqrt(force);
    assert.ok(r>=0&&r<=30);
    dot(a,b,33,dark,force==null);
    if(force!=null){g.strokeStyle=dim;g.lineWidth=2;g.stroke();if(r)dot(a,b,r,tint)}
    dots.push(force);
  }
  return dots;
}
async function photo(series,index,x,y,w,h){
  if(layout){
    rect("#203440",x,y,w,h);
    label("LAYOUT TEST",x+w/2,y+h/2,27,dim,mono,w,"center");
    return null;
  }
  const {plan,photos}=shots[series],item=photos[index],camera=series<2?"rig":"tire";
  const tag="film_"+camera+"_"+(series%2?"low":"high");
  assert.equal(plan.id,tag);assert.equal(item.seq,index+267);
  const bytes=read(join(input,tag,item.seq+".png"));
  assert.equal(sha(bytes),item.image);
  const im=await loadImage(bytes);
  assert.equal(im.width*h,im.height*w);
  g.drawImage(im,x,y,w,h);
  return item.image;
}
const cue=[
  [267,"Can it tip?","The same 16 kg load at two fork heights."],
  [275,"Brakes requested","Both trucks enter the stop on a left turn."],
  [281,"Right side rises","Both right tires on the raised truck lift."],
  [285,"The truck rocks back","Watch the top truck’s left rear tire."],
  [289,"Peak gap of 2.306 mm","Three tires have a gap on the raised truck."],
  [291,"Below 2 mm again","Two samples exceeded 2 mm, 20 ms apart."],
  [312,"Both stopped upright","Result at 33 s. The camera ends at 6.24 s."]
];

async function board(n){
  const i=n-267,raw=turns.map(t=>t.frames[i]),photos=[],sensors=[];
  const [a,b]=raw;
  assert.ok(a.seq===n&&b.seq===n&&a.time===b.time&&a.stop===b.stop&&a.stop===(n>=275));
  const [,title,subtitle]=cue.findLast(c=>n>=c[0]);
  rect(dark,0,0,width,height);
  g.save();g.translate(62,74);g.transform(1,0,-.24,1,0,0);
  rect(orange,0,0,66,43);for(let j=0;j<3;j++)rect(dark,15+14*j,8,5,27);g.restore();
  label("LoadWise",151,110,38,pale,sans,190);
  label("Rover",335,110,38,pale,sans,150,"left",400);
  label(holds.has(n)?"FREEZE":"0.1×",818,110,30,dim,mono,157,"right");
  label(a.time.toFixed(2)+" s",1028,110,43,pale,mono,195,"right");
  rect(line,52,148,976,2);
  label(title,52,239,86,pale,display,976);
  label(subtitle,54,304,39,dim,sans,976);
  for(const [j,r] of raw.entries()){
    const y=346+j*522,c=j?mint:orange;
    rect("#10212c",52,y,976,78);
    rect(c,52,y,7,78);
    label(j?"LOW":"RAISED",80,y+52,36,c,mono,152);
    label(r.stroke.toFixed(3)+" m",245,y+52,34,pale,mono,189);
    label("Left rear",666,y+51,33,dim,sans,192,"right");
    label(reading(r.gap_mm)+" mm",1003,y+53,47,c,mono,320,"right");
    photos[j]=await photo(j,i,52,y+81,306,408);
    photos[j+2]=await photo(j+2,i,364,y+78,664,415);
    // Both SVG and film use 864 px for the pad on the 960 px source.
    // Match the camera projection. Do not move the wheel in the picture.
    g.save();
    g.translate(364,y+78);g.scale(664/1536,415/960);
    g.beginPath();g.rect(0,0,1536,960);g.clip();
    g.strokeStyle=c;g.lineWidth=6;g.globalAlpha=.8;
    g.beginPath();g.moveTo(0,864);g.lineTo(1536,864);g.stroke();
    g.setLineDash([16,15]);g.beginPath();
    g.arc(768,864-12*(80+r.gap_mm),960,0,Math.PI);g.stroke();
    g.restore();
    sensors.push(under(r,175+491*j,1484,c));
    label(j?"Low":"Raised",301+j*491,1465,42,c,sans,205);
    label("Front →",301+j*491,1521,32,dim,sans,196);
  }
  rect(line,539,1415,2,137);
  label("Dot area shows tire force. Dashed means no reading.",540,1614,34,dim,sans,987,"center",400);
  const left=63,right=1017,base=1736;
  const X=k=>left+(right-left)*k/45,Y=gap=>base-98*gap/2.5;
  rect(line,left,base,right-left,2);
  rect(dim,X(8)-1,1645,2,92);
  label("Brake",X(8)+10,1675,27,dim,mono,160);
  for(const [j,track] of turns.entries()){
    g.strokeStyle=j?mint:orange;g.lineWidth=6;g.lineJoin="round";
    if(j)g.setLineDash([17,10]);
    g.beginPath();
    for(let k=0;k<46;k++)g.lineTo(X(k),Y(track.frames[k].gap_mm));
    g.stroke();g.setLineDash([]);
  }
  rect(pale,X(i)-1,1640,3,103);
  for(const [j,r] of raw.entries())dot(X(i),Y(r.gap_mm),10,j?mint:orange);
  label("Left rear gap",left,1786,27,dim,mono,450);
  label("5.34 – 6.24 s",right,1786,27,dim,mono,400,"right");
  label(layout?"LAYOUT ONLY":"Recorded Gazebo  /  Host brake",52,1854,29,pale,sans,600);
  label("loadwiserover.com",1027,1854,30,mint,mono,340,"right");
  return {seq:n,time:a.time,length:count(n),title,subtitle,photos,sensors,
    run:turns.map(t=>t.run),gaps:raw.map(r=>r.gap_mm),strokes:raw.map(r=>r.stroke)};
}
async function run(){
  mkdirSync(output);
  if(preview.length){
    for(const n of preview.map(Number)){
      await board(n);
      write(join(output,n+".jpg"),await canvas.encode("jpeg",96));
    }
    return;
  }
  assert.ok(!layout&&shots.length===4&&process.env.LW_FF);
  const file=join(output,filename);
  const encoder=spawn(process.env.LW_FF,["-v","error","-xerror","-n","-f","rawvideo","-pixel_format","rgba",
    "-video_size","1080x1920","-framerate","30","-i","pipe:0","-an",
    "-vf","scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709",
    "-x264-params","colorprim=bt709:transfer=bt709:colormatrix=bt709",
    "-color_range","tv","-colorspace","bt709","-color_primaries","bt709","-color_trc","bt709",
    "-c:v","libx264","-crf","15","-threads","6","-preset","medium","-g","60","-movflags","+faststart",
    "-metadata","title=LoadWise Rover | Four wheels",file],{stdio:["pipe","ignore","inherit"],windowsHide:true});
  const ended=once(encoder,"close"),list=[];
  try{
    for(let n=267;n<=312;n++){
      const plate=await board(n);
      const frame=canvas.data();
      plate.rgba=sha(frame);
      list.push(plate);
      write(join(output,n+".png"),await canvas.encode("png"));
      for(let j=0;j<plate.length;j++){
        await new Promise((ok,bad)=>encoder.stdin.write(frame,e=>e?bad(e):ok()));
      }
    }
  }finally{encoder.stdin.end()}
  assert.deepEqual(await ended,[0,null]);
  const edit={schema:"lw-four-wheels/1",frames:total,rate:30,name:filename,video:sha(read(file)),
    motion:sha(tape),exposures:sha(exposure),clock:sha(read(__filename)),headline:sha(read(font)),list};
  write(join(output,"edit.json"),JSON.stringify(edit,null,2)+"\n");
  console.log(filename,edit.frames,edit.video);
}
run().catch(e=>{console.error(e);process.exitCode=1});
