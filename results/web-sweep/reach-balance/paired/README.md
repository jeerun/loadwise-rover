# One brake request, two fork heights

[Open the paired view](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare) · [Rear tire close-up](rear-tires.jpg) · [Phone layout](portrait.jpg) · [Narrow layout](narrow.jpg)

[![Two independently recorded turns at trial time 5.78 s](two-stops.jpg)](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare)

Both trials use a 12 kg carton on a 4 kg pallet and the same host speed and curvature requests on a level pad. The requested stop starts at 5.50 s. The two bodies, inclinations and speeds evolve separately. The lift setting is the controlled difference. Measurements come from [Gazebo](../../../endurance-v2/shipping-loaded-turn/) with a 1 ms physics step and a 20 ms sample interval.

| Rear left gap | Raised | Lowered |
| --- | ---: | ---: |
| At 5.54 s | −0.001 mm | 0.031 mm |
| At 5.78 s | 2.306 mm | 0.000 mm |
| Time of peak | 5.78 s | 5.54 s |
| Measured speed at 5.78 s | 0.34 m/s | 0.31 m/s |

The tire contour is based on the 80 mm collision radius. The 46 mm vertical field stays the same for both close-ups. Negative gaps include numerical penetration. The 2 mm reference was exceeded in two consecutive raised samples. Both runs ended upright. The separate [native trial](https://loadwiserover.com/?relay=F-N2-L3-B5&view=qnx) starts with a QNX request to lower and keeps its own clock. [Six trials and the finer step](../stop/) · [Straight withdrawals](../forces/)

## Local release checks

[Build and test commands](../../../../docs/TEAM_ONBOARDING.md#verify-reach-truck-balance) · [Motion sources and SHA-256](analysis.json) · [Local stage](manifest-check.json) · [Delivery log](delivery.json)

- Chrome [1440 × 900](1440x900.json) and [1366 × 768](1366x768.json). WebKit touch emulation [390 × 844](390x844.json), [320 × 568](320x568.json) and [844 × 390](844x390.json). No physical phone was used.
- Each visit reads ten single views and eight paired views back from WebGL. It checks the 13 bodies per run, the two half-width viewports, all 276 samples per graph, the wheel enlargement, transitions and factory pause. On loopback the client rejects a damaged input and discards a late response when the viewer changes modes.
- The [desktop](relay-desktop.json) and [touch](relay-touch.json) visits compare all 2,107 browser snapshots against [the delivery track](../delivery/delivery.json.gz). PT1 waits while the job is held. This verifies browser poses and ownership transitions. Contact forces during the transfer remain untested.
- The [earlier release](../production.json) retains its original delivery, signed assets and browser evidence. The paired view changes the on-demand inspection and its loader signatures. No motion file or QNX program was replaced.

## Published comparison

The [primary deployment](release/production.json) and [Pages backup](release/pages.json) match the on-demand comparison. The release manifest is `6357b28601dea2d969cab5cc8fe3014845ccafc9e55b6993e47d578b0cba006a`. The hosted viewer omits local fault injection. The [desktop](release/desktop/lens.json) and [mobile layout](release/phone/lens.json) each cover nine single views and eight paired readings. [Two truck views](release/desktop/paired.jpg) · [Tire magnification](release/desktop/tires.jpg) · [Native hold](release/desktop/hold.jpg) · [Narrow comparison](release/phone/paired.jpg).

The [normal-clock operator visit](release/running.json) observed 40,114 browser animation frames at the 1× setting. Before permission, maximum PT1 travel was 0 m. The loaded turn used 0.455 m of fork stroke. The operator held the carrier again after 10.151 m and resumed it. At delivery the [exported order](release/desktop/receipt.json) named West receiving. The same job was also checked at all 2,107 optical timestamps on [desktop](release/desktop/route.json) and [touch emulation](release/phone/route.json). A second [normal-clock visit on GitHub Pages](release/pages-clock.json) observed 40,763 frames, the same ownership transitions and the same delivery receipt. Animation counts are specific to each visit. The two stored Gazebo records supply the braking observations.

Run `python -m scripts.check_reach_pair_release` and `python -m unittest scripts.test_check_reach_pair_release` offline. The checked receipts keep the earlier deployment accessible without requiring today's site to be identical.
