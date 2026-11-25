# Four loaded carriers at the packing entrance

A four-wheel carrier leaves the production hall, crosses the portal, drives over a protected cable and climbs onto the packing deck. Three other carriers stand in the staging area throughout the same Gazebo run. Each is a separate 61.64 kg dynamic assembly with a secured 30 kg payload. A native QNX 8.0.0 x86-64 governor approved the moving carrier's steering and speed. The host applied finite wheel effort at each physics step. The three standby vehicles received zero drive torque throughout.

| Measured in this run | Result |
|---|---|
| Front enters / rear clears the portal | 2.16 / 3.44 s |
| Smallest horizontal gap from the moving footprint to a jamb | 0.630 m |
| Front axle first reaches the cable cover / ramp | 3.20 / 4.50 s |
| Measured axle rise over cable crown, front / rear | 11.998 / 12.000 mm |
| Peak body pitch on the rising ramp | 2.864° |
| Travel / final forward speed | 6.645 m / 0.0058 m/s |
| Final vehicle height gain | 0.060 m |
| Minimum footprint separation between the moving carrier and the three parked carriers | 1.419 m |
| Recorded motion | 438 samples at 50 Hz, with 36 link poses per sample |
| Applied native approvals | 355 distinct QNX command IDs across 436 sampled applications |

The planned clear opening is 2.00 m wide and 2.70 m high. The cable protector is 12 mm high. The ramp rises 60 mm over 1.20 m to a level deck. The Gazebo world contains the doorway frame, registered floor profiles and bounding boxes for packing equipment. A small exposed section of the cable outside the travel lane is a visual detail. Clearance and wheel elevation come from the physical link poses; this recording contains no force measurements from a cable sensor. The run ends with the carrier stopped inside D. Pickup from the conveyor and unloading into a packing station remain separate operations. [Registered experiment](plan.json) · [Instantiated collision world](world.sdf) · [Independent audit](report.json)

## Inspect or reproduce

Open the [offline fleet replay](../../../submission/Packing-Fleet.html). The [drive and native command trace](trace.csv), [raw UDP records](wire.json.gz), [four-vehicle poses and applied moments](poses.json.gz) and [verified guest receipt](native.json) share run ID `portal-899cbd159394aa17`. The [trial record](trial.json) includes the source, model, layout and artifact digests. The trial was recorded from a working checkout. Its source-file hashes identify the runner used.

From the repository root, verify the recording with ordinary Python. The negative checks substitute corrupted observations and approvals in memory.

```text
python -m gazebo_bridge.check_packing_passage --check --negative
```

For a fresh native trial, use the installed Gazebo environment, the owner's target configuration and a deployment for this version of `endurance-v2`. Choose a new output directory. The launcher authenticates the guest, retrieves and hashes its binary, runs the governor and confirms its termination. [Native setup and deployment](../../../docs/ENDURANCE_NATIVE.md)

```powershell
pixi run --locked --manifest-path $env:LW_PIXI_MANIFEST python -m gazebo_bridge.packing_passage --out build/packing-repeat-01 --owner-config $env:LW_OWNER_CONFIG --deployment results/endurance-v2/native-build.json
python -m gazebo_bridge.check_packing_passage --dir build/packing-repeat-01 --negative --write
```

Gazebo Harmonic/DART integrated the shared world on Windows at 1 ms. The native law used the `low_centered` profile and the adaptive policy. The host requested up to 0.85 m/s and enforced its independent lease. The 20 ms records keep originating state IDs, approved commands, measured speed and applied wheel torque together. The 8.74 simulated seconds between the first and last samples spanned 7.395 s on the host monotonic clock. The passing-bay experiment elsewhere on the desk remains the example of two carriers in motion at once. [Two-carrier encounter](../traffic/README.md)
