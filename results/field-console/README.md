# Mission console verification

The landing page pairs an actual in-game view with the live experiment controls. The rack diagram draws the transverse center of mass at the selected profile's combined height and signed lateral offset. Each plotted sample and table row comes from the selected experiment.

- [Desktop capture](desktop.png) and [mobile capture](mobile.png) come from the same local console. [Browser checks](browser.json) cover the selectable racks, workspaces and navigation to the standalone yard and recorded trials.
- [Workflow receipt](workflow.json) lists the runs produced when Chrome executed the route, the three Gazebo policies, seeded search, reduction, collision replay, supervision, export and reset. Each record ID maps to a path under `results/`.
- The [crossing reference frame](../../operator_ui/static/crossing-reference.png) shows the separate recorded forklift holding for a crossing cart. The capture script reads the original replay at 10.94 s.
- The console hero is a crop of the [verified chase camera](../driving-game/chase.png). Recreate it with the following FFmpeg command after regenerating the camera evidence. Run from the repository root with FFmpeg on PATH.

```shell
ffmpeg -v error -y -i results/driving-game/chase.png -vf "crop=1040:412:130:248,scale=880:348:flags=lanczos" -frames:v 1 -q:v 2 operator_ui/static/yard-reference.jpg
```
