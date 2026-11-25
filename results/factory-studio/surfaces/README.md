# Interactive surface comparison

The left and right images use the same measured vehicle poses, camera, pixel density and scene assets. The left view disables the material and lighting finish. The right view enables it. Rows show the raised-offset carrier at 2.80 s, the receiving workcell at that same instant, and the independently simulated conveyor handoff at 6.80 s. The orange case keeps its original material color.

![Matched cargo, floor and receiving station browser captures](comparison.jpg)

Chrome rendered these frames on the workstation's RTX 5080 using WebGL2 and ANGLE Direct3D 11. In a foreground concrete patch, the median sRGB triplet changed from **233, 232, 227** to **174, 176, 171**. The archived Isaac hero photograph shows **131, 135, 135** in its foreground concrete patch. The photograph uses a different lens and viewpoint. This patch comparison describes exposure only. The sample IDs, frame hashes, photographic texture identities and redraw time distributions are in [inspection.json](inspection.json).

The interactive study also checks native full-screen entry, Escape and focus return, a map scrub joined to all nine body poses at the matching physics tick, the recorded turn limit, and the station and Scout cameras. A small GPU probe samples the actual HDR environment after convolution in each active view. [Workspace check](workspace.json)

Run from the repository root. The first command checks the recorded material source, sheet and physical pose files. To repeat the capture, supply Python and a local Chrome or Edge executable. This writes the compact review evidence here and the six lossless frames under `build/factory-surface-audit`.

```sh
node operator_ui/check_factory_surface.mjs --check
python -m operator_ui.export_endurance --out build/current-factory.html
node operator_ui/check_factory_surface.mjs python "/path/to/chrome" build/current-factory.html
```
