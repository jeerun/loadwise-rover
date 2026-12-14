// A schematic only. Neither screen distances nor user node positions feed the solver.
const SVG="http://www.w3.org/2000/svg";
function vector(parent,name,attrs={},text){
  const n=document.createElementNS(SVG,name);
  for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);
  if(text!=null)n.textContent=text;
  parent.append(n);
  return n;
}
function shape(parent,points,fill,stroke="none"){
  return vector(parent,"polygon",{points:points.map(q=>q.join(",")).join(" "),fill,stroke});
}
function segment(parent,start,end,cls) {
  return vector(parent,"line",{x1:start[0],y1:start[1],x2:end[0],y2:end[1],class:cls});
}
function mapPoint(x,y){return [54+(x-22.8)*18+(y-12.45)*1.48,18+(27.1-y)*11.45];}
function factoryDrawing(parent){
  // Flattened architectural view with a little parallax on racks and machines.
  function slab(x,y,width,depth,z,fill,front="#152c3b",side="#193546",stroke="#406071") {
    const base=[[x,y],[x+width,y],[x+width,y+depth],[x,y+depth]].map(xy=>mapPoint(...xy));
    const top=base.map(([a,b])=>[a,b-z]);
    if(z){
      shape(parent,[base[0],base[1],top[1],top[0]],front);
      shape(parent,[base[1],base[2],top[2],top[1]],side);
    }
    shape(parent,top,fill,stroke);
  }
  slab(22.8,-4.1,36,32.6,5,"#102331","#07141e","#233d4c");
  for(const {bounds_xy_m:q} of site.banks) {
    const [l,r,b,t]=q,low=Math.max(-3.85,b),high=Math.min(28.2,t);
    slab(l,low,r-l,high-low,1,"url(#tiles)","#17303d","#142c3a","#476273");
  }
  function rack(x,y,count,levels=2) {
    const width=count*1.33;
    for (let k=0;k<levels;k++){
      const h=3+k*6;
      slab(x,y,width,.84,h,"#304856","#193141");
      for(let i=0;i<count;i++){
        const u=x+1.33*i;
        slab(u+.09,y+.06,1.14,.67,h+4,"#536a75","#344956","#435c6b","#263e50");
      }
      const a=mapPoint(x,y),b=mapPoint(x+width,y);
      segment(parent,[a[0],a[1]-h+1],[b[0],b[1]-h+1],"beam");
    }
    for(let i=0;i<=count;i+=2){
      const [px,py]=mapPoint(x+1.33*i,y);
      segment(parent,[px,py],[px,py-levels*6-3],"post");
    }
  }
  for(const y of [25.7,19.6]){rack(29.6,y,4);rack(37.3,y,4);}
  for(const y of [5.1,7.7]){rack(25.4,y,6);rack(34.7,y,4);rack(44,y,6);}
  for(const x of [46,49.2,52.4]){
    slab(x,19.4,1.77,1.28,8,"#486575","#304754");
    slab(x+.36,19.64,.69,.48,11,"#7c97a0","#455f6b");
    slab(x,25.5,1.89,1.1,5,"#38566a");
  }
  for(const [x,y] of [[27,-2.85],[31.8,-2.85],[49.6,-2.85],[26.2,18.7]]) {
    slab(x,y,3.3,.68,4,"#435e6b");
    for(let i=0;i<12;i++){
      const [a,b]=mapPoint(x+.17+i*.27,y);
      segment(parent,[a,b-4],[a+1,b-11],"roller");
    }
  }
  for(const x of [31.7,46.8,53.8])slab(x-1.7,12.1,3.4,.32,2,"#395664");
  for(const [x,y,w] of [[24.6,15.56,1.9],[29,15.56,6.25],[38,15.56,2],[43,15.56,5],[51,15.56,4.8],
    [24.6,9.35,14.9],[42.6,9.35,12]])slab(x,y,w,.14,5,"#7992a0","#425865");
  for(const [x,y,h] of [[42.6,-3.8,3.9],[42.6,2.95,6.4],[43.8,15.55,5.7],[43.8,24,4.1]])slab(x,y,.17,h,7,"#68838e");
  for(const [x,y] of [[42.6,-.03],[42.6,2.95]]){
    const [cx,cy]=mapPoint(x,y);vector(parent,"circle",{cx,cy,r:2.8,fill:"#ffbf79"});
  }
}
function schematic(layout,small){
  // Layer each connected component by hop from its first row. Stable order lets
  // the operator compare closures without the drawing moving under the cursor.
  const nodeKeys=Object.keys(layout.points),neighbors=new Map(nodeKeys.map(k=>[k,[]]));
  for(const e of layout.links){neighbors.get(e.a).push(e.b);neighbors.get(e.b).push(e.a);}
  const levels=[],seen=new Set();
  for(const start of nodeKeys){
    if(seen.has(start))continue;
    let layer=[start];seen.add(start);
    while(layer.length){
      levels.push(layer);
      const next=[];
      for(const x of layer)for(const n of neighbors.get(x))if(!seen.has(n)){next.push(n);seen.add(n);}
      layer=next;
    }
  }
  const cols=levels.length,height=Math.max(small?312:396,88*Math.max(...levels.map(l=>l.length))+76);
  const width=Math.max(small?456:760,cols*165),xy={};
  levels.forEach((layer,i)=>layer.forEach((id,k)=>{
    xy[id]=[91+(width-182)*i/Math.max(1,cols-1),34+(height-68)*(k+0.5)/layer.length];
  }));
  return {width,height,xy};
}
function drawMap(plan,row,focusId) {
  const {layout,blocked}=plan,{j,test,base}=row;
  const small=mapFrame.clientWidth<560;
  mapFrame.dataset.compact=String(small);
  const {width,height,xy}=layout.custom?schematic(layout,small):
    {width:760,height:396,xy:Object.fromEntries(Object.entries(site.points).map(([k,p])=>[k,mapPoint(...p)]))};
  const map=document.getElementById("diagram"),parent=document.getElementById("layers");
  map.setAttribute("viewBox","0 0 "+width+" "+height);
  map.style.minWidth=layout.custom&&width>(small?500:760)?Math.round(width*.77)+"px":"";
  parent.replaceChildren();
  if(!layout.custom)factoryDrawing(parent);
  const line=(e,cls)=>segment(parent,xy[e.a],xy[e.b],cls);
  for(const e of layout.links)line(e,"road-bg");
  for(const e of layout.links)line(e,"road");
  for(const e of base.edges)line(e,"base");
  if(test.ok) {
    const points=test.nodes.map(k=>xy[k].join(",")).join(" ");
    vector(parent,"polyline",{points,class:"route-glow"});
    vector(parent,"polyline",{points,class:"route"});
    vector(parent,"polyline",{points,class:"flow"});
    for(const [i,id]of test.nodes.slice(1).entries()){
      const a=xy[test.nodes[i]],b=xy[id],dx=b[0]-a[0],dy=b[1]-a[1];
      if(Math.hypot(dx,dy)>74){
        const rot=Math.atan2(dy,dx)*180/Math.PI;
        vector(parent,"path",{d:"M-4 -5 3 0 -4 5",class:"arrow",
          transform:"translate("+(a[0]+.6*dx)+","+(a[1]+.6*dy)+") rotate("+rot+")"});
      }
    }
  }
  for(const [id,[cx,cy]] of Object.entries(xy)){
    const active=test.nodes.includes(id);
    vector(parent,"circle",{cx,cy,r:active?3.7:2.35,fill:active?"#abf8e4":"#8ba7b7"});
  }
  for(const e of layout.links){
    const off=blocked.includes(e.id),[ax,ay]=xy[e.a],[bx,by]=xy[e.b];
    if(focusId===e.id)line(e,"selected-link");
    const hit=line(e,"hit");
    hit.dataset.aisle=e.id;
    vector(hit,"title",{},laneName(layout,e)+" · "+gapText(e.width)+" wide · "+(off?"Closed":"Open"));
    if(off) {
      const mark=vector(parent,"g",{transform:"translate("+((ax+bx)/2)+","+((ay+by)/2)+")",
        "data-aisle":e.id,class:"closure"});
      vector(mark,"circle",{r:10.5});
      vector(mark,"path",{d:"M-4 -4 4 4M4 -4 -4 4"});
    }
  }
  for(const [id,station] of Object.entries(layout.stops)){
    const start=id===j.from,end=id===j.to;
    const [cx,cy]=xy[station.node],g=vector(parent,"g",{transform:"translate("+cx+","+cy+")",
      class:"pin "+(start?"from":end?"to":"")});
    const full=label(layout,id);
    vector(g,"title",{},full);
    vector(g,"circle",{r:start||end?11:7});
    vector(g,"circle",{class:"spot",r:start||end?4:2});
    if(!layout.custom&&!start&&!end){
      const anchor=id==="conveyor"?"end":"middle";
      vector(g,"text",{x:id==="conveyor"?-9:0,y:-13,"text-anchor":anchor,class:"letter"},station.department);
      continue;
    }
    const desc=layout.custom?full:station.department+" · "+(start?"From":"To");
    const narrow=Array.from(desc).length>18?Array.from(desc).slice(0,16).join("")+"…":desc;
    const size=Math.max(61,Math.min(156,17+9*narrow.length));
    const dx=!layout.custom&&id==="conveyor"?-16:0;
    const dy=layout.custom?27:["dispatch","shipping","conveyor"].includes(id)?30:-32;
    vector(g,"rect",{x:dx-size/2,y:dy-13,width:size,height:26,rx:6});
    const tag=vector(g,"text",{x:dx,y:dy+.5,"text-anchor":"middle","dominant-baseline":"central"},narrow);
    if(tag.getComputedTextLength()>size-9){tag.setAttribute("textLength",size-9);tag.setAttribute("lengthAdjust","spacingAndGlyphs");}
  }
}
