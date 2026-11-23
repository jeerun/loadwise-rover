// Static yard set dressing. Distances are metres. Parts go into the yard's single GPU batch.
(() => {
  "use strict";
  const ground=-.070;

  // Extra 256 × 128 cells on the sign atlas. Drawn once; no external image or render pass.
  window.LoadWiseYardSurfaceAtlas=ctx=>{
    let state=734591;
    const jitter=()=>((state=Math.imul(1664525,state)+1013904223|0)>>>0)/4294967296;
    const cell=(id,paint)=>{
      ctx.save();
      ctx.translate((id%4)*256,Math.floor(id/4)*128);
      ctx.beginPath();ctx.rect(0,0,256,128);ctx.clip();
      paint();ctx.restore();
    };
    const rect=(x,y,w,h,c)=>{ctx.fillStyle=c;ctx.fillRect(x,y,w,h);};
    const path=(coords,color,fill=true,width=1)=>{
      ctx.beginPath();ctx.moveTo(coords[0][0],coords[0][1]);
      for(const [x,y] of coords.slice(1))ctx.lineTo(x,y);
      if(fill){ctx.closePath();ctx.fillStyle=color;ctx.fill();}
      else{ctx.lineWidth=width;ctx.strokeStyle=color;ctx.stroke();}
    };
    const vertical=(top,bottom)=>{
      const grad=ctx.createLinearGradient(0,0,0,128);grad.addColorStop(0,top);grad.addColorStop(1,bottom);
      return grad;
    };
    function glass(side) {
      rect(0,0,256,128,vertical("#243b43","#82949a"));
      // Cab interior visible through the lower band and a graded sky reflection above.
      const heads=side?[157]:[72,185];
      for(const cx of heads){
        path([[cx-23,125],[cx-18,90],[cx-12,83],[cx+14,83],[cx+22,92],[cx+30,125]],"#3e5253");
        rect(cx-6,77,13,14,"#415454");rect(cx-13,69,28,15,"#4a5e60");
      }
      path([[0,81],[45,75],[87,77],[125,72],[176,79],[205,74],[256,82],[256,92],[180,87],[98,84],[42,82],[0,89]],"#687c78");
      path([[0,78],[40,71],[75,76],[119,67],[145,68],[176,72],[201,67],[233,72],[256,69],[256,79],[209,75],[186,79],[139,74],[98,78],[35,78],[0,83]],"#909e96");
      path([[4,96],[65,90],[111,94],[166,90],[224,94],[254,90],[254,94],[212,99],[165,95],[95,98],[36,96],[4,101]],"rgba(220,216,180,.40)");
      const glow=ctx.createLinearGradient(0,4,256,114);
      glow.addColorStop(0,"rgba(172,187,181,.42)");glow.addColorStop(.52,"rgba(137,158,155,0)");glow.addColorStop(1,"rgba(224,210,172,.20)");
      rect(0,0,256,128,glow);
      for(let i=0;i<95;i++)rect(4+jitter()*247,8+jitter()*112,jitter()*1.3+.2,.65,"rgba(198,204,179,.34)");
      rect(0,0,256,6,"#283a3d");rect(0,6,256,7,"rgba(28,46,47,.40)");
      if(side){
        rect(74,3,4,126,"#2d4344");
        path([[81,11],[84,10],[207,124],[189,120]],"rgba(207,220,206,.09)");
      }else{
        for(const [x,tilt] of [[75,-42],[195,-42]]){
          path([[x,123],[x+tilt,108],[x+tilt-19,106]],"#2e423d",false,2.3);
          path([[x+tilt-23,107],[x+tilt+17,101]],"#283b39",false,2.2);
        }
        rect(96,105,44,5,"rgba(223,211,170,.44)");
      }
      rect(1,122,254,5,"#334441");
    }
    cell(10,()=>glass(false));cell(11,()=>glass(true));
    cell(12,()=>{
      rect(0,0,256,128,vertical("#c7c5ad","#aea995"));
      for(let i=0;i<2200;i++){
        const dark=jitter()>.5;
        rect(jitter()*256,jitter()*128,.4+jitter()*1.3,.5+jitter()*1.4,dark?"rgba(78,75,55,.10)":"rgba(249,234,193,.17)");
      }
      for(const x of [2,49,100,150,201,252]){
        rect(x,0,.8,128,"rgba(65,76,68,.30)");rect(x+1,0,.8,128,"rgba(244,231,196,.53)");
        for(let y=5;y<122;y+=10){rect(x-1,y,1.7,1.2,"#8b9181");rect(x-1,y+1,1,.6,"#d8d5bc");}
      }
      rect(0,85,256,12,"#42645d");rect(0,99,256,2,"#9b7657");
      // A worked marking on the cargo body, with its route notation and a painted freight arrow.
      path([[23,39],[41,39],[30,62],[12,62]],"#966143");
      path([[45,39],[50,39],[39,62],[34,62]],"#a07755");
      ctx.textAlign="left";ctx.fillStyle="#425b53";ctx.font="bold 25px Arial";
      ctx.fillText("NORTH  FREIGHT",59,59,178);
      ctx.fillStyle="#647066";ctx.font="bold 8px Arial";ctx.fillText("REFRIGERATED   ·   LOCAL DISTRIBUTION",59,72);
      rect(206,107,34,10,"#c3bca2");ctx.fillStyle="#64695e";ctx.font="7px monospace";ctx.fillText("NF  072",208,115);
      for(let j=0;j<80;j++){
        const x=jitter()*256,y=122-jitter()*8;
        rect(x,y,.5+jitter()*2,128-y,"rgba(89,79,55,.15)");
      }
    });
    cell(13,()=>{
      rect(0,0,256,128,vertical("#4d676a","#889893"));
      for(let i=0;i<15;i++){
        const a=jitter()*256;
        path([[a-16,123],[a+32,46+jitter()*33],[a+40,41],[a+2,128]],"rgba(206,210,180,.11)");
      }
      rect(0,97,256,3,"#8e9483");rect(0,101,256,7,"rgba(65,81,72,.51)");
      rect(0,117,256,11,"#596e66");
      for(let i=0;i<24;i++)rect(jitter()*256,100+jitter()*12,6+jitter()*13,1,"rgba(221,195,146,.40)");
    });
  };
  const coords=id=>{
    const u=(id%4)*.25,v=Math.floor(id/4)*.25;
    return [[u+.002,v+.248],[u+.248,v+.248],[u+.248,v+.002],[u+.002,v+.002]];
  };
  const material=(mesh,points,id)=>mesh.quad(...points,"ffffff",coords(id));

  function deliveryTruck(mesh,sign,x,y) {
    // A parked forward-control local delivery truck, with its cab facing the start line.
    const p=(a,b,c)=>[x+a,y+b,ground+c];
    const box=(a,b,c,l,w,h,color)=>mesh.block(p(a,b,c),[l,w,h],color);
    const rod=(from,to,width,color)=>mesh.beam(p(...from),p(...to),width,color);
    const face=(points,color)=>mesh.quad(...points.map(v=>p(...v)),color);
    const floorUV=[[-2,0],[-2,0],[-2,0],[-2,0]];
    function tireShadow(a,b) {
      const ring=(r,i,z)=>{
        const angle=i*Math.PI/8;
        return p(a+r*.50*Math.cos(angle),b+r*.24*Math.sin(angle),z);
      };
      for(let i=0;i<16;i++){
        // Concentric contact occlusion adds a broad skid-darkened rim beneath the parked wheel.
        mesh.quad(ring(1,i,.004),ring(1,i+1,.004),ring(.64,i+1,.004),ring(.64,i,.004),"79877e",floorUV);
        mesh.quad(ring(.64,i,.004),ring(.64,i+1,.004),ring(.32,i+1,.004),ring(.32,i,.004),"637268",floorUV);
        mesh.quad(ring(.32,i,.004),ring(.32,i+1,.004),p(a,b,.004),p(a,b,.004),"53625b",floorUV);
      }
    }
    const wheel=(a,b)=>{
      const side=Math.sign(b);
      tireShadow(a,b);
      mesh.cylinder(p(a,b,.44),.435,.195,"y","272b2a",22);
      mesh.cylinder(p(a,b+side*.080,.44),.360,.070,"y","303433",20);
      mesh.cylinder(p(a,b+side*.120,.44),.244,.027,"y","a4aaa0",20);
      mesh.cylinder(p(a,b+side*.142,.44),.142,.031,"y","576263",14);
      mesh.cylinder(p(a,b+side*.158,.44),.073,.020,"y","a9aea4",12);
      for(let i=0;i<6;i++) {
        const t=i*Math.PI/3;
        mesh.cylinder(p(a+.183*Math.cos(t),b+side*.136,.44+.183*Math.sin(t)),.021,.012,"y","454d49",6);
      }
    };
    // Frame, differential housings, side underrun bars and the spare below the insulated box.
    for(const s of [-1,1]){
      box(2.67,s*.44,.62,5.28,.085,.19,"343c39");
      box(2.87,s*.94,.58,1.56,.075,.095,"aab1a5");
      box(2.87,s*.94,.79,1.56,.075,.070,"bfc4b6");
      for(const a of [2.27,3.45])box(a,s*.91,.80,.06,.07,.55,"5b6865");
      for(const a of [.64,4.49])wheel(a,s*.96);
      box(4.93,s*.94,.375,.040,.25,.46,"343934");
    }
    box(2.10,-.67,.62,.68,.42,.47,"92998b");
    box(5.37,0,.58,.15,1.99,.14,"a9aea0");
    box(.16,0,.33,.22,1.23,.18,"444d49");
    for(const a of [.64,4.49])mesh.cylinder(p(a,0,.44),.071,1.79,"y","484e46",10);
    // Faceted cab: front glazing inclines towards its roof. The black reveal separates paint and glass.
    box(.70,0,1.045,1.40,1.83,.87,"b75a40");
    box(.875,0,1.79,1.12,1.73,.68,"b45942");
    face([[.034,.91,1.46],[.034,-.91,1.46],[.290,-.87,2.16],[.290,.87,2.16]],"423f37");
    material(mesh,[[.036,.846,1.512],[.036,-.846,1.512],[.270,-.821,2.111],[.270,.821,2.111]].map(v=>p(...v)),10);
    rod([.028,.74,1.49],[.083,.33,1.655],.018,"2d3532");
    rod([.035,-.15,1.49],[.096,-.62,1.68],.018,"2d3532");
    box(.802,0,2.194,1.235,1.90,.114,"eeead3");
    box(.274,0,2.162,.20,1.91,.075,"693f31");
    box(.148,0,1.437,.30,1.85,.126,"c86e4c");
    box(-.017,0,1.205,.057,1.84,.337,"b65a40");
    box(-.049,0,1.10,.023,1.14,.226,"3e4643");
    for(const z of [1.03,1.10,1.17])box(-.064,0,z,.017,1.06,.015,"858e83");
    box(-.050,0,.734,.17,1.97,.20,"53605c");
    box(-.137,0,.749,.008,.36,.086,"c5af76");
    for(const s of [-1,1]){
      box(-.054,s*.716,1.082,.055,.27,.135,"d3ceac");
      box(-.086,s*.760,1.094,.012,.11,.084,"f2ddad");
      box(-.052,s*.884,1.08,.052,.072,.131,"ca872f");
      box(.74,s*.925,1.08,.89,.025,.49,"af573d");
      box(.970,s*.947,1.343,.151,.019,.031,"333a36");
      face([[.089,s*.918,1.49],[1.175,s*.918,1.49],[1.175,s*.882,2.092],[.310,s*.882,2.092]],"354743");
      const windowPts=[[.150,s*.920,1.55],[1.096,s*.920,1.55],[1.096,s*.891,2.035],[.347,s*.891,2.035]];
      material(mesh,(s<0?windowPts:[windowPts[1],windowPts[0],windowPts[3],windowPts[2]]).map(v=>p(...v)),11);
      rod([.17,s*.912,1.58],[.06,s*1.128,1.63],.035,"343c36");
      rod([.25,s*.892,1.94],[.09,s*1.128,1.84],.026,"454a42");
      box(.070,s*1.14,1.758,.110,.095,.281,"36413e");
      box(.958,s*.963,.759,.48,.20,.066,"7e8980");
      box(1.091,s*.963,.632,.23,.19,.048,"65716b");
      for(const a of [.28,.89])box(a,s*.935,2.201,.095,.032,.037,"d38234");
    }
    // Independent box body, rails, rub strips, riveted panels and a rear pair of sealed doors.
    box(3.484,0,1.898,3.95,1.982,1.795,"c7c7b6");
    for(const s of [-1,1]){
      box(3.484,s*1.002,1.09,3.97,.045,.128,"8c9991");
      box(3.484,s*1.002,2.775,3.97,.051,.084,"a2a99b");
      for(const a of [1.56,2.49,3.49,4.46,5.42])box(a,s*1.003,1.919,.019,.026,1.62,"aeb4a7");
      box(3.483,s*1.018,1.396,3.82,.014,.081,"466865");
      for(const a of [1.67,2.58,3.55,4.53,5.29])box(a,s*1.026,1.094,.115,.010,.027,"e5cc89");
      const left=s<0?1.571:5.407,right=s<0?5.407:1.571;
      material(mesh,[p(left,s*1.012,1.173),p(right,s*1.012,1.173),p(right,s*1.012,2.721),p(left,s*1.012,2.721)],12);
      box(5.475,s*.485,1.941,.055,.93,1.57,"c3c4b5");
      mesh.cylinder(p(5.513,s*.733,1.928),.023,1.59,"z","909b90",9);
      box(5.540,s*.694,1.516,.031,.182,.039,"646e65");
      box(5.465,s*.706,.772,.057,.24,.094,"993f2e");
    }
    box(2.006,0,2.83,.785,1.22,.158,"d5d6c9");
    for(const b of [-.36,-.18,0,.18,.36])box(1.600,b,2.837,.022,.059,.073,"737d75");
  }

  function pallet(mesh,x,y,kind,orientation) {
    const c=Math.cos(orientation),s=Math.sin(orientation);
    const pos=(a,b,h)=>[x+c*a-s*b,y+s*a+c*b,ground+h];
    const box=(a,b,h,l,w,t,col)=>mesh.block(pos(a,b,h),[l,w,t],col,orientation);
    for(const a of [-.45,0,.45]){
      box(a,0,.036,.14,.80,.048,"886e4d");
      for(const b of [-.31,0,.31])box(a,b,.105,.12,.13,.10,"9d825b");
    }
    for(let i=0;i<6;i++)box(0,-.334+i*.134,.178,1.16,.115,.047,i%2?"b49870":"a58b64");
    if(kind==="empty")return;
    if(kind==="tote"){
      // Caged intermediate bulk container and outlet valve on its own wooden runners.
      box(0,0,.64,1.03,.706,.86,"bec4b1");box(0,0,1.064,.96,.66,.058,"cfccad");
      mesh.cylinder(pos(.22,0,1.11),.100,.042,"z","6a6c59",12);
      for(const v of [-1,1]){
        for(let a=-.49;a<.55;a+=.20)box(a,v*.365,.638,.017,.019,.85,"89978b");
        for(const h of [.28,.54,.80,1.03])box(0,v*.365,h,1.035,.021,.023,"788b80");
        for(let b=-.32;b<.38;b+=.16)box(v*.525,b,.638,.019,.018,.85,"829286");
        for(const h of [.28,.54,.80,1.03])box(v*.525,0,h,.021,.74,.023,"788b80");
      }
      box(.18,-.377,.713,.247,.012,.157,"d5cbb0");
      box(.18,-.387,.747,.184,.010,.027,"505f55");
      return;
    }
    for(let layer=0;layer<2;layer++){
      for(const a of [-.274,.274])for(const b of [-.181,.181]){
        box(a,b,.395+.385*layer,.537,.350,.378,layer?"b48e5f":"ac895e");
        box(a,b,.590+.385*layer,.058,.350,.010,"c6a575");
      }
    }
    for(const a of [-.32,.32]){
      box(a,0,.98,.035,.736,.019,"5d6653");
      for(const side of [-1,1])box(a,side*.365,.591,.035,.012,.754,"66715c");
    }
    box(.19,-.364,.785,.217,.012,.125,"e5dcc1");
    for(let j=0;j<7;j++)box(.119+j*.019,-.373,.784,j%3===0?.012:.006,.008,.056,"53584c");
  }

  function receivingBays(m,sign) {
    const box=(x,y,z,l,w,h,c)=>m.block([x,y,z],[l,w,h],c);
    for(const x of [-1,4.5,10]){
      // Contact bumpers, sunken thresholds and dock signals fit the existing three shutter frames.
      box(x,6.82,.080,3.13,.30,.15,"5e6a62");
      for(const k of [-1,1]){
        box(x+k*1.28,6.70,.26,.20,.16,.43,"373f3a");
        for(const z of [.15,.26,.37])box(x+k*1.28,6.61,z,.16,.023,.024,"4e554b");
        box(x+k*1.52,6.83,1.12,.10,.10,1.98,"62675a");
      }
      box(x,6.67,2.22,3.38,.71,.086,"44544b");
      box(x,6.34,2.159,3.18,.045,.089,"839289");
      box(x,6.53,2.159,1.32,.090,.050,"ead09a");
      for(const s of [-1,1])m.beam([x+s*1.35,6.36,2.16],[x+s*1.35,6.88,1.85],.039,"566257");
      box(x+1.72,6.97,1.49,.13,.075,.36,"333d37");
      box(x+1.72,6.922,1.59,.073,.020,.073,"9e4c38");
      box(x+1.72,6.922,1.42,.073,.020,.073,"7d916c");
    }
    // Individual translucent-looking panes behind mullions lend scale to the long clerestory.
    for(let i=0;i<38;i++){
      const x=-6.70+i*.55;
      const tint=["57747a","62817f","627c7a","738d89","526b70","718483"][i%6];
      box(x,7.001,3.43,.475,.017,.53,tint);
      if(i%7<2) {
        material(m,[[x-.228,6.987,3.18],[x+.228,6.987,3.18],
                    [x+.228,6.987,3.68],[x-.228,6.987,3.68]],13);
      }
    }
    box(3.65,6.974,3.46,22,.030,.028,"58695e");
    m.cylinder([13.8,7.04,2.02],.065,3.90,"z","76847b",9);
    for(const z of [.8,2.,3.2])box(13.8,6.998,z,.183,.095,.031,"545e53");
    sign(m,[10.0,6.966,2.63],[.45,0,0],[0,0,.215],4);
  }

  function perimeter(m) {
    const plate=(x,y,z,l,w,h,ink)=>m.block([x,y,z],[l,w,h],ink);
    // A parked-yard drain, pallet-stop rails and service kerbs all sit outside the playable lane.
    for(const [x,y] of [[.35,-2.68],[6.44,-2.67],[11.1,2.73]]){
      plate(x,y,-.061,.93,.33,.014,"545e58");
      for(let i=0;i<13;i++)plate(x-.403+i*.067,y,-.050,.032,.287,.009,"7a8175");
    }
    for(const [a,b,y] of [[-.70,1.38,3.14],[5.79,7.72,2.93],[7.55,9.62,-3.39]]){
      for(const x of [a,b]){
        plate(x,y,-.038,.19,.16,.062,"868f80");
        m.cylinder([x,y,.206],.048,.47,"z","b9a465",10);
      }
      m.beam([a,y,.418],[b,y,.418],.060,"c5ae6a");
      m.beam([a,y,.228],[b,y,.228],.039,"929982");
    }
    const cone=(x,y)=>{
      plate(x,y,-.039,.25,.25,.058,"414c45");
      m.cylinder([x,y,.116],.099,.260,"z","ca7943",10,.026);
      m.cylinder([x,y,.139],.064,.057,"z","ded5b3",10,.048);
    };
    cone(-.37,-3.05);cone(6.95,-2.81);cone(11.53,3.19);
    // Offset chain-link panels enclose the loading supplies at the remote end of the shed.
    for(let j=0;j<3;j++){
      const x=14.6+j*1.24,y=4.35;
      m.cylinder([x,y,.74],.034,1.62,"z","839186",8);
      if(j===2)continue;
      for(const z of [.06,1.49])m.beam([x,y,z],[x+1.24,y,z],.043,"849489");
      for(let i=-5;i<=5;i++){
        const k=i*.24;
        for(const slope of [-1,1]){
          const intercept=slope>0?k:1.43-k;
          const lo=Math.max(0,Math.min(-intercept/slope,(1.43-intercept)/slope));
          const hi=Math.min(1.24,Math.max(-intercept/slope,(1.43-intercept)/slope));
          if(hi>lo+.05)m.beam([x+lo,y,.06+intercept+slope*lo],[x+hi,y,.06+intercept+slope*hi],.010,"849084");
        }
      }
    }
  }

  window.LoadWiseYardProps=(mesh,sign)=>{
    deliveryTruck(mesh,sign,2.82,4.16);
    receivingBays(mesh,sign);
    for(const [x,y,kind,angle] of [[1.40,-3.06,"tote",.04],[2.72,-3.12,"boxes",-.07],
      [6.43,-3.42,"empty",.05],[10.48,3.61,"boxes",-.05],[11.69,3.58,"tote",.02],[-.61,4.70,"empty",.04]])
      pallet(mesh,x,y,kind,angle);
    perimeter(mesh);
  };
})();
