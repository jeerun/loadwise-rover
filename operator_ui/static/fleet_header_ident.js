// The normal dispatch opens straight onto the live controls. Its first-visit
// identity lives inside the existing home link; the explicit replay keeps
// the original illustrated entrance.
function presentFleetHeaderIdent() {
  if (new URLSearchParams(location.search).get("intro") === "replay") return false;
  if (self !== top) return true;

  function mount() {
    const brand = document.querySelector("body > header a.brand");
    const mark = brand?.querySelector("b");
    if (!mark) return;
    const word = document.createElement("span");
    while (mark.nextSibling) word.append(mark.nextSibling);
    brand.append(word);
    word.style.display = "inline-block";
    mark.setAttribute("aria-hidden","true");
    mark.style.cssText = "display:inline-flex;width:29px;height:20px;padding:0;vertical-align:-2px;align-items:center;justify-content:center;gap:3px;overflow:hidden;clip-path:polygon(7% 0,100% 0,93% 100%,0 100%)";
    mark.replaceChildren();
    for (let i=0;i<3;i++) {
      const stripe = document.createElement("i");
      stripe.style.cssText = "width:3px;height:11px;background:currentColor;transform:skewX(-25deg)";
      mark.append(stripe);
    }

    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    const key = "loadwise.header-ident.seen";
    try {
      if (sessionStorage.getItem(key)) return;
      sessionStorage.setItem(key,"1");
    } catch { return; }
    if (motion.matches) return;
    function play() {
      if (motion.matches || !brand.checkVisibility()) return;
      const timing = {easing:"cubic-bezier(.2,.8,.25,1)",fill:"backwards"};
      const animations = Array.from(mark.children,(stripe,i)=>stripe.animate(
        [{transform:"translate(6px,-15px) skewX(-25deg)"},{transform:"skewX(-25deg)"}],
        {...timing,duration:870,delay:120+i*180}));
      animations.push(word.animate([{clipPath:"inset(0 100% 0 0)"},{clipPath:"inset(0)"}],
        {...timing,duration:1190,delay:460}));
      // Loading the 3D scene can occupy an entire frame on a cold GPU. Let
      // the logo advance only on rendered frames so a long task cannot skip it.
      for (const animation of animations) animation.pause();
      let elapsed=0, previous=performance.now(), frame;
      const duration = Math.max(...animations.map(a=>a.effect.getComputedTiming().endTime));
      function paint(now) {
        elapsed += Math.min(64,Math.max(0,now-previous));
        previous=now;
        if (elapsed < duration) {
          for (const a of animations) a.currentTime=elapsed;
          frame=requestAnimationFrame(paint);
        } else {
          animations.forEach(a=>a.finish());
          motion.removeEventListener("change",stop);
        }
      }
      function stop() {
        cancelAnimationFrame(frame);
        animations.forEach(a=>a.cancel());
        motion.removeEventListener("change",stop);
      }
      motion.addEventListener("change",stop);
      frame=requestAnimationFrame(paint);
    }
    requestAnimationFrame(()=>requestAnimationFrame(play));
  }
  if (document.body.classList.contains("deliveryEdition")) mount();
  else window.addEventListener("loadwise:desk-ready",mount,{once:true});
  return true;
}
