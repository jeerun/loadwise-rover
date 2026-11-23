# Native decisions during the takeover experiment

The Gazebo worker and the QNX route executable exchange one synchronous request at a time. Gazebo supplies the observation from its current world. The deployed executable first returns its speed, drive and braking bounds, then its signed curvature for that world. Gazebo consumes both outputs before stepping its finite actuators. Communication uses stdin and stdout on one authenticated SSH session per trial. The takeover tick selects which policy the QNX executable evaluates. As specified in the [experiment plan](../takeover/plan.json), newly issued speed decisions enter an 80 ms simulation-time queue. Existing commands in the queue continue to apply. Steering updates at the control tick.

The [deployment receipt](../qnx_native/trial04/proof.json) identifies QNX 8.0.0 x86_64 and binds the executable to its cross-build. The runner checks the live guest identity, downloads the deployed route CLI to a temporary directory for a SHA-256 comparison and verifies the local route controller source against that deployment. The [stream probe](stream_probe/native-session/native.json) demonstrates six independent request/reply exchanges with a clean native exit.

With nominal control throughout, the raised/offset rover crossed the 60-degree rollover threshold at 2.66 s, reaching 62.59 degrees. With adaptive control from departure, the same world reached the docking criteria at 6.06 s. All 268 and 608 respective requests and replies matched the Gazebo command journals. [Nominal mission](never/mission.json) · [Adaptive mission](from_departure/mission.json)

| First adaptive tick | Activation in simulation | Observed terminal state | QNX replies per run | Two fresh runs |
|---|---:|---|---:|---|
| 102 | 2.04 s | Docked at 5.78 s, 0.03726 m remaining, 0.02365 m/s | 580 | [First](earlier_1/mission.json) · [Repeat](earlier_2/mission.json) |
| 103 | 2.06 s | Crossed the terminal line at 5.70 s, 0.10073 m/s | 572 | [First](middle_1/mission.json) · [Repeat](middle_2/mission.json) |
| 104 | 2.08 s | Reached 63.024 degrees of roll at 3.34 s | 336 | [First](later_1/mission.json) · [Repeat](later_2/mission.json) |

All 2,976 calls across these six trajectories matched the simulator journal and the independent SSH stream capture. Repeats at each tick had identical physics traces, native input/output records and all nine links' recorded poses. The 102/104 pair had 204 identical decisions and 9,189 identical link transforms through the pre-actuation sample at 2.040 s. The first measurable pose difference occurred at 2.042 s. The steering commands diverged at tick 102 and the queued target speeds at tick 106. The 103/104 pair shared 9,279 identical transforms through 2.060 s. These ticks describe this specific virtual world and controller. [Search and selection](../takeover/search.json) · [Pair and repeats](pair.json) · [All three outcomes](three-outcomes.json)

Each mission directory contains `mission.json`, `world.sdf`, `trace.csv`, `poses.json.gz`, `commands.json.gz` and a `native-session` directory. Its `native.json` hashes the physical artifacts and `interactions.jsonl.gz`. The latter preserves every sent request and returned reply before the host uses it. The receipt verifies both text fields against the simulator's own ordered log for every control tick. Round trips include host scheduling, SSH transport and guest execution. Simulation time advances in lockstep and has no fixed relationship to wall time.

Run from the checkout root using the Gazebo environment in [Setup](../../docs/SETUP.md), a passed deployment proof and the target owner's private SSH configuration. The output directory must be new. Set `$tick` to the recorded takeover tick and `$out` to a fresh local output directory. `--nominal` keeps nominal control for the whole mission. The private configuration supplies the explicit guest IPv4 address, authorized user, identity file and pinned known-hosts path. Its fields are the same as those used for the live terminal recording.

```powershell
$env:GZ_IP = '127.0.0.1'
$pixi = Join-Path $env:LOCALAPPDATA 'pixi/bin/pixi.exe'
$manifest = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/pixi.toml'
& $pixi run --manifest-path $manifest python runtime/takeover_qnx.py --tick $tick --owner-config $ownerConfig --proof results/qnx_native/trial04/proof.json --out $out
```

Offline verification runs from the checkout root with standard Python and the committed evidence.

```powershell
py runtime/takeover_verify.py
```

The independently clocked watchdog and command-expiry tests use the [LW2 native route campaigns](../qnx_curved/report.md). This experiment uses a synchronous decision boundary to compare trajectories with a reproducible common prefix.
