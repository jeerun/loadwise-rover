# Can the recovery struts launch the empty machine?

The opposed struts reached the floor and the 145 N·m torque ceiling. They did not launch this rig. The 1 ms solver journal contains 373 ground-contact instants per strut tip. The left tip first touched at 2.490 s and the right at 2.491 s. As both tips pressed into the floor, the largest simultaneous tyre gap over the entire attempt was 0.0045 mm. In the smaller-step repeat it was 0.0687 mm.

The registered flight threshold requires **every** collider to clear the floor by more than 2 mm for 20 ms without any interposed positive solver contact. Each attempt returned to supported wheel balance. The folded-strut control stayed on the floor. These outcomes apply to this finite-effort fixture and programmed sweeps.

[Measured outcomes](review.json) · [Flight definition and motion schedule](plan.json) · [Separate terrain limits](../industrial-steps/README.md)

```sh
pixi run --locked --manifest-path "$LW_PIXI_MANIFEST" python -m gazebo_bridge.industrial_push_off --out build/strut-push --step .001
python -m gazebo_bridge.industrial_push_off --review --check
```
