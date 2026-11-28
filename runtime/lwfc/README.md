# LWFC portable core: LoadWise Factory Control

This module is the portable C++17 core of LoadWise Factory Control (LWFC) for the Transfer Court factory. It holds the traffic manager, the three cell laws, the LWFC1 wire protocol and the journal. These headers make no OS calls. Every API takes the time as an explicit integer millisecond argument on one clock that the caller supplies. On QNX that clock is the guest's `CLOCK_MONOTONIC`. In the host stand-in it is the host's monotonic clock. In the tests it is simulated time. Values from different clocks are never subtracted.

What exists and what has been run:

| Piece | Where | Status |
| --- | --- | --- |
| Site model generated from the archived survey | `runtime/lwfc/gen_model.py` → `include/lwfc/site_model.inc` | Generated; `--check` passes |
| Route admission identical to `runtime/square_dispatch.cpp` `judge()` | `include/lwfc/admission.hpp` | Host test reproduces all 186 archived replies bit for bit |
| Traffic manager, cell laws, protocol, journal, replay | `include/lwfc/*.hpp` | Host tests pass on simulated time |
| Host stand-in | `runtime/lwfc/lwfc_host.cpp` | Built on Windows (llvm-mingw); UDP smoke test passed on loopback |
| Host kinematic plant, shift runner, independent checker | `runtime/lwfc/plant.py`, `run_shift.py`, `guest.py`, `check_lwfc.py` | Run end to end against the host stand-in only (see [Host side](#host-side-plant-runner-and-checker)) |
| Registered shifts and fault matrix | `results/lwfc/shift-a.json`, `shift-f.json`, `faults.json` | Registered before any guest run |
| QNX processes (`lwfc_super`, `lwfc_traffic`, `lwfc_cell`, `lwfc_gw`, `lwfc_statusd`) | not in this module | **Not implemented here.** `build_lwfc.py --qnx-target` exits with a TODO |

The host stand-in and the in-process simulation are development and CI tools. Their output is never QNX evidence. The cell laws are discrete, factory-level interlocks. They do not replace or change the Gazebo-validated continuous laws in `shipping_door.cpp`, `freight_berth.cpp` or `factory_handoff.cpp`.

## Build and test

```sh
python runtime/lwfc/gen_model.py --check     # the committed site_model.inc matches the survey
python runtime/lwfc/build_lwfc.py --host     # builds build/lwfc-host/{test_lwfc,lwfc_host}, runs the tests, writes build.json
build/lwfc-host/lwfc_host --run-id dev-1 --port 47210 --journal build/lwfc-host/dev.journal --record-inputs
build/lwfc-host/lwfc_host --replay build/lwfc-host/dev.journal
```

`build_lwfc.py` uses `CXX` when it is set. Otherwise it uses the pinned llvm-mingw `g++` on Windows, or `g++`/`clang++` on the PATH. The script writes the archived fixture to `build/lwfc-host/square_dispatch_fixture.txt` after it checks the study files against the digests in `native.json`. The receipt `build/lwfc-host/build.json` records the compiler, version, flags, the LF SHA-256 of each source, the SHA-256 of each output, the fixture digests and the test summary line.

## Site model and cell mapping

`gen_model.py` imports `model()` and `header()` from `runtime/square_dispatch.py`. Their output goes into the `.inc` without changes. The embedded admission table therefore has SHA-256 `46f04727…f6f5a`, the `table_sha256` of the QNX build archived in `results/endurance-v2/square-dispatch/native.json`. Node order, edge order and Dijkstra tie-breaking are the same, so admission decisions match. The generator then adds the following.

- **Fleet.** The five vehicles and their homes and speeds come from the `specs` in `operator_ui/static/square_fleet_dispatch.js`. Vehicles are sorted by id: CV1, CV2, FL1, FL2, SC1. Ties are broken by id in this order. Handling durations come from `cargoWork`: forklift pick 4.0 s and place 3.6 s; carrier pick 3.2 s and place 4.4 s. The scout carries no load.
- **Disc radii.** Each radius is `hypot(x, y)/2 + 0.06 m` of the envelope in `sim/square_equipment.json`, the formula the browser dispatcher uses. The values are carrier 0.740 m, forklift 1.306 m and scout 0.722 m.
- **Cells.**
  - `door_f` is the `shipping_gate` portal. It guards edge `ef_gate` (`e_turn`–`ship`), the portal on the route into Shipping F.
  - `lift_w` is the **storage** station (node `store`, approach edge `shelf_dock`). The survey has no bank named "West", so the generator applies this rule: take the westmost dead-end station (one approach edge) that serves a load-carrying class. The service bay is further west, but only the scout serves it and the scout carries no load. Dispatch (`outbound`) lies on the through route to the south, not at a dead end.
  - `conveyor_b` is the `conveyor` station (node `infeed`, Production B).
- **Sidings.** These are `west_n`, `north_pass`, `pack_exit` and `east_n`, the north arcade that runs 8.8 m from the court rows. A vehicle can wait there without cutting any station off. The generator checks this.

## Traffic manager rules (`include/lwfc/traffic.hpp`)

- **Orders.** An order has the form `ORDER <id> <from_station> <to_station> <case|pallet|none>`. Carriers carry `case` and forklifts carry `pallet`. `none` is a visit without handling and suits any class. Both stations must serve the class. The handling steps are PICK at the pickup station, then PLACE at the drop station.
- **Assignment.** Each tick the manager takes queued orders in submission order. It assigns each one to the idle, stationary, synced and compatible vehicle with the shortest admitted route to the pickup station. The pickup-to-drop route must also be admitted. Ties go to the lower vehicle id. Admission is `adm::judge()`. The door counts as usable unless `door_f` reports FAULT or is stale. The input age is the vehicle's observation age. When idle compatible vehicles exist but none is admitted, the order becomes HELD with the judge reason (`AISLE_CLOSED`, `INSUFFICIENT_WIDTH`, …). The manager evaluates it again on every tick.
- **Zones and conflicts.** Each node and each edge is a zone. Two vehicles may hold two zones only when the planar distance between the zones is at least the sum of the two disc radii. Holding one zone twice is the zero-distance case. The geometry is computed from the model, in `Geometry` in `site.hpp`.
- **Corridors.** A vehicle that stands at a node asks for the corridor of its whole remaining route to its next stop. The manager grants the corridor atomically only when every zone in it is free of conflict and every interlock holds. The route is computed with the admission Dijkstra on a graph that leaves out edges near stationary vehicles. When the stop itself is held, or no such route exists, the vehicle HOLDs with `ZONE_HELD_BY:<veh>`. When the route is blocked by aisles, width or the door, it HOLDs with the judge reason. Zones behind the reported position are released. When a vehicle is reported at its corridor end but is still rolling, its GO stays in force until it reports speed 0.
- **Grant order within a tick.** Detours go first, by vehicle id. Vehicles with orders go next, in order submission sequence. Idle vehicles returning home go last, by id.
- **Unblocking.**
  - Eviction: an idle stationary vehicle that blocks a vehicle with an order is sent to a detour. An idle vehicle that is away from home and blocks another idle vehicle is also sent. The target is its home if free; otherwise the nearest free compatible station or siding that is clear of the waiting vehicle's route.
  - Cycle breaking: when stationary vehicles form a wait-for cycle, the lowest id in the cycle detours. No vehicle in such a cycle can be handling.
  - Detour cancel: when a detour's target is meanwhile held by a stationary vehicle, the detour is abandoned (`DETOUR_CANCEL`) and the vehicle is under the rules above again in the same tick. Without it, a traffic restart between 15.5 s and 28 s of the fault-base orders deadlocked (22 of 111 restart times in a simulated sweep; `test_detour_target_taken` keeps six of them).
  - These rules are deterministic. The registered simulated shift completes with them, but they are not a proof of freedom from deadlock for arbitrary order streams.
- **Interlocks.**
  - A corridor that contains `ef_gate` asks `door_f` to OPEN. The manager grants it only when the door reports OPEN_LOCKED for the current demand epoch. The manager demands CLOSE once no lease covers the gate edge and no vehicle has asked for it for 3 s.
  - A corridor that contains `shelf_dock` needs `lift_w` HOME_LOCKED. Handling at the lift station also needs HOME_LOCKED. A load placed at the lift is raised (RAISE, then RAISED, then a `LIFT_UP` record, then HOME). This happens only when no lease covers `shelf_dock` and no vehicle is handling there.
  - `conveyor_b` serves one customer at a time. Pickups come first, then drops, each in order sequence. A drop customer may enter only when the conveyor is STOPPED_EMPTY. A PICK permit needs STOPPED_LOADED and a PLACE permit needs STOPPED_EMPTY, both for the current demand epoch.
  - The door and lift interlocks are checked again on every tick, not only at the grant. A vehicle whose lease covers `ef_gate` while the door is not OPEN_LOCKED for the current epoch gets `HOLD DOOR_NOT_OPEN` and stays inside its leased zones. That case covers a door fault mid-crossing, and the first tick after a restart. A vehicle whose lease covers `shelf_dock` while the lift is not HOME_LOCKED gets `HOLD LIFT_NOT_HOME` in the same way.
- **Permits.** The manager computes each vehicle's permit every tick:
  - `GO <corridor end> <speed>`;
  - `HOLD <reason>`, which carries `PICK` or `PLACE` when a handling permit is granted, with reason `HANDLING`;
  - `STOP ESTOP`;
  - `STOP LEASE_BREACH:<why>`, used when a vehicle is reported outside its leased zones.

  An ESTOP sets every permit to STOP before the call returns. Other HOLD reasons are `IDLE`, `RESYNC`, `UNLOCATED`, `STALE_OBS`, `DOOR_NOT_OPEN`, `LIFT_NOT_HOME`, `CELL_BUSY:conveyor_b`, `CONVEYOR_NOT_READY` and `SETTLING`.
- **Stale observations.** When a vehicle's last VOBS is more than 250 ms old (the survey age limit of square_dispatch), the vehicle HOLDs with `STALE_OBS` and keeps its leases. Other vehicles plan around it.
- **RESYNC.** Leases are never recovered. A vehicle is trusted only after 2 consecutive fresh VOBS that report it stationary. It then claims its node, or the edge it is on together with that edge's far node. The manager grants no corridor and demands `KEEP` from every cell until the whole fleet has synced.
- **CLOSE and OPEN.** `CLOSE <edge>` affects new routes. A corridor that crosses the closed edge further ahead is cut at the node before the edge. A vehicle already on the edge clears it.
- **Recovery.** `Traffic::start(now, &journal_lines)` rebuilds orders, assignments, handling progress, inventory, closures, the ESTOP state and the reset count from the W records. It stops at the first invalid line. The caller must cut that torn tail off before it appends; `lwfc_host` does this.

## Cell laws (`include/lwfc/cells.hpp`)

Each cell law steps every 20 ms. It takes `observe(now, sensor, obstruction, fault)`, `set_demand(now, {want, epoch, reset})` and `step(now)`, and outputs `command()`, `state()`, `reason()` and the adopted `epoch()`. Until the law has a demand it only commands HOLD.

| Cell | States | Rules |
| --- | --- | --- |
| door_f | CLOSED, OPENING, OPEN_LOCKED, CLOSING, JAM_HOLD, FAULT | OPEN or CLOSE on demand; OPENING moves to OPEN_LOCKED on the OPEN sensor; an obstruction while CLOSING moves to JAM_HOLD, which commands OPEN; after 3 s clear and open the door goes back to CLOSING, or to OPEN_LOCKED if OPEN is wanted; travel longer than 3.0 + 1.0 s is a FAULT |
| lift_w | HOME_LOCKED, MOVING, RAISED, FAULT | RAISE and HOME on demand; travel longer than 4.0 + 1.0 s, or an obstruction while MOVING, is a FAULT; a lift found mid-travel at start is a FAULT |
| conveyor_b | RUNNING, STOPPING, STOPPED_EMPTY, STOPPED_LOADED, FAULT | STOP_PICK and STOP_PLACE stop the belt after at least 2 s of running (index time); a STOPPED_EMPTY with STOP_PICK runs again to index a case; a stop longer than 1.5 + 1.0 s, or an obstruction, is a FAULT |

These rules apply to every cell:

- A locked state (CLOSED, OPEN_LOCKED, HOME_LOCKED, RAISED, STOPPED_*) whose sensor disagrees moves to FAULT with reason `SENSOR_MISMATCH`.
- A fault input moves the cell to FAULT.
- FAULT latches until the demand's `reset` count changes (each RESUME increments it) while the fault input is 0. The law then derives its state again from the sensor.
- With more than 250 ms between observations (2 missed observations at 100 ms), the law commands HOLD and reports FAULT/`STALE_OBS`. When observations resume, the law derives its state from the sensor again.
- The manager trusts a reported cell state only when the cell echoes the epoch of the current demand. `KEEP` tells a cell to continue its last adopted demand; the manager sends it after a restart.

## LWFC1 wire protocol (`include/lwfc/protocol.hpp`)

The protocol carries one ASCII frame per UDP datagram, at most 512 bytes. Fields are separated by single spaces. No leading or trailing space is allowed, and the only allowed control character is one trailing LF. `seq` is a decimal integer greater than 0, without leading zeros, and it strictly increases per sender. Decimals have the form `-?(0|[1-9]\d{0,5})(\.\d{1,9})?`; exponents, `+`, `inf` and `nan` are rejected. A frame is dropped and counted by reason when its framing is bad, the run is unknown, the sequence does not increase, a field is out of range, the entity is unknown, or the sender is not paired. The drop reasons are `FRAMING`, `MAGIC`, `TYPE`, `FIELDS`, `RANGE`, `ENTITY`, `UNKNOWN_RUN`, `WRONG_SITE`, `UNPAIRED`, `SEQUENCE` and `WRONG_DIRECTION`.

Frames from the host to the controller:

```
LWFC1 HELLO <run_id> <site_sha256_16>        -> LWFC1 READY <run_id> <pid>
LWFC1 VOBS <run_id> <seq> <veh> <node|-> <edge|-> <progress> <x_m> <y_m> <yaw_rad> <speed_mps> <-|case|pallet> <task_state>
LWFC1 COBS <run_id> <seq> <cell> <sensor_state> <obstruction 0|1> <fault 0|1>
LWFC1 OP <run_id> <seq> <ORDER ...|CLOSE <edge>|OPEN <edge>|ESTOP|RESUME>
```

Frames from the controller to the host. Each reply reuses the request's `seq`.

```
LWFC1 VCMD <run_id> <seq> <veh> <GO|HOLD|STOP> <end_node|-> <speed_limit_mps> <valid_ms> <reason> <route_version> <NONE|PICK|PLACE>
LWFC1 ROUTE <run_id> <veh> <route_version> <node1> <node2> ...
LWFC1 CCMD <run_id> <seq> <cell> <command> <valid_ms> <reason>
LWFC1 OPACK <run_id> <seq> <ACCEPTED|REJECTED> <reason>
LWFC1 STATUS <run_id> <controller_ms> <pid> <tick_count> <estop 0|1>
```

- `<node>` in VOBS is the node the vehicle stands at, or the node it last left. `<edge>` is the edge it is on, leaving from that node, and `<progress>` runs from 0 to 1 along that edge, measured from that node. A stationary vehicle within 0.05 m of a node is at that node. `HELLO` uses the first 16 hex digits of the site.json SHA-256 (`3a60e281ecc19627`).
- `ROUTE` is sent immediately before the VCMD that first uses a new version, and again every 1 s while that version is current.
- `OPACK` answers an OP frame. The spec does not define a reply to OP, so this frame is an extension.
- `valid_ms` is a duration. The receiver applies a command until its own receipt time plus `valid_ms`.
- `controller_ms` in STATUS is the controller's clock and must not be compared with host time.
- `GO` always names a corridor end node, and `HOLD` and `STOP` never do.
- Cell commands: door `OPEN|CLOSE|HOLD`, lift `RAISE|LOWER|HOLD`, conveyor `RUN|STOP|HOLD`.

### Plant contract

The in-process test plant (`tests/lwfc/plant_sim.hpp`) follows these rules, and the host plant should follow them too.

- **Observations.** Report every vehicle and every cell every 100 ms.
- **Vehicle commands.**
  - `GO`: accelerate at 0.5 m/s² up to the speed limit, and never pass the corridor end node.
  - `HOLD`: decelerate at 1.0 m/s².
  - `STOP`, or no valid VCMD: brake at 2.0 m/s².
- **Handling.** Handle only while a valid VCMD carries PICK or PLACE. Pause handling otherwise. Report `PICKING` or `PLACING` during the work. Keep reporting `DONE_PICK` or `DONE_PLACE`, with the new load, until the vehicle moves.
- **Cells.** An expired CCMD holds the actuator.

## Journal (`include/lwfc/journal.hpp`, `replay.hpp`)

```
LWJ1 <seq> <ms> <W|D|I> <TYPE> [field ...] *<fnv1a32 of the text before " *">
```

`seq` increases by one per record across restarts. `ms` is the traffic manager's clock.

| Class | Types | Meaning |
| --- | --- | --- |
| W (write-ahead, recovered) | `BOOT <incarnation> <lines_applied>`, `ORDER <id> <from> <to> <load>`, `ASSIGN <id> <veh>`, `HELD <id> <reason>`, `PERMIT <id> <veh> <PICK\|PLACE>`, `PICKED <id> <veh> <station>`, `PLACED <id> <veh> <station>`, `DONE <id>`, `CLOSE <edge>`, `OPEN <edge>`, `ESTOP`, `RESUME`, `LIFT_UP <count>` | Must be durable before the replies they cover are sent |
| D (decisions) | `GRANT <veh> <version> <end> <nodes…>`, `PERMIT <veh> <motion> <end> <reason> <version> <task>`, `DEMAND <cell> <want> <epoch>`, `DETOUR <veh> <node> <EVICT\|CYCLE> <for>`, `DETOUR_DONE`, `DETOUR_CANCEL <veh> <node> <holder>`, `TRUNCATE`, `RESYNC`, `BREACH` | Informational |
| I (inputs, optional) | `VOBS <veh> <node> <edge> <progress> <x> <y> <speed> <load> <task>`, `CELL <cell> <state> <epoch>`, `OP <line>`, `TICK` | Written before the records they cause when `TrafficConfig::record_inputs` is set |

`lwfc::replay(lines)` restarts each incarnation from the journal lines before its BOOT record. It feeds that incarnation its I records and requires the records it produces to equal the recorded lines byte for byte. The recording may stop early (a killed process); records that were never written are counted as `unrecorded`. Route versions and cell demand epochs are `(incarnation << 20) | counter`, so they never repeat across restarts.

## Tests (`tests/lwfc/test_lwfc.cpp`)

These are host tests on simulated time:

- Reproduction of the 186 archived square-dispatch replies: path, `%.17g` distance, clearance and reason. Only the trailing guest-timing field is excluded.
- Protocol round trips and rejection cases.
- The journal format and its checksum.
- The cell-law sequences.
- Pairing and forgery drops, operator rejections, and a lease breach.
- A registered 12-order shift with all five vehicles and all three cells. It includes three or more door crossings, two conveyor pickups, two lift deliveries raised, an aisle closure, and an ESTOP and RESUME.
- The same shift with a restart of the traffic manager from its journal.
- Bit-for-bit replay with one and two incarnations; one altered decision is detected.
- A door obstruction while closing.
- A door fault under a gate lease. The crossing vehicle is held within 200 ms and finishes after RESUME.
- An ESTOP case and a stale-vehicle case.

Each step of every scenario checks these invariants:

- No pair of leased zones conflicts.
- No gate lease exists unless door_f is OPEN_LOCKED and the plant door is fully open.
- No CLOSE is demanded while the gate edge is leased.
- No lift approach lease exists unless lift_w is HOME_LOCKED and the plant lift is down.
- No handling permit is given at the conveyor unless the matching STOPPED_* state holds.
- No vehicle is outside its leased zones.
- Plant disc separation never falls below the sum of the radii minus 0.1 m.
- No lease breach occurs.

Every scenario also checks that orders keep completing, so a deadlock is detected.

## Host side: plant, runner and checker

These are Python 3.12 standard-library programs. The plant is a **host kinematic model**, not physics, and it never decides a route, a permit or a cell command.

```sh
python runtime/lwfc/build_lwfc.py --host                                        # the stand-in and the core tests
python runtime/lwfc/run_shift.py --stand-in --shift results/lwfc/shift-a.json   # HOST STAND-IN, build/lwfc-runs/<run>/
python runtime/lwfc/run_shift.py --stand-in --shift results/lwfc/shift-f.json --fault traffic-kill
python runtime/lwfc/check_lwfc.py build/lwfc-runs/<run> --negative              # re-check a run; tampered copies must fail
python -m unittest discover -s tests -p test_lwfc_stand_in.py                    # CI: a 30 s stand-in shift, checked
# QNX guest (the orchestrator, the single owner of the target session):
python runtime/lwfc/run_shift.py --owner-config <operator-local.json> --shift results/lwfc/shift-a.json   # results/lwfc/<run>/
```

### Plant (`plant.py`)

- It follows the plant contract above. It steps every 20 ms on absolute host deadlines and reports every vehicle and cell every 100 ms.
- A command acts from the first step at or after its host receipt time. It holds until receipt time + `valid_ms`. Reader threads timestamp each datagram on arrival.
- The door does not close while it is obstructed. The conveyor indexes the cases scheduled in the shift.
- `Plant.step()` is a pure function of the shift, the plant-side injections and the received frames with their receipt times. The checker therefore re-simulates every run and compares each sent frame and log record.
- On start it sends `HELLO` until `READY`. The shift clock starts at the next step. After 600 ms without any controller frame it sends `HELLO` every 500 ms, so a restarted gateway is paired again.
- Plant-side injections: `silence` (no VOBS for one vehicle), `door_obstruction`, `cell_fault` and `forge`. `forge` sends a replayed sequence number, the wrong direction, an unknown run, a field out of range, bad framing, and a VOBS from a second, unpaired socket.
- Logs:
  - `plant.ndjson.gz`: a 100 ms sample per vehicle and cell, with pose, speed, zone, task state, the command in force and the lease remaining. It also records events: zone entries, handling start and finish, cell sensor changes, cases, lift raises, injections, `OPACK`, `READY`.
  - `frames.ndjson.gz`: every frame sent and received, with its step and its host ns after the shift start. No address is ever written.

### Runner (`run_shift.py`, `guest.py`)

`--stand-in` runs the shift against `build/lwfc-host/lwfc_host` on loopback, labelled HOST STAND-IN everywhere. Operator lines travel as OP frames. Process faults are emulated on the single stand-in process:

- `kill`: TerminateProcess or SIGKILL, then a restart on the same journal after 0.5 s.
- `stop_cont`: suspend and resume.
- `door-cell-kill`: not applicable to the stand-in.

`--owner-config` is the QNX guest mode. It was written without access to the guest, and its first use will be the orchestrator's first guest run. The steps:

1. It reads the guest address, account, port, identity and known_hosts only from the owner configuration, and never logs the address.
2. It deploys `build/gcc_ntox86_64/lwfc/{lwfc_super,lwfc_traffic,lwfc_cell,lwfc_gw,lwfc_statusd}` into a fresh `/tmp/lwfc-<run>/` under their real names. It copies every file back and compares SHA-256 before anything runs.
3. It starts `lwfc_super` over SSH and records each stdout line with its host receipt time.
4. It writes the operator lines from a persistent guest shell (`echo '<line>' > /dev/lwfc/control`), at their shift times.
5. It takes snapshots (`cat /dev/lwfc/fleet /dev/lwfc/cells /dev/lwfc/orders`, `pidin -F '%a %b %N %p %J %B'`).
6. It injects process faults by name, with pids read from `pidin -F '%a %A'`.
7. At the end it stores a `slog2info` dump filtered to `lwfc*` buffer sets. It sends SIGTERM to `lwfc_super` and fetches every non-binary file from the run directory. A `*.journal` file is stored gzip-compressed.

Every captured guest text passes through a redaction of IPv4, IPv6 and e-mail addresses.

**Contract the runner assumes from the QNX processes.** Agree on these or change the runner's defaults:

- `lwfc_super` accepts `--super-args`. The default is `--run-id {run} --dir {dir} --udp-port {port}`, and `lwfc_gw` listens on UDP port 47210 unless `--port` says otherwise.
- `lwfc_statusd` provides `/dev/lwfc/control`. A write of an accepted line returns success, so the shell's exit status is 0. A rejected line returns an error.
- `lwfc_traffic` writes its journal with input records (`TrafficConfig::record_inputs`) to a file named `*.journal` in the run directory, on the guest's `CLOCK_MONOTONIC`.
- The slog2 buffer-set names start with `lwfc`.
- `lwfc_cell` has the cell name as an argument, for example `lwfc_cell door_f`.

Each run folder holds:

- `run.json`: the receipt. It contains the mode and label, the shift and fault digests, the clocks, the controller build or deployment digests, the plant timing and the file digests.
- `shift.json` and `fault.json`.
- `plant.ndjson.gz` and `frames.ndjson.gz`.
- `actions.ndjson`: every runner action, with host ns after the shift start.
- `controller/`: the stand-in logs and `traffic.journal`, or, for a guest run, `super.ndjson`, `snapshot-*.txt`, `slog2info.txt` and `guest/`.
- `check.json`.

### Checker (`check_lwfc.py`)

The checker never uses the controller's own order states, permits or counters as verdicts. Geometry and disc radii are recomputed from `site.json` and `sim/square_equipment.json`. All times are host ms after the shift start, and journal times are only compared with each other.

| Check | From | Rule |
| --- | --- | --- |
| `leases` | frames, plant zones | At every zone entry and every new GO, the physical zones plus the remaining corridor of each GO in force (its ROUTE from the vehicle's position to the end node) never conflict between two vehicles |
| `permits` | frames, plant zones and samples | An edge is entered only under a valid GO whose route contains it, in that direction, before the end node. Speed rises only under a valid GO. Without one the vehicle slows at least at 1.0 m/s² (HOLD) or 2.0 m/s² (STOP or expired) |
| `interlocks` | plant events, CCMD | `ef_gate` is entered or permitted only while the door is fully open. The door never leaves OPEN, and is never commanded CLOSE, with a vehicle on or permitted through the gate. The same holds for `shelf_dock` and the lift (HOME), plus no lift motion or RAISE during handling at the lift. Handling at the conveyor starts only in STOPPED_LOADED (pick) or STOPPED_EMPTY (place), and the belt never runs during it |
| `separation` | 100 ms samples | Disc gap ≥ −0.10 m (2 × the 0.05 m node tolerance); the minimum is reported |
| `orders` | OPACK or guest-shell exit status, plant handling events, journal W records | Each accepted order is DONE (pick of the right load at the pickup node, then the same vehicle's next place at the drop node; for `none`, rest at both nodes) or HELD with a reason. A controller DONE without physical evidence, a double DONE or a double assignment fails |
| `closure`, `estop`, `forged`, `operator_ops_accepted`, `expectations`, `fault` | as above | The registered shift and fault-case limits |
| `wire_vs_journal` | frames, journal | Each VCMD the plant received equals the permit recorded in the journal right after the matching `I VOBS` record (aligned on the %.17g observation fields) |
| `replay` | journal | `build/lwfc-host/lwfc_host --replay` reproduces every record bit for bit (all incarnations) |
| `plant_replay` | frames, plant log | The plant re-simulated from the received frames produces the same frames and log records |

`--negative` tampers with copies of a passing run, and each copy must fail the check that covers it:

- a gate entry while the door was not open;
- a delivery the plant never made;
- a GO the controller never sent;
- an altered journal decision with a valid checksum.
