# Does stopping Forklift 01 block Forklift 02?

[Open both tests](https://loadwiserover.com/?compare=stops) · [One step apart on a narrow screen](bend.jpg) · [Reproduction](../../../docs/TEAM_ONBOARDING.md#compare-stops-at-packing-d)

[![Two browser views with synchronized speed graphs and a plan of Packing D. At the end of the same observation interval, 02 has travelled 0.00 m on the left and 2.72 m on the right.](compare.jpg)](https://loadwiserover.com/?compare=stops)

Each panel starts from a new copy of the order scheduler. Both trucks carry a 30 kg carton and 3 kg pallet. Forklift 01 leaves Packing D for Shipping F. Forklift 02 leaves Storage A to enter Packing D. The only input that changes between panels is the time the operator requests braking on 01. The two sides align at that request.

| Request time | Travel by 02 while 01 is stationary | What 02 did |
| ---: | ---: | --- |
| 6.64 s | 0.00 m | Braked and waited |
| 10.12 s | 0.00 m | Braked and waited |
| 10.16 s | 1.97 m | Braked, then resumed |
| 12.92 s | 1.97 m | Braked, then resumed |
| 12.96 s | 2.72 m | Continued without braking |
| 14.64 s | 2.72 m | Continued without braking |

For each request we sampled every 0.04 s from 0.64 s before the request until 4.12 s afterwards. We measured 02's path by summing the planar displacements between samples from +1.20 s to +4.12 s. At each sample in that interval, 01 was stationary. At 6.64 s and 14.64 s, 01 was moving at 0.93 m/s before braking. It rolled a further 0.5544 m in each case. The graph covers the approach and braking as well as the 2.92 s measurement.

The [browser scheduler](../../../operator_ui/static/fleet_operator_stop.js) checks a braking path and its occupied end against other routes. It reserves braking distance for moving traffic. Two trucks need not touch for one to wait. The first timing at which 02 resumes within this observation window is 10.16 s on this grid. A timing step is a browser simulation input. It is neither an operating recommendation nor a measurement of native latency.

## What changes at the bend?

![Two plots of all 201 browser settings. Forklift 02 waits through 10.12 seconds, restarts from 10.16 through 12.92 seconds and continues without braking from 12.96 seconds. The lower plot shows the distance travelled by 01 after the request.](distances.svg)

Choose **Try 0.04 s apart** for the first change. To test the second change, move the right slider to 12.92 s and press the right arrow once. The other panel stays fixed. Both boundaries are specific to this route, model and observation period.

Run `python results/web-sweep/stop-comparison/plot.py --check` from the repository root to verify the figure against [sweep.json](sweep.json). Omit `--check` to redraw it. The script uses the standard library.

## Public checks

The [route preview release](../route-focus/#public-checks) repeats both browser checks on the newer map. The table below records the original comparison deployment.

The [custom domain](domain.json) matched the [GitHub Pages verification](../../endurance-review/factory-square/online/releases/pages-2026-12-15-stop-comparison/pages-verification.json) at `cb8e564bc665`. Both serve the same 410 manifest entries. These browser checks used [the public map](https://loadwiserover.com/) on Windows. Each includes 120 paired opening samples, comparison and route views, the direct link, the ability to return to a prepared draft and explicit confirmation of two orders. The tests recorded no network writes.

| Windows browser | Two stops | 0.04 s apart | Recorded route messages |
| --- | --- | --- | --- |
| [Chrome 1440 × 900](public-chrome/browser.json) | [Cameras](public-chrome/compare.jpg) | [Bend](public-chrome/bend.jpg) | [QNX](public-chrome/routes.jpg) |
| [Playwright WebKit 390 × 844, emulated touch](public-webkit/browser.json) | [Cameras](public-webkit/compare.jpg) | [Bend](public-webkit/bend.jpg) | [QNX](public-webkit/routes.jpg) |

To repeat, use the [browser prerequisites](../../../docs/TEAM_ONBOARDING.md#compare-stops-at-packing-d) and save into a new build folder.

```sh
node operator_ui/check_stop_comparison.mjs chromium https://loadwiserover.com/ build/public-desktop 1440x900
node operator_ui/check_stop_comparison.mjs webkit https://loadwiserover.com/ build/public-touch 390x844
```

## What the checks cover

* The [201 inputs](sweep.json) span 6.64 s through 14.64 s. Of 24,120 frame pairs, every selected wheel pose, time, distance and final hold was checked by the [host test](../../../operator_ui/check_stop_comparison.mjs). Of the 201 cases, 88 ended in a wait, 70 included braking and a restart, and 43 ran through. This is a deterministic sweep. The counts do not estimate event probabilities.
* The [recorded dispatch](../../endurance-v2/square-dispatch/) is `square-dispatch-4f26b7cb870805aa`. QNX 8.0 admitted routes #99 and #65. The web test compares both requests and replies with the [wire journal](../../endurance-v2/square-dispatch/wire.json.gz). This comparison runs [browser kinematics](../../../operator_ui/static/fleet_stop_model.js), with no new guest or contact experiment.
* [Chrome desktop](chrome-1440.json), [Chrome narrow](chrome-320.json) and [WebKit narrow](webkit-390.json) observed manifest `1d63946e6ab39142da963a3fe1e28293b326acfbaf5bf41acc53da0f882a608e`. All three checked pause, camera clocks, the slider, draft preservation and explicit confirmation. The desktop test also rejected damaged scripts and styles and dropped the comparison WebGL context. It kept the plan, then recovered both cameras on reopening.
* The [desktop tour](tour-1440.json) and [touch tour](tour-320.json) exercised the same controls with an empty shift and a five-order shift. Phone-sized visits used touch emulation on a workstation. The asset hashes identify the loopback stage. Loopback URLs in these files are historical test origins.

**Playback** · On first open with motion enabled, the browser check observed all 120 paired updates, including the approach to the stop. On a cold start, shader preparation can hold the initial pose for about two seconds on the test workstation. Each animation frame advances at most one step. Playback can take longer than 4.76 seconds. The 25 Hz rate describes simulated time. Reduced motion opens at the result.

The [4K captions](LoadWise-Rover-4K.srt) belong to the team's earlier Operator Floor film. That film shows the five vehicles. This new browser view lets the operator repeat just the two forklift jobs without timing a manual stop.
