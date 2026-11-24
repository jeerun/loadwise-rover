const fs=require("node:fs"),path=require("node:path");
const T=require(path.resolve("operator_ui/vendor/three-r160/three.min.js"));
global.window=global;
const [pagePath,out]=process.argv.slice(2);
if(!out)throw Error("Pass the exported geometry HTML and output directory.");
const js=fs.readFileSync("operator_ui/static/sim_library.js","utf8");
require(path.resolve("operator_ui/static/studio_scout_rig.js"));
const unit=new T.BoxGeometry(1,1,1);
function mesh(parent,g,m,pos,size){const o=new T.Mesh(g,m);if(pos)o.position.fromArray(pos);if(size)o.scale.fromArray(size);parent.add(o);return o}
const src=js.slice(js.indexOf("function rounded("),js.indexOf("function bolt("));
const rounded=new Function("T","mesh","geometryCache",src+";return rounded")(T,mesh,new Map);
const ctx={T,mesh,rounded,material:(c,m,r)=>new T.MeshStandardMaterial({color:c,metalness:m,roughness:r}),unit,cyl:new T.CylinderGeometry(1,1,1,48)};
const page=fs.readFileSync(pagePath,"utf8"),records=JSON.parse(page.match(/id="recordings">([\s\S]*?)<\/script>/)[1]);
for(const [i,record] of Object.entries(records).slice(23)){
 const result=[];
 for(const s of record.shapes){
  const node=new T.Group();
  if(!buildStudioScoutRig(node,s,ctx))continue;
  if(s.chain.length!==1||s.chain[0].inverse)throw Error("Unexpected shape attachment");
  const p=s.chain[0];node.position.fromArray(p);node.quaternion.fromArray(p,3);node.updateMatrixWorld(true);
  const objects=[];
  node.traverse(m=>{
   if(!m.isMesh)return;
   const q=m.geometry.attributes.position,point=new T.Vector3(),pts=new Map();
   for(let j=0;j<q.count;j++){
    point.fromBufferAttribute(q,j).applyMatrix4(m.matrixWorld);
    const xyz=point.toArray().map(v=>Math.round(v*1e6)/1e6);pts.set(xyz.join(),xyz);
   }
   objects.push({name:m.name,v:[...pts.values()]});
  });
  result.push({s,objects});
 }
 fs.writeFileSync(path.join(out,i+".json"),JSON.stringify(result));
}
