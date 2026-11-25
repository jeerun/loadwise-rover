# Court freight shuttle

One QNX 8.0.0 process issued 3,699 signed-direction velocity limits, stops and berth-release decisions for eight commissioning scenarios. A separate host program integrated the car’s longitudinal position and speed at 50 Hz. The three captive pallet positions carry a combined 360 kg design load in the model. The recorded tests do not qualify a physical hoist or demonstrate pallet unloading.

| Scenario | Observed result |
| --- | --- |
| Eastbound / westbound | The car traversed the 19.65 m berth spacing in both directions. The first release came at 17.36 s, within 12 mm of the berth centre. Each recording includes 0.40 s of permitted dwell and a final speed of zero. |
| Occupied block | The controller withdrew movement permission during travel. The simulated car braked to rest with 1.239 m to the blocked centre-position limit. After the input cleared, the car resumed and reached its berth at 20.94 s. |
| Stale / unsecured / overload | Each input withheld motion at the west berth for all 51 observations. The overload input was 361 kg against the configured 360 kg limit. |
| Emergency stop | The guest returned zero speed. The host’s finite emergency braking stopped the car at X 37.211 m. |
| Presenter disconnected | The host closed its command transport during travel, observed the genuine guest end record and applied its separate emergency brake. The remaining 101 samples have no guest decision. |

The reference machine uses a 520 kg design tare, a 1.25 m/s travel limit, 0.65 m/s² acceleration, 0.90 m/s² service braking and 1.60 m/s² emergency braking. Occupancy and latch states are controlled commissioning inputs. Stations, car geometry and control limits are bound to the exact surveyed site. The earlier commissioning run used three column positions that intersected existing signs. The final native binary was rebuilt after the optical clearance check and the complete scenario suite was repeated. [Site register](site.json) · [Geometric clearance](../../endurance-review/factory-square/rail-triangles.json)

The SSH adapter exchanges one sample at a time with a freshly started guest process. Within QNX, the input thread sends each observation to the controller thread using `MsgSend`, `MsgReceive` and `MsgReply`. `TimerTimeout` bounds each local IPC call. `CLOCK_MONOTONIC` measures the decision computation on the guest. The host records its own round trip separately. Sample times are simulation time. [Native run and malformed-input probes](native.json) · [Raw wire](wire.jsonl.gz) · [All eight traces](report.json) · [Independent audit](audit.json)

From the repository root, verify the original responses and integrate every recorded position again. The negative tests alter a position, a block input, a fallback attribution and a denied speed.

```sh
python -m runtime.check_rail_transfer --check --negative
```

To acquire a new trial, activate the owner’s QNX SDP, then use a fresh output directory. The adapter checks the uploaded ELF by reading it back and removes its own temporary guest program after the run. A local host build without the owner configuration can rehearse the same finite plant.

```sh
python -m runtime.rail_transfer --build --qnx
python -m runtime.rail_transfer --out build/rail-native-new --owner-config PRIVATE_PATH
python -m runtime.rail_transfer --build
python -m runtime.rail_transfer --out build/rail-host-new
```
