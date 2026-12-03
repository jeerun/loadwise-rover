// Keep normal RAF scheduling in both documents. Feed only the fleet integrator fixed timestamps so
// the real order admission, pick delays, turns and cameras can be compared at the same simulation time.
export function testClock() {
  if(!location.pathname.endsWith("/Fleet-Orders.html"))return;
  const request=window.requestAnimationFrame.bind(window);
  const clock=window.opticsClock={stamp:1000,target:1000,real:false,matched:0};
  let previousReal;
  window.requestAnimationFrame=function(fn){
    if(fn.name!=="animate"||!Function.prototype.toString.call(fn).includes("model.update(dt)"))return request(fn);
    return request(now=>{
      clock.matched++;
      if(clock.real&&previousReal!=null)clock.stamp+=Math.max(0,now-previousReal);
      else if(!clock.real)clock.stamp=Math.min(clock.stamp+100,clock.target);
      previousReal=now;fn(clock.stamp);
    });
  };
}
