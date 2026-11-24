/* Link-attached industrial covers for the recorded two-axle leveling mechanism.
   The actuator barrel follows deck pitch, its nested rod follows the actual axle.
   All dimensions are metres. The two road plates move independently. */
(() => {
  "use strict";
  window.studioLeveling=(parent,s,t)=>{
    if(!["deck","front_axle","rear_axle","front_pad","rear_pad"].includes(s.anchor))return false;
    const f={
      casting:t.material("#42575c",.63,.38), fascia:t.material("#62787a",.47,.38),
      seam:t.material("#243136",.47,.47), tyre:t.material("#282d31",.04,.75),
      nickel:t.material("#a5ada6",.78,.36), shaft:t.material("#d5dedb",.87,.20),
      brass:t.material("#d2a152",.55,.38), black:t.material("#101c23",.60,.25),
      mute:t.material("#655c43",.38,.52)
    };
    const panel=(position,size,m)=>t.rounded(parent,position,size,m);
    const box=(position,size,m)=>t.mesh(parent,t.unit,m,position,size);
    const pin=(x,y,z,r,len,m,axis="z")=>{
      const k=t.mesh(parent,t.cyl,m,[x,y,z],[r,len,r]);
      if(axis==="z")k.rotation.x=Math.PI/2;else if(axis==="x")k.rotation.z=Math.PI/2;
    };
    if(s.anchor==="deck"&&s.name==="deck"){
      // An enclosure enclosed by outboard telescopic corner guides.
      panel([0,0,-.021],[.794,.486,.035],f.seam);
      panel([0,0,.005],[.816,.494,.050],f.casting);
      panel([0,0,.031],[.820,.500,.018],f.fascia);
      panel([0,0,-.064],[.496,.353,.077],f.seam);
      panel([0,0,-.106],[.420,.301,.010],f.casting);
      for(const side of [-1,1]){
        panel([0,side*.239,-.015],[.585,.026,.073],f.fascia);
        panel([.038,side*.252,-.012],[.34,.003,.037],f.seam);
        for(let i=0;i<12;i++)box([-.086+i*.022,side*.254,-.012],[.012,.003,.019],f.casting);
        for(const x of [-.276,.272]){pin(x,side*.254,-.019,.008,.003,f.nickel,"y");}
        panel([side*.40,0,.002],[.020,.420,.042],f.seam);
        for(const y of [-.133,.133]){
          panel([side*.412,y,.008],[.007,.064,.010],f.brass);
          pin(side*.414,y*.45,.006,.010,.004,f.black,"x");
        }
        // Captive tie-down rails and fasteners rise only beside the carton.
        panel([0,side*.197,.042],[.572,.035,.007],f.nickel);
        for(const x of [-.255,-.158,-.065,.065,.158,.255])box([x,side*.197,.046],[.029,.008,.001],f.seam);
      }
      for(const x of [-.34,.34]){
        panel([x,0,-.044],[.100,.413,.024],f.casting);
        for(const y of [-.153,.153]){
          panel([x,y,-.065],[.069,.073,.034],f.seam);
          pin(x,y,-.100,.028,.087,f.casting);
          pin(x,y,-.142,.030,.015,f.nickel);
          pin(x,y,-.150,.025,.006,f.tyre);
          for(const dx of [-.023,.023])pin(x+dx,y,.038,.004,.006,f.nickel);
        }
      }
      return true;
    }
    if(s.anchor==="deck"&&s.name==="secured_cargo"){
      const [x,y,z]=s.size;
      const shell=t.material("#ba9455",.28,.60);
      panel([0,0,-.012],[x*.986,y*.982,z*.80],shell);
      panel([0,0,.050],[x,y,.017],f.seam);
      panel([0,0,.064],[x,y,.028],shell);
      for(const side of [-1,1]){
        panel([side*.461*x,0,0],[.022,y,.146],f.casting);
        panel([0,side*.499*y,.014],[.116,.003,.026],f.seam);
        panel([0,side*.500*y,.020],[.077,.004,.008],f.nickel);
        for(const xx of [-.124,.124]){
          panel([xx,side*.50*y,.043],[.023,.005,.031],f.nickel);
          panel([xx,side*.513*y,.046],[.014,.003,.012],f.seam);
        }
        panel([side*.35*x,0,.077],[.014,y*.76,.006],f.seam);
      }
      return true;
    }
    if((s.anchor==="front_axle"||s.anchor==="rear_axle")&&s.name==="axle"){
      panel([0,0,0],[.046,.47,.043],f.casting);
      for(const side of [-1,1]){
        const y=side*.153;
        panel([0,y,.017],[.065,.072,.041],f.seam);
        pin(0,y,.069,.016,.088,f.shaft);
        pin(0,y,.042,.022,.012,f.brass);
        pin(0,y,.029,.025,.013,f.casting);
        pin(0,side*.205,0,.028,.043,f.nickel,"y");
        pin(.028,y,.012,.008,.009,f.nickel,"x");
      }
      return true;
    }
    if((s.anchor==="front_pad"||s.anchor==="rear_pad")&&s.name==="contact_plate"){
      const [x,y,z]=s.size;
      panel([0,0,-.001],[x,y,z-.002],f.casting);
      box([0,0,z/2-.0008],[x,y,.0016],f.nickel);
      for(const side of [-1,1]){
        // A full-height stroke remains between the moving table and its test-cell pit.
        panel([0,side*.236,-.055],[.145,.135,.077],f.seam);
        for(const dx of [-.048,.048])pin(dx,side*.236,-.105,.019,.098,f.shaft);
        panel([side*.153,0,.0201],[.012,.658,.0002],f.mute);
        for(const yy of [-.29,-.08,.08,.29])pin(side*.154,yy,.02025,.005,.0005,f.seam);
        panel([0,side*.372,-.006],[.201,.004,.017],f.brass);
      }
      return true;
    }
    return false;
  };
})();
