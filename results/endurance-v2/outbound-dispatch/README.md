# Two outbound arrival gates

The operator selects a destination before each run. Four physical Endurance carriers share the same level Gazebo world. The moving carrier starts at (23.35, 1.50) m with 30 kg secured low and centered. Three other carriers receive zero drive effort. The actual QNX 8.0.0 x86_64 guest approves speed, braking and steering. The host validates the originating sample's 100 ms lease and applies finite wheel torque.

| Selected approach | Run | Elapsed simulation time | Final axle-frame origin x | Final speed |
|---|---|---:|---:|---:|
| Dispatch belt, x = 29.20 m | outbound-dd135f5893f048e6 | 7.60 s | 29.045 m | 0.0028 m/s |
| Pallet staging, x = 39.60 m | outbound-70ae7764916434b6 | 19.76 s | 39.440 m | 0.0218 m/s |

Both arrivals completed ten consecutive low-speed samples within the registered 0.22 m stopping envelope. Minimum lateral clearance at the doorway was 0.630 m. Collision geometry reconstructed from each machine's nine measured link poses gives this clearance. The waypoint marks the central aisle alongside each station. The physical missions end there with their loads secured.

The [first shipping attempt](attempts/shipping-01/) retains its full 35 s record. At 0.80 s the applying host had spent 57.0644 ms between updates with only 54.725 ms remaining on the preceding lease. It latched the physical stop while moving at 0.8498 m/s. The carrier stopped at x = 23.991 m. Host rearm masked 1,711 further positive guest targets. The repeat used the identical scenario, wheels and lease.

The [independent audit](report.json) binds simulation samples to wire decisions and preserves both the arrival and failed mission receipts. The world contains 14 registered E collision envelopes. Its [geometry](layout.json), [criteria](plan.json) and capture sources in `sources/` are frozen with the evidence.

```sh
python -m gazebo_bridge.outbound_dispatch_check --check --negative
```

With the documented Gazebo environment and the verified native guest available, run the acquisition inside that environment. The destination directory must be new. To acquire only one gate, add `--destination shipping` or `--destination outfeed`.

```sh
python -m gazebo_bridge.outbound_dispatch --out build/outbound-new --owner-config /path/to/private/operator-local.json
```
