# Portable experiment workflow

Run from the project directory, after building the actual C++ governor:

    make
    python3 bench/run_campaign.py --help
    python3 bench/run_campaign.py --seed 7 --output results/my_run

The default runs seven fixed cases and eight seeded cases in three modes. A
persistent native C++ subprocess is used for each governed mode. The nominal
mode is a no-governor ablation. No operating-system comparison is performed.

Replay the full campaign or one reduced case:

    python3 bench/run_campaign.py --replay results/my_run/scenarios.json --no-reduce --output results/full_replay
    python3 bench/run_campaign.py --replay results/my_run/reduced_scenario.json --no-reduce --output results/reduced_replay

An existing nonempty output directory is refused to avoid overwriting evidence.
The controller executable may be selected with `--controller`; a Python
implementation is never substituted for a missing executable.

If the original campaign used a nondefault step, pass the same `--dt` when
replaying. The step is recorded in `campaign.json`; scenario files describe the
physical setup and fault schedules, while the integration step is a run setting.

## What is modeled

The robot is a point moving forward in one dimension. Acceleration and braking
take finite time. Braking is limited by the smaller of fixed force divided by
total mass and traction coefficient times gravity. There is no wheel geometry,
slip, tilt, contact solver, hardware controller, QNX runtime, or Gazebo model.

The same scenarios, initial states, and fault schedules are used for every mode.
Each run derives fresh measurements from its own motion. Sensor blackout holds
the previous range measurement, while speed remains an ideal plant-state input.
Planner blackout suppresses heartbeat updates; the host still computes nominal
mission commands. This is not an actual process-crash experiment.

Commands arrive through an explicit delay queue. An older sequence number cannot
replace a newer applied command. Commands and fault boundaries are sampled on the
simulation step grid, adding up to one step of timing quantization. All time in
the experiment is simulated time. Subprocess I/O timeout is not a performance
measurement.

## Read results honestly

- Mission completion requires reaching the goal and slowing to <= 0.02 m/s
  without collision. This is an explicit stopping tolerance.
  Remaining stopped before the goal is failure to complete.
- Physical collision is different from a stopping-envelope violation. Both are
  recorded. The physical-envelope check is independent of the governor output.
- Both reaction-distance formulas assume constant speed during command delay.
  The plant can continue accelerating under an older command during that delay;
  the diagnostic envelope is therefore not an exact braking guarantee.
- A known infeasible initial condition cannot be solved even by immediate ideal
  braking. It remains a recorded collision.
- Delay faults can exceed the declared controller reaction budget. Those cases
  remain in results and are classified separately from collisions within the
  declared assumptions.
- Search is a finite seeded sample, not exhaustive verification. Reduction only
  deletes faults and halves selected magnitudes while a collision still occurs.
  It does not establish a globally minimal counterexample.

Full scenarios and all metrics are exported. Every campaign collision/envelope
violation and the normal examples have CSV traces. Reduction records every trial
scenario and outcome, plus a CSV for the final reduced scenario. The Markdown
report is generated from the executed measurements.

The fixed example scenarios are also available in
`bench/scenarios/example_scenarios.json`.

## Verification

    python3 -m unittest discover -s bench/tests -p 'test_*.py' -v

These tests require the real compiled governor. They exercise finite braking,
mission completion, stale input, reproducibility, exported replay, preserved
failures, and local collision reduction. They do not verify QNX or Gazebo.
