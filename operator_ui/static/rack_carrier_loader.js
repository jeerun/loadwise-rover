  let direct=null;
  async function openRelay(id) {
    if (!freight) await loadFreight();
    if (!freight || !window.installCarrierDesk) {open("receiving");return;}
    if (!direct) direct=window.installCarrierDesk({relay:freight.relay,rack:window.shippingRackMap.rack,
      onRelease:()=>{lastRailState="";syncRail(rail.state());}});
    if(dialog.open) dialog.close();
    window.shippingRackMap.activate();
    direct.open(id);
  }
  return {open,receiveCase,openRelay,
    stepRelay(dt){if(freight?.relay.busy()){freight.relay.advance(dt);direct?.step();}},
    focusCargo(id){if(!freight)return;if(freight.relay.busy()){direct.open();return;}
      open("receiving");freight.focusCargo(id);},
