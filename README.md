# LoadWise Rover

**QNX 8.0 decides when a loaded factory vehicle may move, and it stops the fleet safely when anything goes wrong.**

A factory with forklifts, carriers, doors, lifts and conveyors is controlled by one supervised set of QNX processes. The vehicles and machines are simulated. Every motion is a short **lease** granted by QNX. If a QNX process crashes, stalls or receives stale or forged input, the leases run out and the vehicles brake. The supervisor then restarts the process and the fleet resumes from a recovered journal.

▶ **[Open the factory control room](https://jeerun.github.io/loadwise-rover/)** · 🎬 **[Judge film (2:50)](submission/LoadWise-Factory-Control.mp4)** · 📊 **[Registered results](results/lwfc/README.md)**

![Loaded carrier crossing the Shipping F gate](results/endurance-review/factory-square/isaac/carrier.jpg)

## The problem

Automated vehicles in factories share aisles, doors and lifts with each other and with people. The dangerous moments are failures: a crashed controller, a frozen process, a late sensor message, or a spoofed command. LoadWise asks a simple question: **when the control software itself fails, does the machinery end up stopped and safe, and does it recover on its own?**

## How QNX is used

| QNX feature | What it does here |
| --- | --- |
| **Supervised process set** | `lwfc_super` spawns and respawns `lwfc_traffic` (fleet traffic manager), three equipment cells (door, lift, conveyor), the UDP gateway `lwfc_gw` and the `/dev/lwfc` resource manager. |
| **Message passing** (`MsgSend`/`MsgReceive`, named channels) | The gateway asks traffic and the cells for decisions; `TimerTimeout` bounds every wait so a hung server can't block the gateway. |
| **Timers and priorities** | Traffic runs a 50 ms timer and the cells 20 ms. All use `SCHED_RR`, ranked by how safety-critical they are: supervisor 30, traffic 22, door and lift 20, conveyor 18, network gateway 15. |
| **Resource manager** | `/dev/lwfc` exposes fleet status and an operator control file (`ESTOP`, `RESUME`). |
| **Security policy** (`secpolpush`, `on -T`) | In a separate demonstration, all seven processes ran as one security type, and a process without a connect rule was refused. |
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
| `lwfc_traffic` killed | Respawned, **2,539 journal lines recovered**, fleet at rest within 1,088 ms and moving again 1.39 s later |
| `lwfc_traffic` frozen (SIGSTOP) | Gateway `MsgSend` timed out, leases expired, fleet at rest within **686 ms** (1,500 ms) |
| `lwfc_gw` killed | Every vehicle lease expired **292 ms** after the kill (500 ms), re-paired at 611 ms |
| Door obstructed while closing | Door commanded OPEN in **82 ms** (400 ms), 0 CLOSE commands while obstructed |
| 7 forged frames (replayed, wrong direction, unknown run…) | **0 replies** |
| One vehicle's sensor goes silent for 1 s | That vehicle at rest within **400 ms** (1,000 ms); no other vehicle affected |

Across batch 2, 201,073 journal lines replayed with 0 mismatches. On the guest, the gateway's `MsgSend` to the traffic manager took **p50 28–38 µs**. In batch 1 the gw-kill run **failed** (a host-clock tie on the 500 ms limit), and that failure is kept in the record.

## Honest limits

- **No hardware.** Everything runs in simulation, and QNX runs in a VirtualBox virtual machine.
- **Timing is not hard real time.** The VM shares the host CPU with the simulator. In 3 of the 18 registered runs, all three cells lost timer ticks together while their own work stayed under 3 ms, which points to the whole guest pausing rather than LWFC code ([analysis and how to confirm it](docs/CELL_TIMER_INVESTIGATION.md)). [`bench/rt_latency`](bench/rt_latency/README.md) separates QNX's own timer and IPC behaviour from host noise.
- **The web demos are replays**, not live control.

## Try it

- **Online:** [control room](https://jeerun.github.io/loadwise-rover/) · [two forklifts](https://jeerun.github.io/loadwise-rover/submission/Run-Forklifts.html) · [crossing with a delivery van](https://jeerun.github.io/loadwise-rover/submission/Mixed-Traffic.html) · [would QNX release the carrier? 250 ms vs 251 ms input age](https://jeerun.github.io/loadwise-rover/submission/Shift-Review.html?view=route-check)
- **Offline:** open `submission/Fleet-Orders.html` in Chrome or Edge, with `results/` beside `submission/`.
- **Build for QNX:** C++17, QNX SDP 8.0 `q++ -Vgcc_ntox86_64`. See [native build and IPC](docs/ENDURANCE_NATIVE.md) and [the guest runbook](docs/QNX_RUNTIME.md).
- **Verify without a guest:** `make test` (Python 3.11+, host C++17 compiler). On Windows, use `python scripts/host.py test`.

## More

- **[EVIDENCE.md](EVIDENCE.md)** holds the full evidence log: every workcell, vehicle and study (forklift picks, rail bend, battery exchange, balancing Scout, payload-aware braking).
- [What QNX controls](submission/QNX-Coverage.html) · [Judge guide](docs/JUDGES.md) · [Status](docs/STATUS.md)
