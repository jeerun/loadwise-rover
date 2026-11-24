(() => {
  "use strict";
  const $=id=>document.getElementById(id),NS="http://www.w3.org/2000/svg";
  const groupNames={passage:"Factory passage",balance:"Balance",grip:"Sample grip",recover:"Self-righting",pick:"Pick & place"};
  const choices={passage:{dispatch:"Two-wheel dispatch",clear:"Caster · 320 mm",refusal:"Fit check · 180 mm",forced:"Bypass · 180 mm"},
    balance:{active:"Balance on",off:"Balance off"},grip:{"lipped-both":"Lipped fingers","lipped-open":"Lipped · open",both:"Flat pads",open:"Flat · open"},
    recover:{"active-front":"Forward fall · levers on","off-front":"Forward fall · off","active-back":"Backward fall · on","off-back":"Backward fall · off"},
    pick:{transfer:"Wide stand · retract hands","transfer-open":"Wide stand · retract open",narrow:"Narrow stand · grasp","narrow-open":"Narrow stand · hands open",
      "wide-retreat":"Wide stand · back away","wide-retreat-open":"Wide stand · back away open",
      pocket:"Pocket fingers · grasp","pocket-open":"Pocket fingers · hands open"}};
  const intro={passage:"Can a small scout leave its parked carrier, pass between two machines and return?",
    balance:"Two driven wheels support a freely pitching body. Compare wheel feedback with the motors off.",
    grip:"Two independent arms reach for a loose 2 g sample. The test shelf lowers so the pads must support it.",
    recover:"A fallen scout must right itself, fold its recovery levers and stand on its two wheels.",
    pick:"Follow one loose specimen from the fixed pickup stand to the receiving stand. Compare the same commands with the hands left open."};
  let data,g="passage",key="dispatch",ms=2,run,t,now=0,play=false,ev=[],selectedIndex=0;
  const fixed=(v,n=2)=>Number(v).toFixed(n).replace(/^-0(?:\.0+)?$/,x=>x.slice(1));
  const signed=(v,n)=>{const z=fixed(v,n);return Number(z)>0?"+"+z:z;};
  const val=(row,k)=>{const i=run.fields.indexOf(k);return i<0?null:row[3][i];};
  const first=()=>run.rows[0][0],end=()=>run.rows.at(-1)[0];
  const idx=s=>{let lo=0,hi=run.rows.length;while(lo<hi){const m=(lo+hi)>>1;if(run.rows[m][0]<=s+1e-9)lo=m+1;else hi=m;}return Math.max(0,lo-1);};
  const nice=s=>s.replaceAll("_"," ").replace(/^./,x=>x.toUpperCase());
  const pos=row=>val(row,"scout_x_m")??val(row,"x_m")??val(row,"axle_x_m");
  function svg(s,kind,attrs={},txt=""){const e=document.createElementNS(NS,kind);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,v);if(txt)e.textContent=txt;s.append(e);return e;}
  function port(id){const a=$(id),w=a.clientWidth,h=a.clientHeight;a.replaceChildren();a.setAttribute("viewBox",`0 0 ${w} ${h}`);return[a,w,h];}
  function transform(p,u,v,w){const [x,y,z,i,j,k,l]=p;
    return [x+(1-2*(j*j+k*k))*u+2*(i*j-k*l)*v+2*(i*k+j*l)*w,
      y+2*(i*j+k*l)*u+(1-2*(i*i+k*k))*v+2*(j*k-i*l)*w,
      z+2*(i*k-j*l)*u+2*(j*k+i*l)*v+(1-2*(i*i+j*j))*w];}
  function hull(p){const sorted=p.sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
    function half(side){const r=[];for(const x of side){while(r.length>1){const a=r.at(-2),b=r.at(-1);if((b[0]-a[0])*(x[1]-a[1])-(b[1]-a[1])*(x[0]-a[0])>0)break;r.pop();}r.push(x);}return r.slice(0,-1);}
    return half(sorted).concat(half(sorted.reverse()));}
  function render(id,elevation,close,row){
    const [s,w,h]=port(id),axis=elevation?2:1;
    const passage=g==="passage";const x=pos(row)??0;
    const mobile=w<450;
    let span,cx,cy,vertical;
    if(passage&&!close){span=3.66;cx=1.18;cy=0;vertical=1.29;}
    else if(passage){span=.58;cx=x;cy=.084;vertical=.23;}
    else if(g==="pick"){
      const sx=row[2][run.links.indexOf("source")][0],rx=row[2][run.links.indexOf("receiver")][0];
      const lower=Math.min(sx,rx,x-.03),upper=Math.max(sx,rx,x+.07);
      span=close?.235:Math.max(.29,upper-lower+.18);
      cx=close?x+.046:(lower+upper)/2;cy=elevation?.07:0;vertical=close?.265:.22;
    }else if(g==="grip"){span=close?.20:.32;cx=x+.043;cy=elevation?.06:0;vertical=close?.14:.22;}
    else if(g==="balance"){span=close?.27:.62;cx=close?x:.12;cy=elevation?.073:0;vertical=close?.20:.32;}
    else {span=close?.36:.38;cx=x;cy=elevation?.07:0;vertical=elevation?.21:.24;}
    const z=Math.min((w-26)/span,(h-(close?37:34))/vertical);
    const X=v=>w/2+(v-cx)*z,Y=v=>h/2+7-(v-cy)*z;
    const label=(xx,yy,txt,attr={})=>svg(s,"text",{x:X(xx),y:Y(yy),"font-family":"Segoe UI,Arial","font-size":mobile?9:11,fill:"#516757",...attr},txt);
    function box(x0,y0,l,b,attr){svg(s,"rect",{x:X(x0),y:Y(y0+b),width:l*z,height:b*z,...attr});}
    function line(x0,y0,x1,y1,attr){svg(s,"line",{x1:X(x0),y1:Y(y0),x2:X(x1),y2:Y(y1),...attr});}
    const ink=(l)=>l==="mother"?"#a5afb1":l==="source"?"#929d9f":l==="receiver"?"#718e9c":l==="shelf"?"#88949a":l==="specimen"?"#e1aa42":l.includes("pad")?"#33515e":
      l.includes("forearm")?"#889a9c":l.includes("lever")?"#b88746":l.includes("wheel")||["left","right","caster"].includes(l)?"#354047":"#61737a";
    if(elevation&&g==="pick"){svg(s,"rect",{x:0,y:Y(0),width:w,height:Math.max(0,h-Y(0)),fill:"#cbd5c4"});
      svg(s,"line",{x1:0,x2:w,y1:Y(0),y2:Y(0),stroke:"#7f9481"});}
    else if(elevation){box(cx-span,-.7,span*2,.7,{fill:"#cbd5c4"});line(cx-span,0,cx+span,0,{stroke:"#7f9481"});}
    else{for(let xx=Math.floor((cx-span)/(.5))* .5;xx<cx+span;xx+=.5)line(xx,-1,xx,1,{stroke:"#d5dfd0"});line(cx-span,0,cx+span,0,{stroke:"#b1c2af","stroke-dasharray":"4 5"});}
    if(passage && !elevation){
      const width=key==="refusal"||key==="forced"?.18:.32;
      for(const side of [-1,1]){const y=side<0?-.95:width/2;
        box(1.10,y,.60,.95-width/2,{fill:"#a0afa0",stroke:"#6b8272"});
        for(let j=0;j<6;j++)line(1.13+j*.098,side*width/2,1.17+j*.098,side*(width/2+.047),{stroke:"#cbb36c","stroke-width":2});}
      box(-.42,-.30,.84,.60,{fill:"#839385","fill-opacity":.13,stroke:"#728577","stroke-dasharray":"4 3"});
      // The stationary carrier's wheel journals are outside these scout archives. Draw the SDF
      // configuration as a dashed dimensional reference, transformed by its measured base pose.
      const carrier=run.carrier,p=row[2][run.links.indexOf("mother")]??["x","y","z","qx","qy","qz","qw"].map(k=>val(row,"mother_"+k));
      for(const [u,v,h,r] of carrier.wheels){const at=transform(p,u,v,h);svg(s,"circle",{cx:X(at[0]),cy:Y(at[1]),r:r*z,fill:"#b0bdac",stroke:"#728c75","stroke-dasharray":"3 2"});}
      for(const [idx,d] of [carrier.deck,carrier.cargo].entries()){
        const pts=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([a,b])=>transform(p,a*d[0]/2,b*d[1]/2,idx?.96:.19));
        svg(s,"polygon",{points:pts.map(v=>X(v[0])+","+Y(v[1])).join(" "),fill:idx?"#c5b17a":"#a0afa0","fill-opacity":.34,stroke:"#8a9b84","stroke-dasharray":"3 2"});}
      label(0,-.40,"Parked carrier",{"text-anchor":"middle"});
      box(2.40,-.16,.20,.32,{fill:"#dae1c9",stroke:"#7d9068","stroke-dasharray":"3 2"});
      label(2.50,-.25,"Inspect",{"text-anchor":"middle"});
      label(1.4,Math.min(.53,width/2+.25),Math.round(width*1000)+" mm",{"text-anchor":"middle",fill:"#364e40","font-weight":600});
      for(const xv of [0,1,2])label(xv,-.55,xv+" m",{"text-anchor":"middle","font-size":9});
    }
    if(passage&&elevation&&Math.abs(x)<.65){
      const underside=val(row,"deck_underside_m")??.12;
      box(-.32,underside,.64,.14,{fill:"#b0bdad","fill-opacity":.35,stroke:"#829783","stroke-dasharray":"4 3"});
    }
    if(g==="pick"){
      const link=n=>row[2][run.links.indexOf(n)];
      for(const side of ["l","r"]){
        const path=[transform(link("body"),...run.guides[side]),link("carriage_"+side),link("forearm_"+side),link("pad_"+side)];
        svg(s,"polyline",{points:path.map(p=>X(p[0])+","+Y(p[axis])).join(" "),fill:"none",stroke:"#7a8874","stroke-width":1.6,"stroke-dasharray":"3 2"});
      }
    }
    for(const part of run.drawOrder??run.parts){
      const name=run.links[part.link];
      if(name==="mother")continue;
      const pose=row[2][part.link],c=part.local,d=part.dims;
      if(d.length===1){
        const center=transform(pose,...c);svg(s,"circle",{cx:X(center[0]),cy:Y(center[axis]),r:z*d[0],fill:ink(name),stroke:"#375949","stroke-width":1.0,"data-part":name});
        if(["left","right","caster"].includes(name)&&elevation&&z*d[0]>6){
          svg(s,"circle",{cx:X(center[0]),cy:Y(center[axis]),r:z*d[0]*.55,fill:"#78898e",stroke:"#2d3c44","stroke-width":1});
          svg(s,"circle",{cx:X(center[0]),cy:Y(center[axis]),r:z*d[0]*.25,fill:"#303d43"});
        }
        const marker=transform(pose,c[0]+d[0]*.8,c[1],c[2]);line(center[0],center[axis],marker[0],marker[axis],{stroke:"#e9be74","stroke-width":1.4});
      }else{
        const outer=[];
        for(const a of [-.5,.5])for(const b of [-.5,.5])for(const h of [-.5,.5]){
          const p=transform(pose,c[0]+a*d[0],c[1]+b*d[1],c[2]+h*d[2]);outer.push([p[0],p[axis]]);}
        svg(s,"polygon",{points:hull(outer).map(v=>X(v[0])+","+Y(v[1])).join(" "),fill:ink(name),
          "fill-opacity":["source","receiver","shelf"].includes(name)?.58:.92,stroke:"#466554","stroke-width":1.15,"data-part":name});
      }
    }
    if(g==="pick"&&!close){
      for(const [id,title] of [["source","Pickup"],["receiver","Receiver"]]){
        const p=row[2][run.links.indexOf(id)];label(p[0],-.021,title,{"text-anchor":"middle","font-size":10,"font-weight":"600"});}
      const object=row[2][run.links.indexOf("specimen")];
      const dx=.018,dz=.020;line(object[0],object[2]+.007,object[0]+dx,object[2]+dz,{stroke:"#8c7231"});
      label(object[0]+dx,object[2]+dz+.002,"2 g sample",{fill:"#6b572c","font-weight":"600"});
    }
    if(g==="grip" && !close){
      const sample=row[2][run.links.indexOf("specimen")],toX=sample[0]+.055,toY=sample[1]+.046;
      line(sample[0]+.009,sample[1]+.006,toX,toY,{stroke:"#8e793e"});
      label(toX+.002,toY+.002,"2 g sample",{"font-weight":"600",fill:"#725d31"});
    }
    const unit=passage&&!close?.5:(g==="grip"||close?.025:.05),bar=unit*z;
    const ay=h-(close?24:9),ax=w-12-bar;
    svg(s,"path",{d:`M${ax},${ay-3}v3h${bar}v-3`,stroke:"#4b6452",fill:"none"});
    svg(s,"text",{x:ax+bar/2,y:ay-4,"text-anchor":"middle","font-size":9,fill:"#46604f"},(unit*1000)+" mm");
  }
  function measure(row){
    if(g==="passage")return [pos(row),"m","Distance from carrier"];
    if(g==="grip")return [val(row,"obj_shelf_gap_m")*1000,"mm","Sample above shelf"];
    if(g==="pick")return [(val(row,"obj_low_m")-val(row,"source_top_m"))*1000,"mm","Sample bottom / pickup height"];
    return [val(row,"pitch_deg"),"°","Measured body pitch"];
  }
  function chart(){
    const [s,w,h]=port("chart"),r=run.rows;const lo=run.range[0],hi=run.range[1],L=41,R=w-12,T=9,B=h-20;
    const X=a=>L+(R-L)*(a-first())/(end()-first()),Y=a=>B-(B-T)*(a-lo)/(hi-lo);
    for(const v of [lo,(lo+hi)/2,hi]){svg(s,"line",{x1:L,x2:R,y1:Y(v),y2:Y(v),stroke:"#d8e1d5"});
      svg(s,"text",{x:L-4,y:Y(v)+3,"text-anchor":"end","font-size":10,fill:"#526655"},fixed(v,Math.abs(hi-lo)>8?0:1));}
    const stride=Math.max(1,Math.floor(r.length/w));
    const pts=r.filter((_,i)=>i%stride===0||i===r.length-1).map(a=>X(a[0])+","+Y(measure(a)[0])).join(" ");
    svg(s,"polyline",{points:pts,fill:"none",stroke:"#2e7868","stroke-width":1.8});
    svg(s,"line",{x1:X(t),x2:X(t),y1:T,y2:B,stroke:"#b66e2b","stroke-width":1.6});
    for(let i=0;i<5;i++){let v=first()+(end()-first())*i/4;svg(s,"text",{x:X(v),y:h-3,"text-anchor":"middle","font-size":10,fill:"#526655"},fixed(v,1)+" s");}
  }
  const shortEvent={release_s:"Release",exit_cradle_s:"Leave carrier",enter_station_s:"Inspect",leave_station_s:"Return",docked_s:"Dock",refused_s:"Refuse",
    first_wall_contact_s:"Wall contact",settled_s:"Fallen and still",wheel_catch_s:"Wheel catch",recovered_s:"Recovered",fall_s:"Fall threshold"};
  const friendly={outbound:"Outbound",return:"Return",station:"Inspection stop",settle:"Settling",failed:"Stopped"};
  function draw(){
    selectedIndex=idx(t);const f=run.rows[selectedIndex],m=measure(f);
    $("clock").textContent=fixed(t,3)+" s";$("time").value=t;
    $("phase").textContent=friendly[f[1]]||nice(f[1]);
    const atEvent=ev.filter(e=>e[1]<=t+1e-8).at(-1)?.[0];
    $("narrative").textContent=g==="pick"?({recover:"Stabilize the two-wheel chassis",raise:"Bring both hands up to the fixed pickup stand",
      reach:"Extend toward the sample",grasp:key.endsWith("open")?"Keep the fingers open":"Close the lipped fingers",
      lift:"Raise the carriages with zero requested drive speed",transfer:"Drive toward the receiving stand",lower:"Lower the carriages over the receiver",
      release:"Open both fingers",withdraw:"Retract both arms",settle:"Measure receiver support and hand clearance"}[f[1]]??""):atEvent||"Start of recorded trial";
    $("metric").textContent=fixed(m[0],m[1]==="m"?3:1)+" "+m[1];$("metricLabel").textContent=m[2];
    $("play").textContent=play?"Ⅱ Pause":t>=end()?"↺ Replay":"▶ Play";
    for(const btn of $("jumps").children)btn.setAttribute("aria-pressed",Math.abs(t-Number(btn.dataset.t))<.002);
    render("mainPlot",g==="balance"||g==="recover"||g==="pick",false,f);
    render("detailPlot",g==="passage"||g==="grip",true,f);
    chart();
    const V=(label,num,units,factor=1,d=2)=>[label,num==null?"Outside overlap":fixed(num*factor,d)+" "+units];
    const fields=[V("Sample time",f[0],"s",1,3),V("Body pitch",val(f,"pitch_deg")??val(f,"scout_pitch_deg"),"°")];
    if(g==="passage")fields.push(V("Distance from carrier",pos(f),"m",1,3),V("Drive speed",val(f,"speed_mps"),"m/s",1,3),
      V("Left wheel torque",val(f,"left_torque_nm"),"mN·m",1000));
    if(g==="balance")fields.push(V("Axle position",pos(f),"mm",1000),V("Left wheel torque",val(f,"left_torque_nm"),"mN·m",1000));
    if(g==="grip")fields.push(V("Sample above shelf",val(f,"obj_shelf_gap_m"),"mm",1000),V("Left pad travel",val(f,"closure_l_m"),"mm",1000),
      ["Bilateral support in proof",run.stats.proof_samples?`${run.stats.dual_contact_samples} / ${run.stats.proof_samples} samples`:"Audit pending"]);
    if(g==="recover")fields.push(V("Shell above floor",val(f,"shell_gap_m"),"mm",1000),V("Left lever angle",val(f,"left_arm_rad"),"°",180/Math.PI),
      V("Lever pad above floor",val(f,"pad_gap_m"),"mm",1000));
    if(g==="pick"){
      $("currentMotion").textContent="Drive request "+signed(val(f,"target_vx_mps")*1000,1)+" mm/s · Measured axle "+signed(val(f,"axle_vx_mps")*1000,2)+" mm/s · Pitch "+signed(val(f,"pitch_deg"),2)+"°";
      const max=run.encoderScales[f[1]];
      $("scaleLabel").textContent="Phase scale ±"+fixed(max,2)+" rad/s.";
      fields.push(V("Requested forward speed",val(f,"target_vx_mps"),"mm/s",1000,1),
        V("Measured axle speed",val(f,"axle_vx_mps"),"mm/s",1000,1),
        V("Measured sample bottom above floor",val(f,"obj_low_m"),"mm",1000,1),
        V("Requested axle position",val(f,"target_x_m"),"mm",1000,1),V("Measured axle position",val(f,"axle_x_m"),"mm",1000,1));
      for(const side of ["left","right"]){
        const omega=val(f,side+"_omega_radps"),torque=val(f,side+"_torque_nm"),id=side==="left"?"encLeft":"encRight";
        const [s,w,h]=port(id),cy=h*.55,cx=w/2;
        const len=(w*.46)*Math.min(1,Math.abs(omega)/max),direction=Math.sign(omega);
        s.dataset.rate=omega;s.dataset.torque=torque;
        svg(s,"line",{x1:4,x2:w-4,y1:cy,y2:cy,stroke:"#a4b4a3"});
        svg(s,"line",{x1:cx,x2:cx,y1:cy-5,y2:cy+5,stroke:"#4d6558"});
        if(len>=.65){const x2=cx+direction*len,col=direction<0?"#a55d3f":"#2f7863";
          svg(s,"line",{x1:cx,x2,y1:cy,y2:cy,stroke:col,"stroke-width":3});
          svg(s,"polygon",{points:[[x2,cy],[x2-direction*4,cy-3],[x2-direction*4,cy+3]].map(v=>v.join(",")).join(" "),fill:col});}
        $(side+"Reading").textContent=signed(omega,3)+" rad/s  ·  "+signed(1000*torque,3)+" mN·m";
      }
    }
    $("values").innerHTML=fields.map(([k,v])=>"<dt>"+k+"</dt><dd>"+v+"</dd>").join("");
  }
  function events(){
    let a=Object.entries(run.events).filter(([k])=>shortEvent[k]).map(([k,v])=>[shortEvent[k],v]);
    if(g==="passage"&&key==="dispatch"){
      for(const [phase,title] of [["outbound","Leave carrier"],["station","Inspect"],["return","Return"]]){
        const f=run.rows.find(r=>r[1]===phase);if(f)a.push([title,f[0]]);}
      const passage=run.rows.find(r=>pos(r)>=1.40);if(passage)a.push(["Inside gap",passage[0]]);
    }
    if(g==="grip"){const v=data.plans[key].schedule_s;a=[["Reach",v.reach],["Close",v.close],["Lower shelf",v.lower_support],["Proof begins",v.proof_from],["Proof ends",v.proof_to],["Release",v.release]];}
    if(g==="pick"){
      let phase=null;
      a=run.rows.flatMap(r=>{if(r[1]===phase)return [];phase=r[1];return [[nice(phase),r[0]]];});
    }
    if(g==="balance")for(const phase of ["outbound","station","return"]){const f=run.rows.find(r=>r[1]===phase);if(f)a.push([nice(phase),f[0]]);}
    a.push(["Final sample",end()]);return a.filter(([,v])=>v>=first()&&v<=end()).sort((a,b)=>a[1]-b[1]);
  }
  function pick(k,step,initial=false){
    play=false;key=k;ms=step;run=data.runs[k+"-"+step];if(!run)throw Error("Missing archive for "+key);
    const vals=run.rows.map(r=>measure(r)[0]);let low=Math.min(...vals),high=Math.max(...vals);
    const pad=Math.max(.02,(high-low)*.06);run.range=[low-pad,high+pad];ev=events();$("jumps").replaceChildren();
    for(const [title,s] of ev){const b=document.createElement("button");b.textContent=title;b.dataset.t=s;b.onclick=()=>seek(s);$("jumps").append(b);}
    $("case").value=k;$("step").value=step;$("outcome").textContent="Outcome · "+run.outcome;
    const q=run.stats;
    $("feedback").hidden=g!=="pick";
    $("liftFinding").hidden=g!=="pick";
    $("placeEvidence").hidden=g!=="pick";
    document.body.dataset.group=g;
    if(g==="pick"){
      const layer=n=>({source:0,receiver:0,specimen:2}[n]??1);
      run.drawOrder=run.parts.slice().sort((a,b)=>layer(run.links[a.link])-layer(run.links[b.link]));
      run.encoderScales={};
      for(const r of run.rows){const peak=Math.max(Math.abs(val(r,"left_omega_radps")),Math.abs(val(r,"right_omega_radps")));
        run.encoderScales[r[1]]=Math.max(.01,run.encoderScales[r[1]]??0,Math.ceil(peak*100)/100);}
      const plan=data.plans[k],mm=v=>fixed(1000*v,1)+" mm";
      const [begin,finish]=plan.windows_s.lift_motion;
      const lift=run.rows.filter(r=>r[0]>=begin-1e-9 && r[0]<=finish+1e-9);
      const rates=["left","right"].map(side=>{
        const v=lift.map(r=>val(r,side+"_omega_radps"));
        return side+" "+signed(Math.min(...v),3)+" to "+signed(Math.max(...v),3)+" rad/s";
      }).join(", ");
      const displacement=1000*(val(lift.at(-1),"axle_x_m")-val(lift[0],"axle_x_m"));
      $("liftFinding").textContent="Lift window "+fixed(begin,2)+"–"+fixed(finish,2)+" s. Drive request "+
        signed(1000*val(lift[0],"target_vx_mps"),1)+" mm/s. The axle moved "+signed(displacement,2)+" mm. Measured encoder ranges: "+rates+".";
      $("intro").textContent="The 2 g sample starts on a "+mm(plan.source.size_m[1])+"-wide stand. "+
        (key.endsWith("open")?"The hands stay open during the same lift and drive commands.":"Follow the two-wheel scout as it lifts the sample and moves it to the receiver.")+
        (plan.retreat?" The axle receives a retreat command after release.":" The arms retract while the axle holds its transfer target.");
      if(q.checks){
        const names={initially_supported:"Initial source contact",lifted:"Lift height",pads_bearing_load:"Support by both pads",
          unsupported_by_tables:"Free of table contact in transit",traveled:"Transfer distance",supported_at_destination:"Receiver support",
          settled:"Settled sample",withdrawn:"Fingertip clearance",upright:"Upright base"};
        const terms=[["Measured rise",mm(q.rise_m)],["Final forward displacement",mm(q.transfer_m)],
          ["Receiver-only contact in proof",fixed(100*q.placed_receiver_contact_fraction,0)+"%"],
          ["Peak sample speed in final proof",fixed(1000*q.peak_placed_speed_mps,2)+" mm/s"],
          ["Minimum required fingertip clearance",mm(plan.acceptance.min_withdrawn_pad_separation_m)],
          ["Fingertip clearance lower bound",mm(q.withdrawal_lower_bound_m)]];
        terms.push(...Object.entries(q.checks).map(([name,ok])=>[names[name]??nice(name),ok?"Pass":"Miss"]));
        $("placeProof").innerHTML=terms.map(([n,v])=>"<dt>"+n+"</dt><dd>"+v+"</dd>").join("");
      }
    }
    if(g==="passage")$("intro").textContent=key==="dispatch"?
      "The four-wheel carrier stays parked. Its two-wheel scout balances through a 320 mm opening, stops for inspection and returns.":
      key==="clear"?"The scout uses two driven wheels and a rear caster. Its 208 mm footprint fits the 320 mm opening.":
      key==="refusal"?"A 208 mm scout meets a 180 mm opening. The fit check keeps both wheel motors off.":
      "With the fit check bypassed, the same 208 mm scout attempts the 180 mm opening. Both wheels contact the machine housings.";
    if(g==="grip"&&q.proof_samples)$("intro").textContent="The shelf moves down beneath a loose 2 g sample. During the one-second proof, both pads touched in "+q.dual_contact_samples+" of "+q.proof_samples+" recorded observations.";
    if(g==="recover")$("intro").textContent="The scout settles on its "+(key.endsWith("front")?"front":"back")+". "+(key.startsWith("active")?"Two force-limited recovery levers push against the floor.":"The comparison keeps the same levers folded.")+" Inspect the measured pitch and clearances.";
    $("chartTitle").textContent=g==="passage"?"Travel from carrier (m)":g==="pick"?"Sample bottom relative to pickup stand (mm)":g==="grip"?"Sample above shelf (mm)":"Body pitch (°)";
    $("mapName").textContent=g==="passage"?"Factory passage · plan":g==="pick"?"Pickup and receiver · elevation":g==="grip"?"Arms and specimen · plan":"Free body · side view";
    $("detailName").textContent=g==="recover"?"Recovery levers · plan":g==="pick"?"Scout and specimen · plan":g==="grip"?"Shelf and specimen · elevation":g==="balance"?"Wheel track · plan":"Scout elevation";
    $("proof").textContent=`${run.src} · ${run.rows.length} observations · ${(run.rows[1][0]-first()).toFixed(3)} s sample interval · mission SHA-256 ${run.sha}`;
    $("archive").href="https://github.com/jeerun/loadwise-rover/tree/main/"+run.src;
    $("time").min=first();$("time").max=end();$("play").disabled=false;
    const entry=initial?(key==="dispatch"?ev.find(e=>e[0]==="Inside gap")?.[1]:
      g==="pick"?ev.find(e=>e[0]==="Lift")?.[1]:null):null;
    seek(entry??first());
  }
  function selectGroup(group,initial=false){
    g=group;$("intro").textContent=intro[g];$("case").replaceChildren();for(const [k,n] of Object.entries(choices[g]))
      if(data.runs[k+"-2"])$("case").add(new Option(n,k));
    for(const button of $("groups").children)button.setAttribute("aria-pressed",button.dataset.group===g);
    pick($("case").value,ms,initial);
  }
  function seek(s){play=false;t=Math.max(first(),Math.min(end(),Number(s)));draw();}
  function loop(stamp){if(!play)return;t=Math.min(end(),t+(stamp-now)*.001*Number($("speed").value));now=stamp;if(t===end())play=false;draw();if(play)requestAnimationFrame(loop);}
  function toggle(){if(play){play=false;draw();return;}if(t===end())t=first();play=true;now=performance.now();draw();requestAnimationFrame(loop);}
  async function init(){
    const bytes=Uint8Array.from(atob($("archiveData").textContent),c=>c.charCodeAt(0));
    data=await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
    for(const [k,n] of Object.entries(groupNames)){if(!Object.keys(choices[k]).some(id=>data.runs[id+"-2"]))continue;
      const b=document.createElement("button");b.textContent=n;b.dataset.group=k;b.onclick=()=>selectGroup(k);$("groups").append(b);}
    $("case").onchange=()=>pick($("case").value,ms);$("step").onchange=()=>pick(key,Number($("step").value));$("play").onclick=toggle;
    $("time").oninput=()=>seek($("time").value);
    if(["http:","https:"].includes(location.protocol))$("back").href="/simulation-desk";
    if(location.hash==="#pick-place" && [...$("groups").children].some(b=>b.dataset.group==="pick"))g="pick";
    selectGroup(g,true);new ResizeObserver(()=>{if(run)draw();}).observe($("mainPlot"));
    window.scoutDesk={state:()=>({key,ms,t,play,id:run.run_id,src:run.src,outcome:run.outcome,sample:run.rows[selectedIndex][0],
      phase:run.rows[selectedIndex][1],links:run.links,poses:run.rows[selectedIndex][2],range:[first(),end()]}),seek,
      select:(group,id,step)=>{selectGroup(group);pick(id,step);}};
  }
  init().catch(e=>{$("phase").textContent="Could not read this recording.";console.error(e);});
})();
