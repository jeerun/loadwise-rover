// node operator_ui/check_mixed_traffic_model.mjs [--json]
// Independent host checks for the browser crossing study; no guest or physics engine.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import "./static/mixed_traffic_model.js";

const {config: c, sample, summary, durationS, modes} = globalThis.LoadWiseMixedTraffic;
const root = new URL("../", import.meta.url);
const bytes = path => readFileSync(new URL(path, root));
const json = path => JSON.parse(bytes(path));
const sha = path => createHash("sha256").update(bytes(path)).digest("hex");
const near = (a, b, tolerance = 1e-8) => assert.ok(Math.abs(a-b) <= tolerance, a + " != " + b);
const site = json("sim/factory_square.json");
const audit = json("results/endurance-v2/square-layout/survey.json");
const sdfPath = "results/endurance-v2/square-layout/layout.sdf";
assert.equal(audit.site_sha256, sha("sim/factory_square.json"));
assert.equal(audit.world_sha256, sha(sdfPath));
const nodes = Object.fromEntries(site.nodes.map(node => [node.id, node.xy_m]));
assert.deepEqual([c.crossingX, c.laneY], nodes.hi_d);
assert.deepEqual([c.crossingX, c.robot.startY], nodes.lo_d);
assert.deepEqual([c.crossingX, c.robot.endY], nodes.pack);
assert.deepEqual(site.edges.filter(edge => ["court_d", "packing_dock"].includes(edge.id))
  .map(edge => [edge.a,edge.b]), [["lo_d","hi_d"],["hi_d","pack"]]);

// Check the whole swept volumes against actual registered fixed collision boxes.
// The truck drives a straight +X and the carrier a straight +Y, so the sweep
// union between endpoints is itself a box. This check has no timestep gaps.
const bounds = (x, y, z, l, w, h) => [[x-l/2,x+l/2],[y-w/2,y+w/2],[z-h/2,z+h/2]];
const fixed = [];
for (const [,name,contents] of bytes(sdfPath).toString().matchAll(/<collision name="([^"]+)">([\s\S]*?)<\/collision>/g)) {
  if (name === "slab") continue;
  const numbers = tag => contents.match(new RegExp("<"+tag+">([^<]+)</"+tag+">"))[1].trim().split(/\s+/).map(Number);
  const [x,y,z,roll,pitch,yaw] = numbers("pose");
  assert.equal(Math.abs(roll)+Math.abs(pitch)+Math.abs(yaw),0);
  fixed.push({name, box: bounds(x,y,z,...numbers("size"))});
}
assert.ok(fixed.some(b => b.name === "east_transfer") && fixed.some(b => b.name === "van_f"));
const overhead = json("sim/square_rail.json");
for (const x of overhead.gantries.x_m) for (const y of overhead.gantries.column_y_m) {
  // Include the larger base shoe, conservatively extruded to crossmember height.
  const top = overhead.gantries.crossmember_top_m;
  fixed.push({name:"rail-support",box:bounds(x,y,top/2,...overhead.gantries.shoe_xy_m,top)});
}
assert.ok(Math.min(overhead.car.bottom_m, overhead.track.beam_bottom_m) > Math.max(c.truck.heightM,c.robot.heightM));
function bodyBox(b) {
  const ca = Math.abs(Math.cos(b.yaw)), sa = Math.abs(Math.sin(b.yaw));
  return bounds(b.x,b.y,b.heightM/2,b.lengthM*ca+b.widthM*sa,b.widthM*ca+b.lengthM*sa,b.heightM);
}
function separation(a, b) {
  const distances = a.map(([lo,hi],i) => Math.max(b[i][0]-hi,lo-b[i][1]));
  return Math.max(...distances) > 0 ? Math.hypot(...distances.map(n => Math.max(n,0))) : Math.max(...distances);
}
const fixedGap = {};
for (const body of ["truck","robot"]) {
  const lo = bodyBox(sample(0)[body]), hi = bodyBox(sample(durationS)[body]);
  const swept = lo.map(([a,b],i) => [Math.min(a,hi[i][0]),Math.max(b,hi[i][1])]);
  const closest = fixed.map(({name,box}) => ({obstacle:name,gapM:separation(swept,box)})).sort((a,b) => a.gapM-b.gapM)[0];
  assert.ok(closest.gapM > .2, body + " swept envelope reached " + closest.obstacle);
  fixedGap[body] = closest;
}

const dt = .002;
const measurements = {};
let minimumWithYield = Infinity, minimumIgnoringYield = Infinity;
for (const mode of modes) {
  let previous = sample(0,mode), observedStop = null, firstArrival = null;
  let maxAcceleration = 0, maxBraking = 0, minimumGap = Infinity;
  for (let k=1; k<=Math.round(durationS/dt); k++) {
    const s = sample(k*dt,mode);
    near(s.robot.x,c.crossingX);
    near(s.robot.yaw,Math.PI/2);
    near((s.robot.y-previous.robot.y)/dt, .5*(s.robot.speedMps+previous.robot.speedMps), .0002);
    assert.ok(s.robot.y >= previous.robot.y-1e-12);
    assert.ok(s.robot.speedMps >= 0 && s.robot.speedMps <= c.robot.cruiseMps+1e-10);
    const acceleration = (s.robot.speedMps - previous.robot.speedMps)/dt;
    maxAcceleration = Math.max(maxAcceleration,acceleration);
    maxBraking = Math.max(maxBraking,-acceleration);
    if (s.truck) {
      const t = s.truck, p = previous.truck;
      near(t.y,c.laneY);
      near(t.yaw,0);
      near((t.x-p.x)/dt,(t.speedMps+p.speedMps)/2,.0003);
      assert.ok(t.speedMps >= 0 && t.speedMps <= c.truck.cruiseMps);
      assert.ok(Math.abs(t.speedMps-p.speedMps)/dt <= c.truck.brakeMps2 + 1e-8);
      const gap = separation(bodyBox(t).slice(0,2),bodyBox(s.robot).slice(0,2));
      near(s.clearanceM,gap);
      minimumGap = Math.min(minimumGap,gap);
    } else assert.equal(s.clearanceM,null);
    near(s.gapToBarM, c.stopBarY - bodyBox(s.robot)[1][1]);
    if (!s.mayEnter) assert.ok(s.gapToBarM >= c.stopMarginM-1e-10);
    if (mode === "blind") assert.ok(s.signal === "unknown" && !s.mayEnter);
    if (s.phase === "holding") {
      assert.equal(s.robot.speedMps,0);
      near(s.gapToBarM,c.stopMarginM);
      if (observedStop === null) observedStop = s.timeS;
    }
    if (s.phase === "arrived") {
      assert.equal(s.robot.speedMps,0);
      near(s.robot.y,nodes.pack[1]);
      if (firstArrival === null) firstArrival = s.timeS;
    }
    if (mode === "crossing") {
      const noYield = sample(s.timeS,"clear").robot;
      const ungated = separation(bodyBox(s.truck).slice(0,2),bodyBox(noYield).slice(0,2));
      minimumIgnoringYield = Math.min(minimumIgnoringYield,ungated);
      minimumWithYield = Math.min(minimumWithYield,s.clearanceM);
    }
    previous = s;
  }
  assert.ok(maxAcceleration <= c.robot.accelMps2+1e-8 && maxBraking <= c.robot.brakeMps2+1e-8);
  assert.ok(minimumGap >= c.clearanceM);
  const expected = summary(mode);
  if (expected.stopAtS === null) assert.equal(observedStop,null);
  else near(observedStop,expected.stopAtS,dt);
  if (expected.arrivalS === null) assert.equal(firstArrival,null);
  else near(firstArrival,expected.arrivalS,dt);
  measurements[mode] = {observedStop,firstArrival,minimumGapM:Number.isFinite(minimumGap) ? minimumGap : null,
    maxAccelerationMps2:maxAcceleration,maxBrakingMps2:maxBraking};
}
assert.ok(minimumIgnoringYield < 0, "The empty-lane trajectory must physically intersect the passing truck");
assert.ok(minimumWithYield >= c.clearanceM && summary("crossing").arrivalS > summary("clear").arrivalS);
const {detectedAtS,brakeAtS,stopAtS,tailClearAtS,releaseAtS} = summary("crossing");
near(bodyBox(sample(detectedAtS).truck)[0][1], c.detectionX);
assert.ok(detectedAtS < brakeAtS && brakeAtS < stopAtS && stopAtS < tailClearAtS);
near(bodyBox(sample(tailClearAtS).truck)[0][0], bodyBox(sample(tailClearAtS).robot)[0][1] + c.clearanceM);
near(releaseAtS-tailClearAtS,c.confirmS);
assert.equal(sample(tailClearAtS-1e-6).signal,"occupied");
assert.equal(sample(releaseAtS-1e-6).signal,"confirming");
assert.equal(sample(releaseAtS-1e-6).robot.speedMps,0);
assert.equal(sample(releaseAtS+1e-6).mayEnter,true);
assert.ok(sample(releaseAtS+1e-6).robot.speedMps > 0);
// After seeking backward both the blind stop and forward time trace are reproducible.
const hold = sample(5,"blind");
sample(15,"clear");
assert.deepEqual(hold,sample(5,"blind"));
assert.deepEqual(sample(-1),sample(0));
assert.deepEqual(sample(durationS+5),sample(durationS));
for (const invalid of [Infinity,NaN,"4",null]) assert.throws(() => sample(invalid),RangeError);
assert.throws(() => sample(4,"unrecognised"),RangeError);
const output = {model:c.version, durationS, stepS:dt, surveySha256:audit.world_sha256,
  modelSha256:sha("operator_ui/static/mixed_traffic_model.js"), fixedGap, measurements,
  truckClearanceWithYieldM:minimumWithYield, hypotheticalClearanceIgnoringYieldM:minimumIgnoringYield,
  scenarios:Object.fromEntries(modes.map(mode => [mode,summary(mode)]))};
if (process.argv.includes("--json")) console.log(JSON.stringify(output,null,2));
else console.log("PASS "+c.version+" | 3 modes at "+dt+" s | moving gap "+
  minimumWithYield.toFixed(3)+" m | carrier holds "+(releaseAtS-stopAtS).toFixed(3)+" s | crossing / clear arrival "+
  summary("crossing").arrivalS.toFixed(3)+" / "+summary("clear").arrivalS.toFixed(3)+" s | blind remains stopped");
