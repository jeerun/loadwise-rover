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

  function dispatchYard(m,sign) {
    // The apron continues through the portal. All buildings, containers and distant works
    // share the rover's world coordinates and receive the renderer's directional light.
    const box=(x,y,z,l,w,h,c)=>m.block([x,y,z],[l,w,h],c);
    const beam=(a,b,w,c)=>m.beam(a,b,w,c);
    const pipe=(x,y,z,r,h,c,n=10,top=r)=>m.cylinder([x,y,z],r,h,"z",c,n,top);
    const plate=(x,y,l,w,c)=>box(x,y,ground+.016,l,w,.012,c);
    const feature=(name,build)=>m.feature?m.feature(name,build):build();

    // Box-profile door returns and the thickness of the roof are visible from a lateral camera.
    for(const side of [-1,1]){
      box(17.80,side*3.125,1.65,1.00,.10,3.34,"657c79");
      for(const x of [17.39,17.78,18.15])box(x,side*3.054,1.65,.039,.048,3.31,"8e9c90");
      box(18.23,side*3.15,1.65,.095,.23,3.34,"536e6b");
      box(17.76,side*3.19,.19,1.06,.14,.40,"ac995b");
    }
    box(17.79,0,3.46,1.03,6.29,.20,"687d75");
    box(17.93,0,3.347,.38,2.42,.035,"d9c696");

    // Asphalt, painted sweeps, loading slots and an across-apron trench drain.
    box(27.70,-.42,ground+.004,19.45,20.50,.016,"7e8b83");
    for(const side of [-1,1]){
      plate(23.47,side*2.43,9.86,.073,"c1ae70");
      for(const x of [21.0,25.4,29.8]) {
        plate(x,side*5.25,.055,3.78,"d0c7a4");
        plate(x+.40,side*3.39,.86,.053,"d0c7a4");
      }
    }
    for(let i=0;i<6;i++)plate(19.40+i*1.84,-.13,.78,.065,"c5c5aa");
    plate(18.70,.01,.125,6.06,"455b58");
    for(let j=-15;j<=15;j++)plate(18.70,j*.19,.16,.036,"848e80");
    function bollard(x,y){
      plate(x,y,.35,.35,"64736a");pipe(x,y,.40,.086,.82,"d5aa43",10);
      pipe(x,y,.56,.087,.109,"505f55",10);pipe(x,y,.746,.087,.064,"ece0ac",10);
      pipe(x,y,.827,.077,.046,"d6ac51",10,.036);
    }
    feature("apron-bollard",()=>bollard(20.40,-1.72));
    for(const [x,y] of [[20.4,-3.12],[23.82,2.63],[23.82,3.82]])bollard(x,y);

    function freightBox(x,y,z,l,w,h,body,rib) {
      box(x,y,z+h/2,l,w,h,body);
      for(const side of [-1,1]){
        for(let a=-l/2+.27;a<l/2-.20;a+=.38)
          box(x+a,y+side*w/2,z+h*.51,.065,.052,h*.87,rib);
        for(const height of [.08,h-.08])box(x,y+side*w/2,z+height,l+.07,.095,.106,rib);
        box(x-l/2-.019,y+side*w*.24,z+h*.51,.028,w*.45,h-.23,body);
        for(const i of [.15,.33]){
          box(x-l/2-.065,y+side*w*i,z+h*.52,.048,.043,h*.86,"a3a797");
          box(x-l/2-.091,y+side*w*i,z+h*.45,.06,.18,.041,"889188");
        }
        for(const yy of [-1,1])for(const zz of [.084,h-.084])
          box(x+side*l/2,y+yy*w/2,z+zz,.156,.149,.155,rib);
      }
      box(x-l/2-.084,y+w*.29,z+.58,.009,.27,.126,"d6c49c");
    }
    freightBox(22.74,-5.96,ground+.03,5.90,2.37,2.51,"788c7d","667f74");
    freightBox(25.16,-8.39,ground+.03,6.0,2.36,2.53,"ae765b","99664c");
    freightBox(25.14,-8.38,ground+2.56,5.97,2.34,2.48,"768e91","647c81");
    freightBox(33.67,-6.51,ground+.03,5.92,2.38,2.52,"987354","84664c");
    // A small flatbed belongs to the handling area, with two low timber boxes and a tow eye.
    for(const x of [23.24,24.64])for(const y of [-3.47,-2.78]){
      m.cylinder([x,y,.166],.20,.104,"y","3e4c46",12);
      m.cylinder([x,y,.166],.089,.116,"y","939b8b",10);
    }
    box(23.94,-3.13,.39,2.07,.92,.18,"a47b48");
    for(const x of [23.52,24.32]){
      box(x,-3.13,.71,.70,.73,.50,"b79867");
      for(const side of [-1,1])box(x+side*.28,-3.13,.71,.047,.75,.51,"8f724f");
    }
    for(const y of [-3.47,-2.80])beam([22.91,y,.39],[22.30,-3.13,.21],.044,"838c74");
    box(22.26,-3.13,.211,.13,.10,.033,"69786d");

    // Dispatch workshop: north lights with vertical glass on the short face of each tooth.
    const faceX=29.15, wallY=3.78, width=6.04;
    box(34.22,wallY,1.73,10.12,width,3.58,"929e8f");
    box(faceX-.052,wallY,.35,.10,width+.10,.78,"788a7e");
    for(let y=.89;y<6.78;y+=.35)box(faceX-.045,y,1.79,.047,.029,3.39,"879586");
    for(let k=0;k<3;k++) {
      const start=faceX+k*3.37,end=start+3.37,lo=3.52,hi=4.48;
      m.quad([start,.68,lo],[end,.68,hi],[end,6.88,hi],[start,6.88,lo],"6a8381");
      m.quad([end,.68,lo],[end,6.88,lo],[end,6.88,hi],[end,.68,hi],"7d9999");
      for(const y of [.69,6.87])m.quad([start,y,lo],[end,y,hi],[end,y,lo],[start,y,lo],"839789");
      for(let y=.73;y<6.88;y+=.78)box(end+.02,y,4.01,.06,.062,.90,"626f63");
      box(end,3.78,4.49,.136,6.29,.096,"657a71");
      beam([start,.66,lo],[end,.66,hi],.096,"71877c");
    }
    for(const y of [2.25,5.17]){
      box(faceX-.086,y,1.42,.105,2.04,2.90,"536b63");
      box(faceX-.145,y,1.392,.034,1.84,2.65,"7c8980");
      for(let z=.1;z<2.73;z+=.20)box(faceX-.175,y,z,.032,1.82,.039,"96a091");
      for(const s of [-1,1])box(faceX-.26,y+s*.86,.20,.21,.16,.38,"465551");
    }
    for(const y of [1.08,3.83,6.53])beam([27.87,y,2.99],[29.05,y,2.28],.085,"67766a");
    box(28.46,wallY,3.05,1.39,6.15,.132,"b6b6a1");
    box(27.78,wallY,3.02,.09,6.22,.17,"777e6d");
    feature("warehouse-sign",()=>{
      box(28.990,1.38,3.313,.115,1.25,.40,"475d56");
      sign(m,[28.921,1.38,3.313],[0,-.605,0],[0,0,.182],0);
    });
    pallet(m,27.29,5.71,"boxes",.07);
    pallet(m,27.38,6.63,"tote",-.06);

    // An open loading canopy cuts a distinct silhouette across the farther end of the drive.
    feature("dispatch-canopy",()=>{
      for(const x of [36.68,40.53])for(const y of [-3.5,1.53]){
        box(x,y,1.61,.12,.14,3.29,"526c69");
        box(x,y,.12,.40,.40,.36,"899386");
        for(const side of [-1,1])beam([x,y,2.48],[x,y+side*.48,3.22],.082,"77877a");
      }
      box(38.60,-.98,3.35,4.38,5.58,.17,"768d87");
      box(36.45,-.98,3.30,.15,5.64,.24,"536e6b");
      box(36.36,-.98,3.28,.048,5.43,.071,"c1ae7b");
    });
    pallet(m,38.76,-2.31,"boxes",.09);
    // Two ground-supported raw-material silos, ladders and a shared transfer gallery.
    for(const [x,y,h] of [[46.35,-4.80,6.78],[47.10,-8.63,6.25]]) {
      box(x,y,.16,3.33,3.34,.45,"99a398");
      pipe(x,y,h*.5+.33,1.45,h,"aab4a8",18);
      for(const zz of [1.30,2.85,4.38,5.89])pipe(x,y,zz,1.459,.065,"8fa09b",18);
      pipe(x,y,h+.62,1.48,.60,"93a29b",18,.24);
      pipe(x,y,h+.94,.19,.12,"869891",12);
      for(const yy of [-.20,.20])box(x-1.46,y+yy,h*.50+.54,.059,.048,h+.16,"778a80");
      for(let zz=.6;zz<h+.45;zz+=.43)box(x-1.47,y,zz,.062,.42,.044,"83958b");
    }
    beam([46.35,-4.80,6.30],[47.10,-8.63,6.30],.22,"86988e");
    // The lane ends at a distant service court; its low rear building leaves a band of open sky.
    box(52.0,2.65,1.32,3.78,9.1,2.79,"979e8c");
    box(52.0,2.65,2.77,4.04,9.32,.16,"84968a");
    for(const y of [-.68,1.05,2.79,4.53,6.26]){
      box(50.07,y,1.74,.078,1.25,.69,"7d9390");
      box(50.004,y,1.74,.035,.045,.70,"a7ad9d");
    }
    for(const x of [43.6,49.1]){
      for(const y of [-1.9,-.38])box(x,y,1.79,.125,.12,3.67,"819386");
      box(x,-1.14,3.61,.19,1.83,.12,"7a8b7f");
    }
    for(const y of [-1.50,-.72])beam([43.3,y,3.77],[49.44,y,3.77],.18,"96a399");
    // Pole lights at three different depths break up the roof line without filling the sky.
    for(const [x,y,h] of [[21.84,6.91,4.7],[31.45,-4.24,5.7],[43.0,3.24,6.0]]){
      box(x,y,.13,.34,.37,.4,"9da396");pipe(x,y,h/2,.068,h,"778a83",8,.044);
      beam([x,y,h-.40],[x,y-.65,h],.067,"8b9990");
      box(x,y-.68,h-.01,.27,.34,.11,"657a74");box(x,y-.68,h-.072,.18,.24,.023,"ddd8ba");
    }
  }

  function serviceCanopy(m){
    const box=(x,y,z,l,w,h,c)=>m.block([x,y,z],[l,w,h],c);
    const beam=(a,b,w,c)=>m.beam(a,b,w,c);
    // A covered staging bay follows the right-hand boundary. Column shoes and
    // roof members all stand outside the drivable 4.2 m aisle.
    const face=-2.91, rear=-5.91, ridge=3.82, eave=3.54;
    for(const x of [-1.8,2.55,6.9,11.25]){
      for(const y of [face,rear]){
        const z=y===face?eave:ridge;
        box(x,y,(z+ground)/2,.108,.14,z-ground,"45535b");
        for(const side of [-1,1])box(x+side*.062,y,(z+ground)/2,.019,.19,z-ground,"647881");
        box(x,y,.028,.34,.36,.16,"959b99");
        box(x,y,.126,.225,.26,.03,"4c6065");
        for(const i of [-1,1])for(const j of [-1,1])
          m.cylinder([x+i*.095,y+j*.11,.151],.013,.025,"z","a0b0ad",6);
        box(x,y,.42,.19,.204,.55,"b88c41");
        box(x,y,.53,.191,.205,.082,"45535b");
      }
      beam([x,face,eave],[x,rear,ridge],.12,"5f737c");
      beam([x,face,eave-.48],[x,face-.57,eave+.04],.093,"566970");
      beam([x,rear,ridge-.47],[x,rear+.61,ridge-.06],.093,"566970");
    }
    for(let i=0;i<3;i++){
      const x=-1.8+i*4.35;
      box(x+2.175,face,eave,4.35,.12,.18,"51656e");
      for(const h of [eave-.098,eave+.096])box(x+2.175,face,h,4.35,.18,.022,"7a8989");
      for(let j=0;j<8;j++){
        const a=x+j*.544+.004,b=a+.531;
        const mat=j===2||j===5?"a9bcc0":"8a9ba1";
        m.quad([a,face,eave+.13],[a,rear,ridge+.13],[b,rear,ridge+.13],[b,face,eave+.13],mat);
        beam([a,face,eave+.145],[a,rear,ridge+.145],.026,"6f838e");
      }
      for(const t of [.28,.69]){
        const xx=x+t*4.35,y=face-.48;
        for(const side of [-1,1])beam([xx+side*.35,y,eave+.10],[xx+side*.35,y,eave-.18],.016,"62737b");
        box(xx,y,eave-.20,.88,.13,.07,"3d4c55");
        box(xx,y,eave-.24,.81,.098,.018,"f4ebd2");
      }
    }
    // Localised pavement fittings and expansion seams do not change the road height.
    for(const x of [-.7,1.75,4.18,6.61,9.04,11.47]){
      box(x,face-.10,ground+.014,.018,.67,.011,"67706d");
      for(const side of [-1,1])box(x+side*.40,face-.29,ground+.012,.175,.06,.012,"d1b263");
    }
    for(const x of [1.0,5.4,9.55]){
      box(x,2.80,ground+.012,.60,.23,.024,"697976");
      for(let j=0;j<10;j++)box(x-.25+j*.056,2.80,ground+.030,.024,.169,.010,"455354");
    }
  }
  function westWorkshop(m,sign){
    const box=(x,y,z,l,w,h,c)=>m.block([x,y,z],[l,w,h],c);
    const face=-9.20;
    box(face-1.8,1.2,1.75,3.55,16.1,3.64,"97a5ab");
    box(face,1.2,.28,.075,16.2,.69,"627579");
    for(const y of [-4.65,-.42,3.81,7.15]){
      box(face+.035,y,1.18,.095,2.86,2.49,"34444b");
      box(face+.097,y,1.13,.042,2.62,2.32,"79898d");
      for(let i=0;i<14;i++)box(face+.131,y,.105+i*.159,.024,2.61,.022,"a0a9a8");
      for(const side of [-1,1]){
        box(face+.164,y+side*1.38,1.18,.195,.18,2.46,"44555e");
        box(face+.18,y+side*1.21,.22,.28,.22,.43,"364246");
      }
    }
    box(face+.055,1.2,2.98,.09,16.05,.52,"354852");
    for(let y=-6.61;y<9.08;y+=.62){
      box(face+.111,y,2.98,.019,.556,.410,"799496");
      box(face+.14,y+.27,2.98,.049,.031,.53,"52636a");
    }
    box(face-.83,1.2,3.64,2.2,16.5,.13,"60737a");
    box(face+.23,1.2,3.68,.14,16.58,.14,"87979b");
    sign(m,[face+.153,1.70,2.05],[0,.52,0],[0,0,.21],1);
  }
  window.LoadWiseYardProps=(mesh,sign)=>{
    deliveryTruck(mesh,sign,2.82,4.16);
    receivingBays(mesh,sign);
    for(const [x,y,kind,angle] of [[1.40,-3.06,"tote",.04],[2.72,-3.12,"boxes",-.07],
      [6.43,-3.42,"empty",.05],[10.48,3.61,"boxes",-.05],[11.69,3.58,"tote",.02],[-.61,4.70,"empty",.04]])
      pallet(mesh,x,y,kind,angle);
    perimeter(mesh);
    serviceCanopy(mesh);
    westWorkshop(mesh,sign);
    dispatchYard(mesh,sign);
  };
})();
