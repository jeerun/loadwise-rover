# Lift balance on the published map

[Look at the high carton](https://loadwiserover.com/?relay=F-N2-L3-B5&view=qnx) · [Compare the rear tires](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare&detail=tires) · [Pages mirror](https://jeerun.github.io/loadwise-rover/?relay=F-N2-L3-B5&view=qnx)

The [domain](domain.json) and [Pages](../../../endurance-review/factory-square/online/releases/pages-2026-12-14-wheel-reactions/pages-verification.json) served the same 403 assets and manifest. These visits describe commit [b0e79acb1d26](https://github.com/jeerun/loadwise-rover/commit/b0e79acb1d260db6cc90ccab4e8f700da4d40227). The first proof is the held truck at 1.50 s. Open **Center of mass** on a small screen. Choose **Side view** and **First grant** to see why the orange diamond drops toward the floor.

| Recorded screen | Desktop at 1440 × 900 | WebKit at 390 × 844 | WebKit at 320 × 480 |
| --- | --- | --- | --- |
| QNX hold and travel grant | [Domain](domain/footprint-desktop.json) / [Pages](pages/footprint-desktop.json) | [Domain](domain/footprint-phone.json) / [Pages](pages/footprint-phone.json) | [Domain](domain/footprint-narrow.json) / [Pages](pages/footprint-narrow.json) |
| Two host braking trials | [Domain](domain/axles-desktop.json) / [Pages](pages/axles-desktop.json) | [Domain](domain/axles-phone.json) / [Pages](pages/axles-phone.json) | [Domain](domain/axles-short.json) / [Pages](pages/axles-short.json) |

The two larger layouts check every native reply from #75 through #961. The short screen checks 18 instants, opens the QNX view from the comparison and verifies the return to the map. Each tire visit checks all 276 instants in both independent stops. The [native](../footprint/) and [host](../axles/) receipts describe separate trials. These are replay checks with desktop browser engines. They supply no additional vehicle, sensor, guest or physical phone measurements.

The 66 screen captures contain 34 distinct JPEGs. Fourteen match existing images in the two reference folders. [Twenty additional images](views/) retain the remaining bytes. The QNX captures all match the local reference for the same viewport. On the tire page, [the domain after braking](views/axles-desktop-swing.jpg) and [Pages at the request](views/axles-desktop-brake.jpg) each had a small pixel difference from the local desktop view. Their displayed wheel data matched.

## Follow this box on the factory map

[Run the order](https://loadwiserover.com/?relay=F-N2-L3-B5) for the same rack address. F-RT
[lifts the carton](desktop/lift.jpg), lowers it for the turn and [seats the loaded pallet on PT1](desktop/handoff.jpg).
The carrier waits for fork clearance and a [separate departure command](phone/release.jpg).
Then [PT1 takes the load to West](desktop/carrier.jpg). The 12 kg carton rides on a 4 kg rack pallet.
PT1 already has its own 20 kg base pallet.

Both normal-speed browser visits checked that the carrier stayed at zero distance during the release hold,
then paused the order in transit and resumed it. The [custom domain](running.json) and [Pages](pages-clock.json)
produced the same [final receipt](desktop/receipt.json). The [touch layout](phone/receipt.json) preserved the event
sequence. This is a kinematic handoff with an operator release. The separate QNX replay above cannot establish
impact forces, load retention or clearance on a physical transfer.

From the repository root, run `python -m unittest -v scripts.test_reach_hosted`. It checks the recorded release and all image hashes offline, rebuilds the display expectations from the source trials and compares the public readings against the local browser runs. The [operator visits](../../../endurance-review/factory-square/online/releases/pages-2026-12-14-wheel-reactions/) cover the rest of the desk.
