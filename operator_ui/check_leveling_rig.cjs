// Verify that the visual rod and barrel engage at both ends of each recorded axle.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {gunzipSync} = require("node:zlib");
const root=path.resolve(__dirname,"..");
global.window={};
require("./static/studio_leveling.js");
function cylinders(anchor,name) {
  const rods=[],stub={};
  const tools={
    unit:{},cyl:stub,material:color=>color,rounded:()=>({}),
    mesh:(_,geo,mat,p,s)=>{
      const mesh={rotation:{}};
      if(geo===stub)rods.push({pos:p,size:s,mesh,mat});
      return mesh;
    }
  };
  assert.ok(window.studioLeveling({}, {anchor,name,size:[.82,.50,.08]}, tools));
  return rods.filter(rod=>Math.abs(rod.mesh.rotation.x-Math.PI/2)<1e-5);
}
function rot(p,v) {
  const [x,y,z,w]=p.slice(3);
  const [a,b,c]=v,tx=2*(y*c-z*b),ty=2*(z*a-x*c),tz=2*(x*b-y*a);
  return [a+w*tx+y*tz-z*ty,b+w*ty+z*tx-x*tz,c+w*tz+x*ty-y*tx];
}
function point(p,v){return rot(p,v).map((x,i)=>x+p[i]);}
const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0);
const upper=cylinders("deck","deck").filter(c=>c.mat==="#42575c"&&c.size[1]>.07);
const lower=cylinders("front_axle","axle").filter(c=>c.mat==="#d5dedb");
assert.equal(upper.length,4);assert.equal(lower.length,2);
const ui=fs.readFileSync(path.join(root,process.argv[2]||"submission/Simulation-Library.html"),"utf8");
const cases=JSON.parse(ui.match(/id="recordings">([\s\S]*?)<\/script>/)[1]).filter(r=>r.anchor==="deck"&&r.links.includes("front_axle"));
assert.equal(cases.length,4);
const rows=cases.map(r=>{
  const packed=gunzipSync(Buffer.from(r.motion,"base64")), stride=4+r.links.length*28;
  let min=1,max=-1,miss=0;
  const pose=(i,n)=>Array.from({length:7},(_,k)=>packed.readFloatLE(i*stride+4+r.links.indexOf(n)*28+k*4));
  for(let i=0;i<r.count;i++){
    const deck=pose(i,"deck"), axis=rot(deck,[0,0,1]);
    for(const tube of upper){
      const axle=pose(i,tube.pos[0]>0?"front_axle":"rear_axle");
      const rod=lower.find(r=>Math.sign(r.pos[1])===Math.sign(tube.pos[1]));
      const a=point(deck,tube.pos),b=point(axle,rod.pos);
      const d=b.map((v,k)=>v-a[k]),projected=dot(d,axis);
      const eccentricity=Math.hypot(...d.map((v,k)=>v-projected*axis[k]));
      const rodHalf=rod.size[1]*.5*Math.abs(dot(rot(axle,[0,0,1]),axis));
      const sleeveHalf=tube.size[1]*.5;
      const gap=Math.min(sleeveHalf,projected+rodHalf)-Math.max(-sleeveHalf,projected-rodHalf);
      min=Math.min(min,gap);max=Math.max(max,gap);miss=Math.max(miss,eccentricity);
      assert.ok(eccentricity+rod.size[0]<tube.size[0]&&gap>0,`Disconnected visual strut ${r.directory} sample ${i}`);
    }
  }
  return {directory:r.directory,samples:r.count,engagement_min_mm:1000*min,engagement_max_mm:1000*max,max_axis_error_mm:1000*miss};
});
const report={schema:"loadwise-leveling-visual-guide/1",status:"PASS",units:"mm",checked_struts_per_sample:4,cases:rows};
if(process.argv[3])fs.writeFileSync(process.argv[3],JSON.stringify(report,null,2)+"\n");
console.log(JSON.stringify(report));
