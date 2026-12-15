# What happens to the second forklift?

Two trucks carry 33 kg each. Stop Forklift 01 at the shared entrance and Forklift 02 yields. Stop 01 again beyond the turn and 02 keeps moving. Both stops occur in **one browser shift**.

| Position of 01 | Stop → resume request | Observation window | Displacement of 01 | Displacement of 02 |
|---|---:|---:|---:|---:|
| [At the entrance](chromium/yield.jpg) | 6.64 → 10.84 s | 8.00–10.80 s | 0 m | 0 m |
| [Beyond the turn](chromium/clear.jpg) | 20.00 → 24.20 s | 21.36–24.16 s | 0 m | 2.604 m |

Each pair of requests is 4.20 simulation seconds apart, including braking. We sampled the map coordinates 1.36 s after each stop request and again 2.80 s later. The table gives the straight-line distance between those two positions. Both samples show 01 held. In the second window 02 goes from X 44.576 to 47.180 m along Y 13.800 m. The [interactive stop comparison](https://loadwiserover.com/?compare=stops) runs a different experiment with two parallel scenarios and a 2.92 s window.

## Inspect the two orders

1. Save [shift.json](shift.json) locally and [open Shift review](https://loadwiserover.com/submission/Shift-Review.html). Select **Open a saved shift log** and choose that file. The viewer reads it locally.
2. Choose [Forklift 01](webkit/order-1.jpg). Four markers identify the operator's requests on Packing D → Shipping F, admitted by recorded QNX reply **#99**.
3. Choose [Forklift 02](webkit/order-2.jpg). Its Storage A → Packing D route has **#65**. The browser recorded one traffic yield at 6.640 s. The shift was saved at 26 s with both deliveries in progress.

The [original QNX journal](../../endurance-v2/square-dispatch/wire.json.gz) records route decisions under `square-dispatch-4f26b7cb870805aa`. The browser produced the motion, traffic response, operator actions and load handling. The experiment used a fixed simulation clock with ordinary map controls. It did not run the QNX guest or measure a physical stop.

## Check a complete shift

The [five-robot example](https://loadwiserover.com/submission/Shift-Review.html?example=operator-stop) loads the [earlier five-order log](../route-focus/shift.json). It contains one stop on 01, with requests at 14.60 and 18.80 s. The last placement finished at 53.4 s. Scout reached its destination at 61.705 s, the last task in the shift. The operator exported the log later at 77 s.

| Windows browser and CSS viewport | Two stops and one yield | Five-order replay | Results |
|---|---|---|---|
| Chrome, 1440 × 900 | [Events and positions](chromium/review.json) | [Command hashes](chromium/five-orders.json) | [Four placements, 126 kg, one visit](chromium/results.jpg) |
| Playwright WebKit, 390 × 844 with touch | [Events and positions](webkit/review.json) | [Command hashes](webkit/five-orders.json) | [Four placements, 126 kg, one visit](webkit/results.jpg) |

[GitHub Pages](../../endurance-review/factory-square/online/releases/pages-2026-12-15-shift-motion/pages-verification.json) and [loadwiserover.com](domain.json) both served all 410 entries of manifest `c25aa66d1dd72094b2818d038429235e8ff033610e5dd1239a719e8e43faf226` from revision `28b8709137c426d2aeafc08614292be7c198830b`. Both browsers produced byte-identical exports for each experiment. A second pair of visits reproduced the two-truck log, positions and request times. Screenshots of the reopened orders also matched byte for byte. Map pixels varied slightly between visits. The touch test used a desktop browser engine.

Run `node operator_ui/check_saved_requests.mjs --check` offline from the repository root. It verifies the two hosted receipts, saved logs, five QNX request/reply pairs, measured displacements, displayed markers and ten retained screenshots. Each five-order report also lists intermediate screen hashes. Only its final results image is included here.

To repeat, install Playwright with WebKit, set `CHROME_PATH` to Chrome, and use new output folders under the existing build directory. The browser checks use GET requests. Saving and reopening a shift requires no upload.

```sh
node operator_ui/check_saved_requests.mjs chromium https://loadwiserover.com/ build/events-chrome 1440x900
node operator_ui/check_saved_requests.mjs webkit https://loadwiserover.com/ build/events-webkit 390x844
node operator_ui/check_shift_results.mjs chromium https://loadwiserover.com/ build/shift-chrome 1440x900
node operator_ui/check_shift_results.mjs webkit https://loadwiserover.com/ build/shift-webkit 390x844
```

The first pair uses [the fleet clock](../../../operator_ui/fleet_review_clock.mjs) to advance normal browser frames to named instants. The [saved-request check](../../../operator_ui/check_saved_requests.mjs) reads the two vehicle poses at each endpoint. The [five-order check](../../../operator_ui/check_shift_results.mjs) matches the dispatch to the five recorded packets and verifies the visit separately from the four loads.
