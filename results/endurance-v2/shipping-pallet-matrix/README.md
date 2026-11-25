# Shipping F pallet inventory

Each of the thirty shelf addresses has its own 680 × 790 mm timber pallet. Every independent trial contains both racks, six full-width boards, twelve original orange beams and all thirty cartons. One address selects the two free bodies to retrieve. The other twenty-nine cartons and their individual pallet decks and runners are stationary collision geometry. This experiment starts the truck already aligned with the selected bay. [Survey](../../endurance-review/factory-square/shipping-stock-optics/camera.json) · [Registered site and motion plan](plan.json) · [Acceptance criteria](acceptance.json)

The mast has two 3.14 m fixed uprights and one force-driven carriage with 2.90 m of travel. The 84 kg truck includes 48 kg of rear counterweight, the 12 kg mast structure and a 6 kg movable fork. Each free carton weighs 12 kg and each detachable pallet weighs 4 kg. The loaded vehicle totals 100 kg. These are model assumptions. The generator derives its rigid-body inertias from individual components, and the mass calculation independently assembles each loaded pose from the resulting SDF. At the top tier, carrying a 490 mm-tall carton places the modeled center of mass 1.075 m above the nominal floor. [World generator](../../../gazebo_bridge/shipping_matrix_world.py) · [Calculated properties for all thirty addresses](mechanics.json)

The rack boards are 0.336, 1.506 and 2.706 m above floor level. Each pallet provides 90 mm of fork entry under its deck. The native controller brings the truck to the addressed bay, lifts the stack, backs out until the pallet clears the foremost rack structure and lowers it to travel height before approaching the receiving rails. The SDF allows 750 N of vertical mast effort. Wheel force maps through four independent wheels of 80 mm radius. The host records the entire applied effort journal, wheel and model poses, named contact packets and the QNX response to every command. The guide uprights are fixed to the wheeled truck. The selected carton and pallet receive gravity and contact forces in Gazebo.

The revised layout puts the manifest bench at (44.20, −3.70) m and the conveyor at (50.74, −0.65) m. Their former footprints crossed the straight retrieval aisles. All ten lateral bay centers share the same registered donor/receiver separation. Each trial has one receiver 1.89 m south of the original stock center. Results apply to independent, prealigned transfers with an unoccupied receiver. [Previous single-pallet installation](../shipping-pallet-pick/README.md) · [Earlier slotted-shelf installation](../shipping-mobile-pick/README.md)

The `LWPM1` controller executes in the QNX 8.0.0 x86-64 guest. Every 20 ms of **simulation time**, the host synchronously sends a numbered observation to the process over its SSH standard streams. The guest validates the world digest and stock address, checks fork clearance, load support and wheel contact, then returns its two bounded effort commands. Gazebo applies those commands, advances physics and supplies the next observation. Up to three independent worlds may be acquired in parallel, each using a distinct Gazebo partition and native process. The preserved host round-trip clock describes that VM and workstation arrangement. [Native law](../../../runtime/shipping_matrix.cpp) · [World registry and deployment](../../../runtime/shipping_matrix.py) · [Gazebo acquisition](../../../gazebo_bridge/shipping_matrix_pick.py)

**Measured outcomes.** All thirty addresses passed the physical transfer criteria. Each had its own world digest, QNX PID and run ID. Across those trials the guest issued 129,000 replies. The free cartons travelled 1.8820–1.8823 m horizontally, with 7.69–7.96 mm final receiver-center error. After unloading, the truck withdrew 0.7024 m. Time from the start of each run through parking was 31.58 s for the first tier, 46.98 s for the second and 59.00–59.02 s for the third. These are single observations for each independently addressed transfer on equal-length straight lanes. [All thirty outcomes](report.json)

The registered controller is SHA-256 `718933f1b6911d0a23e05b7750453d61ec705463faa5f9231addbbffbec53f79`. Its build records GCC 12.2.0 under QNX SDP, target `gcc_ntox86_64`, C++17, and the accepted world signatures at both physics timesteps. Replaying all 129,000 saved observations through the independent host compilation reproduced the native phase and setpoints. The largest absolute effort difference was less than 0.000000000005 N. [Build and target identity](F-N2-L3-B5/native.json) · [Command comparison](../../../runtime/replay_shipping_matrix.py)

At F-N2-L3-B5 the measured mast travel peaked at 2.8317 m. Minimum clearance between the pallet and the rack during lowering was 136.54 mm. Once driving to the receiver, the loaded mast stayed at or below 0.4559 m travel. Repeating this address on the host with 0.5 ms physics steps produced the same completed outcome and a 0.0128 mm difference in final carton center relative to the 1 ms native recording. [QNX trial](F-N2-L3-B5/trial.json) · [Finer host trial](host-fine-F-N2-L3-B5/trial.json)

**Host shutdown.** The initial three-worker launcher reported nonzero child exits for F-N1-L1-B4, F-N1-L3-B1 and F-N2-L2-B3. The Gazebo hosts had written complete journals and the native processes had returned zero after their final `END 4300` replies. The launcher retained the affected addresses only, so the original host exit cause is unresolved. Three additional serial native runs used fresh run IDs, Python fault diagnostics and an explicit process-exit journal. All three reached `PARKED`, wrote their complete physical and native records and exited zero on the host. The separate repetitions keep the primary thirty-address comparison intact. [Initial launcher result](repetitions/original-launch.json) · [Serial exit codes](repetitions/batch.json) · [Serial physical measurements](repetitions/report.json)

## Reproduce

The mechanics check uses standard Python. Acquisition uses Gazebo Harmonic and the project physics environment. Build the controller with the project host C++ toolchain for commissioning or initialize the licensed QNX SDP and build the x86-64 ELF for native trials. A fresh output folder preserves the original recordings.

```sh
python -m gazebo_bridge.shipping_matrix_mechanics --check
python -m gazebo_bridge.check_shipping_matrix --check
python -m gazebo_bridge.check_shipping_matrix --repetitions --check
python -m runtime.shipping_matrix
python -m runtime.replay_shipping_matrix
python -m runtime.shipping_matrix --qnx
python -m gazebo_bridge.shipping_matrix_pick --case F-N2-L3-B5 --out build/matrix-host-top
python -m gazebo_bridge.shipping_matrix_pick --case F-N2-L3-B5 --owner-config /path/to/operator-local.json --out build/matrix-native-top
python -m gazebo_bridge.shipping_matrix_batch --owner-config /path/to/operator-local.json --out build/repeat-matrix --jobs 2
```

Each slot folder can be inspected independently. `world.sdf` contains both complete racks. `trial.json` binds the world and registration to source, model, clock, unique run and trial file hashes. `native.json` identifies the guest process and binary. `wire.json.gz` contains all native requests and responses. `poses.json.gz`, `trace.csv`, `gravity.json`, `actuation.json.gz` and `contact-packets.json.gz` retain the host measurements and actuation.
