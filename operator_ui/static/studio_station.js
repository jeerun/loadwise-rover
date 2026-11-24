/* Bench transfer tooling. Metric positions are local to each measured Gazebo
   shape. Widening the pedestal is confined to the far side of the cantilever. */
(() => {
  "use strict";
  const libraries=new WeakMap();
  const mm=values=>values.map(n=>n*.001);
  function library(t){
    if(libraries.has(t.material))return libraries.get(t.material);
    const m={
      anodized:t.material("#415358",.68,.34),side:t.material("#53676a",.56,.4),
      graphite:t.material("#263237",.54,.39),elastomer:t.material("#20292b",.06,.72),
      bearing:t.material("#bfc5bc",.8,.28),edge:t.material("#8e9a99",.74,.29),
      amber:t.material("#c89c4b",.36,.4),pin:new t.T.CylinderGeometry(1,1,1,16),
      plates:{},web:null
    };
    libraries.set(t.material,m);return m;
  }
  function tag(t,m,letter){
    if(m.plates[letter])return m.plates[letter];
    const canvas=document.createElement("canvas");canvas.width=512;canvas.height=192;
    const c=canvas.getContext("2d");
    c.fillStyle="#18272a";c.fillRect(0,0,512,192);c.fillStyle="#ceaa61";c.fillRect(6,6,10,180);
    c.fillStyle="#f0eee4";c.font="bold 61px Arial";c.fillText("LW  /  "+letter,30,84);
    c.fillStyle="#bdc9c5";c.font="bold 25px Arial";c.fillText(letter==="A"?"SOURCE NEST":"RECEIVING NEST",31,129);
    c.fillStyle="#849798";for(let i=0;i<35;i++)c.fillRect(32+8*i,147,2+(i%3),19);
    const tex=new t.T.CanvasTexture(canvas);tex.colorSpace=t.T.SRGBColorSpace;
    const mat=new t.T.MeshStandardMaterial({map:tex,roughness:.46,metalness:.18});
    m.plates[letter]=mat;return mat;
  }
  function makeWeb(T){
    // The truss and the three lightening apertures use an actual extruded YZ outline.
    const outline=[[-104,0],[-101,2],[0,2],[0,-37],[-19,-34],[-68,-13],[-102,-4]];
    const holes=[[[-83,-2],[-64,-2],[-64,-9]],[[-56,-4],[-34,-4],[-34,-18]],[[-26,-4],[-9,-4],[-9,-27]]];
    function path(shape,pts){
      shape.moveTo(pts[0][0]*.00072,pts[0][1]*.001);
      for(const [y,z] of pts.slice(1))shape.lineTo(y*.00072,z*.001);
      shape.closePath();return shape;
    }
    const shape=path(new T.Shape(),outline);
    for(const pts of holes)shape.holes.push(path(new T.Path(),pts));
    const geo=new T.ExtrudeGeometry(shape,{depth:.0028,bevelEnabled:false,steps:1});
    geo.translate(0,0,-.0014);
    geo.applyMatrix4(new T.Matrix4().makeBasis(new T.Vector3(0,1,0),new T.Vector3(0,0,1),new T.Vector3(1,0,0)));
    return geo;
  }
  window.buildStudioStation=(parent,s,t)=>{
    if(s.type!=="box"||!["source","receiver","shelf"].includes(s.anchor))return false;
    const kind=s.name.toLowerCase();
    if(!["support","post","bracket","stand_off"].includes(kind))return false;
    const [x,y,z]=s.size.map(v=>v*1000),m=library(t),letter=s.anchor==="receiver"?"B":"A";
    const box=(pos,dim,mat)=>t.mesh(parent,t.unit,mat,mm(pos),mm(dim));
    const round=(pos,dim,mat)=>t.rounded(parent,mm(pos),mm(dim),mat);
    const pin=(pos,rad,depth,axis=0)=>{
      const p=t.mesh(parent,m.pin,m.bearing,mm(pos),mm([rad,depth,rad]));
      if(axis===0)p.rotation.z=Math.PI/2;
      if(axis===2)p.rotation.x=Math.PI/2;
    };
    if(kind==="support"){
      // A full-extent flat wear plate ends exactly at the tested top plane.
      box([0,0,z/2-.30],[x,y,.60],m.bearing);
      round([0,0,-.10],[x*.98,y*.98,z-.75],m.anodized);
      box([0,0,-z/2+.22],[x*.82,y*.78,.44],m.graphite);
      for(const sign of [-1,1]){
        box([sign*.29*x,-.49*y,-.35],[.14*x,.012*y,.7],m.amber);
        box([sign*.29*x,.49*y,-.35],[.14*x,.012*y,.7],m.amber);
      }
      return true;
    }
    if(kind==="stand_off"){
      round([0,0,0],[x*.91,y*.92,z],m.edge);
      round([0,0,-.25*z],[x,y,z*.21],m.graphite);
      return true;
    }
    if(kind==="bracket"){
      // In the jaw corridor the sectional rail stays within the original 10 x 5 mm section.
      box([0,0,.12*z],[x*.93,y,z*.76],m.anodized);
      box([0,0,-.37*z],[x*.75,y,z*.26],m.graphite);
      for(const sign of [-1,1])
        box([sign*.475*x,0,.20*z],[.045*x,y*.985,.14*z],m.edge);
      if(Math.abs(y-220)>.05)return true;
      if(!m.web)m.web=makeWeb(t.T);
      for(const sign of [-1,1]){
        t.mesh(parent,m.web,m.side,mm([8.4*sign,110,-2.6]));
        for(const [offset,h] of [[95,-13],[63,-12],[19,-5]])
          pin([sign*10,110+(offset-110)*.72,h],1.6,1.3);
      }
      round([0,90,-14.2],[22.5,13,14],m.graphite);
      return true;
    }
    if(kind==="post"&&Math.abs(z-104)<.05){
      // All solid extensions below are near y=220 mm, clear of the active jaws.
      round([0,0,-49.25],[76,59,5.5],m.graphite);
      round([0,0,-44.8],[66,52,4],m.edge);
      round([0,0,-39.0],[53,40,9],m.anodized);
      round([0,0,1.8],[37,33,85],m.side);
      for(const sign of [-1,1]){
        round([sign*16.8,0,2],[4,32,80],m.graphite);
        box([sign*10,-16.5,3],[2,1.2,74],m.anodized);
        for(const end of [-1,1])pin([sign*29,19*end,-43.4],2.1,1.5,2);
      }
      round([0,0,44.5],[45,38,13],m.graphite);
      round([0,0,49.1],[38,33,5.4],m.side);
      box([0,-17.2,-14],[28,1.7,13],m.graphite);
      const label=t.mesh(parent,new t.T.PlaneGeometry(.025,.0094),tag(t,m,letter),mm([0,-18.1,-14]));
      label.rotation.x=Math.PI/2;label.castShadow=false;
      box([0,-17.1,29],[25,1.2,2.7],m.amber);
      return true;
    }
    return false;
  };
})();
