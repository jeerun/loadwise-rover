// X is forward. Only the moving fork link changes the unloaded first
// moment with fork stroke. The rear ballast is already part of frame[].
function reachEquilibrium(model,stock,stroke,loaded,ballast,force){
  const {frame,fork,pallet,palletZ,reach,front,rear,gravity,stackBase,pocket}=model;
  const [weight,bx,,bz]=model.ballast;
  const net=stock.net_mass_kg, height=stock.cargo_size_m?.[2];
  if(![net,height,stroke,force].every(Number.isFinite)||net<=0||height<=0||
     stroke<0||stroke>model.limit||force<0||force>model.brake||
     typeof loaded!=="boolean"||typeof ballast!=="boolean"||
     Math.abs(net+pallet-stock.gross_mass_kg)>1e-8||!Number.isFinite(stock.gross_mass_kg))
    throw Error("A declared carton, fork position and bounded brake force are required.");
  const removed=ballast?0:weight;
  const load=loaded?net+pallet:0;
  const mass=frame[0]-removed+load;
  const bottom=stroke-pocket;
  const cargoZ=bottom+stackBase+height/2;
  const x=(frame[0]*frame[1]+load*reach-removed*bx)/mass;
  const z=(frame[0]*frame[3]+fork[0]*stroke-removed*bz+
    (loaded?pallet*(bottom+palletZ)+net*cargoZ:0))/mass;
  // Equilibrium of weight and a horizontal resultant at floor level.
  // Once the rear reaction would need to be negative the assumed
  // four-wheel equilibrium no longer exists. Do not animate a fall.
  const pressure=x+force*z/(mass*gravity);
  const gap=front-pressure;
  const moment=mass*gravity*gap;
  return {mass,stroke,load,x,z,bottom,cargoZ,ballast,force,pressure,gap,moment,
    supported:pressure>rear && pressure<front,staticGap:front-x};
}

// Preserve signed values in the source. Avoid a minus sign on a rounded zero.
function gapText(value,places=3){
  const text=value.toFixed(places);
  return (Number(text)===0?(0).toFixed(places):text)+" mm";
}

// The loaded reverse stroke is level and straight. Starting in reverse
// shifts support toward the front. Stopping in reverse shifts it aft.
// Use its actual trapezoid settings, not the separate forward-stop slider.
function screenWithdrawal(model,source,speed,acceleration){
  const {plan,source:slot,forkOffset}=source;
  if(plan.model_id!==model.model||plan.truck_mass_kg!==model.frame[0]||
     plan.counterweight_mass_kg!==model.ballast[0]||plan.pallet_mass_kg!==model.pallet||
     plan.travel_mast_m!==model.travel||plan.lifting_relative_to_board_m!==model.lift||
     plan.gravity_mps2!==model.gravity||!Number.isFinite(forkOffset)||Math.abs(forkOffset-model.reach)>1e-7||
     !(speed>0&&speed<=plan.speed_cap_mps&&Number.isFinite(acceleration)&&acceleration>0))
    return null;
  const stroke=slot.height_m+model.lift;
  const q=reachEquilibrium(model,slot,stroke,true,true,0);
  const shift=acceleration*q.z/model.gravity, demand=q.mass*acceleration;
  const front=q.staticGap-shift, rear=q.x-model.rear-shift;
  if(!(demand<=plan.drive_force_limit_n&&demand<=plan.brake_force_limit_n&&front>0&&rear>0))return null;
  return {model:model.model,scope:"Level straight withdrawal, rigid estimate",speed_cap_mps:speed,
    acceleration_mps2:acceleration,drive_estimate_n:demand,loaded_kg:q.mass,cg_height_m:q.z,
    front_margin_at_start_m:front,rear_margin_at_stop_m:rear};
}
