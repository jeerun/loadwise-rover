# Three machines on the packing apron

A lift truck drives its forks into a free pallet and raises it beside a loaded four-wheel carrier and an upright two-wheel Scout. All three machines occupy the same Gazebo Harmonic/DART world and share the same 12 seconds of physical time. The surveyed packing department, facility collisions and floor profiles come from the [registered doorway trial](../portal-fleet/layout.json). The machines work on the level strip south of the receiving deck. [Physical plan](plan.json) · [Complete world](world.sdf)

| Machine | Control in this trial | Measured outcome |
|---|---|---|
| 56.00 kg lift truck | QNX 8.0.0 x86-64 approves longitudinal speed and steering. The host applies finite wheel torques and drives the prismatic mast with a 750 N limited servo. | Advanced 0.606 m. The 0.450 m mast stroke raised the pallet runners at least 0.428 m above the floor through the final second. |
| 61.64 kg cargo carrier | The host requests zero wheel drive. The chassis, knuckles and wheels remain dynamic. Its rack carries a fixed 30 kg load. | Planar drift rounded to 0.0000000 m. |
| 70.964 kg industrial Scout | The host balances the empty machine with its wheel controller at 100 Hz and holds its articulated arms with finite joint efforts. | Axle displacement peaked at 33.8 mm. Peak pitch was 0.825°. Both tires had positive floor contacts in every 20 ms observation window. |

The pallet and its 30 kg cargo form a single free 33 kg body. It has three runners and no attachment to the forklift. DART reported deck contact on **both tines in all 51 final hold observations**. The minimum conservative horizontal clearance was 0.365 m between the loaded forklift envelope and Scout and 0.517 m between the loaded forklift envelope and the cargo carrier. The minimum from a vehicle envelope to any registered packing fixture or doorway solid was 0.245 m. The trial ends while the lift truck holds its load. [Independent measurements](report.json)

## Inspect the recording

The [trial manifest](trial.json) identifies run `mixed-d6a58c1a61c2bafb` and hashes the acquired files. The [pose stream](poses.json.gz) stores 34 world link transforms for each of 600 samples in metres, with scalar-last quaternions. Tick 124 at 2.50 s shows fork insertion. Tick 249 at 5.00 s shows the runners 68 mm above the floor. By tick 499 at 10.00 s the runners are 428 mm above it. The [CSV](trace.csv) joins each sample to the originating QNX speed decision, the current steering decision, the applied wheel force, the observed carriage position and the host mast effort. The [Scout loop](scout-control.json.gz) records 1,200 independent wheel-balance observations and applied joint efforts.

The [guest receipt](native-session/native.json) authenticates the QNX executable, session, remote exit and host round-trip observations. The [guest stream](native-session/interactions.jsonl.gz) contains 1,200 requests and replies in the original order. This experiment uses synchronous SSH and an 80 ms simulated drive delay. A delayed guest reply pauses this lockstep experiment. The separate [native controller-loss case](../README.md) covers independent host expiry while the plant advances. The [solver packet archive](contact-packets.json.gz) retains the original positive physical contacts. [Exact producer source snapshots](sources)

From the repository root, ordinary Python can rebuild the report and reject corruptions of wheel force, balancing effort, pallet height and right-tine support. This command reads the recording offline.

```console
python -m gazebo_bridge.mixed_floor_check --check --negative
```

To reproduce the physical trial, use the existing [Gazebo environment](../../../docs/FORKLIFT.md) and [authenticated QNX target setup](../../../docs/ENDURANCE_NATIVE.md). The registered route governor must exist in the deployment named by the selected proof. Set the two owner-local environment variables to the Gazebo Pixi manifest and private target descriptor. Choose a new output directory for each run.

```powershell
pixi run --locked --manifest-path $env:LW_PIXI_MANIFEST python -m gazebo_bridge.mixed_floor --out build/mixed-new --owner-config $env:LW_OWNER_CONFIG
python -m gazebo_bridge.mixed_floor_check --dir build/mixed-new --write --negative
```

For host commissioning, substitute `--host-binary build/route_governor.exe` on Windows, or the compiled host executable on Linux. The resulting trial is labelled `host-reference`. The report reconstructs its physical measurements and records zero native approvals.
