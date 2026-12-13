// 16:9 documentary conformer. Reads Isaac frames, the app's own renders and trace rows.
// Run from the repo with the work directory first. See film/README.md.
const assert=require("node:assert/strict");
const {createCanvas,loadImage,GlobalFonts}=require("@napi-rs/canvas");
const {createHash}=require("node:crypto");
const {existsSync,mkdirSync,readFileSync,writeFileSync}=require("node:fs");
const {join}=require("node:path");
const {once}=require("node:events");
const {spawn}=require("node:child_process");
const {gunzipSync}=require("node:zlib");
const [work,mode,dir,...picks]=process.argv.slice(2);
const proof="results/web-sweep/reach-balance";
const path=(...p)=>join(work,...p),read=p=>readFileSync(path(p)),doc=p=>JSON.parse(read(p));
const sha=v=>createHash("sha256").update(v).digest("hex");
const edit=doc("edit.json"),app=doc("takeMaster/captures.json"),analysis=JSON.parse(readFileSync(join(proof,"analysis.json")));
assert.ok(app.passed&&app.errors.length===0&&Object.keys(app.files).length===234);
assert.equal(app.manifest,sha(read("site/manifest.json")));
assert.equal(app.item,analysis.donor.id);
const stock=analysis.slots.find(row=>row.id===app.item);
const tracks=JSON.parse(gunzipSync(read("reach01/track.json.gz"))).frames;
const rows={};
for(const [k,x] of Object.entries(app.runs)){
  const record=analysis.recordings[k];
  assert.equal(x.id,record.run);assert.equal(x.poses,record.files["poses.json.gz"]);
  const csv=readFileSync("results/endurance-v2/shipping-loaded-turn/"+k+"/trace.csv");
  assert.equal(sha(csv),record.files["trace.csv"]);
  const [fields,...data]=csv.toString().trim().split(/\r?\n/).map(r=>r.split(","));
  rows[k]=data.map(r=>Object.fromEntries(fields.map((s,i)=>[s,s==="reason"?r[i]:Number(r[i])])));
}
const makeFilm=mode==="film",sizing=mode==="proof",pilot=mode==="pilot";
assert.ok(makeFilm||sizing||pilot||mode==="draft");
const master=makeFilm?doc("film-proof.json"):null;
if(master)assert.equal(master.images.length,780);
const QR=doc("qr.json");assert.equal(QR.data,edit.target);
const slate="#0c161e",pale="#e8f0f4",paper="#f7f7f0",aqua="#87eddb",warm="#ffb96e",
      dim="#aabfc9",line="#364951",cold="#76c0ec",alert="#ff9a79";
const W=1920,H=1080,D=makeFilm||sizing?2:1,canvas=createCanvas(W*D,H*D),g=canvas.getContext("2d");
const family='"Segoe UI", Arial',mono="Consolas",hero="LoadWiseDisplay";
assert.ok(GlobalFonts.registerFromPath("operator_ui/vendor/barlow-condensed/BarlowCondensed-SemiBold.ttf",hero));
const min=Math.min,max=Math.max,unit=x=>min(1,max(0,x));
const ease=t=>1-(1-unit(t))**3;
function paint(color,x=0,y=0,w=W,h=H){g.fillStyle=color;g.fillRect(x,y,w,h)}
function ramp(x,y,u,v,a,b){const r=g.createLinearGradient(x,y,u,v);r.addColorStop(0,a);r.addColorStop(1,b);return r}
function type(text,x,y,size,color=paper,face=family,bold=500,align="left",limit=Infinity){
  g.font=(Math.round(bold/100)*100)+" "+size+"px "+face;g.textAlign=align;g.textBaseline="alphabetic";g.fillStyle=color;
  const w=g.measureText(text).width;
  assert.ok(w<=limit,text+" overflow "+w.toFixed(1)+" > "+limit);
  if(text!=="")g.fillText(text,x,y);
  return w;
}
const headline=(s,x,y,h,c=paper,limit=Infinity)=>type(s,x,y,h,c,hero,600,"left",limit);
const small=(s,x,y,c=aqua,size=24,align="left",limit=Infinity)=>type(s,x,y,size,c,mono,600,align,limit);
function stroke(points,col,w=1.5){
  g.lineWidth=w;g.strokeStyle=col;g.beginPath();g.moveTo(...points[0]);for(const p of points.slice(1))g.lineTo(...p);g.stroke();
}
function dot(x,y,r,c){g.beginPath();g.arc(x,y,r,0,2*Math.PI);g.fillStyle=c;g.fill()}
function brand(x,y){
  g.save();g.translate(x,y);g.transform(1,0,-.25,1,0,0);paint(warm,0,0,64,42);
  for(let i=0;i<3;i++)paint(slate,15+i*14,7,5,28);
  g.restore();
  type("LoadWise",x+81,y+33,34,paper,family,710);
  type("Rover",x+243,y+33,34,pale,family,400);
}
function bar(text,color=aqua){
  paint(ramp(0,0,W,H,"#13232d","#060d14"));
  brand(81,48);small(text,W-76,79,color,26,"right");
  paint(line,71,116,W-142,2);
}
function clock(x,y,t,speed){
  small("t  "+t.toFixed(2)+" s",x,y,paper,30);
  small(speed,x+215,y,dim,25);
}
const cache=new Map();
async function image(file,digest){
  if(cache.has(file))return cache.get(file);
  const data=read(file);assert.equal(sha(data),digest);
  const b=await loadImage(data);
  cache.set(file,b);
  if(cache.size>4)cache.delete(cache.keys().next().value);
  return b;
}
async function take(id){
  const info=app.files[id];assert.ok(info,id);
  const b=await image("takeMaster/"+id+".jpg",info.sha256);
  assert.equal(b.width,app.width*app.dpr);assert.equal(b.height,app.height*app.dpr);
  if(info.key){
    const row=rows[info.key][info.seq-1];
    assert.equal(info.fields.t,row.time_s.toFixed(2)+" s");assert.equal(info.verifiedLinks,13);
    assert.ok(info.fields.packet.includes(row.reason));
  }
  return {info,b};
}
function crop(b,sx,sy,sw,sh,x,y,w){
  assert.ok(sx>=0&&sy>=0&&sx+sw<=app.width&&sy+sh<=app.height);
  const d=app.dpr;
  g.drawImage(b,d*sx,d*sy,d*sw,d*sh,x,y,w,sh*w/sw);
}
function chart(values,highlight,x,y,w,h,lo,hi,color,ref){
  const xx=n=>x+n*w/(values.length-1),yy=v=>y+h-(v-lo)/(hi-lo)*h;
  paint("#09121b",x,y,w,h);
  for(let i=1;i<5;++i)paint("#233641",x+i*w/5,y,1,h);
  for(let i=1;i<3;++i)paint("#233641",x,y+h*i/3,w,1);
  for(const [j,c] of [[0,dim],[ref,"#bc8768"]])if(Number.isFinite(j)&&j>=lo&&j<=hi){
    if(j)g.setLineDash([7,8]);stroke([[x,yy(j)],[x+w,yy(j)]],c,1.5);g.setLineDash([]);
  }
  const path=values.map((v,k)=>[xx(k),yy(v)]);
  stroke(path,"#3f5c68",2.5);
  if(highlight>0)stroke(path.slice(0,highlight+1),color,4);
  const cx=xx(highlight),cy=yy(values[highlight]);
  paint(color,cx-1,y,2,h);
  dot(cx,cy,8,slate);dot(cx,cy,5.5,color);
}
function box(x,y,w,h,bg,edge){
  g.fillStyle=bg;g.beginPath();g.roundRect(x,y,w,h,8);g.fill();
  if(edge){g.lineWidth=1.8;g.strokeStyle=edge;g.stroke()}
}
function block(x,y,val,label,color,w=205){
  small(label,x,y,dim,24,"left",w);
  headline(val,x,y+61,57,color,w);
}
function fnumber(n,places=2){return Math.abs(n)<.5*Math.pow(10,-places)?Number(0).toFixed(places):n.toFixed(places)}

async function weigh(n){
  const installed=n<341;
  const {b,info}=await take(installed?"ballast":"empty");
  const m=installed?stock.static_margin_mm:stock.without_ballast_mm;
  const c=installed?aqua:alert;
  bar("01  /  LEVEL FLOOR    ·    STATIC ESTIMATE");
  // Keep the model's own CG, axle, ballast labels and the top of the pallet.
  crop(b,0,61,1050,738,72,163,1050);
  paint(line,1122,159,2,742);
  const x=1192;
  small(installed?"F-RT    /    AT REST":"F-RT    /    WHAT IF?",x,207,c);
  headline(installed?"Rear ballast":"Without ballast",x,296,80,paper,665);
  type(installed?analysis.ballast_kg+" kg included in the truck":"Housing stays in the model",x,352,36,dim,family,500,"left",657);
  paint(line,x,392,644,2);
  small("CENTER OF GRAVITY AT REST",x,456,pale);
  headline(Math.abs(m).toFixed(1)+" mm",x,566,110,c);
  type(installed?"behind the front axle":"beyond the front axle",x,626,43,paper,family,550,"left",650);
  const rear=x+46,front=x+534,mid=front-m/680*(front-rear);
  const by=743;
  paint("#2a434b",rear,by-10,front-rear,20);paint("#4b2d29",front,by-10,100,20);
  for(const v of [rear,front])paint(pale,v-1,by-30,2,60);
  stroke([[mid,by-49],[mid,by+3]],c,3);
  dot(mid,by,14,slate);dot(mid,by,10,c);
  small("Rear",rear,812,dim,25,"center");small("Front",front,812,paper,25,"center");
  small(info.fields.forks+" on forks",76,982,paper,27);
  small("CG height   "+info.fields.cg,528,982,c,27);
  small("Centered load   ·   No braking",1848,982,dim,26,"right");
  return {estimate:installed?"ballast":"empty"};
}
async function matched(n){
  const locked=n>=560&&n<644;
  const seq=n<560?267+Math.floor((n-428)/6):locked?289:290+Math.floor((n-644)/6);
  const time=rows["direct-high"][seq-1].time_s;
  bar("02  /  MATCHED STOP    ·    GAZEBO RECORDINGS",warm);
  headline("Left rear wheel",74,205,75);
  clock(790,193,time,locked?"Peak hold":"0.1× replay");
  small(time<5.50?"TURNING":"STOP REQUESTED AT 5.50 s",1848,191,time<5.5?dim:warm,25,"right");
  for(const [j,key] of ["direct-high","direct-low"].entries()){
    const id=key+"-"+seq;
    const {b,info}=await take(id);
    const X=72+j*912,L=X+446,c=j?aqua:warm;
    assert.equal(rows[key][seq-1].time_s,time);
    box(X,251,866,635,"#0e1c26",line);
    // Identical world and viewport crops. The inset is the app's wheel/floor
    // construction, read from each run's own wheel pose at the same timestamp.
    crop(b,170,55,542,744,X+2,253,449);
    paint(ramp(X+364,0,X+453,0,"#0e1c2600","#0e1c26"),X+364,253,89,616);
    paint(ramp(0,826,0,873,"#0e1c2600","#0e1c26"),X+2,826,449,49);
    headline(j?"Lowered":"Raised",L,324,59,c);
    small(info.fields.speed+" stroke",L,368,dim,24);
    const [mx,my,mw,mh]=info.boxes["[data-macro]"];
    crop(b,mx+1,my+32,mw-2,mh-66,L,403,368);
    small("GAP",L,645,dim,24);
    headline(info.fields.observed,L+75,652,59,paper,307);
    const gaps=Array.from({length:46},(_,i)=>app.files[key+"-"+(267+i)].gaps[2]);
    chart(gaps,seq-267,L,684,370,103,-.15,2.6,c,2);
    small("Peak  "+analysis.recordings[key].peak_mm.toFixed(3)+" mm",L,846,c,26);
  }
  small(n<560?"Host control    ·    Same turn, same load":"2 samples above 2 mm    ·    No rollover",72,982,pale,27);
  small("50 Hz    /    Level pad",1848,982,dim,26,"right");
  return {host:seq};
}
async function qnx(n){
  const seq=n<835?75:n<927?75+Math.round((n-835)*200/30):n<987?686:686+Math.round((n-987)*50/30);
  const {b,info}=await take("native-high-"+seq);
  const samples=rows["native-high"],r=samples[seq-1];
  assert.equal(r.seq,seq);
  const released=r.reason==="ADMIT",c=released?aqua:warm;
  const stage=n<835||n>=927&&n<987?"Hold":n>=987?"1× replay":"4× replay";
  bar("03  /  NATIVE QNX 8.0    ·    RECORDED GAZEBO RUN");
  crop(b,162,53,572,750,72,145,590);
  const x=732;
  small("QNX REPLY    #"+seq,x,192,c,27);
  clock(1415,193,r.time_s,stage);
  headline(released?"Turn approved":"Lower before turning",x,296,87);
  for(const [i,key] of ["speed","command","third"].entries())
    block(x+i*369,385,info.fields[key],["REQUEST","QNX TARGET","MEASURED"][i],[paper,c,pale][i],345);
  paint(line,x,492,1108,2);
  small("FORK STROKE",x,558,dim,25);headline(info.fields.observed,x+228,562,51,paper);
  const series=samples.slice(74,764).map(row=>row.mast_m);
  const target=samples[685].mast_goal_m;
  chart(series,seq-75,x,608,1108,191,.25,3.05,c,target);
  small("1.50 s",x,844,dim);
  small("Travel height   "+target.toFixed(3)+" m",1839,844,warm,24,"right");
  const packet=info.fields.packet;
  box(71,936,1777,87,"#081019",line);
  paint(c,71,942,5,75);
  small(packet,102,989,c,26,"left",1710);
  return {native:seq};
}

const slotList=["slot","lift","aisle","bend","exchange","stack"];
async function photo(idx,poster=false){
  const scene=[78,293,456,596,717,780].findIndex(end=>idx<end);
  const shot=slotList[scene],code=String(idx).padStart(4,"0");
  let file="studio5/film_"+shot+"/"+code;
  const preview=poster||(!makeFilm&&!pilot&&!existsSync(path(file+".json")));
  if(preview)file="studio5/hero_"+shot+"/"+String([22,176,410,516,654,760][scene]).padStart(4,"0");
  const meta=doc(file+".json");
  if(!preview){
    assert.equal(meta.frame,idx);assert.equal(meta.clock,tracks[idx].clock);
    if(master)assert.deepEqual(master.images[idx],[idx,meta.clock,meta.sha256]);
  }
  const b=await image(file+".jpg",meta.sha256);
  assert.equal(b.width,3840);assert.equal(b.height,2160);return b;
}
function over(label,detail,x,y,len,color=aqua,height=114){
  box(x,y,len,height,"#08131ceb","#526167");
  paint(color,x,y+5,5,height-10);
  small(label,x+25,y+40,color,22,"left",len-41);
  type(detail,x+25,y+88,33,paper,family,610,"left",len-41);
}
async function rtx(n){
  const idx=n<185?n:n-850;
  const p=tracks[idx];
  assert.ok(p.clock>=61&&p.clock<165);
  const b=await photo(idx);
  g.drawImage(b,0,0,W,H);
  paint(ramp(0,0,0,153,"#04101aea","#04101a00"),0,0,W,154);
  g.save();g.shadowColor="#050709";g.shadowBlur=6;
  brand(82,44);
  small("BROWSER RELAY    /    ISAAC RTX    /    4×",W-70,74,paper,25,"right");
  g.restore();
  if(idx<78){
    paint(ramp(0,500,0,1080,"#06131d00","#07121bef"),0,500,W,580);
    const y=918+27*(1-ease(idx/23));
    small("SHIPPING F    /    RACK N2    /    TIER 3",75,y-128,warm,25);
    headline("Could it tip?",69,y,129);
    paint(warm,74,y+35,184*ease((idx+1)/24),6);
  }else if(idx<185){
    over("F-RT    /    REACH TRUCK",analysis.donor.net+" kg box + 4 kg pallet",1318,273,494,warm);
  }else if(idx<293){
    over("FORK STROKE",fnumber(p.cart.mast_m,3)+" m",71,169,347,p.phase==="lower"?warm:aqua);
  }else if(idx<456){
    over("F-RT    /    TRAVEL HEIGHT","Heading to PT1",72,170,434);
  }else if(idx<596){
    over("PT1    /    CARRIER","Waiting for F-RT",78,169,449);
  }else{
    const state=p.clear?"Forks clear":p.seated?"Load seated":"Aligning pallets";
    over("F-RT   →   PT1",state,74,159,414,p.clear?aqua:warm);
  }
  if(idx>=596){
    assert.equal(p.seated,idx>=654);assert.equal(p.clear,idx>=713);
    assert.equal(p.owner,idx>=654?"PT1":"F-RT");
  }
  return {rtx:idx};
}
function drawQR(x,y,unit){
  const n=QR.matrix.length;
  paint("#fff",x,y,unit*n,unit*n);
  QR.matrix.forEach((s,j)=>Array.from(s,(v,i)=>{if(v==="1")paint("#030b11",x+i*unit,y+j*unit,unit,unit)}));
}
async function end(n){
  const b=await photo(760,true);
  g.drawImage(b,0,0,W,H);
  paint(ramp(0,0,W,0,"#06101bf0","#0b151c8a"));
  paint(ramp(0,0,0,H,"#05111e81","#061018c8"));
  brand(92,89);
  small("F-RT    /    LIFT BALANCE",83,367,warm,31);
  headline("Replay the stop",76,520,145,"#fbfaf5",1077);
  type("Switch the ballast on and off in the model.",82,608,43,paper,family,500,"left",1080);
  paint(warm,84,697,227*ease((n-1629)/18),6);
  type("loadwiserover.com",82,816,76,aqua,family,650);
  small("FACTORY MAP    /    RACK TO CARRIER    /    BALANCE",83,902,dim,26);
  const side=QR.matrix.length*12;
  drawQR(W-133-side,222,12);
  small("SCAN TO OPEN THE REPLAY",W-133-side/2,836,paper,26,"center");
  return {still:760};
}

async function draw(n){
  assert.ok(Number.isInteger(n)&&n>=0&&n<edit.frames);
  g.save();g.scale(D,D);g.imageSmoothingEnabled=true;g.imageSmoothingQuality="high";
  paint(slate);
  const event=await (n<185?rtx(n):n<428?weigh(n):n<758?matched(n):n<1035?qnx(n):n<1630?rtx(n):end(n));
  g.restore();
  return {n,...event};
}
async function main(){
  mkdirSync(path(dir),{recursive:false});
  if(!makeFilm&&!pilot){
    for(const i of picks.map(Number)){
      await draw(i);
      writeFileSync(path(dir,i+".jpg"),await canvas.encode("jpeg",96));
    }
    console.log("Layout check only",picks.length);
    return;
  }
  const file=path(dir,"visuals.mp4");
  const ff=spawn(process.env.LW_FF||"ffmpeg",["-nostdin","-hide_banner","-loglevel","error","-n",
    "-f","rawvideo","-pixel_format","rgba","-video_size",W*D+"x"+H*D,"-framerate",String(edit.rate),"-i","pipe:0",
    "-an","-vf","scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709",
    "-x264-params","colorprim=bt709:transfer=bt709:colormatrix=bt709",
    "-c:v","libx264","-threads","14","-preset","medium","-crf","15","-tune","film","-g","60",
    "-force_key_frames",edit.chapters.filter(([n])=>!pilot||n<1035).map(([n])=>(n/edit.rate).toFixed(5)).join(","),
    "-color_range","tv","-colorspace","bt709","-color_primaries","bt709","-color_trc","bt709","-movflags","+faststart",file],
    {stdio:["pipe","ignore","inherit"],windowsHide:true});
  const exit=once(ff,"close");
  const events=[];
  try{
    for(let i=0;i<edit.frames;i++){
      if(pilot&&i>=1035&&i<1630)continue;
      if(i%60===0)console.log("Cut",i,new Date().toISOString());
      const event=await draw(i);
      const rgba=canvas.data();
      assert.equal(rgba.byteLength,W*H*D*D*4);
      events.push(event);
      await new Promise((ok,no)=>ff.stdin.write(rgba,e=>e?no(e):ok()));
    }
  }finally{ff.stdin.end()}
  assert.deepEqual(await exit,[0,null]);
  assert.deepEqual(events.filter(e=>"rtx" in e).map(e=>e.rtx),Array.from({length:pilot?185:780},(_,i)=>i));
  const journal={schema:"loadwise-lift-conform/1",frames:events.length,app_manifest:app.manifest,images:master?.ordered_sha256||"pilot",
    visuals:sha(readFileSync(file)),events};
  writeFileSync(path(dir,"frames.json"),JSON.stringify(journal)+"\n");
  console.log("PASS",journal.frames,journal.visuals);
}
main().catch(e=>{console.error(e);process.exitCode=1});
