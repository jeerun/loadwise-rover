    const relay=document.createElement("button");
    relay.id="deliveryRelay";relay.type="button";relay.textContent="Rack to carrier";
    relay.title="Send a box from a shelf to West using F-RT and PT1";
    relay.setAttribute("aria-haspopup","dialog");
    relay.onclick=async()=>{
      relay.disabled=true;relay.textContent="Opening…";
      try{await plant.openRelay();}finally{relay.disabled=false;relay.textContent="Rack to carrier";}
    };
    const layout=document.createElement("style");
    layout.textContent=`
      .deliveryEdition #dispatchStarts #deliveryRelay{color:#ffce98;background:#392b22;border-color:#906a45}
      .deliveryEdition #dispatchStarts:has(#deliveryRelay){max-width:100%}
      @media(min-width:1080px){
        .deliveryEdition[data-fleet=true] .fleetMast{grid-template-columns:minmax(0,1fr)}
        .deliveryEdition[data-fleet=true] #fleetLaunch{width:auto;max-width:100%;column-gap:7px}
        .deliveryEdition[data-fleet=true] #fleetLaunch>button{padding-inline:6px}
      }
      @media(max-width:1150px){
        .deliveryEdition #dispatchStarts:has(#deliveryRelay){display:grid;grid-template-columns:repeat(3,minmax(0,1fr));width:100%}
        .deliveryEdition #dispatchStarts:has(#deliveryRelay)>button{font-size:13px;min-height:44px;line-height:1.16;padding-inline:4px;white-space:normal}
      }`;
    document.head.append(layout);
    // The enhanced map installs its shortcuts in a mutation observer.
    // Join the same row after it has attached the two order previews.
    $("tourStart").before(relay);
    queueMicrotask(()=>$("dispatchStarts")?.append(relay));
