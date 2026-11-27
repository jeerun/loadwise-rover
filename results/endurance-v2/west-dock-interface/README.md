# Can PT1 hand a carton to the West lift?

The Shipping F order contains a 3 kg carton secured to a 20 kg freight pallet. The route ends at a staging mark south of the lift. Three separate questions determine whether a dispatcher can treat this order as ready to raise.

**Commission the steering before authorizing an automatic handoff.** Replaying the approved parking commands on the four-wheel contact model left PT1 facing along the aisle. The guided setdown succeeded when started already facing the deck. The original lift profile separately held the incoming 23 kg order.

![Original and recessed parking maneuvers with measured vehicle heading and position against the route reference](../west-parking-contact/parking.png)

| Independent test | 1 ms physics step | 0.5 ms physics step |
| --- | --- | --- |
| PT1 parking, original aisle | 87.7 mm from staging, 90° heading error | 87.7 mm, 90° |
| PT1 parking, recessed aisle | 330.6 mm from staging, 90° heading error | 330.6 mm, 90° |
| Aligned setdown and withdrawal | All three runners supported, 225.55 N total | All three runners supported, 230.06 N total |

The tested drive uses two powered rear wheels and two passive fork rollers on parallel axes. Wheel and tine load measurements recur throughout the maneuver, but the vehicle misses the required quarter-turn. The 85.14 s result for the pocket is the timing of the earlier prescribed-path run. It cannot be used as a measured delivery time for the wheel-contact model. [Command replay and measured parking poses](../west-parking-contact/report.json)

On the guided bench, all three runners first registered deck support at about 18.4 s. The 23 kg unit remained on the stationary platform during withdrawal. In the final half-second the fork tips were 0.475 m clear of the deck. The fine-step mean includes one 451.11 N sample. The other 49 samples matched the modeled weight of 225.55 N. The bench has guided fore-aft and vertical axes. It starts from its own aligned pose and applies host-controlled finite forces. [Free pallet, contacts and checks](../west-setdown-contact/report.json)

## Where must the pallet go?

![West staging and deck positions beside the measured fork, free-pallet and runner-contact traces](contact.png)

At the registered staging pose, the fork tips are 0.475 m short of the near edge of the deck. The pallet centre has to travel another 1.405 m along the fork axis to reach the deck centre. When centred, the pallet board has 40 mm to either deck edge but only **15 mm** to the parked side pusher. A 20 mm shift toward the pusher still fits inside the deck and intersects the pusher. Once lowered, the tines have 25 mm clearance above the deck and 30 mm below the pallet board. These are nominal dimensions. [Geometry and source identities](registration.json)

The previous route clearance and transit times end at staging. The wheel-contact trial drives the last parking maneuver. A separate guided-fork trial starts aligned, with the lift locked at floor level. Its independent initial state matters whenever the parking truck misses the staging pose. [Parking trials](../west-parking-contact/) · [Guided setdown trials](../west-setdown-contact/)

## What would QNX authorize?

The commissioned lift controller binds its original world and 120 kg handling unit to the binary. Two fresh sessions on the QNX 8.0.0 x86_64 guest received the same supported, at-home input flags from the first recorded floor-level sample. Only the declared gross weight differed between observations. Each case started in the intake phase.

| Declared gross mass | Native decision | Meaning |
| ---: | --- | --- |
| 23 kg | `HOLD LOAD_MASS` | This arriving order is outside the commissioned mass profile. |
| 120 kg | `RAISE FLOOR_SUPPORT` | The commissioned order may raise under these input conditions. |

The probes exercised the controller in isolation and identify a configuration limit. The measured forces and contact outcomes for the 120 kg transfer come from its separate physical trial. [New QNX requests and replies](intake.json) · [Original West loading trial](../freight-berth/README.md)

## Reproduce

From the repository root, verify the registered geometry, its pusher-interference counterexample, the archived intake request and both fresh QNX replies.

```powershell
.\.venv\Scripts\python.exe -m sim.west_dock_interface --check --negative
.\.venv\Scripts\python.exe -m gazebo_bridge.west_parking_check --check --negative
.\.venv\Scripts\python.exe -m gazebo_bridge.west_setdown_check --check --negative
.\.venv\Scripts\python.exe -m runtime.west_dock_intake --check --negative
& "$env:USERPROFILE/isaac62/python.bat" -m operator_ui.plot_west_dock_contact --check
& "$env:USERPROFILE/isaac62/python.bat" -m operator_ui.plot_west_parking_contact --check
```

To repeat the intake probe, use the commissioned lift executable in `build/freight-berth-qnx`, the owner's existing pinned guest configuration and a new output path. The probe checks the ELF against the original deployment, verifies its round-trip hash on the guest and records the distinct intake and governor process identifiers. The historical build instructions include the exact two registered SDF worlds. [Build the commissioned binary](../freight-berth/README.md)

```powershell
.\.venv\Scripts\python.exe -m runtime.west_dock_intake --owner-config $ownerConfig --out build/west-intake-repeat.json
.\.venv\Scripts\python.exe -m runtime.west_dock_intake --check --out build/west-intake-repeat.json
```
