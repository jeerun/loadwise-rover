  // Direct receiving also needs the active bay and turning aisle. Keep
  // commissioning and ordinary freight reservations unchanged.
  function covered(pad) {
    if (!pad) return cover;
    const [x,y,u,v]=pad;
    if (!pad.every(Number.isFinite) || u<=x || v<=y) throw Error("Invalid relay workcell.");
    return [...cover,box([(x+u)/2,(y+v)/2,0],u-x,v-y)];
  }
  let mode="",reserved=cover;
