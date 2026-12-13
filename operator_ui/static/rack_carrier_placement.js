  function placeCargo(id,xyz,changed,yaw=0) {
    const cargo = byCargo.get(id);
    if (!cargo || !xyz || (cargo.yaw===yaw && cargo.last?.every((n,i) => n===xyz[i]))) return;
    cargo.last=xyz.slice();cargo.yaw=yaw;
    const [cx,cy,cz]=cargo.item.center_xyz_m, c=Math.cos(yaw), s=Math.sin(yaw);
    placement.makeRotationZ(yaw).setPosition(...xyz).multiply(around.makeTranslation(-cx,-cy,-cz));
    for (const p of cargo.parts) {
      moved.multiplyMatrices(p.inverse,placement).multiply(p.global);
      p.mesh.setMatrixAt(p.instance,moved);
      p.mesh.instanceMatrix.needsUpdate = true;
      changed.add(p.mesh);
    }
    for (const sheet of prints) {
      const first = cargo.index*sheet.stride*3, end = first+sheet.stride*3;
      for (let k=first;k<end;k+=3) {
        const dx=sheet.original[k]-cx, dy=sheet.original[k+1]-cy;
        sheet.pos.array[k]=xyz[0]+c*dx-s*dy;
        sheet.pos.array[k+1]=xyz[1]+s*dx+c*dy;
        sheet.pos.array[k+2]=sheet.original[k+2]-cz+xyz[2];
      }
      sheet.pos.needsUpdate = true;
    }
    const bottom = xyz[2]-cargo.item.size_m[2]/2-plan.deck_thickness_m-plan.runner_height_m;
    for (const [i,part] of plan.pallet_parts.entries()) {
      const [x,y,z,rx,ry,rz]=part.pose;
      stroke.position.set(xyz[0]+c*x-s*y,xyz[1]+s*x+c*y,bottom+z);
      stroke.rotation.set(rx,ry,rz+yaw,"ZYX"); stroke.scale.fromArray(part.size); stroke.updateMatrix();
      wood.setMatrixAt(cargo.index*plan.pallet_parts.length+i,stroke.matrix);
    }
    wood.instanceMatrix.needsUpdate = true;
  }
