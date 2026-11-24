# Native four-wheel route recheck · 2026-11-24 UTC

Nine matched Gazebo Harmonic/DART missions used a QNX 8.0.0 x86_64 guest for final motion approval. Every trial generated its own trajectory using a 2 ms physics step, the same 30 kg rigid load mass and 48 kg gross mass. Commands were applied as finite wheel efforts. In the nominal ablation both raised configurations rolled past 60°. Both governed policies docked all three profiles. Each cell below represents one run. The 0.02 s offset-profile difference is a single observation. [All outcomes, telemetry, packet timing and world files](route01/report.md)

| Payload | Nominal | Conservative | Adaptive |
|---|---:|---:|---:|
| Low, centered | Docked, 4.16 s | Docked, 6.62 s | Docked, 4.94 s |
| Raised, centered | Rolled, 2.70 s | Docked, 6.56 s | Docked, 5.94 s |
| Raised, offset | Rolled, 2.64 s | Docked, 6.62 s | Docked, 6.60 s |

The ten physical trials achieved 0.805–0.807 simulated seconds per host second with a requested upper pacing rate of 1.00. Every observed 20 ms control-sample interval exceeded 20 ms of host time; none exceeded 40 ms. The report gives sample counts, host intervals, source-age upper bounds at actuation and QNX producer periods for every trial. The retained sampling frequency supports control-interval measurements. Individual 2 ms physics-step overruns were not logged. [Timing table and measurement definitions](route01/timing.md)

Two subsequent **host-reference** Gazebo smoke runs checked per-step instrumentation on the Windows loopback governor. The second run at `32d8810` kept all 2,710 intervals through settling and docking. The 5.420 simulated seconds took 6.723 host seconds (0.806×). The host interval p50/p95/p99 was 2.507/2.586/2.633 ms, with a 4.718 ms maximum. Two callbacks entered after the previous paced start plus 2 ms, all paced starts were over 2 ms apart, and one gap exceeded 4 ms. The offline verifier recalculates these counters, quantiles and elapsed span from the compressed journal. [First host smoke](host-pacing01/mission.json) · [Host run with raw capture](host-pacing02/mission.json) · [Physics intervals in nanoseconds](host-pacing02/physics_step_timing.csv.gz)

The tenth trial sent SIGTERM to its own native route governor while the rover was moving at 2.743 m/s. The guest supervisor reported wait status 143. Physics advanced, the host actuator lease expired, and finite braking brought the rover to rest. Delivery remained incomplete. On the separate VM freeze trial the host continued advancing its 1-D plant during a 1.202 s confirmed pause, observed finite braking to rest, required a new authorization, and confirmed that the same VM had resumed. [Process termination](route01/raised_offset_adaptive_producer-loss/native.json) · [Mission trace](route01/raised_offset_adaptive_producer-loss/trace.csv) · [Seven freeze checks](freeze01/freeze.json) · [Host-clock pause boundaries](freeze01/pause_window.json)

## Execution and provenance

- The Windows host sourced its installed SDP environment and selected the GCC 12.2.0 `gcc_ntox86_64` q++ target. The generated VirtualBox image reported `QNX / 8.0.0 / x86pc / x86_64`. Hello, 124 starter governor checks, 32 LW1 checks, 39 LW2 checks, route fixtures and receiver supervision executed on this guest. The unchanged starter executable prints the historical words “host only”; the proof records the verified ELF upload, guest command and actual exit. [Compiler and target variants](compiler-ipc.txt) · [Native outputs](proof02/proof.json)
- The closed loops used source `a858e8f0dfe06aff44732898c94c08c75a6c202a`. The target owner compared uploaded and downloaded executables by SHA-256. Each native route receipt binds a fresh run ID, a separate governor and receiver PID, UDP capture, trace and world. The 1-D normal run docked with 0.321 m clearance. The injected transport/freshness run passed all 15 checks, including deliberate planner termination and independent expiry. [First native proof](proof01/proof.json) · [1-D docking](proof01/dock/integration.json) · [Timing and fault results](proof01/faults/integration.json)
- Revision `3aae1a0506a66879cecc496da0c050bde91f9f9f` added the previously missing SEND-blocked fixture. Its `route_governord` SHA-256 matched the earlier physical campaign. The 100 ms guest monotonic request returned ETIMEDOUT at 104 ms with the server stalled before receive, and 100 ms after receive without a reply. Both lie inside the existing 80–500 ms observation interval. Each value has one sample in this suite. These intervals describe the virtual guest. The live receiver's startup and termination checks also passed. [Two distinct IPC witnesses](proof02/proof.json) · [Probe source](../../runtime/reply_probe.cpp)
- Gazebo emitted a DynamicFactory warning about its gz-msgs10 descriptor during the headless trials. The ten trials still captured bidirectional packets, finite forces and DART motion. Full mission outcomes include infeasible samples in successful dockings. Positive mission completion alone does not establish satisfaction of every analytic constraint. [Detailed outcomes](route01/report.md)

## Reproduction

From a clone, inspect the recorded receipts and SHA-256 links with ordinary Python. This invocation passed on Windows.

~~~powershell
.\.venv\Scripts\python.exe results/native-recheck-20261124/verify.py
.\.venv\Scripts\python.exe results/native-recheck-20261124/timing.py
~~~

The native owner used the existing, running, host-only `loadwise-rover` guest. These are the corresponding PowerShell commands, with a fresh output directory for a repeat. The identity file and pinned host key remain outside Git. Supply your own private local configuration on an authorized QNX installation. [Build and boot guide](../../docs/QNX_VM_WINDOWS.md) · [Native proof and dedicated-VM freeze prerequisites](../../docs/TARGET_PROOF.md)

~~~powershell
cmd.exe /d /q /c 'call "%USERPROFILE%\qnx800\qnxsdp-env.bat" >nul && .venv\Scripts\python.exe runtime\build.py --qnx-target gcc_ntox86_64 && q++ -Vgcc_ntox86_64 -std=c++17 -O2 -Wall -Wextra -Iinclude src/governor.cpp tests/governor_tests.cpp -o build/gcc_ntox86_64/governor_tests'
$c = Get-Content -Raw "$env:LOCALAPPDATA\LoadWise\qnx-vm\rover-8.0.6-v1\operator-local.json" | ConvertFrom-Json
$auth = @('--guest', $c.guest, '--user', $c.user, '--identity-file', $c.identity_file, '--known-hosts', $c.known_hosts)
$rev = git rev-parse HEAD
$run = 'build/native-recheck-' + [guid]::NewGuid().ToString('N')
.\.venv\Scripts\python.exe runtime/target_proof.py @auth --arch x86_64 --bundle build/gcc_ntox86_64 --source-revision $rev --qnx-ssh-sha2 --out "$run/proof" --starter-suite --dock --faults
if ($LASTEXITCODE -ne 0) { throw 'Native proof failed' }
$proof = "$run/proof/proof.json"
$px = "$env:LOCALAPPDATA\pixi\bin\pixi.exe"
$mf = "$env:LOCALAPPDATA\LoadWise\gazebo-harmonic\pixi.toml"
& $px run --locked --manifest-path $mf python gazebo_bridge/native_campaign.py @auth --proof $proof --out "$run/route" --include-loss
~~~

The step-timing smoke uses the existing host-built `build/route_governord.exe` and the same Pixi manifest. The `--capture-packets` option also retains the compressed physics interval journal.

~~~powershell
& $px run --locked --manifest-path $mf python gazebo_bridge/network_mission.py --out "$run/host-pacing" --profile low_centered --policy adaptive --scenario mission --capture-packets
~~~

For this externally bounded freeze the owner resolved the registered UUID via `VBoxManage showvminfo loadwise-rover --machinereadable` and used `runtime/freeze_fixture.py @auth --vm-uuid $uuid --proof $proof --out "$run/freeze"` with the project Python interpreter in an exclusive guest session. The runner also checked the guest MAC and running state, and verified restoration after resuming. The published iterations used separate fresh output directories. The recorded two-mode suite was run without `--dock --faults` after the first complete native proof. [Freeze runner](../../runtime/freeze_fixture.py)

## QNX documentation and installed package scope

Sources below were consulted on 2026-11-24. QNX documents a WSL 2/QEMU route for Windows 11 x86_64. On this machine `wsl --list --verbose` reported WSL was absent. The existing Windows SDP + generated x86_64 VirtualBox route delivered the observed guest executions. [Official WSL/QEMU codelab](https://qnx.github.io/codelabs/qsti-qemu-on-wsl/index.html) · [Windows SDP and WSL](https://qnx.software/en/blog/2026/using-qnx-sdp-with-wsl2-on-windows) · [mkqnximage](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/m/mkqnximage.html)

The governor creates a `_NTO_CHF_FIXED_PRIORITY` channel and requires `PROCMGR_AID_PUBLIC_CHANNEL` on a policy-enforced guest. Its timer/pulse dispatch runs at RR priority 10 and the network receiver at 9. Its channels omit `_NTO_CHF_UNBLOCK`, and the receiver arms SEND and REPLY timeouts immediately before MsgSend. With a channel created by `name_attach(NULL, ...)` the kernel can deliver an unblock pulse and the server must handle it to unblock a reply-blocked client. The fixture tests the actual governor's flags. [name_attach](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/n/name_attach.html) · [ChannelCreate](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/c/channelcreate.html) · [TimerTimeout](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timertimeout.html)

The QNX eMudhra advisory applies to self-hosted images. Its system CA threshold is ca-certificates-mozilla 3.131.1-r5 and its pip threshold is 26.2.2. It directs owners of applicable images to update their APK packages, remove curl's independent CA override according to the user's curl configuration, restart an open browser, and verify system, pip and curl separately. The target here was built with mkqnximage 0.6.0.06031T202610011839L. QSC metadata identifies target curl 0.0.2.00446T202407261305L and target OpenSSL 3.0.22.00012T202610012115L. The guest reported curl 8.8.0 / OpenSSL 3.0.22; its APK, pip, Python, Epiphany and the advisory's curl bundle were absent. The healthy endpoint and four advisory endpoints all returned curl code 6 (DNS failure) on the isolated guest. **External TLS trust verification is BLOCKED on this image.** No remedial package change was applied. If the team adopts a self-hosted image for Internet access, repeat the three checks from that image. [Official advisory](https://qnx.software/en/blog/2026/emudhra-ca-issue) · [Guest inventory](advisory-image-inventory.txt) · [Connectivity outcomes](advisory-curl.txt)
