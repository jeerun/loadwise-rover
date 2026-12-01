# LWFC: LoadWise Factory Control

This module is LoadWise Factory Control (LWFC) for the Transfer Court factory. Its portable C++17 core holds the traffic manager, the three cell laws, the LWFC1 wire protocol and the journal. These headers make no OS calls. Every API takes the time as an explicit integer millisecond argument on one clock that the caller supplies. On QNX that clock is the guest's `CLOCK_MONOTONIC`. In the host stand-in it is the host's monotonic clock. In the tests it is simulated time. Values from different clocks are never subtracted. On QNX the core runs as a supervised set of five programs (see [QNX process set](#qnx-process-set)).

What exists and what has been run:

| Piece | Where | Status |
| --- | --- | --- |
| Site model generated from the archived survey | `runtime/lwfc/gen_model.py` → `include/lwfc/site_model.inc` | Generated; `--check` passes |
| Route admission identical to `runtime/square_dispatch.cpp` `judge()` | `include/lwfc/admission.hpp` | Host test reproduces all 186 archived replies bit for bit |
| Traffic manager, cell laws, protocol, journal, replay | `include/lwfc/*.hpp` | Host tests pass on simulated time, and a liveness campaign of 26,000 simulated order streams with injected faults ended with every stream complete or documented and no safety violation (see [Liveness](#liveness-progress-watchdog-recovery-mode-and-campaign)) |
| Host stand-in | `runtime/lwfc/lwfc_host.cpp` | Built on Windows (llvm-mingw); exercised on loopback by `lwfc_probe.py` and by `tests/test_lwfc_stand_in.py` (commands below) |
| Request logic of the QNX processes (IPC structures, sender authority, gateway, traffic and cell services, period statistics, respawn policy) | `include/lwfc/qnx/*.hpp` except `qnx.hpp` | Host tests pass, including the registered shift through the split logic, a door cell killed under a gate lease, and a traffic restart (simulated time) |
| QNX processes `lwfc_super`, `lwfc_traffic`, `lwfc_cell`, `lwfc_gw`, `lwfc_statusd` | `runtime/lwfc/lwfc_*.cpp`, `include/lwfc/qnx/qnx.hpp` | Cross-compiled with the QNX SDP 8.0 `q++` (gcc 12.2.0) with `-Wall -Wextra`, no warnings. Run on the QNX 8.0.0 VirtualBox guest as development pilots only (`results/lwfc/plan.json` pilots, raw outputs in `results/lwfc/pilots/`): bring-up, process drills, the smoke shift, shift-a and every fault case passed the checker there, and the lwfc/hardened build passed the smoke shift, shift-a (twice) and all eight fault cases again; no registered guest run exists yet. The liveness build (`lwfc/liveness`: stopping span, progress watchdog and recovery mode, cell reply timing) has been cross-compiled without warnings, identically in two builds (SHA-256 `lwfc_super` `2f550787aed1fd8facbbe96a80aad7e083c7f6f9f552d8599d2668ec3f69029a`, `lwfc_traffic` `1c2047f04cadd6a31f21c422d087d40e6740b6d6e3d99fc45589b224d8260c3e`, `lwfc_cell` `f5438faadb50090a2a5383dc42f44dfb45d75d7a0fd85ac5d36f035ca52788b9`, `lwfc_gw` `41a4bd6b7ed260382dc4168d70f0c6dab7d6922c1793bfa486a4f8caaef62f01`, `lwfc_statusd` `3f35cff1eaf3370d815fb7e8ebcb83d4199c088d556baa3d6bbd2e2c58befef0`; all five differ from build D because `qnx.hpp` changed), and has not been run on the guest |
| Host kinematic plant, shift runner, independent checker | `runtime/lwfc/plant.py`, `run_shift.py`, `guest.py`, `check_lwfc.py`, `contract.py` | Run end to end against the host stand-in, and against the QNX guest as pilots (see [Host side](#host-side-plant-runner-and-checker)) |
| Shifts and fault matrix | `results/lwfc/shift-a.json`, `shift-f.json`, `faults.json`, `plan.json` | Draft, not registered (`registered_utc` null); revised once after the first pilots, with the reasons in `faults.json` revisions |

The host stand-in and the in-process simulation are development and CI tools. Their output is never QNX evidence. The cell laws are discrete, factory-level interlocks. They do not replace or change the Gazebo-validated continuous laws in `shipping_door.cpp`, `freight_berth.cpp` or `factory_handoff.cpp`.

## Build and test

```sh
python runtime/lwfc/gen_model.py --check     # the committed site_model.inc matches the survey
python runtime/lwfc/build_lwfc.py --host     # builds build/lwfc-host/{test_lwfc,test_lwfc_qnx,lwfc_host}, runs both tests, writes build.json
python runtime/lwfc/campaign.py --seed0 1000001 --count 16000 --variant -1 --out build/lwfc-campaign/mixed   # liveness campaign (below)
build/lwfc-host/lwfc_host --run-id dev-1 --port 47210 --journal build/lwfc-host/dev.journal --record-inputs
build/lwfc-host/lwfc_host --replay build/lwfc-host/dev.journal
python runtime/lwfc/lwfc_probe.py --host 127.0.0.1 --port 47210 --run-id dev-1   # scripted LWFC1 conversation
# inside the QNX SDP environment (qnxsdp-env.bat / qnxsdp-env.sh):
python runtime/lwfc/build_lwfc.py --qnx-target gcc_ntox86_64   # build/gcc_ntox86_64/lwfc/{5 ELFs, build.json}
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
- **Corridors.** A vehicle that stands at a node asks for the corridor of its whole remaining route to its next stop. The manager grants the corridor atomically only when every zone in it is free of conflict and every interlock holds. The route is computed with the admission Dijkstra on a graph that leaves out edges near stationary vehicles. When the stop itself is held by a stationary vehicle, or a stationary vehicle stands on every route to it, the vehicle HOLDs with `ZONE_HELD_BY:<veh>` and waits for that vehicle (the wait-for graph below). When the route is blocked by aisles, width or the door, it HOLDs with the judge reason; when admission allows a route and no single stationary vehicle blocks it, with `NO_CLEAR_ROUTE`. A zone on the route held by a moving vehicle gives `ZONE_HELD_BY:<veh>` without a wait-for edge. Zones behind the reported position are released. When a vehicle is reported at its corridor end but is still rolling, its GO stays in force until it reports speed 0.
- **Stopping span.** A permit change reaches the plant with the reply to the vehicle's next VOBS (one 100 ms observation period) and acts from the next 20 ms plant step, and HOLD decelerates at 1.0 m/s². The stopping span of a trusted vehicle is the leading part of its lease that it may still enter before a permit change can stop it: its position (its node; or its edge and that edge's far node); for a vehicle reported at a node but rolling onto the next edge of its lease (VOBS reports a node up to 0.05 m past it), that edge and its far node as well; and every further edge and node it reaches within `speed × 150 ms + speed² / (2 × 1.0 m/s²)` (`TrafficConfig::reaction_ms`, `hold_decel_mps2`). A stationary vehicle's span is its node. For a breached or unsynced vehicle the whole zone set counts. A closure, an intrusion or a re-sync never cuts a lease inside its holder's span.
- **Grant order within a tick.** Detours go first, by vehicle id. Vehicles with orders go next, in order submission sequence. Idle vehicles returning home go last, by id.
- **Unblocking.**
  - Eviction: an idle stationary vehicle that blocks a vehicle with an order is sent to a detour. An idle vehicle that is away from home and blocks another idle vehicle is also sent. The target is its home if free; otherwise the nearest free compatible station or siding that is clear of the waiting vehicle's route; otherwise any other free node that is nobody's stop and clear of that route. When no node qualifies the failure is reported, not silent: `D EVICT_STUCK <evictee> <for> <blocker|->` is recorded once while it lasts, and the evictee HOLDs with `EVICT_STUCK:<blocker>` and waits for the first stationary vehicle on its nearest way out (the admitted route, ignoring vehicles, to the nearest node clear of the waiting vehicle's route). The cycle breaker below then sees that dependency and can move a vehicle that has an order. Before this rule FL2, idle at store behind CV2 at hi_a (store's only exit), blocked CV1 and FL1 for good after a traffic restart, and nothing was recorded (review of release/rc1, finding 4: random streams 62189 and 61688, `test_review_rc1_streams`).
  - Cycle breaking: when stationary vehicles form a wait-for cycle, one member detours, clear of the routes the other members wait for: the lowest id first, then the other members by id. A cycle counts only when every member is at rest, has no detour and is not handling; a vehicle at the conveyor station that waits for the belt's turn is not handling. A member is skipped when the vehicle that waits for it waits for the conveyor's turn (`CELL_BUSY:conveyor_b`): moving the belt's customer does not hand the turn on (stream 62927). The detour target is the nearest free compatible station or siding; when none qualifies, any other node that is free, nobody's stop and clear of those routes. A cycle that no member can leave is not waited out silently: its members HOLD with `CYCLE_STUCK:<veh they wait for>`, and `D CYCLE_STUCK <members>` is recorded once while the set of stuck cycles is unchanged. Before this rule only the lowest id was tried and `detour()` gave up silently: after a traffic restart, random stream 3007 (no conveyor pickups) left CV2 at ship waiting for FL2 at outbound and FL2 for CV2 for good, at 4 of 13 orders, although FL2 could move (review of lwfc/integrated, finding 3; `test_restart_cycle`, which also closes the aisles around that line to check the CYCLE_STUCK report and its release).
  - Detour cancel: a detour is abandoned (`D DETOUR_CANCEL <veh> <target> <blocker|reason>`) when its target is held by a stationary vehicle, when a stationary vehicle stands on every route to it (the vehicle then waits for that one, `ZONE_HELD_BY:<veh>`), or when admission refuses the route. The vehicle is planned again in the same tick for its own stop and is under the rules above again. A detour waits only for a vehicle that is moving, or for the door or the lift. Before the second and third cases a detour whose route was blocked waited for ever, and the cycle breaker took the detouring member for a broken cycle: fault-free random streams 20588, 20624 and 30906 (conveyor pickups) deadlocked for good (review of release/rc1, finding 1, 22 of its 26 permanent stalls in 30,000 streams; `test_review_rc1_streams`). Without the first case a traffic restart between 15.5 s and 28 s of the fault-base orders deadlocked (22 of 111 restart times in a simulated sweep; `test_detour_target_taken` keeps six of them, and random order stream 178, which still takes a detour target, keeps the cancellation itself under test).
  - Interlock reservation: a vehicle whose corridor is refused only by the door or the lift (`DOOR_NOT_OPEN`, `LIFT_NOT_HOME`) reserves that corridor for the rest of the tick. A vehicle later in the grant order whose corridor conflicts with it waits with `RESERVED_BY:<veh>`.
  - Yield home: an idle vehicle returning home waits with `YIELD:<veh>` while its home conflicts with the stop of a vehicle that has an order.
  - The two rules before end an eviction/return livelock that random order streams found with no fault injected (safety review, finding 2): the order vehicle was refused at the door, and in the same tick the idle vehicle it had evicted was granted the way back to its home, which was the order vehicle's stop (seed 53: 27 eviction/return pairs by 1500 s, 6 of 10 orders). `test_livelock_streams` keeps five such streams and `test_random_streams` runs 460 random streams (200 without conveyor pickups, 100 with, 60 with conveyor pickups and a traffic restart, and 100 without conveyor pickups and with a traffic restart, the combination added after the review of lwfc/integrated); every one completes without an invariant violation. The earlier rules fail 5 of the named streams and 6 of the first 360.
  - These rules are deterministic. They are tested on these streams and on the liveness campaign below; they are not a proof of freedom from deadlock for arbitrary order streams. The progress watchdog below is the net for what they miss.
  - Throughput: the whole-route corridor serialises traffic. The longest time without an order completing among the 460 random streams is 195.8 s (stream 36, which completes at 873 s), and 268.5 s among the 22,000 fault-mix and fault-free streams of the campaign; the random-stream test therefore counts 300 s without a completion as a deadlock, while the registered scenarios keep 180 s.
- **Interlocks.**
  - A corridor that contains `ef_gate` asks `door_f` to OPEN. The manager grants it only when the door reports OPEN_LOCKED for the current demand epoch. The manager demands CLOSE once no lease covers the gate edge and no vehicle has asked for it for 3 s.
  - A corridor that contains `shelf_dock` needs `lift_w` HOME_LOCKED. Handling at the lift station also needs HOME_LOCKED. A load placed at the lift is raised (RAISE, then RAISED, then a `LIFT_UP` record, then HOME). This happens only when no lease covers `shelf_dock` and no vehicle is handling there.
  - `conveyor_b` serves one customer at a time. A customer keeps the turn while it still has its conveyor step and is committed to the station: its zones hold the conveyor node (it stands there, or drives there under its corridor). Otherwise the turn goes to the first committed candidate in order sequence, else to the first pickup, else to the first drop (no drop while a production case is known to wait on the belt). A vehicle that waits for the turn, at the station or before driving there, HOLDs with `CELL_BUSY:conveyor_b` and waits for the customer, so a cycle through the turn is visible to the cycle breaker. Before this rule the first candidate by order took the turn on every tick even when it could not reach the belt, while a candidate standing at the station waited invisibly; the customer is not journalled, so after a traffic restart random stream 51131 deadlocked (review of release/rc1, finding 5: streams 51131 and 62927, `test_review_rc1_streams`). A drop customer may enter only when the conveyor is STOPPED_EMPTY. A PICK permit needs STOPPED_LOADED and a PLACE permit needs STOPPED_EMPTY, both for the current demand epoch. A cell that leaves the state an interlock needs withdraws the permits that depend on it in the call that reports it, not at the next tick.
  - A drop customer that finds the belt stopped and loaded first asks for one index run (`D CONVEYOR REINDEX`): a case a vehicle placed is carried away by the running belt. If the belt stops loaded again, the case is a production case that only a pickup removes (`D CONVEYOR LOADED`): drops wait with `CONVEYOR_LOADED`, the belt runs, and the waiting vehicle evicts nobody. A pickup at the conveyor, or the belt seen STOPPED_EMPTY, clears it (`D CONVEYOR CLEAR`). The conveyor rule is checked before the zone rules, so a vehicle that may not use the belt yet does not evict whoever parks at the station. Before this rule a drop at the conveyor starved for as long as a production case waited, the belt stayed stopped, and the idle carrier at the station was evicted and came back every ~50 s (safety review, finding 4; `test_conveyor_drop`).
  - The door and lift interlocks are checked again on every tick, not only at the grant. A vehicle whose lease covers `ef_gate` while the door is not OPEN_LOCKED for the current epoch gets `HOLD DOOR_NOT_OPEN` and stays inside its leased zones. That case covers a door fault mid-crossing, and the first tick after a restart. A vehicle whose lease covers `shelf_dock` while the lift is not HOME_LOCKED gets `HOLD LIFT_NOT_HOME` in the same way.
- **Permits.** The manager computes each vehicle's permit every tick:
  - `GO <corridor end> <speed>`;
  - `HOLD <reason>`, which carries `PICK` or `PLACE` when a handling permit is granted, with reason `HANDLING`;
  - `STOP ESTOP`;
  - `STOP LEASE_BREACH:<why>`, used when a vehicle is reported outside its leased zones. A breached vehicle keeps its old lease and adds every zone it is observed in (its node, or its edge with both end nodes), and it counts as an obstacle, so no corridor is granted through where it really is. After RESUME it keeps the zones of its last observation while it re-syncs. Before this rule another vehicle was granted a corridor through a breached vehicle's real position (minimum disc gap −1.46 m; safety review, finding 1; `test_breach_protects_position`).
  - `HOLD ZONE_INTRUDED:<veh>` or `STOP ZONE_INTRUDED:<veh>`, for a vehicle whose lease a breached vehicle is observed in. The rule above protects the breached vehicle's position only against grants made after the breach. A lease granted before it is cut at once, in the observation that records the breach and on every later observation of the breached vehicle. When the first zone of the lease that conflicts with the observed position (its node, or its edge with both end nodes) lies beyond the holder's stopping span, the corridor ends at the last node before that zone (as a closure cuts a corridor), the holder gets HOLD in the permit refresh of that same call, and `D INTRUDED <veh> <intruder> HOLD <cut node>` is recorded. When it lies inside the span, the holder gets STOP and its lease is cut to the span, which releases every zone beyond it (`D INTRUDED <veh> <intruder> STOP <cut node>`, or `-` when nothing lay beyond the span). The holder takes no order and no new corridor until every intruder is trusted again, i.e. re-synced after RESUME and not breached (`D INTRUSION_CLEAR <veh>`); then it finishes its remaining corridor. Before the cut CV1 kept its GO through SC1, put inside CV1's active corridor at ship, and drove into it (minimum disc gap −1.46 m; review of lwfc/integrated, finding 2; `test_breach_into_lease`). Before the span rule the STOP path kept the holder's whole corridor, so every re-sync of the intruder after RESUME conflicted with zones the holder would never use and was breached again for good (review of release/rc1, finding 2: its `minimal 0` case, 79 of 80 `intrude` and 60 of 60 `stopfar` cases stuck after RESUME); and a holder reported at a node while rolling onto the next edge was cut to that node and breached at its next observation (finding 3, `minimal 2`: 80 of 80 compliant holders breached). `test_intrusion_span` keeps these cases. The hold reaches the plant with the holder's next VCMD, i.e. within one observation period (100 ms); until then the plant still applies its previous GO lease.

  An ESTOP sets every permit to STOP before the call returns. Other HOLD reasons are `IDLE`, `ARRIVED` (at rest at the end of a corridor before the next tick has planned for it), `RESYNC`, `UNLOCATED`, `STALE_OBS`, `SETTLING`, `DOOR_NOT_OPEN`, `LIFT_NOT_HOME`, `CELL_BUSY:conveyor_b`, `CONVEYOR_NOT_READY`, `CONVEYOR_LOADED`, `ZONE_HELD_BY:<veh>`, `RESERVED_BY:<veh>`, `YIELD:<veh>`, `CYCLE_STUCK:<veh>`, `EVICT_STUCK:<veh>`, `RESYNC_CUT:<veh>`, `NO_CLEAR_ROUTE`, the recovery-mode reasons `RECOVERY:<veh>`, `AT_STOP`, `BLOCKED_BY:<veh>` and `RECOVERY_MOVES_SPENT`, and the admission reasons (`AISLE_CLOSED`, which is also the reason of a vehicle whose corridor a CLOSE cut at its node, `INSUFFICIENT_WIDTH`, …). Every HOLD and STOP carries a reason, and only a GO says `GRANTED`; the tests check both at every step.
- **Stale observations.** When a vehicle's last VOBS is more than 250 ms old (the survey age limit of square_dispatch), the vehicle HOLDs with `STALE_OBS` and keeps its leases. Other vehicles plan around it.
- **RESYNC.** Leases are never recovered. A vehicle is trusted only after 2 consecutive fresh VOBS that report it stationary. It then claims its node, or the edge it is on together with that edge's far node (`D RESYNC`). A trusted lease that conflicts with the claim only beyond its holder's stopping span is cut at the last node before the conflict (`D RESYNC_CUT <holder> <claimant> <cut node>`; the holder HOLDs with `RESYNC_CUT:<claimant>` if the cut leaves it at its node), and the claim stands. Any other conflict, with a trusted vehicle's stopping span, a breached vehicle's protected zones or a re-syncing vehicle's observed zones, means that two vehicles stand in conflicting zones, which no lease can resolve: `D OCCUPANCY_CONFLICT <claimant> <zone> <other> <other zone>` is recorded and the claimant is breached (`STOP LEASE_BREACH:RESYNC_CONFLICT`), so the intrusion rule above holds the other one. Both stay stopped until one of them has been moved and RESUME is given; until then this is the reported end of a stream (the campaign below counts it as documented). After a traffic restart the vehicles claim in vehicle order, so the second of such a pair to claim is the breached one, whichever of the two moved without a permit. The manager grants no corridor and demands `KEEP` from every cell until the whole fleet has synced.
- **CLOSE and OPEN.** `CLOSE <edge>` affects new routes. A trusted vehicle's corridor that holds the closed edge beyond the vehicle's stopping span is cut at the node before the edge (`D TRUNCATE <veh> <end node> <edge>`). A vehicle that can no longer stop before the edge, because the edge lies inside its stopping span, keeps its corridor and clears the edge. A breached vehicle's zones are a protection set and are never cut. Before the span rule a vehicle reported at a node (up to 0.05 m past it) while rolling onto the closed edge was cut to that node and breached at its next observation (review of release/rc1, finding 3: its `minimal 1` case and 60 of 60 `closeedge` holders; `test_close_rolling` keeps the case and the review's sweep, in which a closure of a later edge still cuts 54 corridors in 60 streams).
- **Progress watchdog and recovery mode.** With an assigned order pending the manager must make progress: a trusted vehicle reported in another zone (motion), or an order step (arrival at a stop, a pick, a place). After 30 s without either (`TrafficConfig::watchdog_ms`), or 300 s without an order step (`livelock_ms`, for vehicles that move without getting anywhere), it enters recovery mode (`D RECOVERY ENTER <NO_MOTION|NO_ORDER_STEP> <ms>`). Time under ESTOP or while the fleet re-syncs is not counted, and RESUME and a restart start the count again. Recovery mode ends at the next order step (`D RECOVERY EXIT PROGRESS <moves>`), when no order is assigned any more (`NO_ASSIGNED_ORDER`), or when an ESTOP or a re-sync holds the fleet (`ESTOP`, `RESYNC`). In recovery mode the normal corridor and unblocking rules are off, and one vehicle moves at a time:
  - While a trusted, observed vehicle holds a corridor (it drives, or the door or the lift holds it inside its corridor), nobody else gets one, and every other stationary vehicle HOLDs with `RECOVERY:<that vehicle>` (`D RECOVERY WAIT <veh> <reason>` when that corridor is not under GO).
  - Otherwise the leader is the vehicle of the first assigned order, in submission order, that can take a step towards its order's stop. Its detour, if any, is cancelled (`DETOUR_CANCEL … RECOVERY`). Its route is the admitted route that respects aisle closures and the door and ignores vehicles. (1) When no vehicle's zones conflict with that route, the leader is given its corridor through the normal grant with all its lease and interlock checks (`D RECOVERY GO <veh> <stop>`), or waits for the door or the lift with that reason. (2) Otherwise the first movable vehicle on the route, nearest to the leader first, is sent to the nearest node it can reach now (around stationary vehicles and closed aisles) that is clear of the leader's route, free, and no other vehicle's order stop or detour target (`D RECOVERY MOVE <veh> <node> <leader>`). Movable means trusted, observed, stationary at a node, not intruded and not handling; an idle vehicle or one with an order alike. (3) Otherwise the first stationary vehicle on the way out of a movable blocker is moved clear of the leader's route and of that way out (the leader itself only clear of the way out). A leader that has used 15 recovery steps (`recovery_moves`, 3 × the fleet) is set aside with `RECOVERY_MOVES_SPENT` until the next order step or operator line.
  - A leader that cannot take a step is skipped with its reason as its HOLD reason: not at rest (`SETTLING`), `STALE_OBS`, `ZONE_INTRUDED:<veh>`, `LEASE_BREACH` (its permit stays STOP), `AT_STOP` (its next step is handling, which its cell allows or not), a conveyor reason, an admission reason, or `BLOCKED_BY:<veh>`. When no leader can take a step, every vehicle HOLDs with a reason, the step is tried again on every tick, and `D RECOVERY STUCK <leader> <reason>` (a vehicle blocks the way and cannot be moved: `BLOCKED_BY`, `RECOVERY_MOVES_SPENT`, `NO_CLEAR_ROUTE`) or `D RECOVERY HOLD <leader> <reason>` (the leaders wait for a cell, a handling step, an aisle or a fault) is written once until it changes.
  - Why this cannot wait in a circle: one corridor exists at a time and every other vehicle is a fixed obstacle, so no two corridors wait for each other. The leader's route does not depend on where vehicles stand, a relocated vehicle is sent clear of it, and nothing else moves meanwhile, so each completed step (1) brings the leader to its stop, which is an order step and ends recovery, and each step (2) removes one vehicle from that route for good. Steps per leader are bounded, so recovery either reaches an order step or ends in a reported HOLD or STUCK; it never waits silently, and every grant goes through the normal lease and interlock checks, so it cannot break a safety invariant. This is an argument for the rules as written, not a proof that recovery finds a way whenever one exists: a configuration that needs moves these three steps do not try ends in `RECOVERY STUCK` with its reason.
- **Recovery.** `Traffic::start(now, &journal_lines)` rebuilds orders, assignments, handling progress, inventory, closures, the ESTOP state and the reset count from the W records. It stops at the first invalid line. The caller must cut that torn tail off before it appends; `lwfc_host` does this.

## Cell laws (`include/lwfc/cells.hpp`)

Each cell law steps every 20 ms. It takes `observe(now, sensor, obstruction, fault)`, `set_demand(now, {want, epoch, reset})` and `step(now)`, and outputs `command()`, `state()`, `reason()` and the adopted `epoch()`. Until the law has a demand it only commands HOLD.

| Cell | States | Rules |
| --- | --- | --- |
| door_f | CLOSED, OPENING, OPEN_LOCKED, CLOSING, JAM_HOLD, FAULT | OPEN or CLOSE on demand; OPENING moves to OPEN_LOCKED on the OPEN sensor; an obstruction while CLOSING moves to JAM_HOLD, which commands OPEN; after 3 s clear and open the door goes back to CLOSING, or to OPEN_LOCKED if OPEN is wanted; travel longer than 3.0 + 1.0 s is a FAULT |
| lift_w | HOME_LOCKED, MOVING, RAISED, FAULT | RAISE and HOME on demand; travel longer than 4.0 + 1.0 s, or an obstruction while MOVING, is a FAULT |
| conveyor_b | RUNNING, STOPPING, STOPPED_EMPTY, STOPPED_LOADED, FAULT | STOP_PICK and STOP_PLACE stop the belt after at least 2 s of running (index time); a STOPPED_EMPTY with STOP_PICK runs again to index a case; a stop longer than 1.5 + 1.0 s, or an obstruction, is a FAULT |

These rules apply to every cell:

- A locked state (CLOSED, OPEN_LOCKED, HOME_LOCKED, RAISED, STOPPED_*) whose sensor disagrees moves to FAULT with reason `SENSOR_MISMATCH`.
- **A travel completes only on a reading taken under its command.** The cell answers every reading with its command, and the plant acts on a command from its receipt. OPENING, CLOSING, MOVING (each direction; a reversal starts the count again) and STOPPING therefore lock only on the second reading received in that travel, the first one sampled after the cell had answered with the travel's command, provided the reply reached the plant before it sampled that reading (the reply timing below enforces this). Before this rule a CLOSE then OPEN demand flip between two readings left the door in OPENING with the last stored reading OPEN, which the cell had answered with CLOSE; the law locked OPEN_LOCKED on it while the plant door was at 0.993 and closing, and traffic gave CV2 a GO on `ef_gate` with the door at 0.98 (random stream 3089, no fault: then a SENSOR_MISMATCH fault and 0 of 10 orders; review of lwfc/integrated, finding 1). `test_cells` keeps the flip for the door (the plant executed the CLOSE, and the CLOSE never reached it) and for the lift, and `test_door_reversal_stream` the stream; both fail with the earlier law. The cost is one observation period on a reversal; a normal 3 s door travel reads dozens of times.
- **Reply timing.** The rule above needs each reply to reach the plant before the plant samples its next reading. The law enforces that instead of assuming it (review of release/rc1, finding 6: at a reply delay of about 210 ms and above the earlier law locked the door open while it was closing, and the lift home while it was rising). A reading confirms a travel only when (1) it arrived 50 to 150 ms after the reply to the reading before it was sent, and that reply was delivered (`lwfc_cell` reports a failed `MsgReply`, i.e. the gateway's 10 ms `TimerTimeout` had expired, through `unanswered()`); and (2) no reply with the opposing command (CLOSE for an open lock, OPEN for a closed one, RAISE for a home lock, LOWER for a raised one, RUN for a stopped belt) was sent within the reply window before it: 500 ms once the law has timed a response, and 2000 ms before that and again after a REPLY_LATE. A response is the time from a reply that starts a visible motion (door OPEN from CLOSED or CLOSING and CLOSE from OPEN or OPENING, lift RAISE from HOME and LOWER from RAISED, conveyor RUN from a stop) to the first reading that shows the motion. It is timed only from a clean start, with no reply of the same command in the 2000 ms before, so an earlier reply cannot be taken for its cause. A timed response above 300 ms (`CellTiming::reply_ceiling_ms`: the reply delay plus at most one 20 ms plant step and one 100 ms observation period, so a reply delay above about two observation periods) latches FAULT `REPLY_LATE`, which RESUME clears like any fault. A refused reading does not lock (reason `UNTIMELY_READING`); the travel locks on a later reading or times out. `lwfc_cell` prints the counts as `unanswered=` and `untimely_readings=` in its STATS lines. Only a lock after a reversal waits: a door or lift at rest commands its own position, so after a full travel the opposing command is seconds old. `test_cell_timing` drives door and lift laws against a 20 ms plant with readings every 100 ms at a random phase and random demand flips (300 trials per law and case): no early lock at constant reply delays of 0 to 1900 ms; no fault up to 240 ms; REPLY_LATE in all 600 trials at 300 and at 400 ms, and in 583 and 487 at 1000 and 1900 ms (the others time out, or keep reversing without a lock); no early lock under guest stalls of 60 to 400 ms or with 20 % of the replies lost. The earlier law locked early in 167 and 156 of the 600 trials at 212 and 240 ms. Not covered: a round trip that grows from below 300 ms to above 500 ms between two timed travel starts, and any round trip above 2000 ms (at 2500 ms the fuzz shows early locks in 88 of 600 trials). The lock after a reversal takes up to 0.5 s longer (2 s before the first timed response); `test_cells` keeps the door, lift and conveyor cases.
- A fault input moves the cell to FAULT.
- FAULT latches until the demand's `reset` count changes (each RESUME increments it) while the fault input is 0. The law then derives its state again from the sensor.
- With more than 250 ms between observations (2 missed observations at 100 ms), the law commands HOLD and reports FAULT/`STALE_OBS`. When observations resume, the law derives its state from the sensor again.
- **Start and respawn mid-travel.** A cell process that starts (or is respawned by `lwfc_super`) while its actuator is moving derives OPENING, CLOSING or MOVING from the sensor. Such a state is never a locked one, so no interlock trusts it. The law commands HOLD until its first demand arrives in a report reply; a lift found MOVING takes the direction of that demand. The travel timeout counts from the adoption of the demand, not from the start of the process, so a respawn alone never latches a FAULT. Before this rule a lift found MOVING latched FAULT `UNKNOWN_TRAVEL` at once, and only RESUME cleared it; the `door-cell-kill` fault cases have no RESUME (lwfc/host report). `test_cells` and the split test `split-lift_w-killed-mid-travel` keep the case; the latter fails with the earlier law.
- The manager trusts a reported cell state only when the cell echoes the epoch of the current demand. `KEEP` tells a cell to continue its last adopted demand; the manager sends it after a restart.

## LWFC1 wire protocol (`include/lwfc/protocol.hpp`)

The protocol carries one ASCII frame per UDP datagram, at most 512 bytes. Fields are separated by single spaces. No leading or trailing space is allowed, and the only allowed control character is one trailing LF. `seq` is a decimal integer greater than 0, without leading zeros, and it strictly increases per sender. Decimals have the form `-?(0|[1-9]\d{0,5})(\.\d{1,9})?`; exponents, `+`, `inf` and `nan` are rejected. A frame is dropped and counted by reason when its framing is bad, the run is unknown, the sequence does not increase, a field is out of range, the entity is unknown, or the sender is not paired. The drop reasons are `FRAMING`, `MAGIC`, `TYPE`, `FIELDS`, `RANGE`, `ENTITY`, `UNKNOWN_RUN`, `WRONG_SITE`, `FOREIGN_SENDER`, `UNPAIRED`, `SEQUENCE` and `WRONG_DIRECTION`.

**One plant per run** (`proto::Pairing`, used by `lwfc_gw` and the stand-in). The first `HELLO` with the right run and site pairs its sender (address and port). A `HELLO` from any other sender is dropped as `FOREIGN_SENDER` while the paired plant has been heard from within the last 2 s, so a second sender that has learnt the run id can never report a position or move a lease; its VOBS, COBS and OP frames are `UNPAIRED`. A plant that restarts on a new socket pairs again once the old socket has been silent for 2 s; by then every lease the old socket held has expired at the plant (`valid_ms` is 300). The gateway keeps only the paired plant's address, so there is no peer table to fill. Before this rule a second sender that sent `HELLO` was paired as well, and a false VOBS from it moved CV1's lease (safety review, finding 3); `test_second_sender` and the gateway test keep that case.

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

**Size and recovery time.** The journal is not rotated; it grows for the whole run and a respawned `lwfc_traffic` reads all of it. Measured on the QNX 8.0 VirtualBox guest (development pilots, guest `CLOCK_MONOTONIC`): the 600 s shift-a with input records wrote 59,112 lines and 4,691,973 bytes (about 7.8 kB/s, 28 MB per hour). With that journal in place (pilot dev-288898), `lwfc_traffic` went from SPAWN to READY with all 59,112 lines recovered in 147 ms, and after a `kill -9` from SPAWN to READY with 59,257 lines in 92 ms (DEATH to READY 656 ms including the 0.5 s respawn back-off). The journal's `fdatasync` maximum was 52.9 ms in the incarnation that started on the preloaded journal, before the kill (`/dev/lwfc/cells`), and 3.8 ms (one sync) in the incarnation after it (its STOP line). While it recovers, requests to it time out at the clients (10 ms) and the plant's leases run out, which is what a respawn does anyway. The bound we work to: one run of at most 3600 s (`run_shift.py` refuses longer shifts), i.e. about 28 MB of journal on the guest `/tmp`, which is `/data` with 49,796 KB available of 64,136 KB (`df -k /tmp` in pilot dev-2021d3); recovery has been measured only up to the 4.7 MB of a 10-minute shift. A longer service life needs a checkpoint and segment rotation, which is not implemented.

| Class | Types | Meaning |
| --- | --- | --- |
| W (write-ahead, recovered) | `BOOT <incarnation> <lines_applied>`, `ORDER <id> <from> <to> <load>`, `ASSIGN <id> <veh>`, `HELD <id> <reason>`, `PERMIT <id> <veh> <PICK\|PLACE>`, `PICKED <id> <veh> <station>`, `PLACED <id> <veh> <station>`, `DONE <id>`, `CLOSE <edge>`, `OPEN <edge>`, `ESTOP`, `RESUME`, `LIFT_UP <count>` | Must be durable before the replies they cover are sent |
| D (decisions) | `GRANT <veh> <version> <end> <nodes…>`, `PERMIT <veh> <motion> <end> <reason> <version> <task>`, `DEMAND <cell> <want> <epoch>`, `DETOUR <veh> <node> <EVICT\|CYCLE> <for>`, `DETOUR_DONE <veh> <node>`, `DETOUR_CANCEL <veh> <node> <blocker\|reason\|RECOVERY>`, `EVICT_STUCK <evictee> <for> <blocker\|->`, `CYCLE_STUCK <veh,veh,…>`, `TRUNCATE <veh> <end> <edge>`, `RESYNC <veh> <node> <edge\|-> <version>`, `RESYNC_CUT <veh> <claimant> <cut node>`, `OCCUPANCY_CONFLICT <veh> <zone> <other> <other zone>`, `BREACH <veh> <why> <node\|-> <edge\|->`, `INTRUDED <veh> <intruder> <HOLD\|STOP> <cut node\|->`, `INTRUSION_CLEAR <veh>`, `CONVEYOR <REINDEX\|LOADED\|CLEAR> …`, `RECOVERY ENTER <why> <ms>`, `RECOVERY EXIT <why> <moves>`, `RECOVERY GO <veh> <stop>`, `RECOVERY MOVE <veh> <node> <leader>`, `RECOVERY WAIT\|HOLD\|STUCK <veh> <reason>` | Informational |
| I (inputs, optional) | `VOBS <veh> <node> <edge> <progress> <x> <y> <speed> <load> <task>`, `CELL <cell> <state> <epoch>`, `OP <line>`, `TICK` | Written before the records they cause when `TrafficConfig::record_inputs` is set |

The liveness build adds D record types only (`EVICT_STUCK`, `RESYNC_CUT`, `OCCUPANCY_CONFLICT`, `RECOVERY …`) and new `DETOUR_CANCEL` reasons. The line format and the W records are unchanged, so the journal keeps the name LWJ1: recovery reads only W records, and journals of earlier builds recover on this one and the other way round. A journal replays bit for bit only on the core that wrote it (the checker's replay provenance).

`lwfc::replay(lines)` restarts each incarnation from the journal lines before its BOOT record. It feeds that incarnation its I records and requires the records it produces to equal the recorded lines byte for byte. The recording may stop early (a killed process); records that were never written are counted as `unrecorded`. Route versions and cell demand epochs are `(incarnation << 20) | counter`, so they never repeat across restarts.

## Tests (`tests/lwfc/test_lwfc.cpp`)

These are host tests on simulated time:

- Reproduction of the 186 archived square-dispatch replies: path, `%.17g` distance, clearance and reason. Only the trailing guest-timing field is excluded.
- Protocol round trips and rejection cases.
- The journal format and its checksum.
- The cell-law sequences, including a door CLOSE/OPEN and a lift RAISE/HOME demand flip between two readings and the delayed lock of the reply timing (`test_cells`), and the reply-delay fuzz of `test_cell_timing`.
- Pairing and forgery drops, operator rejections, and a lease breach: before another vehicle's grant (`test_breach_protects_position`) and into another vehicle's active GO corridor (`test_breach_into_lease`).
- Named streams: five former livelocks, a conveyor drop under a production case, random stream 3089 (door reversal), random stream 3007 with its traffic restart (wait-for cycle), a wait-for cycle no member can leave until the aisles reopen (CYCLE_STUCK), and 460 random order streams.
- The regressions of the review of release/rc1: its seven deadlocked streams (`test_review_rc1_streams`: 20588, 20624 and 30906 without a fault; 62189 and 61688 with a late restart; 51131 and 62927 through the conveyor turn); a CLOSE of the edge a vehicle is rolling onto, and the review's 120-stream `closeedge` sweep (`test_close_rolling`); a breach inside a holder's stopping span (`minimal 0`, `minimal 2`) and the review's 220-stream `intrude` and `stopfar` sweeps (`test_intrusion_span`); recovery mode on two campaign streams and on 80 streams with the watchdog at 3 s (`test_recovery_mode`); three streams with an aisle closed until 1000 s (`test_watchdog_closure`); and 240 chaos streams of the campaign generator (`test_chaos_sample`).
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
- No lease breach occurs, except the one a scenario injects. Against a breached or re-syncing vehicle's zones only a STOPped trusted vehicle may hold a conflicting zone.
- Every HOLD and STOP carries a reason, and only a GO says GRANTED.

Every scenario also checks that orders keep completing, so a deadlock is detected.

**Regressions against release/rc1.** The suite also compiles against the core of release/rc1 (`68bddd6`); small shims at the top of `test_lwfc.cpp` set or read the watchdog and reply-timing settings only when the core has them. Extract that core and build against it:

```sh
mkdir -p build/rc1-core && git archive 68bddd6 include/lwfc | tar -x -C build/rc1-core
g++ -std=c++17 -O2 -Wall -Wextra -ffp-contract=off -Ibuild/rc1-core/include -Itests tests/lwfc/test_lwfc.cpp -o build/rc1-core/test_lwfc
(cd build/rc1-core && ./test_lwfc ../lwfc-host/square_dispatch_fixture.txt)
```

Run on 1 December 2026 with the pinned llvm-mingw `g++`, that build failed 49 of its 15,402 checks, and every new regression above among them: the seven streams of the review stalled; the rolling closure and every `closeedge` case of the entered edge breached its holder; `minimal 0`, `minimal 2` and all 220 `intrude` and `stopfar` cases failed; the watchdog closure streams completed 4, 1 and 2 orders before the reopening instead of 8, 4 and 5; the cell laws locked early in the fuzz from 212 ms and in the `test_cells` flips; and 49 of the 240 chaos-sample streams broke an invariant (45 lease conflicts, 2 vehicles outside their lease, 2 HOLD permits with reason GRANTED). The current core passes all 15,402.

`tests/lwfc/test_lwfc_qnx.cpp` tests the request logic of the QNX processes on the host (simulated time, not QNX evidence): the IPC structures and their range checks, the sender authority matrix, the gateway's drops and replies, the period histograms, the respawn policy and the journal cut offsets. It also runs the registered 12-order shift through `tests/lwfc/split_core.hpp`, which connects the gateway, the traffic service and three cell services with copies of the real IPC structures and the same sender checks. The shift runs three ways: plain, with the door cell killed while a vehicle holds the gate lease and respawned 0.5 s later, and with `lwfc_traffic` restarted from its journal at 52 s. Each journal replays bit for bit.

### Liveness: progress watchdog, recovery mode and campaign

`test_lwfc --campaign <seed0> <count> <variant>` runs chaos streams: the random order streams above (8 to 16 orders in the first 120 s) with faults drawn per seed for variant -1: conveyor pickups, a traffic restart (early or late), one to three aisle closures of 10 to 60 s, one or two ESTOP/RESUME, a vehicle silent for 0.3 to 3.3 s (stale observations), a door obstruction, a cell fault input for 1 to 4 s followed by RESUME, a cell process restart (a fresh law), a vehicle moved without a permit to a free node (RESUME 5 to 15 s later), and one moved into another vehicle's lease (RESUME, then an operator move to a free node and RESUME while the two still conflict). Variant -2 adds a breach into a lease that nobody clears; such a stream may end documented, in an `OCCUPANCY_CONFLICT` for a pair that includes the intruder, with the breached one of the pair holding `STOP LEASE_BREACH:RESYNC_CONFLICT` and the two standing in conflicting zones in the plant. Every other stream must complete; any safety violation fails it. `runtime/lwfc/campaign.py` runs blocks of seeds in parallel and sums the summary lines. The campaign of 1 December 2026 (host build, simulated time, not QNX evidence; summaries in `results/lwfc/campaign/`):

| Variant | Seeds | Streams | Complete | Documented | Failed | Safety violations | Longest still (completed streams) | Longest without a completion | Recovery mode |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| -1, fault mix | 1000001-1016000 | 16,000 | 16,000 | 0 | 0 | 0 | 43.8 s | 268.5 s | 29 streams, all complete |
| -2, with uncleared breaches | 2000001-2004000 | 4,000 | 3,317 | 683 | 0 | 0 | 44.8 s | (documented streams stall) | 690 streams |
| 0, no fault | 3000001-3003000 | 3,000 | 3,000 | 0 | 0 | 0 | 22.0 s | 231.1 s | none |
| 1, conveyor pickups, no fault | 3100001-3103000 | 3,000 | 3,000 | 0 | 0 | 0 | 21.7 s | 240.0 s | none |

"Still" is measured in the plant, not by the watchdog: an assigned order pending, no ESTOP, no vehicle changing its physical zone and no pick or place. Both longest still times among completed streams are an operator closure that every pending order needed (`packing_dock` from 151.4 s to 198.4 s in stream 1013301, `shelf_dock` from 229.7 s to 275.7 s in stream 2002486), held with `AISLE_CLOSED` and recorded. The minimum disc gap was 0.020 m. The test plant braked harder than 1.0 m/s² under GO 86 times (69 and 17 in the first two rows), each in the last centimetres of a corridor, 90 to 160 ms after a HOLD for the door, the lift or a re-sync was lifted; none followed a cut of that vehicle's lease. Before these rules the review of release/rc1 found 26 permanent, unreported stalls in its 30,000-stream sweep (no fault, conveyor pickups, restarts, closures, ESTOP, a silent vehicle, a door obstruction and combinations), 3 of them in 6,000 fault-free streams.

## QNX process set

On the QNX 8.0 guest LWFC runs as five programs from one folder, for example `/tmp/lwfc-<run>/`, under their real names. `lwfc_super` starts the others.

| Process | SCHED_RR | Channel and name | Role |
| --- | --- | --- | --- |
| `lwfc_super` | 30 | private channel | `posix_spawn` of the static table (`include/lwfc/qnx/supervision.hpp`) with explicit policy and priority, an empty signal mask, default dispositions and its own process group per child. `procmgr_event_notify(PROCMGR_EVENT_PROCESS_DEATH)` with an event registered by `MsgRegisterEvent(SYSMGR_COID)` and made updateable, so the pulse carries the dead pid; `waitpid()` gives the status; a 100 ms timer pulse sweeps `waitpid()` as well. Respawn back-off 0.5 s, 1 s, then 2 s; OUT_OF_SERVICE after 3 deaths in 60 s; `kill -USR1` clears the latch. After every spawn and death it sends the roster (the pid of every role) to the `lwfc_traffic` it spawned, checked with `ConnectServerInfo()`. |
| `lwfc_traffic` | 22 | `/dev/name/local/lwfc_traffic` | The traffic manager. 50 ms `SIGEV_PULSE` timer on `CLOCK_MONOTONIC`. Write-ahead journal `<run-dir>/traffic.journal`: every record is written before the reply it covers, and a batch with a W record is `fdatasync()`ed first (`--sync w`, the default). On start it recovers the journal and cuts a torn tail. Input records are on by default, so the journal replays on the host (`lwfc_host --replay`). |
| `lwfc_cell <name>` | 20 (door_f, lift_w), 18 (conveyor_b) | `/dev/name/local/lwfc_cell_<name>` | One binary; the law is chosen by argv. 20 ms pulse timer; the law's watchdog commands HOLD and reports FAULT/STALE_OBS after more than 250 ms without an observation. A reporter thread sends the cell state to `lwfc_traffic` under `TimerTimeout(10 ms)` after every release and at once after a state change; the reply carries the demand and the gateway pid. |
| `lwfc_gw` | 15 | no channel | The only networked process. It binds the UDP port, then locks its abilities (with `-U` it continues as that user). It forwards VOBS and OP to `lwfc_traffic` and COBS to the cell, each under `TimerTimeout(10 ms)`, and returns the owner's reply as ROUTE/VCMD, CCMD or OPACK. When an owner times out, refuses or is gone it sends nothing (the plant's lease runs out) and skips that owner for 50 ms. STATUS once a second. |
| `lwfc_statusd` | 10 (base) | `/dev/lwfc/{fleet,cells,orders}` 0444, `/dev/lwfc/control` 0200 | Resource manager. Its channel has no fixed priority, so each request runs at the client's priority. Reads take a fresh text from `lwfc_traffic`; writes are parsed with the OP parser and forwarded. A malformed or rejected line fails the write with EINVAL; an unreachable `lwfc_traffic` fails it with EAGAIN. |

Rules every process follows:

- **IPC.** Requests are the fixed-size structures of `include/lwfc/qnx/msg.hpp`, with types above `_IO_MAX`. A server accepts a request only when the received and the sent lengths equal the structure size, the header is valid and the sender's pid is the one the roster registered for that role. Otherwise it answers `MsgError` with EBADMSG, EPERM, EINVAL or ENOSYS. Only the parent may send the roster. A cell accepts COBS only from the gateway pid that `lwfc_traffic` names. `_IO_CONNECT` from `name_open()` is answered EOK.
- **Channels.** The server channels are created by the process itself (`ChannelCreate` + `dispatch_create_channel` + `name_attach`) with `_NTO_CHF_FIXED_PRIORITY | _NTO_CHF_DISCONNECT`. A `_PULSE_CODE_DISCONNECT` releases the client's server connection with `ConnectDetach(scoid)`. `_NTO_CHF_UNBLOCK` is deliberately not set: a client whose `TimerTimeout` expires while REPLY-blocked is released by the kernel at once, so a stopped server cannot hold a control client past its timeout. This is the same choice `runtime/governord.cpp` makes. The pulse handler still answers `_PULSE_CODE_UNBLOCK`. Timer pulses carry a random cookie, and a pulse with another value is counted and ignored.
- **Clients.** Every `MsgSend` is preceded by `TimerTimeout` on the SEND and REPLY states. The timeouts are 10 ms for the gateway and the cells, and 50 ms for the supervisor's roster and the resource manager. A connection whose server is gone is reopened by name on the next call.
- **Server authentication.** `/dev/name/local` is open to any local process, so a name proves nothing. `lwfc_super` pins the exact pid it spawned before it sends the roster. Every other client (the cells' reporters, the gateway's owners, the resource manager) accepts a server only when its parent is the client's own parent, i.e. when `lwfc_super` spawned it; the parent is read with `DCMD_PROC_INFO` on `/proc/<pid>/ctl` (same user, so no XPROCESS ability is needed). Anything else is refused with EACCES before a request is sent, noted in slog2 and counted (`untrusted=`). On the guest, a `lwfc_traffic` started by hand while the real one was latched OUT_OF_SERVICE held the name and was refused by all five clients (pilot drill, see `results/lwfc/plan.json` pilots).
- **Privileges.** After setup each process calls `mlockall()`, which the QNX 8.0 library reference documents as a no-op because all memory stays locked. It then locks its abilities. With `-U uid[:gid]` (passed on by `lwfc_super`) it replaces its supplementary groups with the one group, denies and locks every non-root ability except CHANNEL_CONNECT, PROT_EXEC and MAP_FIXED, and continues as that user (the `-U` path has not been run on the guest). Without `-U` it stays root, denies and locks every root ability except PROT_EXEC, MAP_FIXED and CHANNEL_CONNECT, and reports `abilities=root_locked`. `lwfc_super` keeps root and denies and locks the 23 root abilities it never uses (it keeps SETTYPEID: the System Security Guide says a process without it "may not even spawn a process"); the change is not inherited by its children. Respawns after this lockdown work on the guest (kill -9 drills). `--no-lockdown` (on `lwfc_super`, passed to every child) turns this off for diagnosis only.
- **Supervisor start.** `lwfc_super` sets SIGCHLD to SIG_DFL without SA_NOCLDWAIT (an ignored SIGCHLD inherited from its parent would keep children from becoming zombies and blind `waitpid()`), refuses a `--port` outside 1..65535 before it spawns anything, and makes the shared stdout non-blocking: a reader that stops draining it cannot block a control loop, a line that does not fit is dropped and counted (`say_dropped=` in STATS, STOP and END lines), and slog2 keeps everything.
- **Journal durability.** A failed `write()` of the journal, or a failed `fdatasync()` of a batch with a W record, makes `lwfc_traffic` exit (code 4) before it replies; `lwfc_super` respawns it and the new process recovers from what is on disk.
- **Logs.** Each process registers its own slog2 buffer set `lwfc` with one buffer named after its role (`super`, `traffic`, `door_f`, `lift_w`, `conveyor_b`, `gw`, `statusd`). On the supervisor's stdout, which the children share, each process prints one line per event, written with a single `write()`:

  ```
  LWFC1 <SUPER|TRAFFIC|CELL|GW|STATUSD> <guest_ms> <EVENT> <name> <pid> <detail>
  ```

  `guest_ms` is the guest's `CLOCK_MONOTONIC` in ms. `detail` is one token of comma-separated `key=value` pairs. The events are:
  - `lwfc_super`: START, LOCKDOWN, SPAWN, SPAWN_FAILED, DEATH, OUT_OF_SERVICE, RESET, ROSTER, STOP, EXIT, END, ERROR.
  - The services: READY, STATS (every 10 s and at stop), ERROR and ORPHANED.
  - `lwfc_traffic` also prints ROSTER, CELL_LOST and OP.
  - Each cell also prints STATE, TRAFFIC_LOST and TRAFFIC_BACK.
  - `lwfc_gw` also prints OWNER_LOST and OWNER_BACK.

  A service ends by itself (ORPHANED) when its parent is gone.
- **Period statistics.** `lwfc_traffic` and each cell measure the interval between timer releases and the work time per release with `ClockCycles()` (SYSPAGE `cycles_per_sec`). They report p50, p95, min and max of the interval, the work p50, p95 and max, and the overruns. An overrun is an interval longer than 1.5 periods. A percentile is the upper edge of a 10 µs interval bin or a 2 µs work bin. Clients report MsgSend round trips the same way. The figures appear in the STATS lines and in `/dev/lwfc/cells`.
- **A lost cell.** When the roster shows that a cell's process is gone, `lwfc_traffic` feeds `cell_report(UNKNOWN)` for that cell at once. It uses the ordinary input, which is journalled as an I record and replays bit for bit. Vehicles that lease the cell's guarded edge therefore hold at the next tick. The host split-shift test measured 40 ms of simulated time. The respawned cell adopts the current demand from its first report reply.

### Starting the set on the guest

1. Build inside the SDP environment: `python runtime/lwfc/build_lwfc.py --qnx-target gcc_ntox86_64`. Copy the five ELFs from `build/gcc_ntox86_64/lwfc/` to `/tmp/lwfc-<run>/` with the project's digest round trip. Compare them with `elf_sha256` in `build.json` and make them executable.
2. Start, in the foreground of the session or with `nohup` (an ignored SIGHUP stays ignored):

   ```sh
   /tmp/lwfc-<run>/lwfc_super --run-id <run> --bin-dir /tmp/lwfc-<run> --run-dir /tmp/lwfc-<run> --port 47210 [--bind <guest address>] [-U <uid>:<gid>] [--duration-s <s>]
   ```

3. Expected lines, in this order for `lwfc_super`. The lines of the other processes interleave.

   ```
   LWFC1 SUPER <ms> START lwfc_super <pid> run=<run>,sched=RR30,priority_set=1,death_notify=1,death_errno=0,sweep_ms=100,record_inputs=1,sync=w,user=root
   LWFC1 SUPER <ms> LOCKDOWN lwfc_super <pid> denied_root_abilities=24,result=0,mlockall_rc=0
   LWFC1 SUPER <ms> SPAWN lwfc_traffic <pid> binary=lwfc_traffic,policy=RR,priority=22,attempt=1,pgroup=own
   LWFC1 SUPER <ms> SPAWN lwfc_cell.door_f <pid> binary=lwfc_cell,policy=RR,priority=20,attempt=1,pgroup=own
   LWFC1 SUPER <ms> SPAWN lwfc_cell.lift_w <pid> ...priority=20...
   LWFC1 SUPER <ms> SPAWN lwfc_cell.conveyor_b <pid> ...priority=18...
   LWFC1 SUPER <ms> SPAWN lwfc_gw <pid> ...priority=15...
   LWFC1 SUPER <ms> SPAWN lwfc_statusd <pid> ...priority=10...
   LWFC1 TRAFFIC <ms> READY lwfc_traffic <pid> sched=RR22,chid=<n>,period_ms=50,journal=/tmp/lwfc-<run>/traffic.journal,recovered_lines=0,recovery=COMPLETE,torn_tail_cut=0,incarnation=1,record_inputs=1,sync=w,mlockall_rc=0,abilities=root_locked,uid=0,parent=<super pid>
   LWFC1 CELL <ms> READY lwfc_cell.door_f <pid> sched=RR20,chid=<n>,service=lwfc_cell_door_f,period_ms=20,watchdog_ms=250,mlockall_rc=0,abilities=root_locked,uid=0
   LWFC1 GW <ms> READY lwfc_gw <pid> sched=RR15,udp_port=47210,bind=any,run=<run>,owner_timeout_ms=10,mlockall_rc=0,abilities=root_locked,uid=0
   LWFC1 STATUSD <ms> READY lwfc_statusd <pid> sched=RR10,paths=/dev/lwfc/{fleet,cells,orders,control},timeout_ms=50,parent_watch=1,mlockall_rc=0,abilities=root_locked,uid=0
   LWFC1 SUPER <ms> ROSTER lwfc_traffic <pid> generation=<n>,incarnation=1,lost_cells=0
   LWFC1 TRAFFIC <ms> ROSTER lwfc_traffic <pid> generation=<n>,door_f=<pid>,lift_w=<pid>,conveyor_b=<pid>,gw=<pid>,statusd=<pid>,lost=0
   LWFC1 CELL <ms> TRAFFIC_BACK lwfc_cell.door_f <pid> traffic_pid=<pid>          (one per cell: the first report was answered)
   LWFC1 TRAFFIC|CELL|GW <ms> STATS ...                                            (every 10 s)
   ```

4. Look at it on the guest: `pidin -P lwfc_super` (names, priorities, RECEIVE states), `pidin -p lwfc_traffic abilities`, `ls -l /dev/lwfc /dev/name/local`, `cat /dev/lwfc/fleet /dev/lwfc/cells /dev/lwfc/orders`, `echo ESTOP > /dev/lwfc/control`, `echo RESUME > /dev/lwfc/control`, `slog2info -b lwfc`.
5. From the host: `python runtime/lwfc/lwfc_probe.py --host <guest address> --port 47210 --run-id <run>`. It should print `PROBE PASS`. The probe is not the plant: the vehicles stand still at home.
6. Fault drills: `kill -9 <pid>` of a cell, of `lwfc_traffic` or of `lwfc_gw` should print DEATH with `status=signal:9`, then SPAWN after `backoff_ms`. A new `lwfc_traffic` prints READY with `recovered_lines` greater than 0. A new `lwfc_gw` needs a fresh HELLO from the plant, because pairing is per process. `kill -STOP <traffic pid>; sleep 2; kill -CONT <traffic pid>` stalls the traffic manager: the gateway's and the cells' requests time out after 10 ms, and the plant's leases run out. Three kills of one process within 60 s print OUT_OF_SERVICE; `kill -USR1 <super pid>` prints RESET and respawns it. `kill <super pid>` stops the set in reverse order and prints STOP, EXIT and END lines.

### Guest pilots: what the QNX 8.0 guest showed

Development pilots on the QNX 8.0.0 VirtualBox guest (2 vCPU, 1 GB), before any registration. Each is listed in `results/lwfc/plan.json` pilots, and its raw output is kept byte for byte under `results/lwfc/pilots/<id>/` (index and known defects in `results/lwfc/pilots/README.md`, digests in `SHA256SUMS`). Figures below are pilot measurements on that guest, not registered results, and each names the pilot it comes from.

- Bring-up: all six processes print READY with the table's SCHED_RR priorities; `pidin` shows the real names and priorities (the cells' reporter threads in CONDVAR, `lwfc_gw` in SIGWAITINFO inside `poll()`); `/dev/lwfc/{fleet,cells,orders}` read with `cat`; `echo … > /dev/lwfc/control` takes ORDER, ESTOP and RESUME (exit 0) and refuses a bad line (exit 1); `slog2info -b lwfc` lists the seven buffers.
- Drills: `kill -9` of a cell, `lwfc_traffic` or `lwfc_gw` prints DEATH `status=signal:9` in the same millisecond and SPAWN after the back-off. DEATH to READY of a first death (0.5 s back-off) took 524 to 656 ms on the guest clock in the first round of pilots: dev-1b3440 524, 542 and 569 ms; dev-f6d124 545, 568 and 583 ms; dev-0bc9d1 584 ms; the seven fault pilots with a kill 582 to 607 ms; dev-288898 656 ms with the 4.7 MB journal to recover. The second round's four kills took 505 to 605 ms (dev-dbbb17 505, dev-7fb9be 590, dev-40970c 603, dev-f19abd 605). A second death within 60 s (1 s back-off) took 1,065 and 1,095 ms (dev-0bc9d1, dev-1b3440); a new `lwfc_traffic` recovers its journal; `kill -STOP` of `lwfc_traffic` makes the cells and the gateway time out (errno 260, ETIMEDOUT) and `cat /dev/lwfc/fleet` report it unavailable; three deaths in 60 s latch OUT_OF_SERVICE and `kill -USR1` resets it; an impostor `lwfc_traffic` is refused by every client.
- Found on the guest and fixed: the QNX 8.0 `strtod()` is not correctly rounded (see `proto::detail::decimal`): 8384 of the 60001 inputs 0.000..60.000 parse one ULP off on the guest and 0 on the build host (pilot dev-2021d3, which repeats the unretained probe dev-41bfe8 with the same probe ELF bytes); the replay provenance compared a QNX-only header; three draft fault expectations did not fit the real process isolation (`faults.json` revisions).
- Seen and left as is: every `lwfc_super` connection to `lwfc_traffic` delivers one `_IO_DEVCTL` (0x106, 16 bytes, dcmd 0x318 = `DCMD_CHR_ISATTY`, logged in slog2) that `lwfc_traffic` answers with ENOSYS; the other clients' connections do not, and marking the connection close-on-exec did not change it; a respawned `lwfc_traffic` refuses the cells' first reports (EPERM) for the ~100 ms until `lwfc_super`'s roster reaches it.
- shift-a pilot dev-4263ad (600 s, build C of `results/lwfc/pilots/README.md`): checker PASS; timer periods on the guest: `lwfc_traffic` 50 ms p95 52.65 ms, max 55.6 ms, 0 overruns; cells 20 ms p95 21-22.5 ms, max 30-34 ms, 1 to 3 overruns (> 30 ms) in about 30,000 periods; gateway to `lwfc_traffic` MsgSend p50 34 µs, p95 182 µs, max 4.9 ms; journal `fdatasync` max 10.3 ms.
- Second round, lwfc/hardened build (`lwfc_traffic` 3815fafe…, `lwfc_cell` fd55098a…; the other three ELFs unchanged): the smoke shift (dev-07494b), shift-a twice (dev-bc77ed, dev-504ed3: 12/12 orders, 30,000 replies compared with 0 mismatches, replay MATCH, ESTOP at rest 696 ms after the send) and all eight fault cases (dev-d91144, dev-7fb9be, dev-dbbb17, dev-f19abd, dev-7100f3, dev-40970c, dev-2fef27, dev-a98d7a) passed the checker. Timer periods in dev-504ed3, with nothing else running on the host: `lwfc_traffic` p95 54.68 ms, max 64.5 ms, 0 overruns; cells p95 22.7-23.6 ms, max 31.9-44.8 ms, 12 to 61 overruns in about 30,000 periods; MsgSend p95 210 µs, max 4.3 ms; `fdatasync` max 11.0 ms. That is less regular than dev-4263ad, with per-tick work still at p95 0.39 ms (traffic) and 0.06 ms (cells); the cause was not identified, and host load is not controlled. These pilots do not exercise the three defects fixed in that build (host-test regressions do); they show that the build runs the registered shift and the draft fault matrix on the guest.

## Host side: plant, runner and checker

These are Python 3.12 standard-library programs. The plant is a **host kinematic model**, not physics, and it never decides a route, a permit or a cell command.

```sh
python runtime/lwfc/build_lwfc.py --host                                        # the stand-in and the core tests
python runtime/lwfc/run_shift.py --stand-in --shift results/lwfc/shift-a.json   # HOST STAND-IN, build/lwfc-runs/<run>/
python runtime/lwfc/run_shift.py --stand-in --shift results/lwfc/shift-f.json --fault traffic-kill
python runtime/lwfc/check_lwfc.py build/lwfc-runs/<run> --negative              # re-check a run; tampered copies must fail
python -m unittest discover -s tests -p test_lwfc_stand_in.py                    # CI: a 30 s stand-in shift, checked
python -m unittest discover -s tests -p test_lwfc_slog2.py                       # the per-run slog2 filter, on the retained pilot dumps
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
- `door-cell-kill` and `door-cell-kill-gate`: not applicable to the stand-in.

`--owner-config` is the QNX guest mode. It has been run against the QNX 8.0 guest as development pilots (`--pilot`, see the pilots in `results/lwfc/plan.json`); no registered guest run exists yet. The steps:

1. It reads the guest address, account, port, identity and known_hosts only from the owner configuration, and never logs the address.
2. It deploys `build/gcc_ntox86_64/lwfc/{lwfc_super,lwfc_traffic,lwfc_cell,lwfc_gw,lwfc_statusd}` into a fresh `/tmp/lwfc-<run>/` under their real names. It copies every file back and compares SHA-256 before anything runs.
3. It starts `lwfc_super` over SSH and records each stdout line with its host receipt time.
4. It writes the operator lines from a persistent guest shell (`echo '<line>' > /dev/lwfc/control`), at their shift times.
5. It takes snapshots (`cat /dev/lwfc/fleet /dev/lwfc/cells /dev/lwfc/orders`, `pidin -F '%a %b %N %p %J %B'`).
6. It injects process faults by name, with pids read from `pidin -F '%a %A'`.
7. At the end it sends SIGTERM to `lwfc_super`, then stores the `slog2info` lines of this run's processes only: the buffer sets `lwfc.<pid>` of `lwfc_super` and of every pid in its SPAWN lines, respawns included. slogger2 keeps the buffers of processes that have exited, so the guest's dump also shows earlier runs; their lines are counted in `actions.ndjson` (`dropped_other_processes`) and not kept, and the guest's logs are never cleared. Before this filter, 7 of the 14 pilot dumps held other runs' lines (`results/lwfc/pilots/README.md`; `tests/test_lwfc_slog2.py`). It then fetches every non-binary file from the run directory. A `*.journal` file is stored gzip-compressed.

Every captured guest text passes through a redaction of IPv4 (also in the `a.b.c.d.port` form QNX prints for sockets), IPv6 and e-mail addresses.

### Runner and QNX process contract

One contract, kept in `runtime/lwfc/contract.py` and checked by `tests/test_lwfc_contract.py`, which reads the C++ sources and fails when the runner and the processes drift apart (`python -m unittest discover -s tests -p test_lwfc_contract.py`). Before it, the runner started `lwfc_super --dir … --udp-port …`, which `lwfc_super` rejects with exit 2 (QNX and evidence reviews).

| Item | Value |
| --- | --- |
| Binaries | `lwfc_super lwfc_traffic lwfc_cell lwfc_gw lwfc_statusd`, deployed under these names into `/tmp/lwfc-<run>/` with a SHA-256 round trip and checked against `elf_sha256` of `build/gcc_ntox86_64/lwfc/build.json` (every binary must be listed) |
| `lwfc_super` command line | `--run-id {run} --bin-dir {dir} --run-dir {dir} --port {port}` plus `--bind {bind}`; options with a value: `--run-id --bin-dir --run-dir --bind --port -U --sync --duration-s`; flags `--no-record-inputs --no-lockdown`; anything else prints the usage line and exits 2 |
| Gateway address | `{bind}` is the guest's own address from the owner configuration, so `lwfc_gw` receives only on the host-only interface (`--bind-any` turns this off). The runner records only the template; a literal address in `--super-args` is refused |
| UDP port | 47210 (`lwfc_super --port`, also `lwfc_gw`'s default); `lwfc_super` refuses a port outside 1..65535 |
| Journal | `<run-dir>/traffic.journal`, input records on by default, times on the guest's `CLOCK_MONOTONIC`; fetched gzip-compressed as `controller/guest/traffic.journal.gz` |
| slog2 | one buffer set `lwfc` per process, buffers `super traffic door_f lift_w conveyor_b gw statusd`; the runner keeps the `slog2info` lines of the run's own pids (`run_shift.slog2_for_run`) |
| `/dev/lwfc` | `fleet`, `cells`, `orders` (0444) and `control` (0200). `echo '<line>' > /dev/lwfc/control`: exit 0 when `lwfc_traffic` accepted the line; the write fails with EINVAL (shell exit 1) for a malformed or rejected line and with EAGAIN when `lwfc_traffic` did not answer within 50 ms |
| Cells and roles | `lwfc_cell <door_f\|lift_w\|conveyor_b> --run-id …`; roles `lwfc_traffic lwfc_cell.door_f lwfc_cell.lift_w lwfc_cell.conveyor_b lwfc_gw lwfc_statusd` at SCHED_RR 22, 20, 20, 18, 15, 10, `lwfc_super` at 30 |
| stdout | `LWFC1 <SUPER\|TRAFFIC\|CELL\|GW\|STATUSD> <guest_ms> <EVENT> <name> <pid> <detail>` on `lwfc_super`'s stdout, recorded as `controller/super.ndjson` with host receipt times |
| Guest | the run is labelled QNX 8.0 only when `uname -s` is QNX and `uname -r` starts with 8.0 |

Pilots: `--pilot` writes a guest development run to `build/lwfc-dev/<run>/` (ignored by git) and removes `/tmp/lwfc-<run>/` from the guest once its files are fetched (also after a failure, after the set is stopped and the journal saved). Registered guest runs go to `results/lwfc/<run>/`.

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
