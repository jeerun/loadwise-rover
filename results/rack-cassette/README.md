# Raised-offset cargo rack

![The folded rack between the loaded case and the drive base](turn.jpg)

The raised rack holds the 30 kg case high and to the right of the rover centreline. The case centre is 0.96 m above the floor and 0.13 m to the right. The 18 kg base brings the gross mass to 48 kg. A floor-level view can now show how the case meets the tray and how the tray connects to the deck. [Opposite side](low.jpg) · [Overhead and recorded path](overview.jpg) · [Physical parameters](../../sim/profiles.json)

The original visual design uses two flared cheek plates with open windows and folded returns, a front shear web with two through-openings, a top tray, cross-ties and bolted feet. The deck top is at 0.260 m and the underside of the case is at 0.880 m. These parts are a proposed exterior for the inert replay. The Gazebo trial and its QNX decisions use the original mass model, inertia, geometry and contact measurements. Manufacturing, strength and the mass of this proposed rack have not been validated.

At 3.80 simulation seconds of `curve-679b334662d8ded6`, source observation 189 requested 3.150 m/s, QNX command 235 approved 0.99049 m/s for the turn and Gazebo measured 0.99282 m/s. All three photographs use that same sample. The Turn and opposite views reuse the archived lenses, exposure and stage. The overhead view reuses the warehouse overview lens and the path sampled from the measured base positions. Compare the model from an identical viewpoint in the [previous Turn photograph](../editorial-cameras/turn.jpg). [Native trial](../robot_motion/raised_offset_adaptive/) · [Camera, geometry and pose receipt](receipt.json)

Isaac Sim 6.2.0 on the workstation's RTX 5080 rendered the three 1920 × 1080 JPEGs using PathTracing with 128 requested samples per view. The camera program freezes the measured pose, applies the cosmetic layer, reads back member bounds and checks the base, cargo and wheel transforms before shooting. Prepare the recorded stage using the [stage runbook](../replay-cameras/README.md). The capture requires the licensed workstation installation and an empty output folder. GPU or software changes may change image bytes.

```powershell
& "$env:USERPROFILE/isaac62/python.bat" isaac_bridge/capture_rack_cassette.py --out build/rack-cassette-repeat
```

The portable check compared all three lenses, the base and wheel poses, the cargo pose and the connected deck-to-tray bounds. It also rejected deliberately altered evidence. Run it from the project root against the saved photographs.

```sh
python -m isaac_bridge.check_rack_cassette --negative
```

[Original rack geometry](../../isaac_bridge/rack_cassette.py) · [Camera source](../../isaac_bridge/capture_rack_cassette.py)
