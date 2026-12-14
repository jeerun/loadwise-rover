# Did the wheel lift?

[All four tire loads](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare&detail=tires) · [Compare at the wheel](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare) · [Compare at the forks](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare&metric=pallet) · [Check the QNX hold](https://loadwiserover.com/?relay=F-N2-L3-B5&view=qnx)

![Two trucks in the braking maneuver and synchronized close-ups of their rear left tires](desktop/peak.jpg)

At **5.78 s**, 280 ms after the brake request, the raised truck's left rear wheel had 2.306 mm of clearance. The lowered truck had less than 0.001 mm at the same instant. Both stopped upright. Use **2× detail** to magnify the gap and **Collision shape** to turn the projected radius on or off.

The two views follow the [raised](../../../endurance-v2/shipping-loaded-turn/direct-high/) and [lowered](../../../endurance-v2/shipping-loaded-turn/direct-low/) recordings of the same 12 kg carton on a 4 kg pallet. The host requested a left turn, then a stop. The physics step was 1 ms. Recorded poses are 20 ms apart. Neither trial met the declared 100 ms sustained-lift condition. The comparison covers 5.34–6.24 s. The separate native trial started with a request to lower the forks.

## A stationary check before the turn

![Truck side elevation and gravity moments at 1.40 seconds](moments.svg)

The counterweight and the two rails share one 60 kg mast link. Splitting out the 48 kg block first requires checking the mass and local center of the combined link against all three pieces. Counting the block twice would exaggerate the restoring moment.

At 1.40 s in [direct-high](../../../endurance-v2/shipping-loaded-turn/direct-high/), the block contributed **+249.48 N·m** about the front axle. The rest of the truck added **+53.97 N·m**. The carton and pallet contributed **−86.36 N·m**. Dividing the net moment by the 0.680 m projected wheelbase gives **319.249 N** on the rear pair. The rear tires recorded **319.252 N** together at that instant.

The [calibration data](moments.json) span the original [plan's](../../../endurance-v2/shipping-loaded-turn/plan.json) stationary window of 0.80–1.40 s inclusive. Across the 31 samples in this run, the prediction averaged 319.2490 N and the recorded rear sum averaged 319.2584 N. All 279 sample times across nine records had four exact-time vertical readings. The largest absolute difference between the gravitational moment and the moment of the rear readings was 0.04482 N·m. These figures describe the records, with no new test threshold.

For each pose the [calculation](../../../../scripts/check_reach_moment.py) projects the centers of 13 inertial bodies onto the pad. Multiply each mass by gravity and its signed distance behind the line through the front wheel centers. Check the sum against each rear tire's vertical force times its own perpendicular distance, using the floor projections of the spherical contacts. Only the prediction of *total rear force* uses the mean of those two lever arms. This check assumes static equilibrium. Steering, braking and load movement require the recorded motion below.

### Why are there two figures for the center of mass?

The [balance view](https://loadwiserover.com/?relay=F-N2-L3-B5&view=balance) uses the nominal rack center, 885 mm forward of the truck origin. The combined center projects 222.235 mm behind the front axle there. On the turn pad at sample 70 the payload sits about 890.4 mm forward. That places the combined center 221.370 mm behind the axle. The second calculation uses the archived link poses including their inertial offsets.

## Three moving interfaces

![One time marker across left rear clearance, pallet position and carton position](shift.svg)

Each row compares both trucks at **sample 289**. See [the retained readings](cargo.json) for all nine runs.

| At 5.78 s | Raised | Low |
| --- | ---: | ---: |
| Hub height less the 80 mm radius | 2.306 mm | 0.000102 mm |
| Lowest rendered tread vertex above the pad | 2.334 mm | 0.006571 mm |
| Pallet shift in the fork frame | 0.474 mm | 4.059 mm |
| Carton shift in the pallet frame | 0.029 mm | 0.055 mm |
| Body roll | 0.172° | <0.001° |
| Load projection behind the line through the tine ends | 71.369 mm | 69.876 mm |

Both runs have a contact message at that instant at each tine and between carton and pallet. Neither has a retained left rear wheel force value at the same sample. An em dash preserves a missing reading. Contact age uses the oldest of the three most recent support messages within 70 ms. Earlier packets cannot establish continuous contact.

In **All four wheels**, select [Right rear peak](desktop/swing.jpg) and then [Left rear peak](desktop/footprint.jpg). At 5.62 s both right tires on the raised truck were about 1.67 mm above the pad. Just 160 ms later three gaps were positive. The left front, left rear and right rear measured 1.314, 2.306 and 0.986 mm respectively. The only retained tire force at that sample was 944.1 N at the right front. In the [0.5 ms check](../stop/cases.json) these gaps were 1.118, 2.103 and 0.985 mm with 944.3 N at the right front. These snapshots neither time a continuous loss of support nor establish a rollover.

The plan view shows a 680 mm wheelbase and 440 mm track. Each dot's **area** is proportional to the tire's vertical reaction. Only an exact-time solver packet can produce a value. A dashed ring marks a missing packet. A measured zero keeps a solid ring. The two plots use a single scale. The browser test checks all eight positions, signed gaps, areas and force readings at every displayed sample.

- In the lowered run, **pallet** displacement peaked at 4.540 mm at 5.56 s. In the raised run it peaked at 0.646 mm at 5.84 s. Each value is relative to the support at 1.50 s and measures horizontal displacement in its rotating frame.
- The largest raised **carton** shift, 0.120 mm at 11.88 s, was later than either the camera or the [web chart](../channels/). The table below the offline camera uses 1.50–33.00 s and lists each observation's own time.
- The 0.5 ms host repeats recorded peak left rear clearance of 2.103 mm raised and 0.019 mm low. The raised pallet displacement peak changed to 1.208 mm. Small transient values depend on the numerical step. These are individual simulated runs.

For each of 14,184 observations the [checker](../../../../scripts/check_reach_cargo.py) projects both outside corners of each tine end vertically onto the pallet underside, checks that the projected edge is within the deck and clear of the runners, then compares the combined load center with the end line. The smallest distance was 69.752 mm behind the tips, in the native run that started raised. This level-pad geometry cannot predict restraint under impact. The [straight rack withdrawals](../forces/), [brake trials](../stop/) and [browser handoff](../delivery/) have different clocks and separate scopes.

## Did the truck settle?

![The raised truck's wheel gaps diminish and the four rows of force records fill in](desktop/rest.jpg)

The wheel camera ends at 6.24 s. Open **Did the truck settle?** below the camera to choose any of the nine runs. The orange trace shows the greatest signed gap across all four wheels for six seconds from that run's brake request. A colored cell means that the contact log contained the vertical tire force at that exact pose time. An empty cell cannot distinguish a lifted tire from a missing reading. In particular, **the first complete stretch of readings is not a touchdown measurement**.

| Trial | Brake request | First pose with all four readings at every subsequent sample through 33 s |
| --- | ---: | ---: |
| Host, raised, 1 ms | 5.50 s | 9.16 s |
| Host, low, 1 ms | 5.50 s | 6.04 s |
| Host, raised, 0.5 ms | 5.50 s | 11.04 s |
| Host, low, 0.5 ms | 5.50 s | 5.78 s |
| Native QNX, start raised and lower before travel | 17.72 s | 18.26 s |

Across the [nine histories](rest.json), the [check](../../../../scripts/check_reach_rest.py) visited 11,773 poses from each brake request through the end of its recording. It used the original one-second stop window and strictly less than 25 mm/s criterion. The largest horizontal base speed over the 50 final intervals per run was 0.05034 mm/s or less. All four forces were present and positive at each of the 459 final-window observations. The sum at 33.00 s in the 1 ms raised comparison was 980.665 N, the static weight of the simulated truck and load to three decimal places.

The final pose alone cannot establish what happened in the corner. The base up vector stayed above horizontal throughout the nine recorded stops. Each run also passed the original full-trajectory overturn check. The 0.5 ms repeat with raised forks had complete readings from 10.92 s, 120 ms earlier than the first 0.5 ms run. Neither this timing nor the transient gaps provide a rating for a warehouse truck.

## What the camera shows

The offline viewer uses a matched perspective camera and a level orthographic camera. Isaac Sim renders the [recorded transforms](motion.json.gz) with its physics timeline paused. The full-truck stage has 88 meshes. A separate stage for the close-up contains just the 12 meshes of the same left rear wheel, the level pad, the ruler and studio scenery. This keeps the right tire from obscuring the backlit gap. The camera tracks the axle horizontally with its optical axis 32 mm above the pad. It keeps a 128 × 80 mm field across 1,536 × 960 pixels. Eight 2 mm stripes spaced at 10 mm check scale and elevation in each close-up. The detail setting shows the same crop on both sides.

The [image check](../../../../scripts/check_reach_tire.py) counts the continuous backlit rows immediately above the pad, across the middle 236 pixels. It reads the image before comparing with the projected tread vertices. Each edge has a one-pixel allowance for rasterization at 12 pixels/mm. The web exporter repeats the check after WebP compression. It allows a one-row change. This detects a wrong wheel, obscured gap or incorrect pose at peak lift. It cannot resolve a hundredth of a millimetre.

At 5.78 s the raised and low frames had **29 and 1** backlit rows. Their projected tread positions predict 28.01 and 0.08 pixels. Treat the single row as below the optical resolution. The [source record](exposures.json) lists all 92 readings. The same test checks every one of the 736 scale marks. Each encoded view was then checked in both browsers.

The dashed circle projects the spherical collision geometry. The solid line marks the pad. The measured gap comes from Gazebo hub height. The optical tire is faceted and rotates. Its lowest point is recomputed from [2,656 distinct tread vertices](vertices.bin.gz) for every pose. With the forks lowered, tread shape alone can introduce a larger difference than the entire measured peak. Never infer submillimetre lift from picture pixels.

[Desktop detail](desktop/detail.jpg) · [Touch layout](phone/full.jpg) · [Lossless source hashes](exposures.json) · [Packed WebP hashes](browser.json) · [Chromium](desktop/check.json) · [WebKit](phone/check.json). Both browser runs use desktop engines.

## Reproduce

For recorded checks use Python 3.11 or newer, NumPy for the ruler test and an unmodified checkout. These read archives without running a guest.

```powershell
python -m scripts.check_reach_cargo
python -m scripts.check_reach_rest
python -m scripts.draw_reach_cargo
python -m scripts.check_reach_tire
python -m scripts.check_tire_review
python -m unittest scripts.test_check_reach_cargo scripts.test_check_reach_rest scripts.test_check_reach_tire scripts.test_check_tire_review
```

With the private file, use `python -m scripts.check_tire_review --html PATH_TO_OPEN_TIRE_CAMERA_HTML`. It rebuilds the data and viewer, checks each encoded frame and matches the complete file against both visits. All four images must be ready before the display changes. The browser check deliberately holds back image decoding on restart and presses Pause. The old sample must remain visible after decoding finishes.

To rebuild the optical inputs first reproduce the [handoff export](../film/#reproduce-the-short) through `reach01/factory.json.gz`. Use its pinned source and materials, then return to this checkout. Set `$work` to a fresh writable output folder and `$scene` to the original registered export. Use the original Kit installation for rendering and a host environment with Pillow and NumPy for image checks.

```powershell
python -m isaac_bridge.reach_tire $scene "$work/take"
python -m scripts.check_reach_tire --scene $scene --motion-only
$env:LW_KIT = (Get-Content "$env:ISAAC_SIM_DIR/VERSION").Trim()
$track = "results/web-sweep/reach-balance/tire/motion.json.gz"
& "$env:ISAAC_SIM_DIR/python.bat" "$PWD/isaac_bridge/capture_reach_tire.py" $scene $track "$work/take/film.json" "$work/render"
python -m scripts.check_reach_tire --scene $scene --captures "$work/render" --write "$work/new-exposures.json"
```

A fresh render can differ by GPU, Kit and encoding libraries. Keep the new ledger separate. With the **original** lossless captures and corresponding encoders, build and check the offline page as follows. Use the team Playwright setup with Chromium, WebKit and `CHROME_PATH` for desktop Chrome.

```powershell
$page = "$work/Open-Tire-Camera.html"
python -m operator_ui.export_tire_review $page --captures "$work/render"
python -m operator_ui.export_tire_review $page --check
node operator_ui/check_tire_review.mjs $page "$work/desktop" 1440x900 chromium full
node operator_ui/check_tire_review.mjs $page "$work/phone" 390x844 webkit full
```

### Four wheels on a phone

`LoadWise-Four-Wheels.mp4` is a silent 16 s portrait companion. Each of the 46 observed poses appears for six frames at 30 fps, with longer labeled holds at five moments. The camera clock stops at 6.24 s. The last caption refers to the outcome at 33 s. Force dot area is proportional to the retained value. A dashed ring marks an absent packet.

For a new local copy use the original PNG captures, Node with `@napi-rs/canvas`, the registered Barlow font plus Segoe UI and Consolas, and a local FFmpeg build with libx264 and ffprobe. Run from the Git root. The decoder compares every picture with its source plate, including the four camera regions. Keep each new edit in a fresh location.

```powershell
$env:LW_FF = (Get-Command ffmpeg).Source
node results/web-sweep/reach-balance/tire/wheel.cjs "$work/render" "$work/wheels"
python -m scripts.check_four_wheels --plates "$work/wheels"
python -m scripts.check_four_wheels --video "$work/wheels/LoadWise-Four-Wheels.mp4"
```

The last command compares the MP4 with the registered cut. A different font rasterizer or encoder can change the bytes. Without the MP4, run `python -m scripts.check_four_wheels` for the [edit decisions](edit.json) and [decoding record](decoded.json).
