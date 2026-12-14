# One carton, two robots

![The reach truck approaches, picks and hands off in Shipping F. The pallet carrier completes the trip to West.](shots.jpg)

The [live map](https://loadwiserover.com/?relay=F-N2-L3-B5) runs the order in the browser. This companion shows the same job with higher-fidelity lighting and close-ups for review away from the GPU workstation. The reach truck stays in Shipping F. PT1 carries the loaded stack 51.157 m, including alignment and reversing, to West receiving. The carton remains F-N2-L3-B5 throughout.

The private folder opens at **Open-Delivery.html**. Start the delivery, compare **On PT1** with **Forks clear**, then choose **Release PT1** at the hold. The plot switches from fork stroke to signed carrier speed. Pin the route for the whole trip or follow each station. The 4K selector uses the same time as 1080p. The controls move the local replay only. In the standalone MP4 the assumed operator release takes no additional time. Use the map to select different stock or hold both vehicles for as long as you like.

| Event | Active simulation time | First image index at or after the event |
| --- | ---: | ---: |
| Pick 12 kg carton plus 4 kg pallet | 65.40 s | 492 |
| Lower for travel | 97.93 s | 735 |
| Set down on PT1’s 20 kg base pallet | 148.14 s | 1112 |
| Clear the fork pockets | 156.06 s | 1171 |
| F-RT clear of the transfer area, release pending | 175.67 s | 1318 |
| Stack on the receiving pad | 275.59 s | 2068 |
| PT1 clear | 280.70 s | 2106 |

The [order record](../local/delivery.json) is authoritative. The chapter labels use the event time. Each frame displays its actual sampled time. For example, seating was at 148.1397 s. The first image after seating is at 148.20 s. The release check is sampled exactly. The chart, map and labels pause together.

### Is the mast too tall?

![Static elevations for the pickup, travel and load transfer](load-path.svg)

In **Check balance** the fixed guides stay 3.14 m long. At the high and low settings the truck has the same 16 kg at the same horizontal offset. Lowering brings its combined center of gravity down by 521.4 mm. The horizontal projection stays 222.235 mm behind the front axle. Turning off **48 kg ballast** removes that mass from the estimate only. The loaded projection moves 61.856 mm past the front axle. This would require support outside the assumed wheel positions.

**Over PT1** shows frame 1111, the last one before the simulated transfer. The small pallet is 1.066 mm above the larger deck. **On PT1** shows frame 1112. The fork tops are 0.728 mm below the pocket roof. The box and its 4 kg pallet now count against PT1, which also carries the 20 kg base. The truck's mass falls from 100 to 84 kg and its static margin increases to 368.375 mm. The tines are still inside the pockets. PT1 needs clearance and a separate operator release.

[The calculation](../../../../operator_ui/reach_support.py) places the centers from the archived F-RT SDF through the browser link transforms. With the load aboard there are 11 truck links and two load bodies. The camera stores the carton frame, so the pallet origin is recovered at the runner feet using its SDF cross-section. The margin is the front-axle coordinate minus the mass-weighted mean of the longitudinal positions. The vertical figure is the mass-weighted mean of the heights. The drawing uses one scale and freezes each pose on a level floor. The offload rule assigns support at one instant. The calculation omits inertia from movement, impact, flex and any period of shared support. [The brake runs](../paired/) provide independent wheel measurements in motion.

### How accurately must the pallets line up?

At the hold, **Check fit** uses a plan view and an 8× corner enlargement. The [footprint check](../../../../operator_ui/pallet_fit.py) projects four corners of the top board and each runner onto PT1's 1,200 × 800 mm deck. The rack pallet is 790 mm along the short axis, leaving 5 mm at each end when centered. Its outer runners span 685 mm across, slightly wider than its 680 mm board.

The centered case is checked at all 995 seated frames. The sketch also allows a separate placement exercise. An 8 mm shift gives 3 mm of overhang. A 1° turn about the center puts a runner corner about 0.92 mm beyond an end. Neither the drawing nor its settings move any object in the recording or release PT1. The test is a rectangle containment check. No slip, restraint or impact is inferred.

[Inspect the rotated pallet](fit.jpg) · [Phone layout](fit-phone.jpg) · [Side elevation](support-raised.jpg) · [Ballast removed from calculation](support-excluded.jpg) · [Weight transferred](support-seated.jpg) · [Narrow screen](support-seated-phone.jpg)

## Following the printed address

During the long drive to West the same carton turns away from the camera and reappears. A first capture lost label detail during texture streaming. We repeated the affected camera views with resident textures and the same poses. The [print check](print.json) projects the address panel into 412 visible images. It compares grayscale structure against the reference and checks local contrast. In the first capture 366 samples fell below 0.60 correlation or 15 grayscale levels of standard deviation. All 412 selected images pass, with minima of 0.77755 and 23.088. This measures image fidelity. It cannot identify a carton by OCR or prove a transfer.

## What was checked

* [Delivery track](delivery.json.gz) has 2,107 discrete times over 70.23 s of video, with a nominal 4× playback rate. The first and last samples and the exact hold are bounded by the order clock. Software checks the surveyed route, load support, owner, rigid transforms and all seven affine carrier groups. The handoff shares 780 successive views with [Could it tip?](../film/), with no retiming.
* [Chromium](desktop.json) and [WebKit](phone.json) visits compare the served geometry and timing to the same track, including a 10 s attempted advance without a release. The [wall-clock run](../running.json) uses the ordinary 1× browser clock instead. Phone-width visits use desktop emulation.
* The renderer moves 190 PT1 instances from their original fixed placement into the correct moving frames. Its clock remains at zero. PT1 wheel spin is absent in the app and is not added. The fork carrier and pallet move according to the saved anchors. A static-geometry check probes the line of sight to selected points. It cannot guarantee visibility of every surface.
* The [light check](../../../../scripts/check_delivery_lighting.py) compares full-image mean RGB with 123 preview frames and 18 high-sample stills at matching poses. Between cuts it measures the smaller jump on either side of an isolated brightness peak or dip. The limits are 6 code values out of 255 for a preview difference or a sudden flash and 3 for a still difference. This screen catches lighting resets. Fine texture shimmer still needs visual inspection.
* The support changes in this order are kinematic rules. The model does not measure impact, sliding or wheel lift during this handoff. For actual QNX replies and Gazebo measurements use [the separate brake comparison](../../../../docs/DEMO.md#compare-two-stops-together). These recordings do not establish a safe operating envelope for hardware.
* [Script](script.json), [English voice](voice.json), [timing](edit.json) and [captions](captions.srt) accompany the cut. The voice is synthesized offline. Music and handling sounds were created in the edit.

## Reproduce

For an offline audit from the repository root run `python -m scripts.check_delivery_review` and `python -m unittest scripts.test_reach_delivery scripts.test_check_delivery_review scripts.test_reach_support scripts.test_pallet_fit`. With the private delivery add `--media PATH_TO_FOLDER` to the audit. Browsers and the GPU are not required for those receipt checks.

Use the [short's build environment and instructions](../film/README.md#reproduce-the-short) through the checked 780-image handoff and set the same `$work`, `$edit`, `LW_KIT`, `ISAAC_SIM_DIR`, `CHROME_PATH`, `LW_FF` and `LW_VOICE` values. Use an empty work area. From the root, in PowerShell, first check the new poses against the frozen ticket.

```powershell
$delivery = "results/web-sweep/reach-balance/delivery"
$job = "$work/journey2/delivery.json.gz"
node isaac_bridge/export_reach_delivery.cjs "$work/preview" "$work/reach01" "$work/journey2"
python -m isaac_bridge.check_reach_delivery "$work/preview" "$work/reach01" $job sight
python -m scripts.check_delivery_review --inputs-only
python -m scripts.draw_reach_support
$paired = "results/web-sweep/reach-balance/channels/release/production.json"
node operator_ui/check_reach_delivery.mjs https://loadwiserover.com/ "$work/desktop.json" chromium 1440x900 $paired
node operator_ui/check_reach_delivery.mjs https://loadwiserover.com/ "$work/phone.json" webkit 390x844 $paired
```

The original [desktop](desktop.json) and [mobile viewport](phone.json) visits use the earlier host build. For a public retest the fifth argument points at the [load comparison release](../channels/release/production.json). `check_reach_delivery.mjs` requires the served manifest to match the supplied receipt. A future change requires checking and recording that release before re-running this test. Never reuse a receipt from a different version.

Use the licensed Isaac environment for optical rendering. Give the 4K render product a separate light setup before the first real shot. During the switch from 1152 to 3840, the first two cameras lost their local lighting. Repeating both on a warm 4K product restored the fill. We rejected the initial gallery. The commands below pre-roll the last lighting bank and both leading angles. Only `hero2_` and `film_` enter the deliverable. Each output folder must be new.

```powershell
python -m isaac_bridge.delivery_cameras $job proof "$work/probes.json" --label trial_
& "$env:ISAAC_SIM_DIR/python.bat" "$PWD/isaac_bridge/capture_reach_delivery.py" "$work/preview" "$work/reach01" $job "$work/west-probes" "$work/probes.json"
python -m isaac_bridge.check_reach_delivery "$work/preview" "$work/reach01" $job proof --stage "$work/west-probes" --label trial_
python -m isaac_bridge.delivery_cameras $job film "$work/warm.json" --label warm_ --frames 2106
python -m isaac_bridge.delivery_cameras $job film "$work/lighting.json" --label verify_ --frames 0 36 166 319 1318 1414 1610 1636 1798 2106
python -m isaac_bridge.delivery_cameras $job gallery "$work/gallery.json" --label hero2_
python -m isaac_bridge.delivery_cameras $job film "$work/trip.json" --label film_
python -c "from pathlib import Path; import sys,json; w=Path(sys.argv[1]); (w/'west.json').write_text(json.dumps(sum((json.loads((w/p).read_bytes()) for p in ('warm.json','lighting.json','gallery.json','trip.json')),[])))" $work
& "$env:ISAAC_SIM_DIR/python.bat" "$PWD/isaac_bridge/capture_reach_delivery.py" "$work/preview" "$work/reach01" $job "$work/west1" "$work/west.json"
python -m isaac_bridge.check_reach_delivery "$work/preview" "$work/reach01" $job gallery --stage "$work/west1" --label hero2_ --report "$work/paints.json"
& "$env:ISAAC_SIM_DIR/python.bat" "$PWD/isaac_bridge/capture_reach_print.py" "$work/preview" "$work/reach01" $job "$work/west1" "$work/west-print"
python -m isaac_bridge.check_reach_delivery "$work/preview" "$work/reach01" $job film --stage "$work/west-print" --label film_ --middle "$work/studio5" --report "$work/delivery-proof.json"
python -m scripts.check_delivery_label --measure "$work/reach01/factory.json.gz" "$work/west1" "$work/west-print" --film "$work/delivery-proof.json" --write "$work/print-check.json"
```

For the original source frames, rebuild the exposure check with `python -m scripts.check_delivery_lighting --captures "$work/west-print" "$work/studio5" --probe "$work/west-probes" --write "$work/lighting-check.json"`. If the three delivery passes share one directory, omit `--probe`. Each JPEG must match its saved hash. Use `python -m scripts.check_delivery_lighting` to recompute the peaks directly from the [stored values](light.json).

Assemble only from the verified plates. The encoder checks the source order, every presentation timestamp, full movie decoding, thumbnail luminance against the corresponding source, 19 subtitles and eight chapter starts. It writes two independent H.264 MP4s, each encoded directly from the originals.

```powershell
python "$edit/speak.py" $env:LW_VOICE "$delivery/script.json" "$work/westSpeech2" --terms "$delivery/terms.txt"
python "$edit/sound.py" $work relayAudio1 westSpeech2
python "$edit/audio_master.py" $work relayAudio1 westMix1 delivery
python "$delivery/finish.py" "$work/delivery-proof.json" "$work/studio5" "$work/west-print" "$work/westMix1" "$work/movies" --handoff "$work/film-proof.json"
python -m operator_ui.export_delivery_review "$work/movies/Open-Delivery.html"
python -m operator_ui.export_delivery_review "$work/movies/Open-Delivery.html" --check
```

Keep **Open-Lift-Review.html** and **LoadWise-Wheel-Loads.html** from the [team instructions](../../../../docs/TEAM_ONBOARDING.md#compare-the-six-measured-stops) in the same directory for the evidence links. With the original delivery, use `node operator_ui/check_delivery_review.mjs PATH_TO_HTML NEW_OUTPUT_DIR 1440x900 complete` or `390x844 portable`. A new render can produce different hashes. Use `layout` to check a fresh cut before registering it separately. Preserve the original receipts and checksums. The per-frame images, model caches and full movies stay outside the hosted site and Git history.
