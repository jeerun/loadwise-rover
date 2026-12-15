# LoadWise Rover

**One map. Five robots. What happens when you stop one?**

[Open the factory map](https://loadwiserover.com/) · [Take the tour](https://loadwiserover.com/?tour=1) · [Scan the map QR](results/web-sweep/one-map/LoadWise-Rover.png) · [Backup map](https://jeerun.github.io/loadwise-rover/)

Choose **Try all 5 robots** and select **Forklift 02**. Follow the numbered route from Storage A to Packing D. **Send all 5 orders** starts four deliveries and a Scout visit. The browser simulates motion along routes admitted in recorded QNX 8.0 trials. [Preview on desktop and phone](results/web-sweep/route-focus/).

[Review the five orders](https://loadwiserover.com/submission/Shift-Review.html?example=operator-stop) · Forklift 01 received a stop request at **14.6 s** and a resume request at **18.8 s**. Select Forklift 02 to check its own timeline. To review your run, choose **Save shift log** on the map and open the JSON in Shift review.

**[Compare two stops at Packing D](https://loadwiserover.com/?compare=stops)** · On the left, Forklift 01 blocks the aisle. On the right, it clears the turn and 02 travels another **2.72 m** in the same 2.92 s. Move the brake time or select **Try 0.04 s apart** to see when 02 brakes and restarts. [See both screens and all 201 timings](results/web-sweep/stop-comparison/).

**[Plan a shift with your own aisles](https://loadwiserover.com/submission/Aisle-Planner.html)** · Paste your aisle widths, distances and job list. Compare closures before scheduling maintenance. The browser runs the C++ route checks locally. Then [check the shift log](https://loadwiserover.com/submission/Aisle-Planner.html#review) for trips that went differently. Enter your own counts offline or try the practice log. [Try the 13-trip example](https://loadwiserover.com/submission/Aisle-Planner.html#receiving) · [Test 295 trips](docs/TEAM_ONBOARDING.md#test-a-shift-with-295-trips) · [Input format and scope](docs/TEAM_ONBOARDING.md#test-a-shift-with-your-own-aisles)

[![Opening sequence showing the five destinations and two of four handoffs confirmed](results/web-sweep/one-map/Map.jpg)](https://loadwiserover.com/)

[Operator Floor · 2:58](docs/DEMO.md#open-with-the-whole-factory) · [English captions](results/web-sweep/stop-comparison/LoadWise-Rover-4K.srt) · [Check the 4K cut](docs/TEAM_ONBOARDING.md#verify-the-operator-floor-cut) · [Earlier Factory Relay edit](results/web-sweep/reach-balance/relay/)

**[Move one box with two vehicles](https://loadwiserover.com/?relay=F-N2-L3-B5)** · Pick a high bay, watch the reach truck load the carrier and decide when to release it for West. Track the same box across the factory and save its delivery record. [Try the handoff](docs/DEMO.md#handoff-from-a-high-bay) · [Verify the browser model](docs/TEAM_ONBOARDING.md#check-the-rack-to-carrier-relay)

**[Can the little truck tip?](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare)** Choose **Rear tires** and play the two recorded stops at 0.1×. With the same 16 kg on the forks, the rear left tire cleared the floor by up to 2.306 mm raised and 0.031 mm lowered. Both runs ended upright. [Remove the ballast in the model](https://loadwiserover.com/?relay=F-N2-L3-B5&view=balance) or [inspect the separate QNX run](https://loadwiserover.com/?relay=F-N2-L3-B5&view=qnx) that withheld travel until the load was low. Open **Center of mass** and select **First grant** to see [where the weight sits](results/web-sweep/reach-balance/footprint/).

**[What moved on the forks?](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare&metric=pallet)** At 5.56 s the low truck's pallet had shifted 4.540 mm. Switch to **Rear-left gap** and choose **Peak gap**. At 5.78 s the other truck has the larger tire clearance. [Inspect all four wheel loads on the map](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare&detail=tires) · [Follow the load and the measurements](results/web-sweep/reach-balance/)

## Run the fleet from one map

1. Choose **Try all 5 robots**. Match each number on the map to its destination and recorded QNX reply. Nothing moves until you confirm.
2. Select **Send 5 orders → Expand map**. Two forklifts carry pallets to Shipping and Packing, two carriers take cases to the conveyor and storage, and the Scout visits Outbound. **ETA & QNX** shows which vehicles have to wait.
3. Open Forklift 01's camera and stop it. Watch the other vehicles on the map. A stopped truck can block a shared aisle. Resume it to clear the way.
4. Confirm the four unloads. Open **ETA & QNX → Results**. Select a robot to see when it loaded, stopped or arrived and which recorded route QNX approved. **Save shift log** downloads the orders. The unloaded Scout counts as a visit.

[See the completed shift](results/web-sweep/shift-results/desktop-results.jpg) · [Inspect the Scout on a small screen](results/web-sweep/shift-results/phone-visit.jpg) · [Read the saved orders](results/web-sweep/shift-results/shift.json)

**Try two forklifts** runs just the pallet jobs. To plan your own group, open **AI dispatch** and preview your request before confirming. Both presets work without an AI account. The browser schedules movement and estimates arrival times from recorded QNX route approvals. **QNX proof** opens the underlying evidence.

**[Which truck keeps working?](https://loadwiserover.com/?pickup=offset)** Open **Off-center pallet** on the map, choose **3D replay → Truck B**, then switch to **Both aligned**. At the same 7.20 s instant the two recordings show B holding or carrying, with A still carrying in both. Expand **QNX reply** to see the command. **Factory map** returns to your dispatch. [Source trials](results/endurance-v2/twin-mobile-pick/)

**Local AI** drafts orders in the browser without a key. Under **AI settings**, **Team API** charges the team during the demo window and **My API key** charges your OpenAI account. Both online options can incur a charge at preview. [Dispatch modes and privacy](dispatch_api/README.md)

![Loaded carrier crossing the Shipping F gate](results/endurance-review/factory-square/isaac/carrier.jpg)

## What if the traffic manager stops?

In a [registered fault test](results/lwfc/shift-f-traffic-kill-20261201t130124z/), we terminated the traffic manager on a QNX 8.0 virtual machine. When permission to move expired, the host braked the simulated fleet to rest within **1.09 seconds** of the kill request. The QNX supervisor restarted the manager, which recovered 2,539 journal entries. The fleet resumed and completed **all four orders**.

[Registered results](results/lwfc/README.md) · [Earlier technical replay](submission/LoadWise-Factory-Control.mp4)

Forklifts and carriers share aisles, doors and lifts. A delayed command can outlast the conditions that made it valid. In the registered factory study, QNX issues short-lived permissions called **leases**. The host independently enforces expiry, even when the process that issued a lease can no longer respond.

![During the traffic fault, simulated CV2 slows while its permission has expired and comes to rest at 26.10 s](results/lwfc/web/cv2-stop.svg)

At **25.40 s** CV2 was already slowing. Its next QNX command reached the host at **25.703 s**. [Replay the Shift F stop](https://jeerun.github.io/loadwise-rover/submission/Traffic-Stop.html) · [Inspect the commands and check the graph](docs/JUDGES.md#who-stops-cv2)

In a [separate Gazebo lift test](results/endurance-v2/twin-forklift/README.md), we moved one 33 kg pallet sideways by 720 mm before the lift. QNX withheld permission to lift it in all 1,100 decisions. That pallet stayed on the floor while the other forklift raised its load to a mean clearance of **428 mm**.

## How QNX is used

| QNX feature | What it does here |
| --- | --- |
| **Supervised process set** | `lwfc_super` spawns and respawns `lwfc_traffic` (fleet traffic manager), three equipment cells (door, lift, conveyor), the UDP gateway `lwfc_gw` and the `/dev/lwfc` resource manager. |
| **Message passing** (`MsgSend`/`MsgReceive`, named channels) | The gateway asks traffic and the cells for decisions; `TimerTimeout` bounds every wait so a hung server can't block the gateway. |
| **Timers and priorities** | Traffic runs a 50 ms timer and the cells 20 ms. All use `SCHED_RR`, ranked by how safety-critical they are: supervisor 30, traffic 22, door and lift 20, conveyor 18, network gateway 15. |
| **Resource manager** | `/dev/lwfc` exposes fleet status and an operator control file (`ESTOP`, `RESUME`). |
| **Security policy** (`secpolpush`, `on -T`) | In a separate demonstration, all seven processes ran as one security type, and a process without a connect rule was refused. In a second one, each process ran in its own type: only the gateway's type could reach the network stack, and the kernel refused all 19 channel connections that the policy has no rule for. |
| **Write-ahead journal** | A respawned traffic manager recovers its state; every journal replays bit for bit on the host. |

## Architecture

```mermaid
flowchart LR
  subgraph QNX["QNX 8.0 guest (VirtualBox)"]
    SUP[lwfc_super<br/>spawn + respawn]
    GW[lwfc_gw<br/>UDP gateway]
    TR[lwfc_traffic<br/>50 ms, journal]
    C1[door cell]
    C2[lift cell]
    C3[conveyor cell]
    ST[lwfc_statusd<br/>/dev/lwfc]
    SUP -.supervises.-> GW & TR & C1 & C2 & C3 & ST
    GW -- MsgSend --> TR
    GW -- MsgSend --> C1 & C2 & C3
  end
  PLANT["Host plant<br/>(vehicles, door, lift, conveyor)"] -- "observations (UDP)" --> GW
  GW -- "leased commands" --> PLANT
  REC[(Journals + recordings)] --> WEB["Browser control room<br/>(replays recorded decisions)"]
  PLANT --> REC
  TR --> REC
```

**What runs where:** decisions run on QNX. Vehicle and machine motion is a host kinematic model, with Gazebo and Isaac Sim used for physics trials and camera footage. The public browser pages **replay recorded QNX decisions**; they don't connect to a live QNX guest.

## Results (registered study, batch 2: 9 of 9 PASS)

The test plan was registered before the runs. Limits are in brackets. [Full tables](results/lwfc/README.md#registered-results)

| Fault injected | What happened |
| --- | --- |
| Operator ESTOP via `/dev/lwfc/control` | Fleet at rest within **699 ms** (1,500 ms) |
| `lwfc_traffic` killed | Respawned, **2,539 journal lines recovered**, fleet at rest by 1.09 s and moving again by 1.39 s after the kill request |
| `lwfc_traffic` frozen (SIGSTOP) | Gateway `MsgSend` timed out, leases expired, fleet at rest within **686 ms** (1,500 ms) |
| `lwfc_gw` killed | Every vehicle lease expired **292 ms** after the kill (500 ms), re-paired at 611 ms |
| Door obstructed while closing | Door commanded OPEN in **82 ms** (400 ms), 0 CLOSE commands while obstructed |
| 7 forged frames (replayed, wrong direction, unknown run…) | **0 replies** |
| One vehicle's sensor goes silent for 1 s | That vehicle at rest within **400 ms** (1,000 ms); no other vehicle affected |

Across batch 2, 201,073 journal lines replayed with 0 mismatches. On the guest, the gateway's `MsgSend` to the traffic manager took **p50 28–38 µs**. In batch 1 the gw-kill run **failed** (a host-clock tie on the 500 ms limit), and that failure is kept in the record.

## Honest limits

- **No hardware.** Everything runs in simulation, and QNX runs in a VirtualBox virtual machine.
- **Timing is not hard real time.** The VM shares the host CPU with the simulator. In 3 of the 18 registered runs, all three cells lost timer ticks together while their own work stayed under 3 ms, which points to the whole guest pausing rather than LWFC code ([analysis and how to confirm it](docs/CELL_TIMER_INVESTIGATION.md)). [`bench/rt_latency`](bench/rt_latency/README.md), run on a second guest, found the cause in the virtual machine: its timer wake-ups are tens of milliseconds late even when it is idle and stop while a guest CPU is busy, while `MsgSend` keeps a round trip of 1–2 µs. VirtualBox ran that guest without VT-x ([records](results/rt-latency/dev-guest-20261207/README.md)).
- **The web demos are replays**, not live control.
- **Root.** The services ran as root with locked abilities. The first guest run without root failed: the services dropped root and then refused each other ([records](results/lwfc-nonroot/README.md)). A later build runs them as an ordinary user, on a second guest only (below).

## After the registered study (demonstrations, not registered)

Development pilots of December 7 on a second QNX guest. They change no registered result. The changed sources are kept beside the registered ones as [the next build](runtime/lwfc/next/README.md), so the registered sources stay byte for byte what the 18 runs used.

- **Off root.** With one more ability kept after the drop, the six services ran as user 100: a 600 s shift finished 12 of 12 orders, the traffic-kill case passed, and `pidin` listed every service as user 100 and only `lwfc_super` as root. [Records](results/lwfc-next/README.md#off-root)
- **One security type per process.** `lwfc_super` spawned its six children into their own types under a pushed policy, first as a build of a teammate's branch and then as the next build. A smoke shift, a 600 s shift and the traffic-kill case passed the checker each time, and `ifconfig` found an interface under the gateway's type only. [Records of the branch build](results/lwfc-typed-spawn/README.md) · [of the next build](results/lwfc-next/README.md#one-type-per-process)
- **The policy's channel rules, tested by breaking them.** A probe started under each of the seven types connected to exactly the 9 servers the policy names; the kernel refused the other 19 connections with `EPERM`. [Records](results/lwfc-next/README.md#the-channel-rules-tested-by-breaking-them)
- **Gateway handling time.** The gateway measures each request on the guest from receipt to reply: a median of 108–162 µs and a p99 of 0.5–1.0 ms in sixteen runs of the two builds. [Branch build](results/lwfc-typed-spawn/README.md#gateway-handling-time-on-the-guest) · [next build](results/lwfc-next/README.md#gateway-handling-time-on-the-guest)
- **What failed.** The first run without root (above), and the first run of the latency benchmark, which left the guest unreachable until it was reset. Both are kept.
- **Not combined yet.** The off-root runs had no policy, and the runs under the policy ran as root.

## Try it

- **Online:** [control room](https://jeerun.github.io/loadwise-rover/) · [two forklifts](https://jeerun.github.io/loadwise-rover/submission/Run-Forklifts.html) · [crossing with a delivery van](https://jeerun.github.io/loadwise-rover/submission/Mixed-Traffic.html) · [would QNX release the carrier? 250 ms vs 251 ms input age](https://jeerun.github.io/loadwise-rover/submission/Shift-Review.html?view=route-check)
- **Offline:** open `submission/Fleet-Orders.html` in Chrome or Edge, with `results/` beside `submission/`.
- **Build for QNX:** C++17, QNX SDP 8.0 `q++ -Vgcc_ntox86_64`. See [native build and IPC](docs/ENDURANCE_NATIVE.md) and [the guest runbook](docs/QNX_RUNTIME.md).
- **Verify without a guest:** `make test` (Python 3.11+, host C++17 compiler). On Windows, use `python scripts/host.py test`.

## More

- **[EVIDENCE.md](EVIDENCE.md)** holds the full evidence log: every workcell, vehicle and study (forklift picks, rail bend, battery exchange, balancing Scout, payload-aware braking).
- [What QNX controls](submission/QNX-Coverage.html) · [Judge guide](docs/JUDGES.md) · [Status](docs/STATUS.md)
