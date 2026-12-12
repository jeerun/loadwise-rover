// Visual counterpart to isaac_bridge/forklift_casting.py. Swept sections use
// the same x, half-width, bottom, top and corner radius as the recorded skin.
function pickupTruck(studio, spec) {
  const {T,paint,box,cylinder,draw,group,label,batch,shade,texture} = studio;
  const iron=paint(0x40504e,.37,.62), trim=paint(0x273232,.43,.45);
  const black=paint(0x171d21,.73,.09), rubber=paint(0x27282a,.83,0);
  const saffron=paint(0xd98b13,.31,.22), steel=paint(0x9eacac,.27,.78);
  const blade=paint(0x87908c,.39,.68), bronze=paint(0xad8952,.35,.6);
  const wood=paint(0xb48654,.83,0), pulp=paint(0xc59967,.86,0), tape=paint(0xe5b978,.42,.06);
  const strap=paint(0x473527,.54,.2);
  let seed=67;
  const noise=()=>(seed=seed*16807%2147483647)/2147483647;
  function timber(kraft){
    return texture(384,192,(c,w,h)=>{
      c.fillStyle="#f8f4ef"; c.fillRect(0,0,w,h);
      for(let i=0;i<530;i++) {
        const x=noise()*w,y=noise()*h;
        c.strokeStyle=i%4?"#422515":"#fff";
        c.globalAlpha=noise()*(kraft ? .085 : .143);
        c.lineWidth=noise()*(kraft ? .86 : 1.9);
        c.beginPath();c.moveTo(x-w/2,y);
        c.bezierCurveTo(x-75,y+noise()*6,x+31,y-noise()*7,x+w/2,y);
        c.stroke();
      }
      c.globalAlpha=1;
      const wash=c.createLinearGradient(0,0,0,h);
      wash.addColorStop(0,"#29150611");wash.addColorStop(.82,"#29150600");
      wash.addColorStop(1,"#2915064a");
      c.fillStyle=wash;c.fillRect(0,0,w,h);
    });
  }
  const boards=studio.scan("Kiln dried pallet boards");
  if(boards)wood.color.setRGB(.91,.81,.70);
  wood.map=wood.bumpMap=boards||timber(false);wood.bumpScale=.00045;
  pulp.map=pulp.bumpMap=timber(true);pulp.bumpScale=.00011;
  const glass=paint(0x11272c,.16,.4);
  function casting(rows) {
    const coords=[], faces=[], stride=16;
    for(const [i,[x,w,low,high,r]] of rows.entries()) {
      for(let j=0; j<stride; j++) {
        const q=Math.floor(j/4), angle=Math.PI/2*(q+(j%4)/3);
        coords.push(x,(q===0||q===3 ? w-r : r-w)+r*Math.cos(angle),
          (q<2 ? high-r : low+r)+r*Math.sin(angle));
        const a=i*stride+j, b=i*stride+(j+1)%stride;
        if(i)faces.push(a-stride,b-stride,a,a,b-stride,b);
      }
    }
    const last=(rows.length-1)*stride;
    for(let i=1;i<stride-1;i++)faces.push(0,i+1,i,last,last+i,last+i+1);
    const mesh=new T.BufferGeometry();
    mesh.setAttribute("position",new T.Float32BufferAttribute(coords,3));
    mesh.setIndex(faces);
    mesh.computeVertexNormals();
    return mesh;
  }
  const housing = casting([
    [-.340,.115,.258,.385,.044],[-.328,.151,.246,.413,.047],[-.306,.174,.239,.439,.042],
    [-.258,.187,.239,.458,.031],[-.190,.190,.242,.465,.026],[-.124,.187,.246,.455,.021],
    [-.070,.169,.252,.425,.018],[-.043,.143,.264,.397,.018]]);
  const deck = casting([[-.335,.159,.129,.207,.017],[-.294,.193,.120,.228,.021],[-.184,.199,.117,.246,.015],
    [.194,.199,.117,.246,.015],[.295,.179,.128,.232,.012],[.319,.161,.143,.204,.012]]);
  const fender = new T.CylinderGeometry(.096,.096,.055,28,1,true,-1.03,2.06);
  const tire = spec.shapes.tire;
  const wheels = new T.LatheGeometry([[.038,-.033],[tire-.012,-.033],[tire-.004,-.027],
    [tire-.002,-.022],[tire-.002,.022],[tire-.004,.027],[tire-.012,.033],[.038,.033]]
    .map(p=>new T.Vector2(...p)),40);
  const links = new Map(), ground = [];
  for(const [model,names] of spec.links) {
    const roots={};
    for(const name of names) {
      const node=group();
      node.name=model+"/"+name;
      links.set(node.name,node);
      roots[name]=node;
    }
    function body(key,mat,r=0) {
      const [link,p,d]=spec.shapes[key];
      return box(roots[link],mat,p,d,r);
    }
    if(roots.load) {
      const load=roots.load;
      for(const part of ["pallet_deck","runner_left","runner_right","runner_center"])body(part,wood,.002);
      body("cargo",pulp,.005);
      box(load,tape,[0,0,.2624],[.38,.037,.0006]);
      for(const s of [-1,1]) {
        box(load,wood,[0,s*.246,.093],[.434,.004,.016]);
        box(load,tape,[s*.1903,0,.242],[.001,.037,.04]);
        box(load,strap,[s*.114,0,.2629],[.007,.25,.001]);
        box(load,strap,[s*.114,-.1251,.182],[.007,.001,.158]);
        box(load,strap,[s*.114,.1251,.182],[.007,.001,.158]);
        label(load,[.04,s*.126,.182],[.11,.05],[Math.PI/2,s===1?Math.PI:0,0],
          "LW / "+model.at(-1).toUpperCase(),"#303028","#fff4da",true);
      }
      label(load,[.1908,-.04,.175],[.116,.048],[Math.PI/2,Math.PI/2,0],"33 kg","#30281e","#f8ecd3",true);
      for(const line of [-.18,-.12,-.06,0,.06,.12,.18])box(load,0x694729,[line,0,.102],[.0015,.487,.00035]);
      for(const y of [.213,0,-.213]){
        const foot=shade(studio.world,0,0,.00155,.59,.14,.83);
        ground.push([load,foot,y]);
      }
      ground.push([load,shade(studio.world,0,0,.0013,1.03,1.06,.79)]);
      batch(load);
      continue;
    }
    const {base,mast_assembly:mast,fork}=roots;
    draw(base,deck,iron,[0,0,0]);
    box(base,black,[0,0,.146],[.60,.399,.054],.016);
    box(base,black,[.082,0,.245],[.294,.31,.017],.007);
    box(base,trim,[.082,0,.256],[.285,.30,.014],.005);
    draw(mast,housing,saffron,[0,0,0]);
    box(mast,iron,[-.192,0,.461],[.099,.224,.009],.004);
    box(mast,black,[-.340,0,.35],[.007,.16,.044],.003);
    box(mast,glass,[-.345,0,.35],[.004,.08,.023]);
    for(let i=0;i<5;i++)box(mast,black,[-.223+i*.016,0,.466],[.005,.133,.003]);
    ground.push([base,shade(studio.world,0,0,.0012,1.33,.86,.79)]);
    for(const code of ["fl","fr","rl","rr"]) {
      const carrier=roots["knuckle_"+code],wheel=roots["wheel_"+code],s=code.endsWith("l")?1:-1;
      draw(wheel,wheels,rubber,[0,0,0]);
      for(let n=0;n<36;n++){
        const a=n*Math.PI/18;
        box(wheel,black,[.078*Math.sin(a),0,.078*Math.cos(a)],[.011,.047,.004],0,[0,a,0]);
      }
      cylinder(wheel,trim,[0,0,0],.044,.071);
      for(const [y,r,h,m] of [[.036,.035,.004,steel],[.039,.028,.002,iron],[.041,.019,.003,bronze],[.043,.015,.004,trim]])
        cylinder(wheel,m,[0,y*s,0],r,h);
      for(let k=0;k<6;k++){
        const a=k*Math.PI/3;
        cylinder(wheel,steel,[.023*Math.sin(a),.042*s,.023*Math.cos(a)],.0028,.004);
      }
      draw(carrier,fender,iron,[0,0,0]);
      box(carrier,trim,[0,-s*.041,.042],[.058,.018,.091],.006);
      box(carrier,iron,[code[0]==="f"?-.029:.029,-s*.045,.09],[.083,.039,.018],.006);
      ground.push([wheel,shade(studio.world,0,0,.0014,.23,.155,.95)]);
      batch(carrier);
      batch(wheel);
    }
    for(const s of [-1,1]){
      box(base,black,[-.01,.2*s,.201],[.402,.005,.063]);
      box(base,iron,[-.01,.205*s,.201],[.394,.006,.056]);
      box(base,saffron,[.069,.209*s,.205],[.162,.003,.028]);
      for(let j=0;j<6;j++)box(base,black,[-.153+j*.015,s*.209,.203],[.008,.003,.024]);
      for(const x of [-.183,-.054,.168])cylinder(base,steel,[x,s*.21,.20],.004,.005);
      box(mast,trim,[-.205,s*.19,.378],[.126,.004,.044]);
      for(let j=0;j<6;j++)box(mast,black,[-.25+j*.017,s*.193,.378],[.005,.002,.028],0,[0,.23,0]);
      label(mast,[-.178,s*.192,.312],[.135,.049],[Math.PI/2,s===1?Math.PI:0,0],
        "LW / "+model.at(-1).toUpperCase(),"#eee8d9","#1c292c");
      const y=s*.185;
      box(mast,iron,[.307,y+s*.019,.51],[.044,.007,.78]);
      for(const x of [.2885,.3255])box(mast,iron,[x,y,.51],[.007,.043,.78]);
      box(mast,steel,[.321,y-s*.01,.503],[.003,.020,.737]);
      box(mast,trim,[.296,y,.16],[.071,.06,.081],.005);
      box(mast,saffron,[.28,y,.127],[.106,.068,.014]);
      box(mast,black,[.307,y,.891],[.044,.043,.018]);
      for(let n=0;n<34;n++)box(mast,n%2?steel:trim,[.30,y-s*.028,.17+.020*n],[.009,.004,.017]);
      cylinder(mast,blade,[.301,y-s*.027,.865],.021,.012);
      cylinder(mast,steel,[.301,y-s*.035,.865],.007,.006);
      box(fork,trim,[.330,y-s*.029,.132],[.052,.014,.156]);
      box(fork,iron,[.358,s*.184,.179],[.022,.023,.241],.002);
      for(const z of [.075,.183]){
        cylinder(fork,blade,[.306,y-s*.01,z],.017,.018);
        cylinder(fork,bronze,[.306,y-s*.022,z],.009,.006);
      }
      box(fork,blade,[.367,s*.115,.106],[.035,.064,.128],.003);
    }
    for(const z of [.249,.873])box(mast,iron,[.295,0,z],[.032,.346,.038],.004);
    cylinder(mast,iron,[.286,0,.365],.023,.414,true);
    cylinder(mast,steel,[.286,0,.575],.026,.017,true);
    cylinder(fork,steel,[.286,0,.164],.012,.072,true);
    box(fork,blade,[.320,0,.193],[.082,.047,.026]);
    for(const z of [.074,.158,.291])box(fork,iron,[.356,0,z],[.026,.392,z<.2?.031:.021],.003);
    for(const y of [-.102,-.034,.034,.102])box(fork,blade,[.356,y,.224],[.01,.009,.116]);
    body("tine_left",blade,.003);
    body("tine_right",blade,.003);
    for(const root of [base,mast,fork])batch(root);
  }
  return {
    links,
    shadows(){
      for(const [node,shadow,y] of ground){
        shadow.position.x=node.position.x;
        shadow.position.y=node.position.y+(y||0);
        if(node.name.endsWith("/load"))shadow.material.opacity=.8/(1+(y===undefined?14:100)*Math.max(0,node.position.z));
      }
    }
  };
}
