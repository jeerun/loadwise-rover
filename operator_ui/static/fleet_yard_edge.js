/* The three shipping panels face the vehicle alley. The background apron
 * beyond the west boundary belongs only to the perspective horizon. */
(() => {
  "use strict";
  function panels(site) {
    const [west,east]=site.bounds_xy_m, [,,low,high]=site.court_bounds_xy_m;
    const near=[],far=[], frame=0x2d4046, voids=0x172829, zinc=0x8e9c99,
      folded=0x55676a, warm=0xe0a244, rim=0xc0c6bd, enamel=0x385453;
    // Girt covers, wall brackets and formed louvres stay inside the cladding span.
    const panel=(offset,y,z,w,d,h,c)=>near.push([east-.064-offset,y,z,w,d,h,c]);
    for(let k=0;k<3;++k){
      const y=low-1.325-2.45*k;
      for(const side of [-1,1]){
        const line=y+side*1.16;
        panel(.032,line,1.255,.052,.068,2.49,folded);
        panel(.062,line,1.25,.01,.045,2.48,zinc);
        panel(.083,line,.26,.092,.113,.5,voids);
        panel(.132,line,.26,.008,.092,.35,warm);
      }
      for(const z of [.13,.425,2.344]){
        panel(.034,y,z,.060,2.24,.058,frame);
        panel(.068,y,z+.008,.01,2.24,.025,zinc);
      }
      if(k!==1){
        panel(.026,y,1.418,.055,1.415,.913,folded);
        panel(.057,y,1.418,.011,1.38,.868,voids);
        for(let n=-6;n<=6;++n)panel(.078,y,1.424+n*.063,.044,1.357,.021,zinc);
        for(let u of [-.44,0,.44])panel(.103,y+u,1.418,.016,.028,.868,frame);
        panel(.074,y,1.877,.105,1.48,.031,rim);
      } else {
        for(let n=-1;n<=1;n++){
          panel(.026,y+.46*n,1.30,.052,.453,1.245,frame);
          panel(.064,y+.46*n,1.30,.029,.425,1.217,enamel);
          panel(.085,y+.46*n+.135,1.30,.022,.041,.217,voids);
          panel(.081,y+.46*n,1.73,.01,.142,.042,n?rim:warm);
        }
      }
    }
    // Opposite the service cell, rail supports leave a clear span for ducting.
    for(const x of [west+3.91,west+5.31]){
      near.push([x,low+.044,1.372,1.38,.089,.644,folded],[x,low+.095,1.372,1.323,.02,.593,voids]);
      for(let i=-4;i<=4;i++)near.push([x,low+.108,1.38+i*.06,1.30,.058,.025,zinc]);
      near.push([x,low+.073,1.7,1.392,.144,.025,rim]);
    }
    // The existing backdrop has a lower ground plane. Keep these loading doors
    // behind the west apron and out of the overhead and section maps.
    const mid=(low+high)/2;
    function bay(x,y,z,w,d,h,c){far.push([west-10+x,mid+y,z,w,d,h,c]);}
    bay(-3,0,1.83,6,23,5.24,folded);
    bay(.01,0,3.84,.06,23,.61,0x77949c);
    bay(-2.83,0,4.53,6.94,23.35,.16,frame);
    bay(.33,0,2.87,1.27,23,.162,frame);
    bay(.97,0,2.86,.06,23,.13,rim);
    for(let i=-2;i<=2;++i){
      const y=i*4.48;
      bay(.04,y,1,.1,3.38,3.31,voids);
      bay(.101,y,1.09,.04,3.09,3.04,zinc);
      for(let j=0;j<9;j++)bay(.133,y,-.255+j*.326,.024,3.08,.026,folded);
      for(let j=-1;j<=1;j++)bay(.135,y+.93*j,1.416,.031,.76,.297,frame);
      for(let j of [-1,1]){
        bay(.11,y+2.19,1.83,.24,.095,5.24,frame);
        bay(.42,y+1.91,.01,.168,.164,1.6,warm);
        bay(.42,y+1.91,.52,.182,.178,.15,voids);
      }
      bay(-2.8,y,4.97,1.88,2,.72,frame);
      bay(-2.8,y,5.34,2,2.14,.08,zinc);
    }
    return [near,far];
  }
  if(typeof module==="object" && module.exports){module.exports=panels;return;}
  function attach(){
    const {world,T,site}=window.fleetVehicleCameraScene();
    const far=world.getObjectByName("Outside the works · perspective backdrop");
    const shape=new T.BoxGeometry(), finish=new T.MeshStandardMaterial({roughness:.59,metalness:.27});
    const batches=panels(site).map((rows,i)=>{
      const m=new T.InstancedMesh(shape,finish,rows.length);
      const transform=new T.Matrix4(),tint=new T.Color();
      rows.forEach(([x,y,z,w,d,h,c],j)=>{
        m.setMatrixAt(j,transform.makeScale(w,d,h).setPosition(x,y,z));
        m.setColorAt(j,tint.setHex(c));
      });
      m.name=i?"West backdrop":"Transfer alley";
      m.raycast=()=>{};
      m.castShadow=m.receiveShadow=!i;
      (i?far:world)?.add(m);
      return m;
    });
    window.addEventListener("pagehide",e=>{
      if(e.persisted)return;
      for(const m of batches){m.removeFromParent();m.dispose();}
      shape.dispose();finish.dispose();
    });
  }
  const page=document.documentElement;
  if(page.dataset.serviceBanks)attach();
  else{
    const observer=new MutationObserver(()=>{observer.disconnect();attach();});
    observer.observe(page,{attributes:true,attributeFilter:["data-service-banks"]});
  }
})();
