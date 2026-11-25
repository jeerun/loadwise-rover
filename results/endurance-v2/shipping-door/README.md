# Shipping F overhead door

A carrier with a 30 kg case approaches the east shipping gate, waits while the 48 kg shutter rises, and drives through when its upper lock and measured clearance permit entry. The controller then retracts the lock and lowers the shutter after the vehicle's tail clears. The 1 ms nominal run recorded 1,600 replies from the QNX 8 x86-64 guest. At the centre of the gate, the observed lower shutter edge was 1.680 m high and the top of the loaded vehicle was 0.840 m. [Nominal physical trace](nominal/trace.csv) · [QNX guest and executable identity](nominal/native.json)

| Case | Change to the physical fixture | Evidence to inspect |
|---|---|---|
| Nominal | The service stop and independent curtain test bar stay parked. | The carrier waits at X = 41.35 m. The upper lock extends, the carrier passes X = 42.60 m and the door recloses. [Native recording](nominal/trial.json) |
| Jammed | A separate steel stop slides into the vertical path of the upper section. | Contact began at 5.184 s. QNX issued 1,302 stalled-travel holds starting at 5.98 s. The leaf stopped 0.376 m above the floor and the carrier stayed on the waiting side. [Sensor packets](jammed/contact-packets.json.gz) · [Native trace](jammed/trace.csv) |
| Obstruction | A guided test bar enters the monitored slab during the first closing stroke and then withdraws. | QNX requested reopening at 12.22 s, held the upper position at 13.00 s, then commanded the second closure after the bar cleared. The shutter reached its closed position at 18.74 s. [Physical poses](obstruction/poses.json.gz) · [Native trace](obstruction/trace.csv) |
| Finer solver | Nominal plant at 0.5 ms, controlled by the same C++ law compiled for the host. | Compare position, latch, minimum clearance and terminal speed at 50 Hz. [Host trace](host-fine/trace.csv) |

## Plant and authority

The opening spans 2.40 m along Y. Five joined 328 mm sections make up a single vertically guided panel with a 1.67 m stroke. A separate pin enters beneath the raised panel. The solid panel, pin, obstruction and contact-bearing service stop each have measured dynamics. The 1 ms and half-millisecond runs share the surveyed floor and the same rigid-body parameters. A vertical hoist force supplies the weight term and bounded speed correction. This models a straight vertical door with no curved overhead track or articulated folding between sections. [Survey](../../../sim/shipping_f.json) · [Physics model and collision geometry](../../../sim/shipping_door.py)

The native arbiter decides the applied speed target and leaf/lock references from the physical position, velocity, vehicle envelope, terminal latch position and obstruction measurement. Entry requires a raised, settled leaf, the observed upper lock, at least 100 mm above the vehicle and 80 mm on each side. The crossing camera records all nine truck links, the four gate links and the independent test bar. Position/orientation samples use metres and scalar-last unit quaternions. [Registered controller](../../../runtime/shipping_door.cpp) · [Protocol wire and clocks](nominal/wire.json.gz)

Gazebo on the host applies finite wheel torques, a bounded hoist force and finite-effort latch and test-fixture drives at each solver step. The QNX program uses separate intake and arbiter processes, `ChannelCreate`, `ConnectAttach`, `MsgSend`, `MsgReceive`, `MsgReply` and monotonic `TimerTimeout`. The recorded decision time measures the arbiter's policy call; the host round-trip clock includes SSH, guest scheduling and IPC. The independent 100 ms host lease latches braking and holds the measured leaf and pin positions if a matching command is late or unavailable. Physical time advances in lockstep. These timing samples belong to the workstation/VM arrangement. [Per-step applied forces](nominal/actuation.json.gz) · [Late replies and parser regression](commissioning/README.md)

## Reproduce

The CPU-only checker reconstructs clearance from the recorded physical collision bounds. The acceptance limits were frozen before acquisition. [Criteria](../../../gazebo_bridge/shipping_door_criteria.json)

```sh
python -m gazebo_bridge.check_shipping_door --check --negative
python -m runtime.check_shipping_door_qnx --check --negative
```

For acquisition, use the project's Gazebo Harmonic installation. Build the host C++ controller with `python -m runtime.shipping_door`. In an activated SDP 8 target environment, `python -m runtime.shipping_door --qnx` builds the guest executable for x86-64 and registers both supported worlds. Each run uses a fresh output folder. The private operator configuration locates the previously verified guest and authenticated channel.

```sh
python -m gazebo_bridge.shipping_door --out build/door-normal --case nominal --owner-config PATH_TO_LOCAL_CONFIG
python -m gazebo_bridge.shipping_door --out build/door-jam --case jammed --owner-config PATH_TO_LOCAL_CONFIG
python -m gazebo_bridge.shipping_door --out build/door-beam --case obstruction --owner-config PATH_TO_LOCAL_CONFIG
python -m gazebo_bridge.shipping_door --out build/door-finer --case nominal --step .0005
```

The experiment covers a straight approach, one registered loaded carrier, a mechanical jam and a side-entry curtain test. It is a simulation study of the control sequence, physical clearance and recorded faults.
