# QNX route admission for Transfer Court

Open [the square factory map](../../../submission/Factory-Square.html) to select a vehicle, pickup and destination. QNX 8.0.0 on x86_64 evaluated the recorded choices against the same 36 × 36 m metric survey. The guest calculated every route and its minimum straight-aisle side clearance. The archive includes 180 station-pair requests covering six stations, three vehicle types and two gate states, followed by six specific clearance, closure and freshness tests.

| Vehicle and job | Commissioning input | Guest decision | Distance | Minimum side clearance |
| --- | --- | --- | ---: | ---: |
| Endurance, E outbound to F shipping | Gate open | Admit via the shipping gate | 6.70 m | 0.700 m |
| Endurance, same job | Gate closed | Admit via the court and east arcade | 47.40 m | 0.375 m |
| Endurance, same job | Gate closed and east access blocked | Hold at origin | — | — |
| Forklift, E outbound to D packing | Gate closed and west access blocked | Hold for insufficient width | — | — |
| Endurance, same restrictions and destination | Gate closed and west access blocked | Admit through the 1.35 m aisle | 24.52 m | 0.375 m |

All 186 decisions belong to guest session `square-dispatch-4f26b7cb870805aa`. The host supplied registered graph endpoints and lane conditions. The guest checked destination compatibility, rejected survey age above 250 ms, selected a feasible shortest route and returned the waypoint sequence. Of the 72 holds, 60 were incompatible destinations, nine insufficient width, one a closed aisle, one a closed gate with its alternate blocked and one stale input. World-bound executable identity, target and guest channel are recorded in [native.json](native.json). It also includes fresh guest probes for a sequence duplicate and a changed survey identity.

The metric uses centerline distance and per-side lateral allowance for the vehicle's declared width. The origin identifies a graph node and the destination identifies the station capability. Swept corners, steering dynamics, simultaneous traffic and vertical clearance require their own tests. The shipping gate's separately recorded physical crossing and actuator faults are in [the shipping-door trial](../shipping-door/README.md).

## Reproduce the audit

From the repository root, run the portable standard-library check on Python 3.12 or newer.

```sh
python -m gazebo_bridge.check_square_dispatch --check --negative
```

The checker replays each recorded request against the saved survey. It independently finds the shortest distance and validates each edge, waypoint, side clearance, hold reason and native protocol exchange. It also verifies the exact original survey, generated register, target evidence and producer source hashes. The six controlled record corruptions cover identity, sequence, policy, distance, clearance and waypoint integrity.

With the QNX SDP activated and the configured project VM running, rebuild and acquire into an unused directory.

```sh
python -m runtime.square_dispatch --build --qnx
python -m runtime.square_dispatch --out build/square-route-repeat --owner-config <local-operator-config>
python -m gazebo_bridge.check_square_dispatch --write --dir build/square-route-repeat --negative
```

The acquisition deploys the compiled route service, verifies its downloaded bytes and uses QNX message passing for the decisions. The workbook is [requests.json](requests.json), replies and host timing are in [wire.json.gz](wire.json.gz), and independently reconstructed paths are in [report.json](report.json). The guest's monotonic interval measures the graph decision in its worker, while the host send/receive interval additionally includes SSH transport. Both are samples from this VM session.
