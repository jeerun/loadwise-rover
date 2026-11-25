/* Printed stock faces on the surveyed carton bodies. All positions use factory metres. */
function applyFleetCartonFinish(T, items, world, fixtures) {
  if (!world || !items.length || !items[0].mesh) return;
  const group = new T.Group();
  group.name = "Shipping F / printed stock";
  world.add(group);
  const tileWidth = 512, tileHeight = 256;
  const canvas = document.createElement("canvas");
  canvas.width = 2048;
  canvas.height = 2048;
  const ink = canvas.getContext("2d");

  // Reuse the same paper stock under each print. The grain is fixed across frames.
  const paper = document.createElement("canvas");
  paper.width = tileWidth;
  paper.height = tileHeight;
  const pulp = paper.getContext("2d");
  const fibers = pulp.createImageData(tileWidth, tileHeight);
  let seed = 64071;
  for (let n = 0; n < fibers.data.length; n += 4) {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    const grain = (seed >>> 27) * 0.46 - 7;
    fibers.data[n] = 178 + grain;
    fibers.data[n + 1] = 147 + grain;
    fibers.data[n + 2] = 108 + grain;
    fibers.data[n + 3] = 255;
  }
  pulp.putImageData(fibers, 0, 0);
  pulp.fillStyle = "rgba(88,58,39,.09)";
  for (let x = 2; x < tileWidth; x += 5) pulp.fillRect(x, 0, 1, tileHeight);

  const print = {positions: [], coords: []}, wrapping = {positions: [], coords: []};
  const sides = {positions: [], coords: []};
  function face(batch, corners, u0, v0, u1, v1) {
    const uv = [[u0,v0],[u1,v0],[u1,v1],[u0,v1]];
    for (const vertex of [0,1,2,0,2,3]) {
      batch.positions.push(...corners[vertex]);
      batch.coords.push(...uv[vertex]);
    }
  }
  function arrows(c, x, y) {
    c.save();
    c.translate(x,y);
    c.fillStyle = "#453c31";
    for (const a of [0,15]) {
      c.beginPath();
      c.moveTo(a,8); c.lineTo(a+6,0); c.lineTo(a+12,8); c.closePath(); c.fill();
      c.fillRect(a+4.5,7,3,18);
    }
    c.fillRect(-1,28,29,2);
    c.restore();
  }

  for (const [i, item] of items.entries()) {
    const col = i % 4, row = Math.floor(i / 4);
    ink.save();
    ink.translate(col * tileWidth, row * tileHeight);
    ink.drawImage(paper, 0, 0);
    ink.fillStyle = ["rgba(89,61,36,.13)", "rgba(247,222,183,.12)", "rgba(113,78,45,.04)",
      "rgba(234,197,148,.11)", "rgba(75,62,44,.08)"][(item.bay+item.level+i)%5];
    ink.fillRect(0,0,tileWidth,tileHeight);
    const fold = ink.createLinearGradient(0,0,0,tileHeight);
    fold.addColorStop(0,"rgba(252,228,192,.33)");
    fold.addColorStop(.025,"rgba(221,193,153,.04)");
    fold.addColorStop(.88,"rgba(98,75,51,0)");
    fold.addColorStop(1,"rgba(68,54,40,.24)");
    ink.fillStyle = fold;
    ink.fillRect(0,0,tileWidth,tileHeight);
    ink.strokeStyle = "rgba(91,67,46,.36)";
    ink.lineWidth = 1;
    ink.beginPath();
    ink.moveTo(2,tileHeight); ink.lineTo(7,tileHeight-13); ink.lineTo(4,tileHeight-27);
    ink.moveTo(tileWidth-2,0); ink.lineTo(tileWidth-5,18); ink.lineTo(tileWidth-3,28); ink.stroke();
    // A location ticket identifies the address visible in the map.
    ink.fillStyle = "#c9ac85";
    ink.fillRect(238,0,36,35);
    ink.fillStyle = "#776147";
    ink.fillRect(255,0,1,35);
    ink.fillStyle = "#897255";
    ink.fillRect(0,241,tileWidth,2);
    ink.save();
    ink.translate(350,125);
    ink.rotate((item.bay%3-1)*.008);
    ink.translate(-350,-125);
    ink.fillStyle = "rgba(83,70,48,.36)";
    ink.fillRect(237,63,240,134);
    ink.fillStyle = "#ede8d8";
    ink.fillRect(236,61,240,134);
    ink.fillStyle = "#30352e";
    ink.font = "bold 16px Arial";
    ink.fillText("SHIPPING  /  F",248,85);
    ink.fillRect(248,93,215,2);
    ink.font = "bold 28px Arial";
    ink.fillText(item.id,248,127);
    ink.font = "14px Arial";
    ink.fillText("TIER  " + item.level + "     BAY  " + item.bay,248,154);
    ink.fillStyle = "#bd733d";
    ink.fillRect(248,165,28,6);
    ink.fillStyle = "#39453f";
    ink.font = "11px Arial";
    ink.fillText("LOADWISE   /   MATERIAL HANDLING",282,172);
    ink.restore();
    arrows(ink,28,163);
    ink.restore();

    const [x,y,z] = item.center_xyz_m, [w,d,h] = item.size_m;
    const x0 = x-w/2, x1=x+w/2, y0=y-d/2, y1=y+d/2, z0=z-h/2, z1=z+h/2;
    const front = y0-.002;
    const u0=(col*tileWidth+1)/canvas.width, u1=((col+1)*tileWidth-1)/canvas.width;
    const v0=1-((row+1)*tileHeight-1)/canvas.height, v1=1-(row*tileHeight+1)/canvas.height;
    face(print,[[x0,front,z0],[x1,front,z0],[x1,front,z1],[x0,front,z1]],u0,v0,u1,v1);
    face(wrapping,[[x0,y0,z1+.002],[x1,y0,z1+.002],[x1,y1,z1+.002],[x0,y1,z1+.002]],0,0,1,1);
    face(sides,[[x1+.001,y0,z0],[x1+.001,y1,z0],[x1+.001,y1,z1],[x1+.001,y0,z1]],0,0,1,1);
    face(sides,[[x0-.001,y1,z0],[x0-.001,y0,z0],[x0-.001,y0,z1],[x0-.001,y1,z1]],0,0,1,1);
  }

  // A folded lid and pressure-sensitive tape have a different sheen from the fibreboard.
  const lid = document.createElement("canvas");
  lid.width = 512; lid.height = 512;
  const top = lid.getContext("2d");
  top.drawImage(paper,0,0,512,512);
  top.fillStyle = "#b99b73";
  top.fillRect(229,0,54,512);
  top.fillStyle = "#806749";
  top.fillRect(254,0,2,512);
  top.fillStyle = "#c4a77d";
  top.fillRect(231,0,2,512);
  top.strokeStyle = "rgba(97,75,50,.38)";
  top.lineWidth = 1.6;
  top.strokeRect(5,5,502,502);
  top.strokeStyle = "rgba(108,83,57,.32)";
  for (const edge of [0,512]) {
    top.beginPath(); top.moveTo(edge,4); top.lineTo(255,78);
    top.moveTo(edge,508); top.lineTo(255,433); top.stroke();
  }
  const sidePaper = document.createElement("canvas");
  sidePaper.width=512; sidePaper.height=256;
  const side=sidePaper.getContext("2d");
  side.drawImage(paper,0,0);
  side.fillStyle="rgba(78,58,38,.19)";
  side.fillRect(8,0,2,256);side.fillRect(0,246,512,2);
  arrows(side,447,145);
  function mesh(batch, sheet, name, roughness) {
    const texture = new T.CanvasTexture(sheet);
    texture.colorSpace = T.SRGBColorSpace;
    texture.anisotropy = 8;
    const geometry = new T.BufferGeometry();
    geometry.setAttribute("position",new T.Float32BufferAttribute(batch.positions,3));
    geometry.setAttribute("uv",new T.Float32BufferAttribute(batch.coords,2));
    geometry.computeVertexNormals();
    const material = new T.MeshStandardMaterial({map:texture,roughness,metalness:0,
      polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-1});
    const surface = new T.Mesh(geometry,material);
    surface.name = name;
    // Pointer selection resolves the original body instance under this thin printed face.
    surface.raycast = () => {};
    surface.receiveShadow = true;
    group.add(surface);
  }
  mesh(print,canvas,"Stock tickets and directional handling marks",.88);
  mesh(wrapping,lid,"Sealed carton lids",.71);
  mesh(sides,sidePaper,"Folded carton sidewalls",.91);
  if (fixtures) {
    const strips={positions:[],coords:[]},beamAtlas=document.createElement("canvas");
    beamAtlas.width=2048;beamAtlas.height=512;
    const painter=beamAtlas.getContext("2d");
    for (const [row,rackId] of [...new Set(items.map(i=>i.rack_id))].entries()) {
      const fixture=fixtures.find(f=>f.id===rackId);
      const [rx,ry]=fixture.center_xy_m,[rw,rd]=fixture.size_m;
      for (const level of [1,2,3]) {
        const slots=items.filter(i=>i.rack_id===rackId&&i.level===level);
        const sheetY=(row*3+level-1)*80;
        const relief=painter.createLinearGradient(0,sheetY,0,sheetY+78);
        for(const [stop,tone] of [[0,"#e48d49"],[.09,"#db8040"],[.20,"#b65d2e"],[.76,"#aa5429"],[.88,"#874324"],[1,"#bc662d"]]) relief.addColorStop(stop,tone);
        painter.fillStyle=relief;painter.fillRect(0,sheetY,2048,80);
        for(const slot of slots){
          const offset=(slot.center_xyz_m[0]-rx+rw/2)/rw*2048;
          painter.fillStyle="#e5dfcc";painter.fillRect(offset-69,sheetY+17,138,46);
          painter.fillStyle="#32413c";painter.fillRect(offset-67,sheetY+18,15,44);
          painter.font="bold 28px Arial";
          painter.fillText(slot.rack+" / "+level+"."+slot.bay,offset-47,sheetY+49);
        }
        for(const x of [19,2029]) for(const dy of [19,58]){
          painter.fillStyle="#844621";painter.beginPath();painter.arc(x,sheetY+dy,7,0,2*Math.PI);painter.fill();
          painter.fillStyle="#b4aba0";painter.beginPath();painter.arc(x,sheetY+dy-1,4,0,2*Math.PI);painter.fill();
        }
        const middle=slots[0].bottom_m-.101, y=ry-rd/2+.008;
        face(strips,[[rx-rw/2,y,middle-.062],[rx+rw/2,y,middle-.062],
          [rx+rw/2,y,middle+.062],[rx-rw/2,y,middle+.062]],.001,1-(sheetY+78)/512,.999,1-(sheetY+1)/512);
      }
    }
    mesh(strips,beamAtlas,"Shelf beam flanges and bay address strips",.55);
  }
  group.userData.cartons = items.length;
  return group;
}
