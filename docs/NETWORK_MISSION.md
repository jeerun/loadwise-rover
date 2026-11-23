# Curved Gazebo mission over LW2

Gazebo reports the current wheel-driven rover state to a separately scheduled C++ producer using real UDP. The producer resolves the declared profile and returns governed speed, signed curvature, drive/brake limits and signed acceleration. On Windows, the executable uses its host periodic adapter. A QNX native build of the same service uses the QNX scheduling and IPC path described in the runtime documentation. The repository contains Windows loopback runs and a QNX 8.0.0 x86-64 guest controlling the same physical mission over LW2. [Wire specification](ROUTE_NETWORK.md) · [Target proof sequence](QNX_RUNTIME.md)

## Verified Windows commands

From the checkout after host and optional physics bootstrap, start a fresh process for each trial. Choose a new or empty trial directory. Local mode launches a dedicated producer on a dynamically assigned loopback port, pins the run ID, and stops this process on completion. The policy, profile and route remain fixed for a run.

```powershell
.\.venv\Scripts\python.exe route_net/build.py
$px = "$env:LOCALAPPDATA\pixi\bin\pixi.exe"
$mf = "$env:LOCALAPPDATA\LoadWise\gazebo-harmonic\pixi.toml"
& $px run --locked --manifest-path $mf python gazebo_bridge/network_mission.py --policy adaptive --profile raised_offset --capture-packets --out build/network-demo/mission
& $px run --locked --manifest-path $mf python gazebo_bridge/network_mission.py --policy adaptive --profile raised_offset --scenario producer-loss --capture-packets --out build/network-demo/producer-loss
& $px run --locked --manifest-path $mf python gazebo_bridge/network_mission.py --report --out build/network-demo
```

Use `--profile low_centered|raised_centered|raised_offset` and `--policy nominal|conservative|adaptive` for the nine combinations. The nominal ablation still observes actuator force limits. The command above recreates the network trial family. Wall-clock scheduling and actual packet timing can change the trajectory. Physics step is 2 ms, network observation period 20 ms. The three clocks in each trace are simulation time, host monotonic elapsed from the first Gazebo step and producer-local elapsed since startup. Runtime packet sequence, source-state sequence and simulation tick correlate records. The trace reports the host lease remaining at sample time.

The scene and mission criteria match the offline Gazebo route. Four independent wheel-spin actuators apply finite torque. Local wheel feedback can reduce the received signed effort as forward speed approaches its target. Nominal curvature comes from the path tracker. The network governor returns the final signed curvature and acceleration. The host checks the 100 ms lease on **every** physics step, including the interval between network exchanges. It applies the host fallback after expiry and brings the body to rest with at most 2 m/s² requested longitudinal braking. A new observation generation is required to resume motion after a loss; the loss experiment deliberately keeps generation 1 and terminates after eight consecutive low-speed observations. The curved mission performs one initial explicit arming. Multi-generation recovery is exercised by the runtime integration tests.

The operator-selected producer-loss scenario kills the Windows process during motion and records its PID, exit result, host time and actual speed. It measures whether independent braking starts and whether the body reaches the low-speed criterion. The dock line is virtual; crossing it is a mission failure. Rollover instead uses independently observed pitch or roll >=60°. Numerical margin is calculated from measured body-frame acceleration. An INFEASIBLE reason is a controller diagnostic and can occur on a physically completed run.

## Inspect the records

Each directory contains its generated world, `mission.json` and a 50 Hz `trace.csv`. With `--capture-packets`, `packets.csv.gz` preserves actual ASCII datagrams and receive/transmit times on the host clock, bounded to 4096 records per run. Transfer ranges, lease expiration and diagnostic timing can be examined without recomputing poses. Failure to reach the dock remains visible even when communication and actuation checks pass. The table links to every run including replays. [Generated report](../results/gazebo_network/report.md) · [Machine-readable summary](../results/gazebo_network/summary.json)

The nine `final_*_mission` runs used one Windows producer binary with SHA-256 `4916f1af2e360d21343605bdc8a3ca4335a28d3e16ae6527d2e74d7cd449defb`. The earliest low-profile nominal trial recorded 24 format rejections and crossed the line. Following the round-trip wire-precision correction, the final low nominal trial docked in 4.14 s with a −0.037 m analytic margin and no rollover. Nominal raised centered and raised offset crossed the measured 60° threshold at 2.72 and 2.64 s. All six governed missions docked without rollover or line crossing. Profiles are ordered low, raised and offset. Adaptive took 4.94, 6.00 and 6.64 simulated seconds. Fixed took 6.62, 6.54 and 6.56 s. One run per policy per configuration supports a comparison of these records only. Infeasibility warnings persisted in completed runs. The final adaptive offset trial logged 50 such samples. [Retained initial nominal failure](../results/gazebo_network/low_centered_nominal/mission.json) · [Corrected nominal run](../results/gazebo_network/final_low_centered_nominal_mission/mission.json) · [Offset diagnostics](../results/gazebo_network/final_raised_offset_adaptive_mission/mission.json)

The final producer-loss experiment killed the C++ process while the rover moved at 2.711 m/s. Host expiry occurred 74.4 ms after the confirmed process exit. At 3.18 simulated seconds the rover had remained under the 0.03 m/s stop criterion for eight consecutive observations, with terminal speed 0.00203 m/s. This was an incomplete mission. [Kill, correlations and finite motion](../results/gazebo_network/final_raised_offset_adaptive_producer-loss/mission.json)

Report generation also verifies the compressed capture checksums and joins each positive target in the trace to the exact received command and its originating transmitted state. Across seven full captures, 1,375 positive target samples joined without a sequence, tick, target or curvature mismatch. The largest observed host state-send-to-application interval in those samples was 77.02 ms. That interval uses one host clock. It includes transfer, scheduling and host application; it is not a deadline guarantee. Earlier receipts use raw workstation source bytes. Receipts that declare `source_digest_format` use LF-normalized text hashes to match clean Git checkouts. Model, executable and packet checksums always use the actual bytes. [Packet audit](../results/gazebo_network/packet_audit.json)

## External QNX target

The first external-endpoint rehearsal used a separately launched Windows producer. Raised centered docked in 5.92 simulated seconds. The subsequent QNX 8.0.0 x86-64 matrix ran nine fresh profile/policy missions and a producer-loss trial. All six fixed/adaptive ordinary runs and low nominal docked. Both raised nominal configurations rolled over. For low, raised centered and raised offset, adaptive minus fixed elapsed mission times in this first block were −1.68 s, −0.62 s and −0.06 s. The native producer-loss request was issued at 2.682 m/s. Its supervisor observed SIGTERM exit status 143. On the host clock, acknowledgment arrived 5.22 ms after the request and independent expiry occurred 77.23 ms after request dispatch. The rover met the finite stop predicate at 3.08 simulated seconds and did not dock. [Original rehearsal](../results/gazebo_network/external_loopback/external_launch.json) · [QNX matrix and packet cadence](../results/qnx_curved/report.md) · [Native loss receipt](../results/qnx_curved/raised_offset_adaptive_producer-loss/native.json) · [Finite stop trace](../results/qnx_curved/raised_offset_adaptive_producer-loss/mission.json)

### Native campaign with independent producer loss

Use the trusted SSH account and host-key pin for the QNX 8 guest that generated a successful `runtime/target_proof.py` receipt. The original deployed directory must still exist in the guest. The launcher downloads the current route executable to a temporary host directory before each trial and requires its SHA-256 and the live guest identity to match that receipt. Each trial runs a new Gazebo process and maintains a separate UDP session.

```powershell
$nativeReplay = Join-Path 'build' ('native-curve-' + [Guid]::NewGuid().ToString('N'))
& $px run --locked --manifest-path $mf python gazebo_bridge/native_campaign.py --proof $proofJson --guest $guestIPv4 --user $guestAccount --identity-file $identity --known-hosts $knownHosts --out $nativeReplay --include-loss
```

Supply an unused output directory. The default matrix covers all three loaded profiles and all three policies. Add `--profile low_centered --policy adaptive` for one ordinary case. Use `--loss-only` for a single raised-offset adaptive termination experiment. A complete trial includes `native.json`, the exact native READY line with both process IDs, hashes of the proof, deployed executable, world, trace, mission and packet capture, an exit record, and a positive-command-to-state packet audit. Each result records the physical terminal outcome separately from whether the integration checks passed.

The launch uses QNX `on -s` to create a separate group for this trial, with job control disabled in the supervising shell. The shell reports its immediate producer child's PID and the host cross-checks it with the daemon's own READY line. The same private SSH session carries a stop request bound to that child and run. The supervisor signals its group, waits for the child and reports the actual wait status. A 50 s guest watchdog covers a stalled host. The producer-loss case requests termination during a fresh commanded sample above 0.5 m/s. The host keeps advancing physics and independently expiring the command while SSH confirmation travels back. `expiry_after_stop_request_ms` uses the host request timestamp. The native receipt records the separate stop-request-to-confirmation interval on the same clock. [QNX on utility](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/o/on.html)

Each trial also captures the two READY processes' thread states and the governor's timer with numeric `pidin -p` selectors. The first matrix observed a 20,000 µs monotonic pulse timer. Across its ten runs the observed per-trial median consecutive-command period was 20–21 ms on the producer clock. The per-trial 95th percentiles were 24–29 ms. These intervals use received consecutive sequence IDs and integer-millisecond command stamps. The same receipts separately summarize host receipt intervals and count missing sequence IDs in each observed range. [QNX pidin utility](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/p/pidin.html) · [Timing table](../results/qnx_curved/report.md)

### Repeated governed comparisons

After the first full native campaign, run two further blocks against the same image and verified target proof. Supply a new output directory for each experiment. These commands use the PowerShell variables from the campaign command above.

```powershell
$repeatOut = Join-Path 'build' ('native-repeats-' + [Guid]::NewGuid().ToString('N'))
& $px run --locked --manifest-path $mf python gazebo_bridge/native_replicates.py run --base $nativeReplay --proof $proofJson --guest $guestIPv4 --user $guestAccount --identity-file $identity --known-hosts $knownHosts --out $repeatOut
.\.venv\Scripts\python.exe gazebo_bridge/native_replicates.py report --out results/qnx_curved_replicates
```

The original experiment visits low, raised centered, and raised offset profiles. The added blocks rotate all three profile positions and reverse policy order within selected pairs. Every profile runs both fixed-first and adaptive-first pairs. The driver records the order and rule for one-control-sample differences before starting the 12 extra missions. It keeps every outcome, checks the original SHA-256 of each physical trace and native receipt binding, and reports paired times only for verified dockings with matching model bytes. The offline report can be regenerated without a guest.

All 18 governed missions docked. Adaptive finished sooner in all three low-centered pairs (1.62–1.68 s) and all three raised-centered pairs (0.58–0.62 s). For raised offset it finished 0.06 s sooner twice and 0.08 s later once. The report preserves the two nominal rollovers and the incomplete fault stop from the original block. Regenerating the report from the 22 bound records on Windows produced identical Markdown and JSON bytes. [Ordered observations and matched comparisons](../results/qnx_curved_replicates/report.md) · [Preregistered order](../results/qnx_curved_replicates/plan.json) · [Machine-readable results](../results/qnx_curved_replicates/comparison.json)

