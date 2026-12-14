# Which wheels still carry the load?

[Compare both trucks](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare&detail=tires) · [Open the recorded QNX decision](https://loadwiserover.com/?relay=F-N2-L3-B5&view=qnx) · [Follow the carton](https://loadwiserover.com/?relay=F-N2-L3-B5)

![At the raised truck's largest rear-left gap, its front-right tire has the only retained wheel-force reading.](desktop/peak.jpg)

Select **Play stop** to watch the turn approach its largest rear-left gap at one tenth speed. **Whole trucks** and **Rear tires** switch views at the same cursor time. Each diagram faces forward. A circle's area represents the recorded vertical wheel load in newtons. A dashed outline and a dash in place of the number mean the archive had no reading for that wheel at this exact time. A recorded zero displays as **0.0**.

These are two independent **host-controlled** Gazebo runs with a 12 kg carton on a 4 kg pallet. The brake request was at 5.50 s in both. The separate QNX run starts with a hold for lowering. The host wheel diagrams disappear on that tab. Expand **Center of mass** to see the [native trial’s own four wheel readings](../footprint/).

| 5.78 s | Raised | Lowered |
| --- | ---: | ---: |
| Rear-left gap | 2.306 mm | 0.000 mm |
| Front left | — | 491.4 N |
| Front right | 944.1 N | 239.5 N |
| Rear left | — | — |
| Rear right | — | 249.4 N |

The rear-left reading is absent on **both** trucks here. The gaps come from wheel center heights, the collision radius and the pad elevation. The two measurements answer different questions. A missing reading alone cannot establish that a wheel lifted. A single solver force sample cannot establish a vehicle capacity. [See the stop request](desktop/brake.jpg), [the phone view at 5.62 s](phone/swing.jpg) and [the finer-step comparison](../stop/).

## What was checked

The packet decoder checks paired vertical forces at the wheel and floor. The map uses the value on the compression-positive side of each pair. Times match at integer nanoseconds. A force from an earlier tick is never carried forward. The 276 displayed samples span 1.50–7.00 s at 20 ms intervals. The chart module is fetched only upon entering the tire view.

| Source | Values | Absent | Samples with all four readings |
| --- | ---: | ---: | ---: |
| [Raised](../../../endurance-v2/shipping-loaded-turn/direct-high/) | 947 | 157 | 201 |
| [Lowered](../../../endurance-v2/shipping-loaded-turn/direct-low/) | 1,076 | 28 | 251 |

The [desktop](desktop/check.json), [phone](phone/check.json), [tablet](tablet/check.json), [narrow](narrow/check.json), [landscape](landscape/check.json), [short](short/check.json) and [interrupted download](retry/check.json) receipts cover 2,208 wheel positions per visit. Every displayed time, label, absence mark and dot radius contributes to the digest. Three visits also rotate across the map breakpoint and close the viewer to confirm that ETA returns to the fleet map. The interruption runs on loopback. All phone layouts use desktop browser emulation.

Recheck the receipts with `python -m scripts.check_reach_wheels` and `python -m unittest scripts.test_check_reach_wheels`. The checker compares 92 samples against the [calibrated tire study](../tire/) and verifies the [Chrome](desktop/route.json) and [WebKit](phone/route.json) visits against all 2,107 poses of the **browser** handoff. To repeat a visit on a fresh [local stage](../../../../docs/TEAM_ONBOARDING.md#verify-the-published-balance-views), use these commands from the repository root. Use new output paths and preserve the [original manifest check](manifest-check.json).

```powershell
python -m scripts.check_reach_wheels --stage build/judge-online/dist
node operator_ui/check_reach_wheels.mjs chromium http://127.0.0.1:49344/ build/wheels/desk 1440x900 direct
node operator_ui/check_reach_wheels.mjs webkit http://127.0.0.1:49344/ build/wheels/rotate 320x568 open
node operator_ui/check_reach_wheels.mjs chromium http://127.0.0.1:49344/ build/wheels/retry 1366x768 interrupt
```

The optional stage check expects the release identified by these receipts. The browser commands expect a server running on the shown loopback port, Playwright, the project Python in `PYTHON` and Chrome in `CHROME_PATH`. No guest connection or simulator is required for replay.
