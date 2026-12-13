  const createRackCarrierRelay=window.bindRackCarrier(freightRouteMotion);
  const relay=createRackCarrierRelay({rack,equipment,road,activateRack,onMap,
    traffic:()=>window.loadWiseFleetTraffic(), atWest:()=>truckAt==="west",
    available(){
      const s=legacyState();
      if (occupied || phase!=="draft") return "PT1 is working on a rail order. Finish that order first.";
      if (s.loaded || s.active || s.at_berth!=="west") return "Empty the shuttle and return it to West first.";
      return "";
    },
    onReceipt(){
      truckAt="west";inventoryStamp="";notice="";
      selected.clear();seed();paint();
    }
  });
