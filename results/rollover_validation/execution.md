# Run record

On 2026-11-24, the Windows host ran the same four-wheel force-limited stress input for three payload configurations at 1.0 and 0.5 ms, twice per combination. The vehicle started from rest in a fresh process each time. The raised-centered profile and the 0.5 ms step were outside the original speed-reduction grid. Repeat measurements on this workstation characterize this environment only.

The active Pixi lock matched the tracked lock. The scenario's archived input hashes matched the checked-out physics, model, search code and parameters. The plan records the base Git revision, local runner fingerprint, installed package builds, budgets and thresholds. Pose sampling stayed at 20 ms in both configurations. The wheel servo used the same gains and force limits in all runs. Its applied torque depended on the physical state produced by each run.

The restricted sandbox wrote [its plan](sandbox-plan.json), then Gazebo returned `RuntimeError: Permission denied` constructing its first `gz.TestFixture`. Zero physical trials completed there. The following PowerShell command ran on the workstation and exited 0. Its outputs are preserved here with the same filenames.

```powershell
$env:GZ_IP = '127.0.0.1'
$env:GZ_PARTITION = 'loadwise_rollover_validation'
& "$env:LOCALAPPDATA/pixi/bin/pixi.exe" run --locked --manifest-path "$env:LOCALAPPDATA/LoadWise/gazebo-harmonic/pixi.toml" python sim/validate_rollover_case.py --out build/rollover-validation-20261124
```

The installed Gazebo Windows bindings emitted their existing protobuf descriptor warning at startup. Every child returned success and produced all 280 expected poses from 0.02 through 5.60 simulation seconds. A negative signed wheel gap indicates slight wheel/ground penetration in the contact solver. The rounded near-zero values in the report appear as ±0.00 mm.

The [summary](summary.json) associates each CSV with a profile, physics step, fresh-process repeat, wall duration and SHA-256 of its decompressed LF-normalized bytes. The result can be checked offline with standard Python.

```powershell
python sim/validate_rollover_case.py --verify results/rollover_validation
python -m unittest discover -s tests -p test_rollover_validation.py -v
```
