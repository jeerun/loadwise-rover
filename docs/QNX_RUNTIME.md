# Native QNX session and UDP integration

The square route desk uses a dedicated SDP 8 binary. A worker thread answers route requests over Neutrino message passing. Its compiled graph is bound to the factory survey. For an open gate, closed aisle, incompatible station or stale input, the guest returns an ordered route or a hold reason. The host records the reply and elapsed host time separately from the guest decision interval. A different native program controls the moving carrier, latch and hoist at Shipping F. [186 recorded route decisions and source](../results/endurance-v2/square-dispatch/README.md) · [Physical door controller](../runtime/shipping_door.cpp)

The archived LoadWise Rover portal records the SHA-256 of this manual at revision `c3d7676710dca40f732f481d3d1c5b72b9830591`. That version begins with the original session owner and build commands. The current manual also covers the later factory workcells. [Open the exact manual cited by the archived portal](QNX_RUNTIME.c3d7676.md)

## Dispatch and stationary workcells

### Shipping door

The host reports rover and shutter geometry, latch travel and the position of a separately simulated test bar at 50 Hz. The QNX guest owns longitudinal speed, hoist target and lock target. Its intake sends through an unnamed, fixed-priority Neutrino channel. The separate arbiter checks the sender PID and message size before replying. The target needs the public-channel ability for this cross-process connection. `TimerTimeout` bounds the intake's send/reply operation. The Windows host separately times the exchange, applies finite wheel and hoist efforts and holds on expired authority. The model registration includes the Gazebo world and site survey. [Native implementation](../runtime/shipping_door.cpp) · [Target build, deployment and input probes](../runtime/shipping_door.py) [QNX 8.0 channel flags](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/c/channelcreate.html)

The QNX arbiter measured elapsed time around its own decision function using `CLOCK_MONOTONIC`. In the nominal virtual-target run, 1,600 decisions had a median of 716 ns and P95 of 1,096 ns. Over those same exchanges the host measured a 1.407 ms median and 1.722 ms P95 including IPC and transport. These observations describe the recorded VM and workload. Each replay has its own clock distribution and run ID. [Guest and host distributions](../results/endurance-v2/shipping-door/native-audit.json) · [Geometric crossing and independent stop evidence](../results/endurance-v2/shipping-door/clearance.json)

The valid mobile-exchange trial recorded 3,300 **host monotonic** intervals from the start of the station request through the parsed road-governor reply. P50 was 2.62 ms, P95 was 3.67 ms, P99 was 6.26 ms and the maximum was 14.11 ms. The 100 ms host lease expired zero times in this run. The wrong-ID run had 3,300 intervals with P95 of 2.96 ms. The figures include SSH transport and host-side work. Guest CPU time was unmeasured. Verify the distributions with `python -m runtime.mobile_battery_timing --check`. [Raw timing boundaries and distributions](../results/endurance-v2/mobile-battery/timing.json)

On the mobile service carrier, a station process and a route governor execute on the QNX guest. Each of the 3,300 ticks in a run has one answer from each. The station grant enables the host to submit a departure request to the route governor, which computes the final longitudinal limit. The host runs the bounded actuators and a separate command lease. QNX granted release on the registered ID and withheld it on the wrong-ID trial. [Session adapter](../runtime/mobile_battery_qnx.py) · [Native, pose and contact verifier](../runtime/check_mobile_battery_qnx.py) · [Four-wheel mobile station results](../results/endurance-v2/mobile-battery/native-audit.json)

The operator can follow a decision from an actual QNX process to a physical outcome. Each station's build receipt identifies its world, toolchain and downloaded guest executable. The station runners use their own framed host/guest transport. Neutrino message passing takes place inside the guest. [Station selection and replay](../submission/Mixed-Floor-3D.html) · [Independent workcell records](STATUS.md)

| Decision owner | Inspect the implementation | Inspect the physical consequence |
|---|---|---|
| Battery governor | A monotonic timer delivers a 50 ms pulse on a private channel. Intake uses bounded synchronous IPC. The governor checks isolation, withdrawal, index, seat, ID, latch and power feedback before authorizing each operation. [Native process](../runtime/battery_interlock.cpp) | Correct ID obtained departure permission at 10.86 s. An incorrect ID caused 824 consecutive hold replies. A separate real input pause latched `GUEST_TIMEOUT`. [Cross-checked native replies](../results/endurance-v2/battery-exchange/native-audit.json) |
| Lift arbiter | Separate intake and arbiter processes exchange the four-tire support mask, position, speed and requested shelf height. [Lift process](../runtime/floor_lift.cpp) | The loaded vehicle rose 635 mm. The out-of-range case boarded, settled and remained at rest. [Native runs and half-step comparison](../results/endurance-v2/floor-lift/report.json) |
| Arm travel and release governor | Native request/reply checks contact freshness, bilateral grasp, lift clearance and receiving support. [Arm governor](../runtime/outbound_arm_qnx.cpp) | The free workpiece traveled between nests twice. The jammed trial received zero travel grants. [Arm audit](../results/endurance-v2/outbound-arm/native-audit.json) |

The separate status-device experiment covers resource-manager reads and isolation of a slow observer. The moving-controller-loss trial covers the host's command expiry when the QNX producer stops. [Read the QNX status device](QNX_STATUS_LAB.md) · [Native motion and failure evidence](ENDURANCE_NATIVE.md)

**Owner:** QNX role. This role owns the single target session and the target evidence directory. The Windows build exercises the common decision state machine and nonblocking UDP path. The Windows-hosted QNX compiler built all nine x86-64 guest programs, including the native IPC fixtures. Trial04 executed the programs on a QNX 8.0.0 x86-64 VirtualBox guest and completed finite docking and fault runs. [QNX compiler receipt](../results/qnx_crossbuild/native-check-fix/build.json) · [Guest proof](../results/qnx_native/trial04/proof.json) · [Native proof runner](TARGET_PROOF.md)

## Reproduce the host evidence

From a bootstrapped checkout in PowerShell, use unused output directories. Build output and protocol check results are recorded in [build-windows.txt](../results/runtime-v1/build-windows.txt). The loopback runs start separate C++ governor and Python planner processes.

```powershell
.\.venv\Scripts\python.exe runtime/build.py
.\.venv\Scripts\python.exe runtime/integration.py --scenario mission --out build/udp-docking
.\.venv\Scripts\python.exe runtime/integration.py --out build/udp-faults
```

The ordinary trial uses a 3.2 m straight approach. Completion requires the rover to stop within 0.25–0.42 m of the obstacle at a speed ≤0.03 m/s. The fault trial holds the obstacle 100 m downrange, so checks evaluate intervention and recovery. It advances the same 20 ms finite actuator model throughout. Open integration.json for each predicate and trace.csv for per-tick observations, commands, speeds and causal sequence IDs. Host times vary with scheduler load. The host-pause injection stops simulation for 260 ms then requires braking on the first subsequent actuator step. Its scope is a software simulator whose body also pauses. [Docking](../results/runtime-v1/windows-docking/integration.json) · [Fault trial](../results/runtime-v1/windows-fault-production-loss/integration.json)

## Supported development route

Use the Windows x86-64 SDP cross-toolchain and a generated **VirtualBox x86-64** guest. The QNX 8.0.6 host list covers Windows 11 x86-64. Its image generator documents VirtualBox/VMware on Windows and QEMU on Ubuntu. The QNX Everywhere QSTI for QEMU is a separate Ubuntu setup. The target image here is generated with mkqnximage. Select 8.0.6 if entitled and available. The November 12 release notes require Software Center 2.0.4 or later, Add Installation, and a new baseline with Conservative update policy. [8.0.6 host requirements](https://developers.qnx.com/developers/docs/relnotes8.0/com.qnx.doc.release_notes/topic/8.0.6_prod_release_notes/8.0.6_rn.html) · [mkqnximage](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/m/mkqnximage.html)

1. Sign in to the intended myQNX account in the browser, accept the applicable QNX Everywhere license and deploy it to the account that will run the toolchain. Install the Windows QNX Software Center and sign in there. In Software Center select SDP 8.0 (com.qnx.qnx800), the entitled 8.0.x release and x86-64 tools/target components for the generated VM. Record exact installed version/build IDs privately then copy only non-sensitive version strings to the run manifest. [License access](https://www.qnx.com/products/everywhere/) · [SDP installation](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.qnxsdp.quickstart/topic/install_host.html) · [Software Center downloads](https://www.qnx.com/download/group.html?programid=29178)
2. Configure an isolated VirtualBox host-only network with DHCP. Use the official base VirtualBox package and the machine's actual virtualization capabilities. Keep licensed image output outside Git. Create an empty, dedicated image directory in a nonsynchronized location. [VirtualBox network preparation](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/m/mkqnximage.html)
3. Use the installed SDP's actual qnxsdp-env.bat in a **cmd.exe** session. Locate it from the installation path shown in Software Center. The examples below describe the Windows SDP and image-generation route. The verified compiler commands and output are in the cross-build receipt. Replace capitalized paths with actual local values.

```bat
call "ACTUAL_SDP_INSTALL\qnxsdp-env.bat"
where q++
q++ --version
q++ -V
cd /d "ACTUAL_EMPTY_IMAGE_DIRECTORY"
mkqnximage --type=vbox --arch=x86_64 --build
mkqnximage --run
mkqnximage --getip
```

Collect the guest's uname -a and ifconfig output at its console. Verify the architecture agrees with the installed compiler target. Record the image generator version, VM settings, actual address and bounded run ID with the experiment. A network address from an example cannot identify this guest.

## Windows target preflight

The generic host preflight in scripts/host.py builds a portable compiler probe. Run runtime/qnx_preflight.py alongside it to inspect the Windows cross-development route. The preflight displays only versions, architectures, counts and status. Its default run sends no guest network traffic. On this machine QNX Software Center 2.0.4 answered its offline CLI version query and completed its local profile query. VBoxManage 7.2.22 answered its version query. It reported zero running VMs at the time of the receipt. That historical receipt predates SDK installation. A later sourced SDP produced all nine target programs. [Cross-build](../results/qnx_crossbuild/compiler.txt) · [Original preflight](../results/qnx_preflight/windows.json) · [Negative checks](../results/qnx_preflight/negative_checks.json)

```powershell
.\.venv\Scripts\python.exe runtime/qnx_preflight.py --out build/qnx-preflight.json
```

The preflight checks the documented QSC CLI installation, PATH, and the local Software Center profile inventory when available. It asks qnxsoftwarecenter_clt for its version and installations in offline mode. It searches for qnxsdp-env.bat in sourced SDP roots, discovered profile directories, compiler ancestors and standard qnx8* install locations. Multiple detected installations require an explicit selection. Entitlement is a separate myQNX user action. The preflight does not query license keys, account records or activation material. [QSC command-line reference](https://www.qnx.com/developers/docs/qsc/com.qnx.doc.qsc.user_guide/topic/commandline_qsc.html)

For a nondefault SDP location, supply --sdk with the actual installed directory from Software Center or its qnxsdp-env.bat. The program sources that batch file in a fresh cmd process, verifies that the resolved q++.exe resides below the selected SDP, and requires gcc_ntox86_64 in the actual compiler target listing. The guest argument requires the address of a running target. Use the actual guest address obtained from its console or mkqnximage. Supply --guest-user only for an authorized account whose host key is already trusted in the local SSH client.

```powershell
.\.venv\Scripts\python.exe runtime/qnx_preflight.py --sdk 'ACTUAL_SDP_ROOT' --guest ACTUAL_GUEST_IPV4 --guest-user ACTUAL_GUEST_USER --require-ready --out build/qnx-preflight.json
```

An address alone permits one bounded TCP connection to the specified SSH port. An open port yields tcp_reachable_identity_unverified. The additional account argument enables a noninteractive uname identity query using strict host-key checking. The selected target must report QNX 8.x and x86_64. The --require-ready option returns exit code 1 until the selected compiler target, VirtualBox CLI and compatible guest identity all verify. Exit code 0 authorizes the next proof attempt. A successful native Hello, compiler and governor outputs, and the actuation trace still establish the actual execution evidence.

Five Windows checks exercised a nonexistent SDP environment, repeat output, protection of unrelated files, a guest account supplied without an address, and a loopback listener before and after closure. The local listener verified connectivity and could never qualify as QNX. The recorded JSON contains no usernames, absolute install paths, guest addresses or VM IDs.

## Native proof runbook

For an authorized guest with a verified address and SSH identity, the [target proof runner](TARGET_PROOF.md) collects the build fingerprints, checks the guest OS and architecture, runs the native fixtures and optionally drives a finite-plant docking mission. The manual sequence below can also be executed at the guest console.

The first build used f2413c10cdd758842cfff756c0c537591a55918b. The native qualification build used 8be76ca62501e6b13e21f93643dcc7fd6b871168 and QNX q++ GCC 12.2.0 on Windows x86-64. In the sourced environment, run these commands from the repository root after confirming gcc_ntox86_64 is listed. The builder passes -std=c++17 -D_QNX_SOURCE to q++, explicitly selects the requested target, and links the UDP executable with libsocket. It compiles Hello, the legacy CLI, protocol checks, the timeout fixture, route_governor, governord, route_governord and route_checks. It also copies the route CLI input corpus. [QNX compiler target and feature flags](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/q/qcc.html)

```bat
git rev-parse HEAD
git status --short
.venv\Scripts\python.exe runtime\build.py --qnx-target gcc_ntox86_64
```

Record compiler stdout/stderr and a SHA-256 digest of each output. Use scp with the verified address and authorized guest user to copy the eight normal executables, the separate receiver_startup_probe fault-injection binary, route_cases.txt and receiver_supervision_test.sh under build/gcc_ntox86_64 into one writable guest directory. Set execute permissions on the binaries there. Keep proprietary libraries and images on the target. In the guest directory, capture stdout, stderr and each exit code. Use a unique evidence directory for each trial.

```sh
uname -a
./hello_qnx
printf '%s\n' '0.2 20 1.2 18 30 200 .9 .12 .25 0 0 .18 30' '2 .4 1.2 18 30 200 .9 .12 .25 0 0 .18 30' '0.2 20 1.2 18 30 200 .9 .12 .25 .2 0 .18 30' 'bad' | ./governor_cli adaptive
./protocol_checks
./route_checks
./route_governor < route_cases.txt
./reply_probe
sh receiver_supervision_test.sh receiver-supervision-first-run
./governord ACTUAL_GUEST_IPV4 47910 UNIQUE_RUN_ID adaptive
```

In the route CLI corpus the first three lines request the same 0.95 m radius turn for low/centered, raised/centered and raised/offset respectively, all at 48 kg. The next three use LWSTEER1 with the same requested curvature and acceleration history. On Windows the returned TURN speed targets were 2.013667, 1.309223 and 0.990493 m/s. The steering bounds were 1.052632, 0.657933 and 0.376580 inverse metres. Record actual guest outputs next to the host reference. For this fixed corpus require matching reasons/flags and numeric agreement within 1e-8 in the stated units (well above printed rounding, well below meaningful control resolution). Trial04 recorded all six outputs from the QNX route executable, within the declared numeric bounds. The live LW1 UDP daemon currently governs longitudinal speed for its straight-run scope. [Route inputs](../runtime/route_cases.txt) · [Host reference](../results/runtime-v1/route-cli-host-reference.txt)

The four governor_cli lines should produce CLEAR, BRAKE, STALE_SENSOR and INVALID. The last command should publish READY with the bound port, run ID, governor PID and receiver PID. Record the real process listing/priorities using pidin from another guest shell. On the host, point the bridge at the UDP endpoint reported by the running service, with the same policy and run ID. The remote path labels the evidence **external**. Match target process logs and binary digests to prove the external service was QNX. Arm only one host bridge per run.

```bat
.venv\Scripts\python.exe runtime\integration.py --remote ACTUAL_GUEST_IPV4:47910 --run-id UNIQUE_RUN_ID --scenario mission --out results\ACTUAL_MISSION_RUN
```

Stop governord before resetting the host. Start a new service and host experiment with a **new run ID** and run the fault sequence by omitting --scenario mission. In remote mode the scheduled final event simulates loss of the external link. Test actual VM freeze or target service termination separately during an active moving run. Save the outgoing state journal, last correlated command, host lease-expiry brake, VM console/process evidence, and post-restart two-state rearm. Use the physical and integration gates to decide scope. Do not promote the native gate for host-only traces or a cross-build.

## Native isolation and timing

The receiver and final governor are separate guest processes. Before starting a timer the single-threaded parent creates a public channel and forks a UDP receiver. The receiver attaches using the parent's actual PID and chid, processes one bounded datagram, and uses MsgSend with a 10 ms send/reply timeout. The governor uses MsgReceive/MsgReply and accepts state only from its receiver PID. QNX-local frame layout is confined to two copies of the same executable. The network carries the explicit text records in [PROTOCOL.md](PROTOCOL.md).

The governor requests SCHED_RR priority 10. The receiver requests priority 9. Timer pulses at priority 10 on CLOCK_MONOTONIC request decisions every 20 ms. _NTO_CHF_FIXED_PRIORITY suppresses sender-priority inheritance. The governor never calls MsgSend to the receiver or planner. The periodic path owns the final velocity target and sends a nonblocking UDP datagram. The target does not perform blocking log writes per tick. The host records received command sequences and guest monotonic elapsed times. Gaps can indicate packet loss or scheduling variation. A guest VM can pause indefinitely, so timing claims require actual measurements and the independent host lease. [Periodic pulse example](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timer_create.html) · [Priority settings](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/s/sched_setscheduler.html)

The public channel needs PROCMGR_AID_PUBLIC_CHANNEL under the deployed security policy. Use only permissions granted by the image/target owner. Both peers execute in the same authorized guest account. Unrelated requests are rejected. The channel omits _NTO_CHF_UNBLOCK. With that flag, a reply-blocked client timeout requests an unblock pulse that a stuck server may never process. The default channel created by name_attach(NULL, ...) sets the flag and also needs disconnect handling. There is no pathname registration in this runtime. The server must tolerate a failed late reply after the caller times out. [name_attach](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/n/name_attach.html) · [ChannelCreate](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/c/channelcreate.html) · [TimerTimeout](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timertimeout.html)

The reply_probe fixture uses the same channel flags. A child writes an independent pipe marker after MsgReceive and then hangs without replying. The parent arms a 100 ms timer across both blocking states. Pass requires the marker, ETIMEDOUT and 80–500 ms measured guest elapsed time. The wide tolerance distinguishes a real timeout from the child's three-second cleanup alarm. Trial04 measured 101 ms with errno and ETIMEDOUT both 260, after the receive marker. This is the observed guest timeout in one VirtualBox run. [Native fixture output](../results/qnx_native/trial04/proof.json)

The target's security policy must permit `PROCMGR_AID_FORK` for the two-process services and fork-based probes. The receiver attaches to its parent's public channel using a side-channel connection after the fork. Even a successful `ConnectAttach` can defer resolution until first use. The receiver sends a one-byte readiness message with the same bounded send/reply states as data. The parent announces READY only after replying successfully to that marker from the expected child. The existing timer checks a two-second startup deadline and polls `waitpid(child, ..., WNOHANG)` on each periodic tick. A hung live receiver lets the independent governor age out state. A receiver that exits is reaped and terminates the service with a diagnostic. The host then brakes on lease expiry; restart both sides with a fresh run ID. [QNX fork and required ability](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/f/fork.html) · [QNX connection semantics](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/c/connectattach.html)

The native `receiver_supervision_test.sh` runs two separate cases. The test-only `receiver_startup_probe` exits its receiver with status 23 before the handshake. The parent must report that status and exit without READY. The second case starts the production `governord`, verifies the reported governor PID and receiver handshake, terminates that specific receiver, and requires the parent to detect and report the signal and exit nonzero. The test retains independent logs and allows five one-second checks per phase to bound the test harness. This polling limit does not measure QNX response time. The shell syntax and unchanged host network path were checked on Windows. On QNX, trial04 observed exit 23 before readiness and signal 9 after killing the authenticated live receiver. Both supervision cases passed. [Native process evidence](../results/qnx_native/trial04/proof.json)

## Simulator client

runtime/wire.py exposes GovernorLink for a real-time-paced process. Construct it with the verified IPv4 endpoint, run ID and one known profile. Call exchange at each actuator update using current simulation tick/time, original observation time, host monotonic sample/planner production times, declared speed, clearance, nominal speed and resume generation. Apply the returned target with bounded forces and retain the reason and correlated sequence. The same code handles the host docking trial and the host-expiry tests. For a faster-than-real-time offline experiment use the synchronous simulation runner. The real-time freshness model is specified in [PROTOCOL.md](PROTOCOL.md).


## Gazebo straight-docking and producer-loss runs

After the Gazebo Harmonic setup, the following two commands were exercised with the Windows Pixi environment. Use fresh output directories. The service owns the longitudinal target. The host applies up to 120 N positive drive or 200 N braking spread across four simulated wheel torques. The host checks expiry at every 2 ms physics substep. State/command exchanges run at 20 ms simulation intervals paced using host monotonic time. The criterion is crossing a **virtual chassis-reference docking plane**. Physical obstacle collision is unobserved in these two runs.

```powershell
$pixi = Join-Path $env:LOCALAPPDATA 'pixi/bin/pixi.exe'
$manifest = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/pixi.toml'
& $pixi run --manifest-path $manifest python runtime/gazebo_stop.py --scenario mission --out build/gazebo-udp-dock
& $pixi run --manifest-path $manifest python runtime/gazebo_stop.py --scenario producer-loss --out build/gazebo-udp-loss
```

The headless environment emitted a gz-msgs DynamicFactory descriptor warning. The loaded physics bindings returned poses, velocities and wheel observations for these tests. The first run reached the dock at 0.305 m clearance and 0.027 m/s. The second ended the local C++ governor while the rover was moving and kept sending state. Independent host expiry applied finite braking and the rover stopped at 1.441 m clearance. The full turn-route policy comparison uses its separately versioned route interface. [Physical docking trace and checks](../results/runtime-v1/gazebo-mission-1/gazebo_udp.json) · [Physical loss trace and checks](../results/runtime-v1/gazebo-producer-loss-1/gazebo_udp.json)

To repeat either trial with the compatible guest service after native qualification, append --external ACTUAL_GUEST_IPV4:47910 --run-id UNIQUE_RUN_ID to the Pixi command and match the server's policy. The LW1 finite 1-D native loop is verified in trial04. These two Gazebo straight-track commands have separate Windows evidence. For an external producer-loss test the target owner must terminate the actual service at the printed fault cue and record its process/VM log. A host loss observation alone cannot identify which remote component failed.


## Full route on a guest

For the curved Gazebo route, launch route_governord in the guest with the chosen profile-aware policy, then run the LW2 network mission on the simulation host. The route service shares the C++ route envelopes and QNX timer/IPC code with the tested host path. Its wire responses carry final curvature and signed acceleration as well as the target speed and limits. Use two fresh run IDs for the ordinary and fault cases. The cross-build produced the x86-64 route daemon. Ten native LW2 trials joined the issued command, original state packet, guest timer, process identity and binary digest. The matrix includes all three profiles, each policy and an actual native producer termination. [Native Gazebo outcomes](../results/qnx_curved/report.md) · [Producer termination](../results/qnx_curved/raised_offset_adaptive_producer-loss/native.json) · [Route protocol and commands](ROUTE_NETWORK.md)


## Full VM suspension

The dedicated VirtualBox freeze fixture revalidates the guest identity, ELF and VM network-adapter binding, then pauses the VM while an independent Windows actuator keeps running. In the second trial the host applied expiry starting at tick 44 and reached rest at tick 91. All seven predicates passed. The original generation remained latched on restoration. A fresh generation restored 0.6 m/s motion by tick 143. The recorded host-monotonic pause-confirmed to resume-request interval was 1.203 s. These results concern the finite 1-D host plant driven by the LW2 service. [Procedure and first failed predicate](TARGET_PROOF.md#dedicated-vm-freeze-fixture) · [Successful freeze receipt](../results/qnx_freeze/trial02/freeze.json) · [Packet record](../results/qnx_freeze/trial02/packets.csv.gz)
