# Supporting the sample from below

The original flat fingers lost the 2 g specimen at the 2 ms integration step. The follow-up redistributes the same pad mass to add a 2.4 mm-thick inward-facing lip to each wrist. An 11 mm-wide starting shelf gives the two tips access beneath the sample. All four forearm and grip force limits, both wheel torque limits, the specimen dimensions, the commanded motion and the one-second proof criteria carry over from the [original trial](../scout-hands/README.md). The revisions change the fingers and starting shelf together, so the result applies to this combined design. [Follow-up registered before execution](plan.json)

| Wrist command | Physics step | Sample–shelf gap, minimum | Both pads observed | Peak body pitch throughout |
| --- | --- | ---: | ---: | ---: |
| Closed | 2 ms | +24.49 mm | 101 / 101 | 9.48° |
| Closed | 1 ms | +24.82 mm | 101 / 101 | 8.24° |
| Open | 2 ms and 1 ms | Sample stayed on shelf | 0 / 101 | 7.08° and 7.09° |

The 2 ms run registered contact on each lip and each pad face during the proof window. The 1 ms run registered both faces. At both steps the lowered shelf and the floor were clear of the held object. The scout remained free to pitch, and the underside of its shell remained more than 21 mm above the floor. After the proof window, the hands receive an open command at 6.80 s. [Independent audit](audit.json) · [2 ms world poses](both-2ms/poses.json.gz) · [1 ms commands and sample motion](both-1ms/trace.csv)

The two closed-loop time steps establish repeatability for this small simulated sample and fixture. Floor friction, finger stiffness, sensing, manufacturing tolerances and a hardware mechanism would need separate measurements before applying the result to a real factory task.

### Repeat on Windows

From the project root with the locked Gazebo environment, choose a new output directory.

```powershell
$px = "$env:LOCALAPPDATA/pixi/bin/pixi.exe"
$mf = "$env:LOCALAPPDATA/LoadWise/gazebo-harmonic/pixi.toml"
& $px run --locked --manifest-path $mf python gazebo_bridge/hands_trial.py --tips lipped --case both --step .002 --out build/repeat-lipped-hands-2ms
python gazebo_bridge/check_scout_hands.py --tips lipped --run build/repeat-lipped-hands-2ms
```

The first 2 ms process returned a nonzero status after writing all measured records. The complete data passed the offline verifier. Repeating the same input in a new process returned zero and reproduced the hold and all 101 contact observations. The repeat is the canonical 2 ms run. [Attempt identities, hashes and measurements](repeat-2ms.json)
