# From a floor pallet to the west freight berth

A dedicated pallet lift raises one free **120 kg gross pallet** to the freight train's **2.880 m deck**. A short horizontal pusher slides it into the first of three pallet positions. Once all three runners bear on the receiver, the pusher retracts and the empty lift returns to the floor. The new Gazebo workcell uses a grounded copy of the parked train deck at the registered west berth. The moving train and its corner remain separate trials. [Watch the loading cycle](../../../submission/Freight-Loading.html) · [Open the train](../../../submission/Factory-Square.html#rail).

## Which vehicle brings it?

A walk-behind powered pallet truck or an automated low-lift pallet truck could feed this station. The 120 kg pallet has two 355 mm-wide channels on 460 mm centres. They extend 800 mm from the entry face, with 105 mm of vertical clearance. Its symmetric load places the centre of gravity 400 mm from that face. The feeder needs a load plate covering 120 kg at that load centre. An example fork pair is 800 mm long and 150 mm wide per tine, on 460 mm centres, with the tops lowered to 75 mm. That leaves 102.5 mm on either side of each centred tine and 30 mm overhead. The inlet sits flush with the approach across a 10 mm construction joint. Feeder roller passage, floor capacity and braking still require commissioning. [Pallet and station geometry](../../../gazebo_bridge/freight_berth_world.py)

The project forklift's 600 × 65 × 25 mm tines on 230 mm centres can physically enter both channels. At the lowest position their tops are 60 mm high. The closest clearance is 30 mm at the centre runner and 45 mm above the tines. Their tips extend 200 mm past the pallet's load centre. However, the mast's 750 N actuator is below the 1,177 N static load of the pallet alone. The 6 kg fork assembly adds another 59 N. This forklift cannot raise the 120 kg load with its registered actuator. The station trial starts with the pallet on its platform. [Existing fork and mast definition](../../../sim/forklift_world.py)

The earlier mobile forklift carried a **33 kg** loose pallet assembly to **428 mm** measured runner clearance. The earlier stationary vehicle lift brought a loaded carrier's own tray to **950 mm**. These are the measured limits of the cited trials. The freight workcell adds its own guided lift for the 2.880 m berth. [Fork height cycle](../../lift-cycle/README.md) · [Whole-vehicle lift](../floor-lift/README.md).

## Measured transfers

| Trial | Observed result |
| --- | --- |
| [QNX control, 1 ms DART](native/trial.json) | The pallet moved 1.4960 m across the transfer joint. Its final underside reached 2.880029 m. Feed began at 9.77 s, retraction at 18.06 s, empty return at 22.15 s and completion at 29.98 s. |
| [Host control, 0.5 ms DART](host-0p5ms/trial.json) | Final pallet position was 0.48 mm from the primary endpoint. All three runners remained on the receiver. |
| [Host control, 1 ms DART](host-1ms/trial.json) | The first successful commissioning cycle reached 2.880029 m with the receiver supporting all three runners. |
| [QNX control, misaligned receiver](native-offset/trial.json) | The receiver was physically displaced 180 mm across the berth. QNX withheld lift and feed for all 3,600 samples. The pallet stayed on the floor-level platform. |
| [First commissioning setup](commissioning/flush-lip/trial.json) | A nominally flush transfer stopped after 138 mm of travel. The front runner met the receiver lip, the pusher reached its 1,300 N limit and the case stayed on the lift. A 3 mm positive platform-height lead was introduced for subsequent transfers. |

The pallet is one unconstrained rigid body comprising three 4 kg runners, an 8 kg deck and a secured 100 kg parts bin. DART resolves gravity, collision contact and friction. Two finite-force prismatic joints power the 170 kg lift deck and 12 kg pusher. The primary recorded up to 4,255 N of hoist force, 563 N of pusher force and 0.138° of pallet tilt. At the end the pusher stood 1.5 mm from its home datum and the empty platform had reached floor level. The three runner contact sensors were on the stationary train deck. This run covers the first pallet slot only. It does not certify a structural or personnel lifting capacity.

The guest processed the measured contact, alignment and position flags at 100 Hz. Its intake and governor ran as two processes on QNX 8.0 x86_64. QNX authorized the operating phases and withheld advancement when inputs failed. The host advanced finite position references and applied bounded actuator forces at the solver step. The registered parking fixture remained fixed and locked throughout. Receiver availability and load mass were declared inputs. The primary recorded 41 support-loss hold decisions during the lift. [Native wire audit](native-audit.json) · [Physical audit](audit.json) · [Acceptance criteria](plan.json).

## Verify and reproduce

The following portable checks reconstruct the archived measurements from source SDF geometry, original Gazebo solver packets, 50 Hz world transforms, commanded forces and the genuine native journals.

```powershell
python -m gazebo_bridge.check_freight_berth --check --negative
python -m runtime.check_freight_berth --check --negative
```

On the configured Gazebo host, choose fresh output directories and use the project's locked Gazebo Python environment. The native trial additionally uses the owner's local, verified QNX guest configuration. The native executable registers the exact SDF hashes for the straight and offset fixtures before use.

```powershell
python -m gazebo_bridge.freight_berth --out build/berth-host-1ms
python -m gazebo_bridge.freight_berth --out build/berth-host-fine --step 0.0005
# In the QNX SDP environment
python -m runtime.freight_berth --build --world results/endurance-v2/freight-berth/native/world.sdf --world results/endurance-v2/freight-berth/native-offset/world.sdf
# In the Gazebo environment, with the owner's existing private configuration
python -m gazebo_bridge.freight_berth --out build/berth-native --owner-config $ownerConfig
python -m gazebo_bridge.freight_berth --out build/berth-offset --offset --owner-config $ownerConfig
```

The physics audit rejects a re-signed false endpoint and a fixed freight model. The failed first commissioning setup and first passing host run preserve the exact acquisition source as `producer.py.txt` beside their raw journals. The contact packet captures are binary Gazebo messages encoded in a compressed JSON list for portable inspection.
