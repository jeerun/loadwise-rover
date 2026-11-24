# Inside the QNX motion governor

**Recorded native QNX with a four-wheel Gazebo plant · November 24, 2026.** At 3.80 simulated seconds, an offset load approached the bend at a requested 3.15 m/s. QNX approved 0.990493 m/s. The host applied 0.7013 N of longitudinal effort, and Gazebo measured 0.989618 m/s. State 189, command 236 and 75.07 ms of remaining lease identify that decision in the capture. The rover docked at 6.56 simulated seconds. [Applied trajectory](trials/mission/trace.csv) · [Raw LW2 packets](trials/mission/packets.csv.gz) · [Native process receipt](trials/mission/receipt.json)

![Measured QNX thread activity and Gazebo motion](timeline.png)

The left plot follows the loss trial's body speed. The rover was already decelerating under its last QNX command when the stop was requested. The shaded portion starts at the first simulated sample marked `HOST_EXPIRED` after that request. The right plot shows cumulative thread CPU since the first observation, against the guest's own elapsed clock. The included PNG opens directly. To regenerate it from the captured files, run `python operator_ui/plot_route_observer.py` from the repository root in a plotting environment with Matplotlib 3.10.7. [Figure source](../../operator_ui/plot_route_observer.py)

## What did the two QNX processes do?

The OS ran the motion governor at priority 10 and the UDP receiver at priority 9. A third QNX process at round-robin priority 5 sampled TID 1 of each every 37 ms. Before each route, the fault driver stopped the owned receiver with SIGSTOP for one guest second and resumed it with SIGCONT. The host sent its first route requests after the receiver resumed. These trials exercise a real pre-traffic suspension and a separate in-motion termination. [Observer source](../../runtime/route_observer.cpp) · [Scoped fault driver](../../runtime/run_route_observer.py)

| Trial and observed window | Paired snapshots | Guest wall window, governor | Governor TID CPU | Receiver TID CPU |
|---|---:|---:|---:|---:|
| Docking trial, receiver observed STOPPED | 26 | 924.189 ms | 1.7466 ms | 0.0000 ms |
| Docking trial, route phase | 297 | 10,957.082 ms | 63.7494 ms | 14.9817 ms |
| Loss trial, receiver observed STOPPED | 25 | 881.571 ms | 2.0821 ms | 0.0000 ms |
| Loss trial, route phase before process exit | 76 | 2,778.593 ms | 18.5601 ms | 4.2419 ms |

In the docking trial, all 26 governor snapshots during the receiver hold showed RECEIVE. Its CPU counter advanced between those samples while the receiver's stayed constant. On the route, the governor appeared in RECEIVE 276 times, REPLY 14 times, RUNNING five times and READY twice. The generating service uses a periodic timer pulse. Among 407 consecutive received command pairs the guest-stamped interval was 20 ms at p50, 24 ms at p95 and 27 ms at maximum. The available measurements describe this VirtualBox guest under observation. [Thread samples](trials/mission/threads.csv) · [Command cadence](trials/mission/receipt.json) · [Native runtime implementation](../../route_net)

**Fault trial.** The scoped supervisor terminated the moving native producer at 2.746974 m/s. The last valid command aged out and the host recorded expiry 74.764 host milliseconds after the stop request. Gazebo continued advancing with finite braking to 0.002489 m/s at 3.12 simulated seconds. Delivery remained incomplete. The last three readings of both owned TIDs returned ESRCH from the CPU clock query and ENOENT for the process control file. The host handles expired commands independently of QNX. [Fault and terminal motion](trials/producer-loss/mission.json) · [Kernel observations](trials/producer-loss/threads.csv) · [Process exit](trials/producer-loss/receipt.json)

## Measurement and provenance

- The launch checks the guest identity and downloads the deployed controller through pinned SSH to verify its SHA-256 against the existing proof. The supervisor's per-run ownership handshake supplies both process IDs. The observer ELF is uploaded to a unique temporary directory, read back and compared byte-for-byte. The cross-compiler produced matching observer bytes twice. [Target proof](../native-recheck-20261124/proof02/proof.json) · [QNX GCC 12.2 x86-64 build receipt](build.json)
- The native observer opens only its two process control files read-only. It brackets each TIDSTATUS and CPU reading with the guest monotonic clock. TIDSTATUS reports instantaneous state and effective priority. ClockId(pid,1) and ClockTime return cumulative CPU nanoseconds. The checker decodes raw state 11 as SIGWAITINFO, and preserves unavailable CPU samples as missing. The processes can transition between these successive reads.
- The three phases span idle, the receiver hold and the route. The hold table covers the first through last successive STOPPED receiver samples. The route phase begins before the host initializes the plant and ends at the last successful thread sample. Its duration includes setup. Rows describe TID 1 only. Sample counts describe observation instants. Exact timer dispatch latencies and per-command CPU costs require finer instrumentation.
- Separate domains are guest monotonic nanoseconds for the observer, producer elapsed guest milliseconds for wire decisions, host elapsed monotonic time for leases and Gazebo fixed 2 ms simulation steps for motion. The run ID and two process IDs bind observer samples to the mission. Wire IDs bind individual commands to accepted host actuation. Neither join aligns an individual kernel snapshot to a particular physics frame.
- Both routes used the raised/offset rigid profile and adaptive policy. The retained successful run had 44 INFEASIBLE longitudinal samples. A completed dock does not settle the stability claim for other payloads or maneuvers. The existing three-profile policy comparison covers a different experimental question. [Mission outcomes](trials/mission/mission.json) · [Matched policy trials](../qnx_curved_replicates/report.md)

## Reproduce

From the repository root, a teammate can check the recordings with standard-library Python. The commands passed on Windows. The checker verifies the source, native proof, file digests, session, thread identities, exit errors, physical checks and source-state/command/lease joins. It matched 280 positive-target records in the docked run and 71 in the loss run.

```sh
python runtime/check_route_observer.py results/qnx-route-observer/trials
python runtime/check_route_observer.py results/qnx-route-observer/trials --json
python -m unittest runtime.test_route_observer -v
```

For a fresh pair, provision the target with the project's native proof and its private owner configuration. Use the QNX SDP installation selected by the target owner on a Windows x86-64 host. The following compiler flags, guest execution and Gazebo launch were exercised with the commissioned workstation. Supply the current proof after a reboot. Choose an unused output directory. [Target setup](../../docs/SETUP.md) · [Target ownership and boot](../../docs/QNX_VM_WINDOWS.md)

```powershell
cmd.exe /d /q /c 'call "%USERPROFILE%\qnx800\qnxsdp-env.bat" >nul && q++ -Vgcc_ntox86_64 -std=c++17 -D_QNX_SOURCE -O2 -Wall -Wextra runtime/route_observer.cpp -o build/gcc_ntox86_64/route_observer'
$local = [Environment]::GetFolderPath('LocalApplicationData')
$ownerConfig = "$local\LoadWise\qnx-vm\rover-8.0.6-v1\operator-local.json"
$proof = 'results/native-recheck-20261124/proof02/proof.json'
$out = 'build/observer-repeat-01'
& "$local\pixi\bin\pixi.exe" run --locked --manifest-path "$local\LoadWise\gazebo-harmonic\pixi.toml" python runtime/run_route_observer.py --owner-config $ownerConfig --proof $proof --observer build/gcc_ntox86_64/route_observer --out $out
python runtime/check_route_observer.py $out --proof $proof
```

The SDK validated a QNX x86-64 ELF. Strict C++17 compilation without the QNX feature macro initially hid POSIX declarations. Enabling the supported declarations with `-D_QNX_SOURCE` produced the retained binary. The guest returned exit 2 and empty output for invalid process IDs. A Gazebo message-descriptor warning appeared during startup in the production environment; both captures completed, produced DART trajectories and passed their wire and motion checks.

Official QNX SDP 8.0 API documentation consulted November 24, 2026 covers cross-process thread CPU clock IDs, reading a clock with a null new-value argument and selecting one thread's procfs status. [ClockId](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/c/clockid.html) · [ClockTime](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/c/clocktime.html) · [DCMD_PROC_TIDSTATUS](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.prog/topic/process_DCMD_PROC_TIDSTATUS.html)
