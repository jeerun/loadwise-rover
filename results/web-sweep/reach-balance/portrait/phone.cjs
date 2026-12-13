// A phone edit of the short. Reframe from clean shutters and layout captures,
// never from a scaled or cropped picture of the finished 16:9 composite.
const {createCanvas,loadImage,GlobalFonts}=require("@napi-rs/canvas");
const {readFileSync:read,writeFileSync:write,mkdirSync}=require("node:fs");
const {createHash}=require("node:crypto");
const {gunzipSync}=require("node:zlib");
const {spawn}=require("node:child_process");
const {once}=require("node:events");
const {join}=require("node:path");
const assert=require("node:assert/strict");
const [work,out,...preview]=process.argv.slice(2);
const proof=join(__dirname,".."),film=join(proof,"film");
const sha=b=>createHash("sha256").update(b).digest("hex");
const doc=file=>JSON.parse(read(join(film,file)));
const edit=doc("edit.json"), timeline=doc("frames.json"), app=doc("captures.json");
const shutters=JSON.parse(read(join(work,"film-proof.json"))),source=doc("short.json");
const csv=read("results/endurance-v2/shipping-loaded-turn/native-high/trace.csv");
const [keys,...rows]=csv.toString().trim().split(/\r?\n/).map(r=>r.split(","));
const sweep=JSON.parse(read(join(proof,"analysis.json")));
const slot=sweep.slots.find(t=>t.id===app.item);
const track=read(join(film,"track.json.gz")), poses=JSON.parse(gunzipSync(track)).frames;
assert.equal(sha(csv),sweep.recordings["native-high"].files["trace.csv"]);
assert.equal(shutters.ordered_sha256,timeline.images);
assert.equal(sha(read(join(film,"captures.json"))),"bbc1726ca115094aa7a6bef8c4dd80dbfd4bd12f20936c3adcf8cb6db22b5e8f");
assert.equal(sha(Buffer.concat(shutters.images.map(x=>Buffer.from(x[2],"hex")))),timeline.images);
assert.equal(sha(track),shutters.track);
assert.equal(timeline.app_manifest,app.manifest);
assert.equal(timeline.events.length,1780);
assert.equal(sha(read(join(film,"frames.json"))),source.inputs.clock);
assert.equal(sha(read(join(film,"captions.srt"))),source.inputs.captions);
assert.ok(app.passed&&app.item==="F-N2-L3-B5"&&edit.rate===30);
const canvas=createCanvas(1080,1920),g=canvas.getContext("2d"),sans='"Segoe UI",Arial',mono="Consolas";
assert.ok(GlobalFonts.registerFromPath("operator_ui/vendor/barlow-condensed/BarlowCondensed-SemiBold.ttf","LW"));
const paper="#f9f7f0",dark="#09131c",panel="#101f2a",aqua="#77f2d9",warm="#ffbc72",red="#ff9579",dim="#b1c4d1";
function rect(color,x,y,w,h){g.fillStyle=color;g.fillRect(x,y,w,h)}
function label(s,x,y,h,c=paper,face=mono,limit=960,align="left",weight=600){
  g.font=weight+" "+h+"px "+face;g.textAlign=align;g.fillStyle=c;
  const w=g.measureText(s).width;
  assert.ok(w<=limit,s+" overflow "+w);
  g.fillText(s,x,y);
}
function title(s,color=paper,h=96){label(s,56,318,h,color,"LW")}
function heading(text,color){
  g.save();g.translate(68,94);g.transform(1,0,-.25,1,0,0);
  rect(warm,0,0,64,43);
  for(let k=0;k<3;k++)rect(dark,15+k*14,7,5,29);
  g.restore();
  label("LoadWise",149,129,37,paper,sans);
  label("Rover",326,129,37,paper,sans,180,"left",400);
  label(text,1021,128,30,color,mono,540,"right");
  rect("#2b3b46",58,164,964,2);
}
function eyebrow(t,c=warm){label(t,59,217,31,c)}
function series(v,k,x,y,w,h,lo,hi,color){
  const X=i=>x+w*i/(v.length-1),Y=a=>y+h*(hi-a)/(hi-lo);
  rect("#071019",x,y,w,h);
  for(let i=1;i<4;i++)rect("#2d3f4b",x+w*i/4,y,2,h);
  if(lo<0)rect("#6b7e91",x,Y(0),w,1);
  for(const [n,c] of [[v.length-1,"#526c7e"],[k,color]]){
    g.beginPath();g.strokeStyle=c;g.lineWidth=5;
    g.moveTo(X(0),Y(v[0]));
    for(let i=1;i<=n;i++)g.lineTo(X(i),Y(v[i]));
    g.stroke();
  }
  rect(color,X(k)-1,y,2,h);
  g.beginPath();g.arc(X(k),Y(v[k]),9,0,2*Math.PI);g.fillStyle=color;g.fill();
}
const cache=new Map();
async function image(name,hash){
  if(cache.has(hash))return cache.get(hash);
  const data=read(join(work,name+".jpg"));assert.equal(sha(data),hash);
  const b=await loadImage(data);
  cache.set(hash,b);if(cache.size>4)cache.delete(cache.keys().next().value);
  return b;
}
async function grab(id){
  const meta=app.files[id];assert.ok(meta,id);
  if(meta.seq)assert.equal(meta.verifiedLinks,13);
  const b=await image("takeMaster/"+id,meta.sha256);
  function place(x,y,w,h,l,t,d){
    const a=app.dpr;
    assert.ok(x>=0&&y>=0&&(x+w)*a<=b.width&&(y+h)*a<=b.height);
    g.drawImage(b,x*a,y*a,w*a,h*a,l,t,d,d*h/w);
  }
  return {meta,f:meta.fields,place};
}
function timestamp(s){
  const [h,m,n,ms]=s.split(/[:,]/).map(Number);
  return (((3600*h+60*m+n)*1000+ms)*edit.rate)/1000;
}
const cues=read(join(film,"captions.srt"),"utf8").trim().split(/\r?\n\r?\n/).map(s=>{
  const [id,line,...caption]=s.split(/\r?\n/);
  const [a,b]=line.split(" --> ").map(timestamp);
  return {id:+id,a,b,words:caption.join(" ").split(/\s+/)};
});
assert.equal(cues.length,16);
function subtitle(n){
  const cue=cues.find(t=>n>=t.a&&n<t.b);
  if(!cue)return 0;
  g.font="600 49px "+sans;
  const lines=[""];
  for(const w of cue.words){
    const t=(lines.at(-1)+" "+w).trim();
    if(g.measureText(t).width>922)lines.push(w);else lines[lines.length-1]=t;
  }
  assert.ok(lines.length<=3);
  lines.forEach((s,i)=>label(s,540,1646+64*(i-(lines.length-1)/2),49,paper,sans,924,"center"));
  return cue.id;
}
function footer(s,c=aqua){
  rect("#283945",60,1490,960,2);
  label(s,540,1826,30,c,mono,962,"center");
}
async function balance(id){
  const installed=id==="ballast",c=installed?aqua:red;
  const {place,f}=await grab(id);
  heading("LEVEL FLOOR  /  AT REST",aqua);
  eyebrow("01   STATIC ESTIMATE     ·     CENTERED LOAD",c);
  title(installed?"48 kg rear ballast":"What if we remove it?");
  place(0,61,1050,738,0,379,1080);
  const mm=installed?slot.static_margin_mm:slot.without_ballast_mm;
  label(Math.abs(mm).toFixed(1)+" mm",58,1270,106,c,"LW",404);
  label(installed?"behind the front axle":"past the front axle",474,1265,47,paper,sans,561);
  const a=113,b=850,p=b-mm/680*(b-a);
  rect("#23444e",a,1351,b-a,21);rect("#502d29",b,1351,145,21);
  for(const x of [a,b])rect(paper,x-2,1332,4,59);
  rect(c,p-3,1318,6,46);
  g.beginPath();g.arc(p,1361,17,0,2*Math.PI);g.fillStyle=c;g.fill();
  label("Rear",a,1433,33,dim,mono,200,"center");label("Front",b,1433,33,paper,mono,200,"center");
  footer(f.forks+" on forks   /   Center of gravity at "+f.cg,c);
}
async function pair(seq){
  heading("GAZEBO   /   HOST STOP",warm);
  eyebrow("02   SAME TURN    ·    LEFT REAR WHEEL",warm);
  title("Tire clearance",paper,93);
  const time=app.files["direct-high-"+seq].fields.t;
  label(time,1014,314,58,paper,mono,304,"right");
  for(const [j,key] of ["direct-high","direct-low"].entries()){
    const {place,meta,f}=await grab(key+"-"+seq);
    assert.equal(f.t,time);assert.equal(meta.seq,seq);
    const y=363+j*535,c=j?aqua:warm;
    rect(panel,39,y,1002,510);
    place(170,55,542,744,47,y+4,366);
    label(j?"Lowered":"Raised",436,y+69,63,c,"LW");
    label(f.speed+" stroke",1004,y+66,32,dim,mono,340,"right");
    const [x0,y0,w,h]=meta.boxes["[data-macro]"];
    place(x0+1,y0+32,w-2,h-66,440,y+99,374);
    label("GAP",970,y+160,29,dim,mono,139,"right");
    // Label beside the macro is the same run and command as its truck.
    label(f.observed.replace(" mm",""),996,y+226,65,paper,"LW",162,"right");
    label("mm",988,y+279,34,dim,mono,95,"right");
    const gaps=Array.from({length:46},(_,i)=>app.files[key+"-"+(267+i)].gaps[2]);
    series(gaps,seq-267,437,y+338,566,85,-.15,2.6,c);
    label("Peak   "+sweep.recordings[key].peak_mm.toFixed(3)+" mm",438,y+479,35,c);
  }
  label(seq===289?"Peak hold   /   No rollover":seq<275?"0.1× replay   /   Entering the turn":"0.1× replay   /   Brake requested at 5.50 s",540,1466,32,dim,mono,960,"center");
  footer("Two recorded runs   /   50 Hz   /   Level pad",paper);
}
async function target(seq,n){
  const {f,place}=await grab("native-high-"+seq);
  const row=Object.fromEntries(keys.map((k,i)=>[k,rows[seq-1][i]]));
  assert.equal(+row.seq,seq);assert.ok(f.packet.includes(row.reason));
  const admit=row.reason==="ADMIT",c=admit?aqua:warm;
  heading("QNX 8.0  /  GAZEBO",aqua);
  eyebrow("03   NATIVE REPLY   #"+seq,c);
  title(admit?"Turn approved":"Lower before turning");
  place(162,53,572,750,0,368,553);
  const step=n<835||n>=927&&n<987?"Hold":n>=987?"1×":"4×";
  label(f.t+"   /   "+step,593,424,34,c,mono,464);
  for(const [j,[k,txt]] of [["speed","Request"],["command","QNX target"],["third","Measured"]].entries()){
    const y=530+j*184;
    label(txt,594,y,35,dim);
    label(f[k],591,y+96,83,j===1?c:paper,"LW",434);
  }
  rect("#233844",59,1110,964,2);
  label("Fork stroke",60,1181,40,dim);
  label(f.observed,1019,1187,58,paper,mono,376,"right");
  const z=rows.slice(74,764).map(r=>+r[keys.indexOf("mast_m")]);
  series(z,seq-75,62,1221,955,135,.25,3.05,c);
  label(row.reason,59,1448,38,c);
  const goal=Number(row.mast_goal_m);
  label("Goal "+goal.toFixed(3)+" m",1019,1448,32,dim,mono,349,"right");
  footer("Separate recorded run   /   Native QNX command");
}
async function optical(i,still){
  const shot=["slot","lift","aisle","bend","exchange","stack"][[78,293,456,596,717,780].findIndex(e=>i<e)];
  const p=poses[i],[index,clock,digest]=shutters.images[i];
  assert.equal(index,i);assert.equal(clock,p.clock);
  const im=await image("studio5/film_"+shot+"/"+String(i).padStart(4,"0"),digest);
  assert.equal(im.width,3840);assert.equal(im.height,2160);
  if(still){
    heading("FACTORY MAP",aqua);
    eyebrow("SHIPPING F   /   TIER 3   /   BAY 5");
    title("Try the same stop");
    g.drawImage(im,0,608,2816,1298,0,368,1080,498);
    const matrix=JSON.parse(read(join(__dirname,"qr.json"))).matrix;
    const d=Math.floor(458/matrix.length),x=(1080-matrix.length*d)/2;
    rect("#fff",x,913,d*matrix.length,d*matrix.length);
    matrix.forEach((r,y)=>[...r].forEach((v,j)=>{if(v==="1")rect("#050e12",x+j*d,913+y*d,d,d)}));
    label("loadwiserover.com",540,1440,55,paper,sans,962,"center");
    footer("Compare both stops   /   Rear tires",warm);
    return;
  }
  const intro=i<185,move=i<456,wide=i>=456&&i<717;
  heading("BROWSER  /  ISAAC RTX",aqua);
  eyebrow(intro?"SHIPPING F   /   RACK N2   /   TIER 3":move?"04   RETURN TO THE MAP":"05   TRANSFER PAD",warm);
  const text=intro?"Could it tip?":i<277?"Lower the load":move?"Meet the carrier":i<596?"One carton, two jobs":
    p.clear?"Forks clear":p.seated?"Load on PT1":"Line up the decks";
  title(text,paper,intro?113:97);
  // One fixed optical crop per shot. Keep the lift and the wheels in frame
  // and use full width for the two vehicles at the transfer pad.
  const aspect=wide?16/9:shot==="stack"?1.32:1.102;
  const height=1080/aspect,width=2160*aspect;
  const center={slot:1960,lift:2375,aisle:1830,stack:1610}[shot]||1920;
  assert.ok(center>=width/2&&center+width/2<=3840);
  g.drawImage(im,center-width/2,0,width,2160,0,375,1080,height);
  if(wide){
    const held=p.owner==="PT1";
    assert.equal(p.clear,i>=713);assert.equal(held,i>=654);
    for(const [j,v] of ["F-RT","PT1"].entries()){
      const x=57+j*528,active=held===!!j;
      rect(active?aqua:"#455b69",x,1052,432,6);
      label(v,x,1158,75,active?aqua:dim,"LW");
      const phase=j?(held?"Load seated":"Waiting"):(held?(p.clear?"Forks clear":"Withdrawing"):"On forks");
      label(phase,x,1227,46,paper,sans,461);
    }
    label((held?"Carrier parked until release":"Reach truck moves the pallet"),58,1360,40,paper);
  }else if(shot==="stack"){
    label("PT1    /    LOAD SEATED",58,1295,38,aqua);
    label("Waiting for dispatch",57,1393,74,paper,"LW");
  }else{
    const text=intro?"F-N2-L3-B5   /   "+sweep.donor.net+" kg box + 4 kg pallet":"F-RT    /    Fork stroke "+p.cart.mast_m.toFixed(3)+" m";
    rect(warm,59,1391,6,57);
    label(text,87,1433,39,paper,mono,938);
  }
  footer("Map simulation   /   4× playback   /   "+clock.toFixed(2)+" s");
}
async function draw(n){
  g.save();g.imageSmoothingEnabled=true;g.imageSmoothingQuality="high";
  rect(dark,0,0,1080,1920);
  const ev=timeline.events[n];
  assert.equal(ev.n,n);
  if(ev.estimate)await balance(ev.estimate);
  else if(ev.host)await pair(ev.host);
  else if(ev.native)await target(ev.native,n);
  else await optical(ev.rtx??ev.still,ev.still!==undefined);
  const caption=subtitle(n);
  for(let j=0;j<edit.chapters.length;j++){
    const a=edit.chapters[j][0],b=edit.chapters[j+1]?.[0]??1780;
    const x=58+a*962/1780,w=(b-a)*962/1780-6;
    rect("#354955",x,57,w,5);
    if(n>=a)rect(warm,x,57,w*Math.min(1,(n+1-a)/(b-a)),5);
  }
  g.restore();
  return caption;
}
async function run(){
  mkdirSync(out);
  if(preview.length){
    for(const n of preview.map(Number)){
      await draw(n);
      write(join(out,n+".jpg"),await canvas.encode("jpeg",95));
    }
    return;
  }
  const input=join(work,"master1",source.file);
  assert.equal(sha(read(input)),source.sha256);
  const file=join(out,"LoadWise-Tip-Vertical.mp4");
  const ff=spawn(process.env.LW_FF||"ffmpeg",[
    "-hide_banner","-loglevel","error","-nostdin","-n","-f","rawvideo","-pixel_format","rgba",
    "-video_size","1080x1920","-framerate","30","-i","pipe:0","-i",input,
    "-f","ffmetadata","-i",join(film,"chapters.txt"),
    "-map","0:v:0","-map","1:a:0","-map_chapters","2","-map_metadata","2",
    "-vf","scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709",
    "-x264-params","colorprim=bt709:transfer=bt709:colormatrix=bt709",
    "-color_range","tv","-colorspace","bt709","-color_primaries","bt709","-color_trc","bt709",
    "-c:v","libx264","-crf","16","-threads","8","-preset","medium","-g","60",
    "-force_key_frames",edit.chapters.map(([n])=>(n/edit.rate).toFixed(6)).join(","),
    "-c:a","copy","-metadata:s:a:0","language=eng","-metadata","title="+edit.name,
    "-movflags","+faststart",file],{stdio:["pipe","ignore","inherit"],windowsHide:true});
  const close=once(ff,"close"),list=[];
  try{
    for(let n=0;n<edit.frames;n++){
      if(n%120===0)console.log("Portrait",n,new Date().toISOString());
      list.push(await draw(n));
      await new Promise((yes,no)=>ff.stdin.write(canvas.data(),e=>e?no(e):yes()));
    }
  }finally{ff.stdin.end()}
  assert.deepEqual(await close,[0,null]);
  const log={schema:"lw-tip-portrait/1",video:sha(read(file)),master:source.sha256,
    frames:source.inputs.clock,cut:sha(read(__filename)),captions:source.inputs.captions,
    captures:sha(read(join(film,"captures.json"))),shutters:timeline.images,spoken:list};
  write(join(out,"conform.json"),JSON.stringify(log)+"\n");
  console.log(log.schema,list.length,log.video);
}
run().catch(e=>{console.error(e);process.exitCode=1});
