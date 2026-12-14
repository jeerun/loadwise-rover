# What moved on the forks?

[Open Pallet shift](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare&metric=pallet) · [Tire clearance](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare) · [Carton shift](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare&metric=box) · [Body roll](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare&metric=roll)

![The same request and time for two forklifts. At 5.56 seconds the lowered pallet has moved farther on its forks.](pallet.jpg)

The two F-RT trucks carry the same 12 kg carton on a 4 kg pallet. Each view follows an independent Gazebo run with a host controller. Both receive a stop request at 5.50 s. Both finish upright.

Select a measurement above the graph. The cursor keeps its time and playback pauses. **Peak in view** takes both views to the highest value on either curve between 1.50 and 7.00 seconds. Press **Play stop 0.1×** for the approach to that instant. Use the slider or its arrow keys to inspect individual samples.

| Time | Measurement | Raised | Lowered |
| --- | --- | ---: | ---: |
| 5.56 s | [Pallet on forks](pallet.jpg) | 0.333 mm | 4.540 mm |
| 5.78 s | [Rear-left tire clearance](rear-tires.jpg) | 2.306 mm | 0.000 mm |
| 5.82 s | [Absolute body roll](roll.jpg) | 0.218° | 0.000° |
| 6.34 s | [Carton on pallet](carton.jpg) | 0.115 mm | 0.055 mm |

Each row compares one instant. The larger wheel gap and the larger pallet shift occurred on different trucks. Display values are rounded. A negative tire clearance indicates simulated contact penetration. Each shift is the distance from the start of the request in the horizontal plane of the moving support. It measures displacement, not accumulated sliding distance. The chart window excludes later movement. The native [QNX hold and first permission](https://loadwiserover.com/?relay=F-N2-L3-B5&view=qnx) are in a separate run.

## Verify the public comparison

Run `python -m scripts.check_reach_pair_release` for both sets of visits. The
[desktop](release/desktop/lens.json) and [phone layout](release/phone/lens.json)
records include the comparison cursor and values. The [public site](release/running.json)
and [backup](release/pages-clock.json) also ran the complete handoff at normal speed.
The number of browser callbacks depends on the display and timing of that visit.
Use the [fixed samples](release/desktop/route.json) for a frame-by-frame comparison.

## Reproduce

Follow the [inspector checks](../../../../docs/TEAM_ONBOARDING.md#verify-reach-truck-balance). Run `node operator_ui/check_reach_balance.mjs python --check` to compare the [derived results](analysis.json) with this set of browser visits and the [previous set](../paired/). The sources are the [raised](../../../endurance-v2/shipping-loaded-turn/direct-high/) and [lowered](../../../endurance-v2/shipping-loaded-turn/direct-low/) trials. Each uses its own recorded poses and link order.

The browser takes the pallet origin in the fork frame and the carton origin in the pallet frame using the inverse support rotation. The independent browser check projects world differences onto two support axes and reads roll from the trace. It checks all 276 points per curve, cursor positions, peak buttons, the accessible values and exact links on the [staged map](manifest-check.json). The [full delivery on Chromium](relay-desktop.json) and [WebKit](relay-touch.json) follows the same 2,107 poses and operator release as before. This relay is a browser exercise. These inspections do not change the plant or establish a hardware limit.

[Desktop](1440x900.json) · [Laptop](1366x768.json) · [Phone layout](pallet-phone.jpg) · [Small screen](narrow-pallet.jpg) · [Rotated screen](rotated-roll.jpg) · [Tire close-up](narrow.jpg). All sizes used desktop browsers.
