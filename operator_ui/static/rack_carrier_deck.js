    // The rack renderer follows the original labelled carton and its own
    // pallet through the entire relay. Draw only PT1's freight base here.
    if(item.direct){
      if (!g){g=makeGoods();goods.set(id,g);}
      g.body.visible=g.band.visible=false;
      g.group.visible=Boolean(item.board_xyz_m);
      if (g.group.visible) {
        g.group.position.set(...item.board_xyz_m);
        g.group.rotation.z=item.yaw_rad;
        g.pallet.visible=true;g.pallet.position.z=0;
      }
      return;
    }
