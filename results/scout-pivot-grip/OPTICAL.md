# Rotary Scout pickup photograph and film

[Precision workcell, native 4K](editorial-4k.jpg) · [Fixed camera used for motion](grip.jpg) · [Complete pickup and return](grip.mp4) · [Optical receipt](media.json) · [QNX session](native/native.json)

The two-wheel Scout grips an independent 2 g specimen between two opposing pads. Each side has its own shoulder, elbow and levelling wrist. The optical casings attach to the corresponding Gazebo link in its own coordinate frame. The 27 × 30 × 20 mm box remains a separate measured rigid body throughout the shot.

The film shows all 225 consecutive 25 Hz observations from the 9 s experiment. The left and right fingers close on the side faces, both elbows rise, the wrists keep the case aligned, and both arms lower it back onto its starting fixture. QNX 8 supplied wheel torque to balance the vehicle. The host supplied arm-joint torque and pad closure force. Gazebo integrated contacts and body motion at 1 ms. Isaac Sim photographed the recorded states on a paused timeline.

The native run measured at least **44.818 mm of clearance** during the 4.00–5.50 s hold. Both pads contacted the specimen in every sampled hold observation. Peak absolute body pitch was 1.137°. The native trial passed the registered bilateral contact, unsupported hold, lift height, balance and return checks. The photograph uses native sample 112 at 4.48 s. [Original poses, controls, contact packets and gate receipt](native/motion/)

The recorded stand and contact faces remain in the optical scene. The grey service cabinets, floor finish and lights are original set dressing or licensed optical inputs. The prior guided-carriage experiment has a different mechanism, collision geometry and native session. [Guided-carriage trial](../scout-grip-review/) · [Workshop lighting and materials](../../assets/factory-optics/README.md)

A separate registration check compared the arm ends at 900 hinge positions across the 225 recorded poses. The largest mismatch was 0.00076 mm. All 13,216 jaw vertices fell within the two modeled jaw faces and sliders. The minimum held clearance in the 25 Hz photo sequence agreed with the 100 Hz measurement to within 0.018 mm. [Optical registration](optical-registration.json)

The 3840 × 2160 inspection photograph uses the same native hold sample. The photographic set includes a faced tooling plate at the original support plane, 188 through-bores, a 100 mm index, fixture mounting screws and a neighboring tool crib. Both wheels, arms, wrist pads, specimen and the source stand retain their measured world transforms. The calibrated UHD frame separates the dial comparator from the gripper by 261 pixels, and 43,992 pixels show the specimen. This single 384-sample exposure took 26.45 s on the RTX 5080. [UHD render receipt](editorial.json)

## Reproduction

```sh
node operator_ui/export_pivot_mechanism.mjs results/scout-pivot-grip/native/motion/geometry.json --check
node operator_ui/check_pivot_optics.mjs
python isaac_bridge/capture_scout_pivot.py --verify results/scout-pivot-grip
python isaac_bridge/capture_scout_pivot_editorial.py --verify results/scout-pivot-grip
```

On a licensed Isaac Sim 6.2 workstation:

```powershell
& "$env:ISAAC_SIM_PATH/python.bat" isaac_bridge/capture_scout_pivot.py --source results/scout-pivot-grip/native/motion --output build/optics/pivot-reproduction --ffmpeg $env:LOADWISE_FFMPEG
Copy-Item results/scout-pivot-grip/mechanism.json.gz build/optics/pivot-reproduction/
python isaac_bridge/capture_scout_pivot.py --verify build/optics/pivot-reproduction --ffmpeg $env:LOADWISE_FFMPEG
python isaac_bridge/check_scout_film_color.py build/optics/pivot-reproduction --ffmpeg $env:LOADWISE_FFMPEG
& "$env:ISAAC_SIM_PATH/python.bat" isaac_bridge/capture_scout_pivot_editorial.py --output build/optics/pivot-inspection-reproduction
python isaac_bridge/capture_scout_pivot_editorial.py --verify build/optics/pivot-inspection-reproduction
```

The portable checker authenticates the source geometry and journal, validates every displayed pose digest, compares all six measured joint-angle histories, verifies both finger contacts at the photographed instant, and checks image and stream metadata. Supplying FFmpeg also decodes every video frame. A separate visibility pass kept both jaws in place and found 22,235 specimen pixels in the 2560 × 1440 photograph. They cover 43.72% of the specimen’s projected rectangular bounds. The 1920 × 1080 film uses this same fixed camera for the approach, lift and return. Across 318 colored specimen pixels in the decoded reference frame, median absolute differences from the original photograph were 2 red, 1 green and 2 blue levels on the 0–255 scale.
