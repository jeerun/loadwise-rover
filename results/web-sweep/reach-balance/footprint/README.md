# Could the truck tip toward the carton?

[Open the recorded decision](https://loadwiserover.com/?relay=F-N2-L3-B5&view=qnx) · [Look from the side](desktop/side.jpg) · [Phone layout](phone/plan.jpg) · [Try the counterweight calculation](https://loadwiserover.com/?relay=F-N2-L3-B5&view=balance)

![The high carton is ahead of the front axle. The orange line drops from the combined center of mass to a point between the four wheels.](desktop/hold.jpg)

The guides are 3.14 m tall. Their height alone does not determine whether a truck tips. Follow the **orange diamond** for the center of mass of the loaded truck. The small dot below it marks the point directly under it on the pad. The green outline connects the **wheel centers projected onto the floor**. It stays visible even when a wheel unloads. The plan faces toward the forks in every camera view.

Open **Center of mass** on a small screen. Read the wheel loads and how far the point lies inside the front, right, left and rear edges. Choose **First grant** and compare the diamond positions as the carriage lowers. The load is the same 12 kg carton and 4 kg pallet on an 84 kg truck in both frames. The rear counterweight is included in that 84 kg.

| Recorded quantity | [Hold](desktop/hold.jpg) | [First grant](desktop/grant.jpg) |
| --- | ---: | ---: |
| Native QNX reply | #75 · SET_TRAVEL_HEIGHT | #686 · ADMIT |
| Time | 1.50 s | 13.72 s |
| Travel request → target | 0.65 → 0.00 m/s | 0.65 → 0.65 m/s |
| Measured ground speed, rounded | 0.00 m/s | 0.00 m/s |
| Fork stroke | 2.832 m | 0.455 m |
| Combined center above pad | 1.076 m | 0.553 m |
| Behind front axle | 221 mm | 221 mm |
| From truck right / left | 220 / 220 mm | 220 / 220 mm |
| Two rear forces combined | 319.25 N | 318.15 N |

The center dropped about **523 mm** between these two measured poses. The stroke is carriage travel. The center height includes all 13 bodies. The [design estimate](../) uses nominal placement, which explains its slightly different numbers. The approved target changes before the measured speed catches up. The QNX program used the lift height in its decision. The browser reconstructs the center afterward for inspection.

### How much is holding it back?

At #75 gravity produces a restoring moment of **217.09 N·m** about the front axle on the level pad. The 48 kg ballast contributes +249.48 N·m, the rest of the truck +53.97 N·m and the load −86.36 N·m. This accounts for about 319.25 N at the rear axle, 0.68 m back. [Check the stationary calibration](../tire/#a-stationary-check-before-the-turn). The forward moment would win if the ballast contribution were simply omitted at this pose. This is a calculation only.

### Why keep the four readings?

Gravity alone cannot show dynamic load transfer. During the stop at [17.76 s](desktop/missing.jpg), only one wheel had a retained reading. A dashed ring and **—** indicate missing data. At [17.78 s](desktop/zero.jpg) the solver reported three zeroes and a brief 1,598.4 N at the right front. A measured **0.0** is distinct from an absent packet. Do not infer gap, tip angle or load rating from a single wrench. Compare wheel heights, body attitude and [the final second](../tire/#did-the-truck-settle). On this native run the vehicle stopped upright. Two [separate host runs](../axles/) show why the height matters during a turn and stop.

These records cover a centered stack on a level simulation pad. A moving center projection inside the outline cannot guarantee contact or stability on a truck, on uneven ground or with another load.

## Reproduce

The [original native turn](../../../endurance-v2/shipping-loaded-turn/native-high/) is `loaded-turn-a2db6f00b5d64ac9`. Read back link masses and local inertial offsets from its SDF and trial. Transform each center with the same world pose that drives the mesh. Sum mass times position and divide by 100 kg. For each edge, the signed planar cross product divided by edge length gives distance. Use the four vertical wheel readings for exactly the same integer nanosecond timestamp. The drawing never copies values from another tick or from the paired host tests.

The [Chrome](desktop/check.json) and [WebKit](phone/check.json) visits each stepped through all 887 control samples from 1.50 to 19.22 s. They checked 3,520 recorded readings including three zeros and 28 missing positions. A separate matrix calculation checks the center, all three camera angles, the ground line, outline and label order. The digest covers all displayed commands, clock, speeds, stroke, heights, distances and wheel values. Additional visits check [320 × 480](narrow/check.json), [landscape](landscape/check.json) and [a failed optional download followed by retry](retry/check.json). All phone checks use desktop engines.

Run from the repository root with the [staged site](../../../../docs/TEAM_ONBOARDING.md#verify-the-published-balance-views) on port 49344 and Chrome and Playwright configured as for [the paired wheel study](../axles/). The optional 55,371-byte module loads only when opening the native 3D view.

```powershell
python -m scripts.check_reach_floor
python -m unittest scripts.test_check_reach_floor
python -m scripts.check_reach_floor --stage build/judge-online/dist
node operator_ui/check_reach_footprint.mjs chromium http://127.0.0.1:49344/ build/floor/desktop 1440x900 direct
node operator_ui/check_reach_footprint.mjs webkit http://127.0.0.1:49344/ build/floor/phone 390x844 direct
node operator_ui/check_reach_footprint.mjs webkit http://127.0.0.1:49344/ build/floor/narrow 320x480 open
node operator_ui/check_reach_footprint.mjs webkit http://127.0.0.1:49344/ build/floor/landscape 844x390 open
node operator_ui/check_reach_footprint.mjs chromium http://127.0.0.1:49344/ build/floor/retry 1366x768 interrupt
```
