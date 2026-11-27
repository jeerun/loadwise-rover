# West fork setdown

This contact bench begins with PT1 aligned at the registered West staging mark. The load is the 3 kg Shipping F carton F-N1-L1-B1 centred and secured on a 20 kg timber freight pallet. The pallet and carton form one free rigid body. The registered south apron, pit, flat deck and side pusher retain the West berth coordinates. The deck and pusher are locked at their fully lowered / retracted positions throughout the test.

Two force-limited, host-controlled prismatic joints guide the fork northward by 1.405 m, lower it by 0.150 m and draw it back to staging. Only the registered pair of tines contacts the load. The guide supplies chassis reactions. Mobile driving, wheel support, lift actuation, closed-loop QNX commands and a loose carton inside its restraints are outside this bench.

## Acceptance fixed before acquisition

Run Gazebo Sim 8 with DART at 1 ms and 0.5 ms, using the same geometry and setpoints. Require both tines to contact the board while carrying. Before withdrawal, all three runners must touch the deck, with the tines clear of the board. During the final 0.5 s, require evidence of all three runner contacts, zero fork contact, runner bottom within 5 mm of deck height, a final pallet centre within 15 mm of the target, roll/pitch below 2°, and less than 2 mm horizontal drift across the dwell. Runner and tine support must each recur in at least four of five consecutive 0.1 s windows of their respective dwell. A measured pusher collision disqualifies the handoff. Retracted tines must clear the deck by at least 0.45 m. Report each timestep separately.

## Measurements

| Solver step | Run | First observed support on three runners | Final observed tine contact | Mean final deck reaction | Retracted fork to deck |
| --- | --- | ---: | ---: | ---: | ---: |
| 1.0 ms | `setdown-d5bdcc463bf979c4` | 18.4000 s | 18.4000 s | 225.55 N | 0.475 m |
| 0.5 ms | `setdown-4a2843317d3a9faf` | 18.3995 s | 18.3900 s | 230.06 N | 0.475 m |

Retraction starts at 20.5 s, after the measured support transfer. The load remained centred on the deck at (27.600, 12.340) m in both final dwells. The expected static load is 225.55 N. At 0.5 ms, 49 of 50 simultaneous final samples were 225.55 N and one at 36.96 s was 451.11 N. The table includes that solver spike. No retained packet reported contact with the parked side pusher. Its nominal gap to the pallet edge at the centreline is only 15 mm. A measured gap under lateral approach error requires a separate trial. [Reconstructed outcomes and forces](report.json) · [1 ms receipt](primary/trial.json) · [0.5 ms receipt](fine/trial.json)

The freight manifest supplies the 3 kg net mass. The older B1 rack fixture supplies carton dimensions (0.68 × 0.79 × 0.49 m) and used a different, uniform test mass. Repacking in this bench places the carton centrally with its 0.79 m side along the fork. The West pallet's 20 kg board and runners, the registered fork geometry, and the stationary lift face establish the physical interface. The level stage is 1.405 m short of a centred pallet over the deck. The bench supplies a fixed-heading horizontal guide and a vertical fork slide with 200 N and 900 N force limits. Lateral tire forces, steering tracking, repacking and pallet retention on impact fall outside these results.

## Reproduce

Use the existing Gazebo Harmonic Pixi environment. Give each acquisition a new output directory. Offline verification uses Python's standard library and the two checked-in runs. It rechecks the registered worlds, source and evidence hashes, decodes the original Gazebo packets and compares the pose and contact clocks. The contact logger retains the first original nonempty packet for every distinct collision-pair set in each 10 ms interval.

```powershell
$pixi = "$env:LOCALAPPDATA/pixi/bin/pixi.exe"
$manifest = "$env:LOCALAPPDATA/LoadWise/gazebo-harmonic/pixi.toml"
& $pixi run --locked --manifest-path $manifest python -m gazebo_bridge.west_setdown --step .001 --out build/west-setdown-repeat/primary
& $pixi run --locked --manifest-path $manifest python -m gazebo_bridge.west_setdown --step .0005 --out build/west-setdown-repeat/fine
.\.venv\Scripts\python.exe -m gazebo_bridge.west_setdown_check --root build/west-setdown-repeat --write --negative
.\.venv\Scripts\python.exe -m gazebo_bridge.west_setdown_check --check --negative
```
