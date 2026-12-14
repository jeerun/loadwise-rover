# LoadWise Rover

**[Open the factory map](https://loadwiserover.com/)** and choose **Try all 5 robots**. Verify the five destinations, then select **Send 5 orders → Expand map**. The [guided tour](https://loadwiserover.com/?tour=1) covers vehicle cameras and recorded QNX decisions.

**Submission video** · Use the separate 1080p `LoadWise-Factory-Relay.mp4` (2:58.04). In the [opening shift](../results/web-sweep/one-map/Map.jpg), five robots make four deliveries and one empty Scout visit. The [reach truck](../results/web-sweep/reach-balance/) lowers a high load and hands it to PT1 in a browser simulation. Compare two measured stops, a separate QNX travel hold and the traffic fault. The [closing QR](../results/web-sweep/one-map/TryIt.jpg) opens the factory map. [English captions](../results/web-sweep/reach-balance/relay/LoadWise-Factory-Relay.srt) · [Upload file check](../results/web-sweep/reach-balance/relay/verified.json)

The offline kit includes an earlier film showing dispatch and the separate pickup experiment. [Rack Dispatch (2:16)](LoadWise-Rack-Dispatch.mp4) · [English captions](LoadWise-Rack-Dispatch.srt) · [Film sources](LoadWise-Rack-Dispatch.json)

**Tagline.** A supervised set of QNX 8.0 processes grants every vehicle motion and machine permission in a simulated factory. In the registered runs, the shift's orders still completed after any one of these: a `kill -9` of the door cell, the traffic manager or the gateway; a 2 s SIGSTOP of the traffic manager; a 1 s loss of one vehicle's observations; a door obstruction; or forged frames. The supervisor itself was not killed; its services end when it is gone.

**Category.** Robotics & Medical.

## A supervised QNX 8.0 process set runs the factory

LoadWise Factory Control (LWFC) runs the Transfer Court factory: five vehicles, the Shipping F door, the West lift and the Production B conveyor. Five QNX programs run as seven processes on a QNX 8.0.0 guest. `lwfc_super` (SCHED_RR 30) spawns and supervises:

- `lwfc_traffic` (22), which handles orders, routes, zone leases, interlocks and ESTOP;
- three `lwfc_cell` interlock processes (20, 20 and 18);
- the UDP gateway `lwfc_gw` (15);
- the `/dev/lwfc` resource manager `lwfc_statusd` (10).

The Windows host runs a kinematic plant that moves the vehicles and machines only while the guest's leases last. A separate checker judges each run from records kept on the host and replays the guest's journal bit for bit. A 2:50 English film follows three registered batch-2 runs: the orders, leases and ESTOP of the shift-a run, then a `kill -9` of the traffic manager and its respawn in the traffic-kill run of shift-f, and the forged frames of another shift-f run, followed by the independent check with the batch-1 FAIL. Every QNX frame in it is recorded guest output, and every figure it shows or speaks is bound to its file. Two narrated lines say more than the code: `lwfc_statusd`, the resource manager, serves any local process that its file modes allow and runs each request at that client's priority, and only `lwfc_traffic` and the cells check senders against `lwfc_super`'s roster ([known limits of the film](../results/lwfc/film/README.md#known-limits-kept-in-the-film)). [LoadWise Factory Control film](LoadWise-Factory-Control.mp4) · [English captions](LoadWise-Factory-Control.srt) · [How it was made and checked](../results/lwfc/film/README.md)

<details>
<summary>Earlier text of the film sentence (December 1, before the independent review of the film)</summary>

A 2:50 English film follows one registered batch-2 shift from orders to ESTOP, a `kill -9` of the traffic manager and its respawn, and the independent check with the batch-1 FAIL; every QNX frame in it is recorded guest output, and every figure it shows or speaks is bound to its file.

</details>

### Registered results, December 1, 2026

The plan, both shifts, the fault matrix and the five QNX executables were registered at 12:02:11 UTC, before the first registered run ([plan](../results/lwfc/plan.json)). **In the headline batch (12:42–13:16 UTC), all 9 registered runs passed.** They were a 600 s shift with 12 of 12 orders and an ESTOP, and eight fault cases that each completed 4 of 4 orders. An earlier registered batch (12:03–12:37 UTC) passed 8 of 9. Its gateway-kill run failed the 500 ms lease-expiry limit, with 894 ms counted, because the runner's 15.625 ms host clock gave the new gateway's first replies the same timestamp as its READY. That FAIL stays recorded, and the repeat used a 100 ns clock. [Full registered report, both batches](../results/lwfc/README.md)

| Fault or event (on the QNX guest, or injected by the host plant where marked) | Batch 2, measured on the host clock | Limit |
| --- | --- | --- |
| ESTOP written into `/dev/lwfc/control` during the 600 s shift | fleet at rest within 699.1 ms; 12 of 12 orders done | 1,500 ms |
| `kill -9` of the door cell during a crossing request | door commands resumed, longest gap 700.4 ms; respawned, DEATH to READY 586 ms on the guest clock | 3,000 ms |
| `kill -9` of the door cell with a vehicle on the gate | the crossing completed; longest door command gap 701.5 ms | 3,000 ms |
| SIGSTOP of `lwfc_traffic` for 2 s | fleet at rest within 686.1 ms; moving again 280.3 ms after SIGCONT | 1,500 ms; 10,000 ms |
| `kill -9` of `lwfc_traffic` | fleet at rest within 1,088.0 ms; 2,539 journal lines recovered, both incarnations replayed bit for bit; moving again 1,388.0 ms after the kill was sent | 2,500 ms; 15,000 ms |
| `kill -9` of `lwfc_gw` | every vehicle lease expired 291.6 ms after the kill, the cells' by 291.8 ms; re-paired after 610.7 ms | 500 ms; 5,000 ms |
| host plant: one vehicle's observations stop for 1 s | that vehicle at rest within 400 ms; no other vehicle held as stale | 1,000 ms |
| host plant: an obstruction while the door closes | door_f commanded OPEN 82.1 ms after the obstruction; next CLOSE command 3,082.2 ms after it cleared | 400 ms; at least 2,900 ms |
| host plant: 7 forged frames, including from a second UDP socket | 0 replies | 0 |

Across all 18 registered runs, 88 of 88 orders were done. The checker found 0 lease, permit, interlock or separation violations, and 402,383 journal lines replayed with 0 mismatches. The host's CPU load, recorded once a second, had a median of 3.08–4.83 %. The guest's `pidin info` reads QNX 8.0.0, 2 processors and 1,023 MB.

**Limits.** The QNX guest is a VirtualBox virtual machine. The vehicles and machines are a host kinematic model, not physics. There is one factory site, and nothing ran on hardware or is certified. Timing is not hard real time. On the guest clock, the cells' 20 ms timers had p95 21.05–44.70 ms across the 18 registered runs. In three runs each cell process that ran to the end had 403–651 overruns (timer intervals longer than 30 ms), for a reason not identified. Host load was recorded (p50 3.08–4.83 %) but not controlled. Only the door cell, `lwfc_traffic` and `lwfc_gw` were killed; `lwfc_super`, `lwfc_statusd` and the lift and conveyor cells were not.

### Try it offline

1. Open [Fleet-Orders.html](Fleet-Orders.html), the factory control room. Press **Send delivery**: the fleet assigns a vehicle to the prepared task, a 33 kg pallet for Shipping F, on a route that QNX admitted. The page replays recorded QNX route decisions and schedules vehicle motion in the browser.
2. **What QNX controls** in its header, or **See the QNX proof** in its strip, opens [QNX-Coverage.html](QNX-Coverage.html). Its first area, **Factory control (LWFC)**, covers the registered shift; the other areas list QNX responsibilities from the earlier studies. Each entry gives its decision and the digests of its records.
3. In the control room, **Registered QNX shift** (**QNX shift** on a phone), **replay that shift** under **What runs where** and **Evidence → Replay a registered QNX shift (LWFC)** open [Factory-Control.html](Factory-Control.html#incident) at its first incident. It replays registered run `shift-a-20261201t124203z` (batch 2, checker PASS): the Transfer Court map with the plant's recorded poses, and every `lwfc_traffic` journal decision, verbatim, with its pid and guest `CLOCK_MONOTONIC`. It also shows the cell states, the supervisor events and the run's own `/dev/lwfc`, `pidin`, `pidin info` and `slog2info` output. Its Source section says what each group of linked files was compared with: the programs and headers with the run's build receipt, the host scripts with `run.json`, and `plan.json` with the registration that the run's `check.json` and build receipt confirm. The page tools and notes are linked as this tree and are not part of the run. The raw files of every registered run are in [results/lwfc](../results/lwfc/README.md).

<details>
<summary>Earlier text of steps 1–3 (December 1, before the replay of the registered run was linked from the control room)</summary>

1. Open [Fleet-Orders.html](Fleet-Orders.html), the factory control room. Select a vehicle and dispatch it on the factory map. The page replays recorded QNX route decisions and schedules vehicle motion in the browser.
2. From there, **What QNX controls** opens [QNX-Coverage.html](QNX-Coverage.html). It lists QNX responsibilities from the earlier studies, each with its decision and the digests of its records. It does not yet cover LWFC, whose evidence is in [Factory-Control.html](Factory-Control.html) (a pilot replay) and [results/lwfc](../results/lwfc/README.md).
3. Open [Factory-Control.html](Factory-Control.html) for LWFC itself. It shows the Transfer Court map with the plant's recorded poses and every `lwfc_traffic` journal decision, verbatim, with its pid and guest `CLOCK_MONOTONIC`. It also shows the cell states, the supervisor events and the run's own `/dev/lwfc`, `pidin` and `slog2info` output. It replays the development pilot dev-504ed3 of November 28 (build D), not a registered run. The raw files of the registered runs are in [results/lwfc](../results/lwfc/README.md).

</details>

### Evidence of QNX use: LWFC

- **Supervision.** [`runtime/lwfc/lwfc_super.cpp`](../runtime/lwfc/lwfc_super.cpp) starts each process with `posix_spawn` at an explicit SCHED_RR priority. It learns of each death from `procmgr_event_notify(PROCMGR_EVENT_PROCESS_DEATH)`, with an event registered by `MsgRegisterEvent`, and reaps it with `waitpid`. It respawns after 0.5, 1 and 2 s, and latches OUT_OF_SERVICE after 3 deaths in 60 s.
- **Message passing.** [`lwfc_traffic.cpp`](../runtime/lwfc/lwfc_traffic.cpp) and [`lwfc_cell.cpp`](../runtime/lwfc/lwfc_cell.cpp) attach their names with `name_attach` on `_NTO_CHF_FIXED_PRIORITY` channels and serve requests with `MsgReceive` and `MsgReply`. Every `MsgSend` from [`lwfc_gw.cpp`](../runtime/lwfc/lwfc_gw.cpp), the cells and [`lwfc_statusd.cpp`](../runtime/lwfc/lwfc_statusd.cpp) is bounded by `TimerTimeout`. The services accept requests only from the pids that `lwfc_super`'s roster names.
- **Timers.** `SIGEV_PULSE` timers on `CLOCK_MONOTONIC` are armed at 50 ms (traffic) and 20 ms (cells), and `ClockCycles()` period statistics record what the guest delivered (see **Limits** above).
- **Resource manager.** `lwfc_statusd.cpp` attaches `/dev/lwfc/fleet`, `cells`, `orders` and `control` with `resmgr_attach`. Orders, ESTOP and RESUME are written into `/dev/lwfc/control` from a guest shell.
- **Logging, privileges and durability.** [`include/lwfc/qnx/qnx.hpp`](../include/lwfc/qnx/qnx.hpp) registers slog2 buffers (`slog2_register`, `slog2f`) and locks abilities with `procmgr_ability`. `lwfc_traffic` writes each journal record before the reply it covers, and calls `fdatasync()` on a batch with a W record first.
- **Build.** `python runtime/lwfc/build_lwfc.py --qnx-target gcc_ntox86_64` uses the QNX SDP 8.0 `q++` (gcc 12.2.0); it gave no warnings and two identical builds. The registered ELF digests are in [`plan.json`](../results/lwfc/plan.json) and in each run's [`qnx-build.json`](../results/lwfc/shift-a-20261201t124203z/controller/qnx-build.json).
- **Output on QNX, in every run folder.** From the headline shift-a run:
  - [`pidin-info.txt`](../results/lwfc/shift-a-20261201t124203z/controller/pidin-info.txt);
  - [`/dev/lwfc` and `pidin` snapshots](../results/lwfc/shift-a-20261201t124203z/controller/snapshot-t132500.txt), this one taken during the ESTOP;
  - [`slog2info.txt`](../results/lwfc/shift-a-20261201t124203z/controller/slog2info.txt);
  - [`super.ndjson`](../results/lwfc/shift-a-20261201t124203z/controller/super.ndjson), with `lwfc_super`'s SPAWN lines and the services' READY and STATS lines on the guest clock (a DEATH and its respawn are in the fault runs, for example [gw-kill](../results/lwfc/shift-f-gw-kill-20261201t130428z/controller/super.ndjson));
  - the [journal](../results/lwfc/shift-a-20261201t124203z/controller/guest/traffic.journal.gz) fetched from the guest.

  The checker's verdict is in [`check.json`](../results/lwfc/shift-a-20261201t124203z/check.json).
- **Security policy, enforced on a separate development guest (demonstration, not registered).** [`runtime/lwfc/policy/`](../runtime/lwfc/policy/) holds a QNX 8.0 security policy written from the code's IPC graph and compiled with `secpolcompile`. On the development guest `loadwise-lwfc-dev`, built by [`runtime/lwfc/lwfc_image.py`](../runtime/lwfc/lwfc_image.py) with `mkqnximage`, the floor's single-type policy was pushed at runtime with `secpolpush` together with three development add-ons from [`runtime/lwfc/image/policy/`](../runtime/lwfc/image/policy/) (sshd's privilege separation, two probe types and io-sock's `network/jailroot`), `lwfc_super` was started with `on -T lwfc_t`, and `pidin -f a_n` listed every LWFC process as type `lwfc_t`. Under that policy, shift-a (12 of 12 orders) and the traffic-kill fault passed the checker. A probe of a type without a connect rule was refused reading `/dev/lwfc/fleet` ("Operation not permitted"), while a probe of a type with that rule was answered. Pushing the floor also showed what it had missed: a derived type for sshd's privilege separation, with a rule and `setuid`/`setgid` for it, and io-sock's `network/jailroot` for `lwfc_gw`'s socket. The registered runs above ran without a policy. *Earlier text of this bullet's middle (pushed at `ed6c9d0`, corrected after an independent review):* "On the development guest `loadwise-lwfc-dev`, built by `runtime/lwfc/lwfc_image.py` with `mkqnximage`, it was pushed at runtime with `secpolpush`, `lwfc_super` was started with `on -T lwfc_t`, and `pidin -f a_n` listed every LWFC process as type `lwfc_t`. Under the policy, shift-a (12 of 12 orders) and the traffic-kill fault passed the checker. ... Pushing it also showed what the policy designed on the host had missed: a derived type for sshd's privilege separation and io-sock's `network/jailroot` for `lwfc_gw`'s socket." [Shifts under the policy](../results/lwfc-policy-shift/README.md) · [Session records](../results/lwfc-dev-guest/README.md) · [Recorded terminal session](../results/lwfc/demo/pages/demo-terminal-policy-20261202t002253z.html)

The project's other QNX work, including the motion governor, the two-carrier aisle arbiter and the scout, is in the two collapsed sections at the end of this entry.

### Host-side tests (host build, simulated time; not QNX evidence)

The registered build's core passed 18,322 of 18,322 core checks and 203 of 203 process-logic checks on the Windows host. A liveness campaign of 26,000 simulated order streams had 0 failed and 0 unsafe streams; 681 streams with an uncleared lease breach ended documented. The `release/rc1` core fails 61 of the 18,322 checks. [LWFC design, rules and tests](../runtime/lwfc/README.md)

### Licences and third-party software

- **QNX.** The QNX SDP 8.0 tools (`q++`, gcc 12.2.0) were used under the owner's QNX non-commercial licence, requested through myQNX and deployed to the owner's own account as [docs/SETUP.md](../docs/SETUP.md#native-qnx) describes. The guest is a QNX 8.0.0 virtual machine under Oracle VirtualBox 7.2.22 ([setup](../docs/QNX_VM_WINDOWS.md), [limits](../results/lwfc/README.md#limits-of-a-virtualbox-guest)).
- **No QNX files are redistributed.** The repository and the kit contain no QNX SDP files and no QNX-built executables. `.gitignore` keeps `build/`, where the QNX builds go, and the SDP folders (`qnxsdp*/`, `qnx800*/`) out of Git. [`scripts/package_submission.py`](../scripts/package_submission.py) builds the kit's source archive from the tracked files and refuses the kit if a member lies in a `qnx800` or `qnxsoftwarecenter` folder, or if a source member has an image, package or binary suffix (`FORBIDDEN_SUFFIXES`, among them `.ifs`, `.qpk`, `.elf`, `.so` and `.exe`) or starts with an ELF or MZ header.
- **The executables that ran.** The five QNX ELFs are identified by SHA-256 in [`plan.json`](../results/lwfc/plan.json) (`registered_build.elf_sha256`) and in each run's [`controller/qnx-build.json`](../results/lwfc/shift-a-20261201t124203z/controller/qnx-build.json). `python runtime/lwfc/build_lwfc.py --qnx-target gcc_ntox86_64` builds them from the sources with an entitled SDP.
- **This project.** [LICENSE](../LICENSE) is the MIT License (copyright 2026 GuardianLab contributors). It covers the project's own code and assets; bundled third-party files keep their own licences. The pages bundle Three.js r160 with its RGBELoader (MIT) and the Barlow Condensed font (SIL Open Font License 1.1), each with its licence ([assets and licences](../docs/ASSETS.md)). They also bundle three CC0 assets from Poly Haven: the Machine Shop 01 light probe by Sergej Majboroda and the Concrete Floor 02 and Plywood textures by Rob Tuytel ([texture licences and digests](../assets/factory-optics/README.md)). The judge site's `NOTICES.txt` credits Three.js and the Poly Haven assets.

<details>
<summary>Earlier entry text (edition of November 25, current until December 1)</summary>

*Note added on December 1, not part of the earlier text: the hosted site was last observed on November 27 and is stale ([release record](../results/endurance-review/factory-square/online/release.json)).*

*Note added on December 7: since December 2 GitHub Pages serves the site from main, and the release record now lists that site's first release, `pages-2026-12-07`: the deployment of commit `564dc7c`, compared file by file with its stage and visited by the five online browser checks. A later change to a registered page makes that release stale until a new one is recorded ([online receipts](../results/endurance-review/factory-square/online/README.md)).*

[Drive the factory online](https://loadwiserover.com/)

Judges can assign loads to five simulated factory vehicles, choose receiving stations and inspect what each robot does at the handoff. For heavy freight, follow a 120 kg pallet between two side bays on the factory floor. Select the occupied doorway and inspect the QNX decision, the braking response and the resumed delivery. Each workcell identifies its own recording and physical scope. [Interactive judge entry](Factory-Photographs.html) · [Follow the pallet](Ground-Freight.html)

**Tagline.** Choose a factory delivery and see how QNX routes the carrier, governs the load and clears the machine at the receiving end.

**Category.** Robotics & Medical. [2:40 demonstration film](Factory-Transfer.mp4) · [English captions](Factory-Transfer.srt) · [Offline factory dispatch desk](index.html#floor)

### What an engineer can do

An operator needs a 30 kg case moved from Outbound E to Shipping F. In a 36 × 36 m virtual factory, select a vehicle and those two stations. An open gate gives the carrier a 6.70 m route. With the gate closed QNX selects a 47.40 m detour. Blocking the east access as well holds the job at origin. Open the separate physical gate replay to see the rover stop, the shutter rise and the mechanical lock engage before the loaded vehicle enters. Each request can be traced to the native decision and its own experiment. [Factory route desk](Factory-Square.html) · [Native planner outcomes](../results/endurance-v2/square-dispatch/report.json) · [Physical gate film](../results/endurance-review/shipping-door/tour/dispatch.mp4)

The floor plan connects the production hall to a packing annex. In a recorded trial one loaded carrier crosses the entrance, a 12 mm cable cover and a 5% ramp while three other loaded vehicles wait in staging. Select a moment on the plan to inspect the request, the native QNX approval, the wheel efforts and the resulting motion. At 02:22 the film follows this crossing from a fixed camera inside packing. [Packing fleet replay](Packing-Fleet.html) · [World, measurements and command trace](../results/endurance-v2/portal-fleet/README.md)

Choose a receiving station on the 3D factory map, lock the case in a low or raised position, choose its lateral offset and set a delivery-time budget. The desk returns the recorded physical outcome for each motion policy. A line-side engineer can see when a faster request saves time, when a deliberately conservative setting suffices and when the carrier rolls over. The station, plant and run identifiers travel with the evidence. [Engineering results](../results/endurance-v2/README.md)

### Where QNX changes the outcome

Our C++ motion governor runs on QNX OS 8.0.0 x86-64. It receives a fresh state and proposed motion, selects permissible speed, curvature and acceleration, and returns a sample-bound command. A Windows host advances the four-wheel Gazebo plant through finite steering and drive torques. QNX timers and native message passing coordinate the receiver and governor. If the producer exits, an independent host lease applies braking while physics continues. A separate QNX process arbitrates two loaded carriers in an aisle, assigning a lane and speed cap to each. [Native code, target identity and build](../docs/ENDURANCE_NATIVE.md) · [Traffic audit](../results/endurance-v2/traffic/native-audit.json)

| Question | Measured result |
|---|---|
| Can the line receive the actual case? | In separate post-dock physical trials, Receiving A took the free case onto its shelf. At Receiving B, contact-dependent conveyor traction moved it onward. The independent case travelled 1.125 m in total and remained supported as the empty rover withdrew. The QNX interlock refused a misaligned shelf and an occupied conveyor. [Station control and solver contacts](../results/endurance-v2/shelf/README.md) |
| Can the raised, right-offset case reach Receiving B? | The nominal carrier rolled at 2.92 s. The payload-aware trial docked at 5.72 s. A 0.5 ms repeat reproduced the nominal rollover and the governed trial docked at 5.78 s. [Matching films](../results/endurance-review/README.md) |
| Does an adaptive policy always deliver sooner? | The fixed conservative and payload-aware trials both docked in 5.72 s for that Receiving B configuration. With a low, centered case the corresponding times were 5.74 and 5.08 s. [All recorded cases, including timeouts](../results/endurance-v2/README.md) |
| Can a second carrier pass without stopping? | On the clear passing bay both loaded vehicles delivered by 11.68 s. The matched stop-and-release trial took 13.44 s. Their closest rolling footprint gap was 0.452 m. Both stopped before entry when the bay was blocked. [Passing-bay film](../results/endurance-review/passing-bay/passing-bay.mp4) · [Native packets and results](../results/endurance-v2/traffic/README.md) |

### What we built during the submission period

The starting project contained a portable C++ braking governor and a one-dimensional simulation. During the submission period the team built the native motion service, vehicle and station physics, two-carrier aisle arbiter, fault and recovery experiments, and offline reviewer desk. The three-policy delivery comparison uses known, secured cargo on level ground. The packing experiment tests one registered 12 mm cover and a 60 mm change in floor height. All vehicle outcomes come from simulation. [Current source and evidence](../README.md) · [Original starter contract](../docs/STARTER_CONTRACT.md) · [Native reproduction](../docs/ENDURANCE_NATIVE.md) · [Source and asset licenses](../docs/ASSETS.md)

The team owner supplies the final public repository and YouTube links at release. The current cut, captions, source receipt and second-machine checks are available for review. [Film source receipt](../results/endurance-film/receipt.json) · [Reviewer walkthrough](REVIEW.md)

</details>

<details>
<summary>Historical submission notes · previous chassis, native diagnostics and GuardianLab evidence</summary>


**Tagline**

QNX decides how fast the same cargo robot can take a turn when its load moves up or to one side.

**Watch the QNX governor.** In the opening warehouse view, the raised-offset rover requests 3.15 m/s. Native QNX command 235 approves 0.99049 m/s. Gazebo measures 0.99282 m/s at that instant. The page replays the physical trial and lets the reviewer inspect the target and the host's original records. [Open the recorded decision](LoadWise-Rover.html#cargo/warehouse) · [Judge's evidence guide](../docs/JUDGES.md)

**Video for review.** In the 166-second English film, 0:30–0:40 shows the QNX guest running compiled code. At 0:40–1:12 the matched native trials compare payload policies. At 1:22–1:40 a reply-blocked client times out on QNX, then a separate experiment shows the host braking when the native producer is stopped. The owner will supply the public YouTube URL at release. [Core Trials](Core-Trials.mp4) · [English captions](Core-Trials.srt) · [Shot sources](../results/core-film/README.md) Beside it, the 2:50 LWFC film shows three registered LWFC runs on QNX 8.0 from recorded guest output; which film is the one for review is the owner's choice. [LoadWise Factory Control](LoadWise-Factory-Control.mp4) · [English captions](LoadWise-Factory-Control.srt) · [Film record](../results/lwfc/film/README.md)

<details>
<summary>Earlier text of the LWFC film sentence above (December 1, before the independent review of the film)</summary>

Beside it, the 2:50 LWFC film shows the registered factory shift on QNX 8.0 from recorded guest output; which film is the one for review is the owner's choice.

</details>

**Try a second decision.** Change the declared rack in **Compare loads** to see how the benefit varies across the three paired trial blocks. The same guest also approves steering and speed from an RTX-generated proposal in a separate Isaac Sim short bend. [Payload comparison](LoadWise-Rover.html#cargo/loads) · [GPU proposal and native reply](../results/gpu-proposal/audit.json)

**Category**

Robotics & Medical

**Native diagnostics and tutorial.** An independently scheduled QNX process reads the receiver and governor's CPU clocks and procfs thread status while a four-wheel trial runs. The two observations can be traced back to the target PIDs, the run's packet capture and the applied wheel commands. The team's QNX 8.0 tutorial uses a second vehicle to teach reading a resource manager and distinguishing observer loss from governor failure. Public URLs can be supplied after owner-authorized release. [Kernel and physical records](../results/qnx-route-observer/README.md) · [Status-device codelab](../docs/QNX_STATUS_LAB.md)

**Development during the submission period.** The team started with the supplied MIT-licensed GuardianLab braking governor, a one-dimensional plant and historical host experiment records. Work recorded from November 23 onward added native QNX 8.0 execution and IPC, the versioned route protocol, finite Gazebo wheel actuation, matched payload trials, real process and guest faults, pose-based replay and this operator workflow. Development used AI-assisted implementation and debugging. The tracked code, run receipts and source attributions are available for team review. [Original kickoff](../docs/kickoff.json) · [Native implementation and receipts](../results/native-recheck-20261124/README.md) · [Assets and attribution](../docs/ASSETS.md)

## The problem

A delivery operator moves a 30 kg box from the deck to a higher rack. The inventory system still reports 30 kg, yet a fast turn can now lift the wheels. A controls engineer needs to decide which route speed to approve and explain that decision to the people changing the rack.

People who drive loaded trucks die this way. In the 1991–1992 U.S. census of fatal occupational injuries the largest class of forklift deaths was an overturned truck: 41 of 170. From 2011 to 2017 forklifts were involved in 614 worker deaths in the United States, and in 9,050 injuries with days away from work in 2017 alone. Driverless trucks and mobile robots now take over this work. The International Federation of Robotics counts 117,500 professional service robots sold for transportation and logistics in 2025, and ISO 3691-4 sets safety requirements for driverless industrial trucks. Those figures describe trucks driven by people. No tip-over rate for driverless trucks was found. [Sources and their limits](../docs/SOURCES.md#who-this-is-for--checked-2026-11-23)

An engineer needs to know whether requested motion suits the declared load, even when the planner is late. A periodic governor on QNX computes its own decision from the latest valid state. Normal actuation requires the guest's reply. If new commands stop arriving, the host lets its lease expire and applies finite braking while its physics loop continues.

## What we built

LoadWise Rover lets the engineer select a known rigid payload, inspect its geometry and run a delivery. The same virtual rover follows a straight, a quarter turn and a final docking segment. The operator can compare a nominal ablation, a conservative policy valid for all three admitted loads and an adaptive policy for the selected rack. GuardianLab preserves failures, reduces their triggering conditions, replays them and exports the evidence.

In the three-dimensional replay, the blue chassis, four wheels and cargo follow Gazebo's measured poses. The team also supplies four editable STEP assemblies, including the empty rover used for calibration. The 30 kg box center moves from 0.34 m to 0.96 m above the floor. The offset configuration shifts the box 0.13 m to the right.

The team extended the supplied GuardianLab C++17 braking baseline with native QNX services, Gazebo wheel dynamics, profile-aware control, CAD export and an operator console. AI tools assisted implementation, experiments and documentation. The motion decisions come from the declared control equations.

## Try the decision yourself

**The blind crossing.** The same loaded forklift approaches a moving cart twice with a 45 cm visibility limit. The normal approach contacts the cart. A map-based request limits the speed to 0.40 m/s before the crossing. On that trip the forklift comes to rest, keeps the pallet raised, waits for five fresh clear observations and docks in 26.42 s. With the cart parked the same change costs 3.80 s. Four native and four finer-step host trials bound the claim to this fixture. [84-second field test](Blind-Corner-Field-Test.mp4) · [Offline challenge](Blind-Corner.html) · [Measured limits](../results/blind-corner/README.md)

In [Aisle Crossing](Aisle-Crossing.html), compare three QNX-governed trips with the raised free pallet. The parked-cart reference docked at 19.52 s. With early visibility, the rover stopped, kept a minimum sampled fork/load-to-cart footprint gap of 217 mm and docked at 23.46 s. With late visibility, QNX reported an infeasible stop at 10.46 s. Its command reached the wheel controller at 10.54 s, and the Gazebo contact sensor reported contact between the right tine and the cart body at 10.646 s. This third trip remains a recorded failure. The host models visibility from Gazebo poses and the selected range limit. [Recorded evidence](../results/crossing/EXPERIMENT.md) · [Narrated clip](Aisle-Crossing.mp4)

Set a delivery budget in [Rack Decision](Rack-Decision.html) and choose where to place the 30 kg cargo. At 6.00 simulation seconds, adaptive control met the budget in all three low and all three raised-centered trials. Neither policy met it on any raised-offset trial. Change the budget to 5.99 seconds: one raised-centered adaptive drive now misses. Export the selected pair to inspect its evidence. These counts come from recorded missions on one route. [Paired runs](../results/qnx_curved_replicates/report.md)

The [forklift experiment](Forklift-Replay.html) shows how the rover receives a load. Two tines enter the pockets of a free, 3 kg pallet carrying a secured 30 kg box. A force-limited carriage lifts it before the QNX-governed drive. The low and high trials both completed a 90° turn and docked. The complete sequence took 17.36 and 19.52 simulated seconds respectively. The loaded counterbalanced model weighs 89 kg and has its own evidence. [Measured pickup and CAD](../docs/FORKLIFT.md) · [Supplemental clip](Forklift-Pickup.mp4)

Open the [interactive replay](Takeover-Replay.html) in a desktop browser. Predict which rover will dock. Both start with the same 30 kg raised, offset load, route, physics settings and nominal commands. Reveal the outcome, then select the intervening trial. During six independent runs the native QNX controller answered 2,976 logged requests for speed and steering. Nine simulated link poses matched through the first intervention.

| Adaptive control starts | What Gazebo measured at the 2 ms physics step |
|---|---|
| 2.04 s | Docked at 5.78 s with 37.3 mm clearance. |
| 2.06 s | Still upright at 5.70 s, crossed the virtual line at 0.101 m/s. The center was 0.46 mm past it at that sample. |
| 2.08 s | Reached 63.02° roll at 3.34 s. |

Each result repeated on QNX. In a separate host-controller check with a 1 ms physics step, the first rover still docked and the last still rolled. The middle case now rolled to 62.88°. The engineer can use these witnesses to identify a rack and turn that need physical testing. The switch times apply to this experiment.

The comparison advances Gazebo after receiving native C++ decisions over a persistent SSH session. The regular networked delivery below uses independent QNX processes, timer pulses, packet freshness checks and a host command lease. [Native matched trials](../results/takeover-native/README.md) · [Secondary physics check](../results/takeover/sensitivity_1ms/sensitivity.json)

## Where QNX matters

Two native processes separate incoming observations from the final motion decision. Neutrino message passing carries validated state. A 20 ms monotonic timer pulse wakes the governor, which issues speed, signed curvature and longitudinal acceleration. The Windows host applies finite actuator torque and checks the command lease on every 2 ms Gazebo step. The host can brake even if the whole command-producing guest freezes.

The controller runs on QNX OS 8.0.0 x86-64 in VirtualBox 7.2.22. The Windows x64 build uses QNX SDP 8.0.6 and q++ / GCC 12.2.0. A QNX server deliberately stalled after receiving a request. Its reply-blocked client returned ETIMEDOUT in 101 guest milliseconds. Terminating the moving native governor in a separate route run triggered independent host expiry after 77.23 ms. The robot stopped upright and missed the delivery.

## Evidence of QNX use

Reviewers can verify the QNX connection in seven places.

- **QNX-specific code.** `runtime/governord.cpp` creates its channel with `ChannelCreate` and connects with `ConnectAttach`. It passes state with `MsgSend`, `MsgReceive` and `MsgReply`. It arms a 20 ms `CLOCK_MONOTONIC` timer with `SIGEV_PULSE_INIT`, `timer_create` and `timer_settime`, bounds blocking with `TimerTimeout`, requests `SCHED_RR` through `sched_setscheduler` and supervises its receiver with `waitpid`. `runtime/reply_probe.cpp` stalls a server after receive to measure the timeout.
- **Toolchain and build.** `runtime/build.py --qnx-target gcc_ntox86_64` calls q++ / GCC 12.2.0 from the QNX SDP with `-Vgcc_ntox86_64 -D_QNX_SOURCE`. The compiler transcript bound to the native proof is `results/qnx_crossbuild/native-check-fix/compiler.txt`.
- **Target image.** `docs/QNX_VM_WINDOWS.md` generates the x86_64 guest with `mkqnximage --type=vbox --arch=x86_64`.
- **Output on QNX 8.0.0.** `results/robot_motion/target-screen.json` holds the guest terminal capture. `results/qnx_native/trial04/proof.json` holds the 26-step native proof: 195 checks, the 101 ms ETIMEDOUT, 4 docking checks and 15 fault checks.
- **Two-wheel scout.** `runtime/scout_balance.cpp` forks an intake and a governor. They exchange each sample with `MsgSend`, `MsgReceive` and `MsgReply` under a 100 ms `TimerTimeout`. `results/scout-native/audit.json` records four loaded-fall trials in which the guest issued all 11,600 wheel torque and lever commands. Each equals the host law bit for bit. A stalled governor gave `ETIMEDOUT` after 100 to 109 ms and a zero-torque line. `results/scout-arm/audit.json` records eight more trials with guide members on the scout's hands, four of them forward falls: 23,200 commands, each equal to the host law. `results/scout-balanced/audit.json` records fourteen more on a scout with two balance weights, six of them on the whole transfer course, pick, carry and place: 46,300 commands, each equal to the host law. In the two with an 8 g specimen the scout let go beyond the receiving support.
- **Resource manager, system log and timer.** `runtime/scout_statusd.cpp` attaches `/dev/loadwise/scout` with `resmgr_attach`. Its `io_read` returns text and its `io_devctl` returns one binary report. The governor publishes through `shm_open` and a sequence counter in `include/loadwise/scout_status.hpp` and logs with `slog2f`. `scout_balance --period-us 10000 --high-resolution` releases each period from a timer whose tolerance is set below the tick with `TIMER_TOLERANCE`. `results/scout-interference/audit.json` holds 21 registered runs on the guest: 55,197 replies equal to their recording, 59,430,035 status reads without a torn copy, and `ETIMEDOUT` after 101 to 103 ms when the governor was made to stall. It also records one failed expectation and the limits of the virtual machine.
- **Image, startup and privileges.** `runtime/image/system_files.custom` and `runtime/image/post_start.custom` are `mkqnximage` snippets: the first installs the three executables, the second starts `scout_statusd -U 730:730` at the end of system startup. `results/scout-boot/audit.json` records a second guest in which the device existed 4.5 s after boot. `scout_balance -U` calls `procmgr_ability` to deny and lock every ability and then `setuid`: both governor processes ran as user 731 and all 2,900 replies equal the recording. The same folder records that an image built with `--secpol=open` did not finish booting on this virtual machine, so no security policy is enforced on that guest or on the guest of the registered runs; a policy was later pushed at runtime to a separate `--secpol=no` development guest (see **Security policy** under LWFC above). *Earlier text of this sentence:* "The same folder records that an image built with `--secpol=open` did not finish booting on this virtual machine, so no security policy is enforced."

The [single page](LoadWise-Rover.html#qnx-results) shows the same evidence with line numbers and digests. Its scout tab opens on eleven recordings with guided hands commanded by QNX, eight falls and three whole transfers, and keeps four host-controlled drives without hands in a second view. The scout's hand and hinge servos stay on the host.

## What the engineer learns

On the identical raised-offset rack and route shown in the film, the nominal policy reached 61.19° of roll in 2.64 simulated seconds. Adaptive docked upright in 6.56 s. Across the separate three-block comparison, the adaptive and fixed policies each completed all nine missions. Adaptive saved a median 1.66 s for the low rack and 0.62 s for the raised, centered rack. For the raised, offset rack it saved 0.06 s twice and cost 0.08 s once. An engineer seeking faster deliveries has a measured reason to favor a centered rack on this route.

The comparison covers three known rigid loads, one flat route and this contact model. Governed trials retained 20–48 infeasible command samples each. Physical rollover, wheel separation and mission completion were measured independently. Hardware performance, arbitrary cargo, slopes and patient transport are outside the validation.

## Try it

From the extracted source directory, Python can verify the native evidence and serve recorded 3D playback. Open the printed local address with the path `/robot`, select either raised-offset run and scrub to the turn. The full build instructions cover a fresh host simulation and a new QNX mission.

```text
python scripts/check_demo.py
python operator_ui/server.py
```

[Sub-three-minute demonstration](LoadWise-Rover.mp4) · [Native build, boot and run](../docs/QNX_VM_WINDOWS.md) · [Windows setup](../docs/SETUP.md) · [Captured guest output](../results/robot_motion/target-screen.json) · [Identical-world comparison](../results/robot_motion/README.md) · [Paired results](../results/qnx_curved_replicates/report.md) · [Physical failure search and replay](../results/rollover_replay/report.md) · [License](../LICENSE)

</details>
