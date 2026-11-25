# Industrial Scout wheel-control evidence

The 70.164 kg two-wheel plant raised a loose 1 kg case and returned it to the cantilever fixture. During the registered 8–11 s hold both pads remained in solver contact at every 100 Hz sample. The nearest point of the case stayed at least 227.82 mm above the source, and the greatest vehicle pitch over the 18 s trial was 2.49°. The 0.5 ms host run differed from the primary 1 ms run by 0.0511 mm in minimum held clearance and 0.00216° in peak pitch. The original packet and pose streams are in the three trial folders. [Independent reconstruction](audit.json) · [Registered gates](plan.json)

The host runs Gazebo Harmonic, DART contact dynamics and finite arm servos. The wheel governor runs on QNX 8.0.0 x86-64 in a VM. Its independent intake and governor processes exchanged native Neutrino messages. Each of the 1,800 100 Hz physical samples has an original reply and the matching applied torque on both drive joints. The portable C++ build reproduced all replies. This is a lockstep simulation study. It measures simulated balance under the stated contact model and actuator limits. [Native session](native/native.json) · [Wire exchange](native/exchange.jsonl.gz)

The original micro-Scout executable rejected the industrial wheel authority. The industrial build derives a 24 Nm upper bound from the physical wheel specification and requires the registered robot identity before reading motion samples. Guest fixtures exercise absent and incorrect model identities, altered geometry hashes and a requested 24.001 Nm authority. [Original rejected attempt](commissioning/rejected-micro-elf) · [Build adapter](../../runtime/build_industrial_scout.py)

## Reproduce

Run commands at the repository root. Provide the pinned Gazebo Harmonic environment from the repository's Gazebo setup when invoking the physics runner. Use a new output directory for each run. The native step requires an authorized local target-owner file and a shell with the legitimate QNX SDP 8 x86-64 toolchain environment.

```text
python -m runtime.build_industrial_scout
python -m runtime.build_industrial_scout --qnx
python -m gazebo_bridge.scout_industrial_pickup --out build/repeat-industrial-1ms --step .001
python -m gazebo_bridge.scout_industrial_pickup --out build/repeat-industrial-fine --step .0005
python -m runtime.scout_industrial_qnx --host-gate build/repeat-industrial-1ms --owner-config <local-owner-file> --out build/repeat-industrial-native
python -m gazebo_bridge.check_scout_industrial_grip
```
