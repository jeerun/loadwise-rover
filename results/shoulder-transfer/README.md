# Carrying a loose case between stations

The dedicated QNX 8.0 transfer governor now approves travel, wheel torque, lift and grip in an independent physical trial. This page preserves the original host commissioning runs and their images. [Native transfer and loss study](QNX.md) · [Photographs from the registered host transfer](service-finish/README.md)

The 70.964 kg two-wheel Scout closes its opposed pads on a loose 1.000 kg case at station A, raises it, reverses while balancing, lowers it onto station B, opens both jaws and withdraws. The two fixed steel supports stand 0.820 m apart at a height of 0.600 m. The case and both stands are independent Gazebo bodies. The [compact replay](review.json) contains 675 original time samples and four contact indicators for each frame.

The fixed 4K station camera shows the [case held between the jaws at 11.60 s](optics/carrying.jpg) and [resting on B after withdrawal at 26.80 s](optics/delivered.jpg). The exposure times, raw contact pairs and pose hashes are recorded in the [camera receipt](optics/camera.json).

| Observed outcome | 1 ms primary | 0.5 ms repeat | 1 ms jaws open |
| --- | ---: | ---: | ---: |
| Net case displacement | 0.7204 m | 0.7226 m | 0.0000 m |
| Axle travel during carrying window | 0.8418 m | 0.8419 m | 0.8436 m |
| Minimum clearance above support height in that window | 217.66 mm | 217.72 mm | 0.00 mm |
| Both pads touching during carrying window | 100% | 100% | 0% |
| Final samples supported solely by B | 100% | 100% | 0% |
| Peak absolute pitch | 2.746° | 2.744° | 2.178° |

In the primary run the two pads first gripped at 2.291 s. The case last touched A at 4.335 s, first touched B at 17.785 s, and last touched a jaw at 20.065 s. The robot then moved another 0.198 m away. The final case centre was 0.100 m from station B’s centre, inside its 0.470 m long support. With the pads held open through the same motion, the case remained at station A.

All three runs used Gazebo Harmonic/DART with a host wheel controller and ten finite-effort joint actuators. The experiment uses the jointed shoulder model from the [native station pickup](../scout-shoulder-v2/native/motion/receipt.json). Its new receiving fixture has a narrow tongue supported from the far end, with space for the chassis to pass under it. The task covers one known payload, one straight route and a flat floor.

The [registered criteria](plan.json) include gripper contact, object displacement, release, independent receiving support and balance. The [primary](host-1ms/receipt.json), [repeat](host-0p5ms/receipt.json) and [open-jaw control](open-1ms/receipt.json) retain the source SDF, 25 Hz 3D poses, 100 Hz control records and original contact packets. The open-jaw trial is recorded as a failed delivery and serves as a passing experimental control.

## Repeat and inspect

Use ordinary Python for the independent audit. It re-decodes the Gazebo contact packets, joins them to the solver state, compares the two step sizes and recomputes the published replay.

```sh
python -m gazebo_bridge.check_shoulder_transfer --raw
```

To repeat the physics, set `LW_PIXI_MANIFEST` to the installed locked Gazebo environment. Choose fresh paths. Each process creates its own Gazebo transport partition.

```sh
pixi run --locked --manifest-path "$LW_PIXI_MANIFEST" python -m gazebo_bridge.shoulder_transfer --out build/transfer-repeat/host-1ms --step .001
pixi run --locked --manifest-path "$LW_PIXI_MANIFEST" python -m gazebo_bridge.shoulder_transfer --out build/transfer-repeat/host-0p5ms --step .0005
pixi run --locked --manifest-path "$LW_PIXI_MANIFEST" python -m gazebo_bridge.shoulder_transfer --out build/transfer-repeat/open-1ms --step .001 --open-gripper
```
