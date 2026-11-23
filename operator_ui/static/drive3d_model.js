// Interactive practice model. World coordinates are metres, +x forward, +y left, +z up.
(() => {
  "use strict";
  const clamp = (x, lo, hi) => Math.max(lo, Math.min(hi, x));
  const approach = (x, target, limit) => x + clamp(target - x, -limit, limit);
  const obstacles = [
    {x: 3, y: -.72, length: .38, width: 1.74, height: .65, gate: "A"},
    {x: 7, y: .72, length: .38, width: 1.74, height: .65, gate: "B"}
  ];
  const goals = [
    {x: 3, y: .87, label: "Pass gate A on the left"},
    {x: 7, y: -.87, label: "Pass gate B on the right"},
    {x: 10, y: 0, label: "Return to the center line"},
    {x: 11, y: 0, label: "Brake inside the loading bay"}
  ];
  const laneHalf = 2.10;
  const terrain = x => .07 * (clamp(x - .55, 0, 2) - clamp(x - 7.35, 0, 2));
  function hit(x, y, heading) {
    const c = Math.cos(heading), s = Math.sin(heading);
    // The footprint covers the deck, cargo and tines. SAT uses all four separating axes.
    const halfL = .52, halfW = .255, cx = x + .13 * c, cy = y + .13 * s;
    const dx = halfL * Math.abs(c) + halfW * Math.abs(s);
    const dy = halfL * Math.abs(s) + halfW * Math.abs(c);
    if (Math.abs(cy) + dy >= laneHalf || cx - dx <= -1.35 || cx + dx >= 12.45) return "Lane boundary";
    for (const b of obstacles) {
      const px = cx - b.x, py = cy - b.y, ex = b.length / 2, ey = b.width / 2;
      if (Math.abs(px) >= dx + ex || Math.abs(py) >= dy + ey) continue;
      if (Math.abs(px*c + py*s) >= halfL + ex*Math.abs(c) + ey*Math.abs(s)) continue;
      if (Math.abs(-px*s + py*c) >= halfW + ex*Math.abs(s) + ey*Math.abs(c)) continue;
      return "Gate " + b.gate;
    }
    return "";
  }
  class Run {
    constructor() { this.reset(); }
    clone() { return Object.assign(new Run(), structuredClone(this)); }
    reset() {
      Object.assign(this, {x: 0, y: 0, yaw: 0, speed: 0, steer: 0, distance: 0,
        wheel: 0, stroke: 0, pitch: 0, bodyZ: .30, roll: 0, elapsed: 0, started: false,
        checkpoint: 0, contacts: 0, contact: "", contactFlash: 0, lastContact: "", dockHold: 0, delivered: false,
        maxY: 0, minY: 0, trail: [[0,0]], sensors: [0,0], throttle: false});
    }
    step(dt, keys, assist = null) {
      if (this.delivered) return;
      this.contactFlash = Math.max(0, this.contactFlash - dt);
      const up = keys.has("forward"), reverse = keys.has("reverse"), brake = keys.has("brake");
      const manualSteer = Number(keys.has("left")) - Number(keys.has("right"));
      const intent = manualSteer || clamp(assist?.steering || 0,-1,1);
      this.steer = approach(this.steer, intent * .61, dt * 1.9);
      if (up || reverse || brake && Math.abs(this.speed) > .01) this.started = true;
      if (this.started) this.elapsed += dt;
      this.throttle = up;
      const slope = Math.atan2(this.sensors[0]-this.sensors[1],.68);
      const cap = Number.isFinite(assist?.speedCap) ? clamp(assist.speedCap,0,1.65) : 1.65;
      if (brake || up && reverse) this.speed = approach(this.speed, 0, 2.2*dt);
      else if (this.speed>cap) this.speed = approach(this.speed,cap,2.2*dt);
      else if (up) this.speed = Math.min(cap,this.speed+(this.speed < -.02 ? 1.8 : .97 - .85*Math.sin(slope) - .19*Math.max(0,this.speed))*dt);
      else if (reverse) this.speed -= (this.speed > .02 ? 1.65 : .71)*dt;
      else this.speed = approach(this.speed, 0, dt * (.28 + Math.max(0,.7*Math.sin(slope))*Math.sign(this.speed)));
      this.speed = clamp(this.speed, -.65, 1.65);
      const d = this.speed * dt, turn = d * Math.tan(this.steer)/.68;
      const x = this.x + d*Math.cos(this.yaw + turn/2), y = this.y + d*Math.sin(this.yaw + turn/2);
      const obstacle = hit(x, y, this.yaw + turn);
      if (obstacle && Math.abs(d) > 1e-9) {
        if (obstacle !== this.contact) { this.contacts++; this.contactFlash = 1.3; this.lastContact = obstacle; }
        this.contact = obstacle;
        this.speed = 0;
      } else if (Math.abs(d) > 1e-9) {
        this.contact = "";
        this.x = x; this.y = y; this.yaw += turn; this.distance += Math.abs(d); this.wheel += d/.08;
        this.maxY = Math.max(this.maxY,y); this.minY = Math.min(this.minY,y);
        const prev = this.trail[this.trail.length-1];
        if (Math.hypot(x-prev[0],y-prev[1])>.07) {
          this.trail.push([x,y]); if (this.trail.length>650) this.trail.shift();
        }
      }
      const front = terrain(this.x+.34*Math.cos(this.yaw)), rear = terrain(this.x-.34*Math.cos(this.yaw));
      this.sensors = [front,rear];
      this.stroke = approach(this.stroke,clamp((rear-front)/2,-.035,.035),dt*.03);
      this.pitch = Math.atan2(front-rear+2*this.stroke,.68);
      this.bodyZ = (front+rear)*.5+.30;
      if (this.checkpoint===0 && this.x>=3 && this.x<=3.30 && this.y>=.60) this.checkpoint++;
      if (this.checkpoint===1 && this.x>=7 && this.x<=7.30 && this.y<=-.60) this.checkpoint++;
      if (this.checkpoint===2 && this.x>=10 && this.x<=10.30 && Math.abs(this.y)<=.25) this.checkpoint++;
      if (this.checkpoint===3) {
        const aligned = Math.abs(this.x-11)<.25 && Math.abs(this.y)<.33 && Math.cos(this.yaw)>Math.cos(Math.PI/9);
        this.dockHold = aligned && Math.abs(this.speed)<.075 ? this.dockHold+dt : 0;
        if (this.dockHold>=.35) { this.delivered=true; this.speed=0; this.checkpoint=4; }
      }
    }
  }
  window.LoadWisePractice = {Run, goals, terrain, obstacles, laneHalf, clamp, hit};
})();
