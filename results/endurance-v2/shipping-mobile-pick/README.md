# Wheeled pickup from Shipping F

Select an address in the [forklift review](../../../submission/Shipping-Forklift.html). At the two tested low bays, a 56 kg truck drove under a 12 kg carton, reversed with the load on both tines, lowered it onto two receiving rails, then withdrew. The carton, floor, wheels, fork and both supports have their own collision geometry. The mobile truck has four independently rotating driven wheels and a single powered mast. [Recorded physical outcomes](report.json)

| Surveyed address | Setup | Recorded result |
| --- | --- | --- |
| F-N1-L1-B1 | Fork slots beneath carton | Delivered, 1.886 m horizontal displacement |
| F-N1-L1-B5 | Independent pickup 3.24 m east | Delivered, 1.886 m horizontal displacement |
| F-N1-L1-B1 | Original flat support | Five millimetres of entry clearance, native drive held |
| F-N1-L1-B2 | Manifest table in straight approach | Native drive held on aisle clearance |
| F-N2-L2-B4 | Carton underside at 1.511 m | Above the truck’s 0.580 m fork-top limit, native drive held |

In the B1 trial the chassis moved 2.267 m before the first tine touched the carton. Both tines then supported the load over 1.886 m of reverse travel. The four wheels each turned 3.752 revolutions during that interval. The measured terminal carton centre was 4.220 mm from the receiver centre in plan. After releasing the load the truck withdrew another 0.701 m. The host-only repeat at half the solver timestep changed the final centre by 0.010 mm and peak lift by 0.026 mm. These are individual simulated trials with a prealigned truck, rigid carton and assumed contact friction. The positive bays require the slotted support physically represented in their own registered worlds. [Predeclared physical criteria](acceptance.json) · [Address-specific criteria](slots-acceptance.json)

## Command and measurement

Each native trial exchanges 2,100 measured observations and decisions over 42 s of simulation. The QNX Neutrino 8.0.0 x86-64 guest reads the selected address and model digest, wheel/box support, velocity, mast state and clearance. It selects a motion phase and returns two finite efforts. The host converts longitudinal force to four equal torques using the 80 mm wheel radius, applies a zero-angle bounded steering servo and drives the prismatic mast. Gazebo Sim 8 with DART advances independently moving rigid bodies at 1 ms per step. The QNX SDK built one registered ELF for the five native cases. Each run records its process ID, binary/world digests and wrong-world startup challenge. Timing refers to the simulation clock. [Native B1 identity](native/native.json) · [Raw replies](native/wire.json.gz) · [Actual applied efforts](native/actuation.json.gz)

Each run directory contains its SDF, trial manifest, world-space poses, decoded trace, raw contact packets, actual torques/forces and control transcript. The audit reconstructs travel from both the chassis and wheel rotations, the load path from time-aligned contact packets and the terminal placement from carton and fork geometry. The five native worlds preserve their prior layout including the manifest table. A refusal describes this registered straight approach and vehicle, not every possible route to the bay.

## Reproduction

From the repository root, verify the six packaged runs with standard Python. The model generator reads the rack survey and factory inventory. The QNX toolchain and registered local guest are required only for new native runs.

```sh
python -m gazebo_bridge.check_shipping_mobile_pick --check
python -m runtime.shipping_mobile
python -m runtime.shipping_mobile --qnx
```

Use the installed Gazebo Harmonic Python environment. Supply the private operator configuration and a fresh output directory for each new run. Repeat the native command with cases `east`, `flat`, `upper` and `blocked`. An owner-free command runs the host binary.

```sh
python -m gazebo_bridge.shipping_mobile --case adapter --step .001 --owner-config /path/to/private-operator.json --out build/repeat-mobile/native
python -m gazebo_bridge.shipping_mobile --case adapter --step .0005 --out build/repeat-mobile/host-fine
python -m gazebo_bridge.check_shipping_mobile_pick --case native --folder build/repeat-mobile/native
```

The editable [physical model](../../../gazebo_bridge/shipping_mobile_world.py) reuses the original forklift joints and surveyed carton dimensions. The [versioned plan](plan.json) sets the bounded motion and forces. The [controller](../../../runtime/shipping_mobile.cpp) owns phase transitions. The [review exporter](../../../operator_ui/export_mobile_shipping.py) joins each selected slot, QNX command, Gazebo pose and optical frame.
