# Gazebo wheel-torque mission

The server steps the assembled original SDF at 1 or 2 ms. Every 20 ms the host reads the actual base pose and velocity. A common pure-pursuit planner selects a lookahead point on the same straight–quarter-circle–straight route for each policy. The C++ speed command is queued for 80 ms. The steering policy receives requested curvature, current speed, and previous and next commanded longitudinal acceleration. Its output reaches the wheel angles through finite, torque-limited steering joints. The wheel drive uses bounded torque. The nominal ablation still has the physical actuator limits and the common docking planner. No pose or velocity is prescribed to the Gazebo body.

## Matrix and acceptance

The initial low/centered development trial established working feedback. Before collecting the final comparison, freeze all three 30 kg configurations, all three policies and physics steps of 0.002 and 0.001 s. Use the same generated geometry, initial drop, 0.5 s settling interval, controller period, speed ceiling, 0.95 m turn radius and 25 s driving timeout. Direction is forward then left. Report every run. This is a small deterministic-configuration grid, with one reset per combination and no random sampling. The separate UDP integration fixture runs at wall-clock pace.

Completion requires the base center within the last 0.25 m before the virtual stop line, cross-track error ≤0.25 m and speed ≤0.03 m/s. A center crossing the stop line and body tilt ≥60° are separate terminal failures. Report wheel gap >2 mm, roll, pitch, near-contact slip velocity, cross-track error, analytic margin and infeasible commands independently. Infeasible commands are diagnostic predictions. Wheel gap is geometric evidence of separation, while the static jig measures normal forces. The collision boundary is a virtual docking limit. This experiment does not model impact against a wall. The two-step comparison checks classification and travel-time sensitivity; timing is simulated.

After Windows host and physics bootstrap (see [setup](../docs/SETUP.md)), the following PowerShell invocation launches one run. Change the output path for each reset.

```powershell
$pixi = "$env:LOCALAPPDATA\pixi\bin\pixi.exe"
$manifest = "$env:LOCALAPPDATA\LoadWise\gazebo-harmonic\pixi.toml"
& $pixi run --locked --manifest-path $manifest python gazebo_bridge/mission.py --profile raised_offset --policy adaptive --step 0.002 --out build/my-gazebo-run
```

The versioned network test in [runtime](../docs/QNX_RUNTIME.md) runs a separate straight Gazebo trial with a command lease and a real governor process. The curved route uses local C++ policy queries at simulation updates.
