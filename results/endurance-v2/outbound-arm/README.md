# Fixed tooling arm at E

The SCARA moves a loose 180 g billet between two 140 mm fixture nests, 720 mm apart on the tooling bench. Two rotary axes swing the arm, a vertical quill lowers it, a wrist maintains tool orientation and two independently driven flat jaws close on the part. Gazebo Harmonic with DART supplies the contacts, gravity and rigid-body motion. The arm base is bolted to the surveyed bench. The billet is a separate rigid body with no attachment.

During the 24.00 s native run, the QNX 8.0.0 guest granted travel at 5.71 s and release at 9.72 s on the outward leg, then travel at 14.43 s and release at 18.44 s on the return. The permit process samples measured grip, clearance, alignment and receiving support. The host applies bounded force and torque servos to the six joints. Each of the 560 measured travel intervals had simultaneous positive contacts from both jaws. No other body contacted the billet during lateral travel. Each nest independently supported the released part with open jaws for at least the registered 160 ms window. The wrist can contact the top of the billet while seating. [Physical report](report.json) · [Native process and packet audit](native-audit.json)

In the matched stuck-open trial, QNX denied 1,830 movement requests. The billet remained on A. A 0.5 ms repeat changed the measured minimum carried clearance by less than 0.001 mm and the largest setdown position by 2.50 mm. Each run has an immutable world, 50 Hz pose journal, 100 Hz observations and original solver contact messages. The guest runs in synchronous lockstep for this experiment. [Positive run](native/trial.json) · [Open-clamp fault](native-clamp-open/trial.json) · [Portable model](../../../sim/outbound_arm.py)

Run the portable checks from the repository root. No Gazebo installation is required for these commands.

```sh
python -m gazebo_bridge.outbound_arm_check --check --negative
python -m runtime.outbound_arm_qnx_check --check --negative
```

To reproduce a fresh physics record on a configured Gazebo host, use separate new output directories. For native acquisition source the QNX SDP environment, compile the permit process once, then pass the ignored workstation owner configuration to the Gazebo environment.

```sh
python -m runtime.outbound_arm_qnx --build
python -m gazebo_bridge.outbound_arm --out build/arm-host
python -m gazebo_bridge.outbound_arm --out build/arm-fine --step .0005
python -m gazebo_bridge.outbound_arm --out build/arm-native --owner-config "$LW_OWNER_CONFIG"
python -m gazebo_bridge.outbound_arm --out build/arm-native-open --owner-config "$LW_OWNER_CONFIG" --open-clamp
```
