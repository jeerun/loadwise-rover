# Picking up a load and getting back on two wheels

One simulated scout picked up a loose **4 g** specimen with two lipped hands and drove into a 320 mm factory aisle. At 17.00 s an 80 ms body torque disturbed the scout while its wheels ceased balancing. Its shell hit the floor. Two separate folding levers pushed against the floor, and the wheels caught the vehicle on the way up. **The scout recovered at both physics timesteps. It kept the specimen at 1 ms and dropped it at 2 ms.** The paired wheel-only controls remained on the floor throughout the 29 s horizon. [Machine-readable results](audit.json) · [Trial registration](plan.json)

| Mode and timestep | Settled on shell | First lever-pad contact | Wheel catch | Half-second upright hold complete | Observed specimen at end |
|---|---:|---:|---:|---:|---|
| Levers, 1 ms | 17.57 s | 17.962 s, both tips | 18.82 s | 20.91 s | Both finger faces in contact, bottom 148.2 mm above floor |
| Levers, 2 ms | 17.55 s | 17.944 s, both tips | 18.81 s | 20.81 s | First floor contact at 19.248 s |
| Wheels only, 1 ms | 17.57 s | — | — | — | Both finger faces in contact while overturned |
| Wheels only, 2 ms | 17.55 s | — | — | — | First floor contact at 18.248 s |

In the 1 ms active trial the sample had already traveled at least 379 mm and its bottom cleared the source tabletop by at least 25.2 mm throughout the last half-second before the impulse. The axle was 436.6 mm from its initial station, inside the machine opening. The specimen remained in recent bilateral finger contact on every 100 Hz sample from the impulse to the end. At 2 ms the final hand contacts lasted through 18.960 s. Positive shell/specimen and then floor/specimen contacts record the drop. The hands continued to receive the same closed-grip command during both recoveries.

[Open the factory replay](../../submission/Scout-Factory.html) and select **Loaded scout · fall & recovery**. **Watch balance** shows the early forward and backward wheel correction against a fixed floor ruler in the 2D corner view. **Watch fall** starts playback just before the backward tip. [Measured sub-millimetre and millimetre wheel movements](balance/README.md) In the Mechanism camera, dashed guides show the prismatic joints between physical links. The 1 ms film follows a single recorded trajectory. [Watch the loaded fall](view/Loaded-Fall.mp4) · [Browser verification](view/offline.json)

### One mechanism change

The first four trials used the existing rear trim mass. Its rear face projected 2 mm beyond the shell. The robot struck the floor and then rested on the trim at approximately −90°. At rest the shell sat 2 mm above the floor. The strict trigger required a settled shell within 0.6 mm of the floor, so both policies stayed in the fall phase. Those four failed attempts are in [original](original/) with complete records. For the second set we moved the fixed 6 g trim **3 mm forward**, including its inertia, visual and collision geometry. The registered criteria, actuator limits, clock, load and disturbance stayed the same. [Mechanical change](recessed-trim.json)

### Reading the experiment

The body, wheels, fixed mounts, two lever joints, six hand joints, free specimen, tables and machine housings inhabit one Gazebo Harmonic/DART world. The host applies the controlled perturbation as a −0.08 N·m world-Y couple, with zero translational force. Both controls use the same finite wheel, hand and folded-hinge actuation before the event. After a confirmed fall the active policy swings the levers and starts wheel balance at the catch angle. The control policy keeps the levers folded and tries wheel balance from the same settled fall. Each policy generates its own physical trajectory.

The offline check reconstructs pitch, shell clearance, distal-pad height and tire proximity to the floor from actual Gazebo link poses. It checks all non-wheel collision solids for positive clearance during the recovered hold. Named solver contacts separately identify shell impacts, each lever tip and both finger contacts with the free specimen. The negative floor gap of about 0.96 mm in the 2 ms dropped specimen is recorded solver penetration. The display is sampled at 25 Hz and the state journal at 100 Hz. A timestep-dependent result from one run per configuration cannot establish a robust grip or a hardware recovery rate. Control and physics for these runs executed on the Windows simulation host.

### Reproduce

From the repository root, validate all eight original and revised executions with standard Python. This reads archived solver packets, source and SDF hashes, all 23,200 high-rate samples and all 5,808 display frames.

```sh
python results/scout-combined/check.py --check
```

For a new run on the verified Windows Gazebo installation, use its locked Pixi environment. Use a new output path for each run. The following PowerShell command follows the tested 1 ms lever setup. Registration pairs it with `--mode wheels` and repeats both at `--step .002`. To reproduce the original geometry, pass `--trim original`. The optional `--start-paused` switch starts the physics worker in its paused state.

```powershell
& "$env:LOCALAPPDATA/pixi/bin/pixi.exe" run --locked --manifest-path "$env:LOCALAPPDATA/LoadWise/gazebo-harmonic/pixi.toml" python gazebo_bridge/combined_recovery_trial.py --mode lever --trim recessed --step .001 --out build/combined-reproduction-01
```

Each directory includes the actual SDF, link geometry, raw finger/lever/shell solver packets, 100 Hz control records, 25 Hz world-pose frames and SHA-256 source and artifact hashes in `combined.json`. The gzip source snapshots in [sources](sources/) preserve the exact first-attempt producer. The repository contains the complete compressed packets. The original runs also record their 100 Hz hand feedback despite the inhibited recovery trigger.

### Verify the recorded and current browser views

The loaded-fall film was captured with the standalone factory page stored in Git at `a96ec3f005cd17ebcb3b66829cf40f1f37b67b83`. The verifier inserts the eleven original compressed Gazebo journals into the [archived page template](view/offline-page-template.html.gz) and checks the SHA-256 of all 7,461,880 reconstructed bytes against the [film receipt](view/offline.json). The current factory page has its own Chromium screenshot, page digest, session ID and physical frame time in the [Scout visuals receipt](../scout-visuals/browser.json).

The earlier Scout Live film retains four exact UI assets from Git revision `6487b3e208b08c734ea329b8edb94c0c3eb20147`, including the original line endings recorded at capture. Its verifier checks them alongside the physics-worker source, physical journal, movie and captured endpoints. Both checks run from the extracted source package with standard Python and no Git history. [Filmed UI source](../scout-live/browser/filmed/ui-source.json.gz) · [Capture receipt](../scout-live/browser/browser.json)

```sh
python operator_ui/check_scout_live_evidence.py
python operator_ui/check_combined_browser_evidence.py
python -m unittest operator_ui.test_scout_capture_sources -v
```
