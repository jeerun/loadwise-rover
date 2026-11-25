# Transfer court cutaway

The plant occupies a 36 × 36 m square. Receiving A, infeed B, service C and packing D share the north bank. Outbound E and shipping F occupy the south bank. Two aisles cross the 6.20 m transfer court, with smaller openings for the Scout and wider portals around the ends of each bank. Nine new architectural openings were tested against the visible triangle meshes from both sides, at three heights and three lateral positions. All 162 rays cleared the structure. [Interactive floor](../../../../submission/Factory-Square.html) · [Registered geometry](../../../../sim/factory_square.json)

| Photograph | What to inspect |
| --- | --- |
| [Endurance at the shipping gate](carrier.jpg) | The loaded four-wheel carrier passes the raised shutter. Its nose, tire sidewalls and orange 30 kg case are visible against the receiving equipment. |
| [Packing aisle at wheel height](shift.jpg) | The complete lift truck, both engaged forks and shelving share a 29 mm view from the opposite side of the workbay. |
| [36 × 36 m cutaway](square.jpg) | Follow the paired central lanes between the two banks. The large department codes face the court and repeat on the floor near each workcell. |
| [Packing D forklift](court.jpg) | Inspect the separate wood stringers and strapped fibreboard case, recessed pallet nails, mast wiring and the calibrated ruler. |
| [Two-wheel Scout](scout.jpg) | Inspect the drive housing, tire and articulated handling arms at the service station. |

All five photographs were rendered directly at 3840 × 2160. The overview removes the optical roof to show both banks. The floor views restore the roof, glazed daylight openings and inspection lights. The forklift and the Scout use the measured machine poses from tick 499 at 10.00 s of `mixed-d6a58c1a61c2bafb`, placed in the square layout. The Endurance close-up uses all nine source body transforms of the separate Shipping F trial at 10.56 s. At command 528, QNX permitted crossing under the locked shutter with its lower edge at 1.680 m and cargo top at 0.840 m. The open shutter sits above the close-up. [Machine inventory](../../../../sim/square_equipment.json) · [Original mixed-floor recording](../../../endurance-v2/mixed-floor/) · [Full door photograph](../../shipping-door/isaac/passage.jpg) · [Camera and source record](camera.json)

The packing bench includes its peg-mounted spanners, coiled hose, tape dispenser, stock bins and task-light channel. The pallet's exposed boards map a licensed photographic plywood sample in metres. The original atlas remains on the underside. Cargo faces use a separate original fibre and lid-tape finish, with the original freight label and observed load dimensions. Brushed, rubber and painted carrier finishes retain their local mapping and original normal strengths. Exterior walls seen through the high windows are optical background beyond the operating bounds. [Editable shop art](../../../../operator_ui/static/square_factory_optics.js) · [Texture credits](../../../../assets/factory-optics/)

The three existing lenses (overview, matched forklift and Scout) retain the preceding edition's camera transforms. The comparison shows the same 4K forklift frame as full photographs resized equally, then the same native region at one image pixel per display pixel. The earlier JPEG is resolved from Git commit `30412c6dfaac98888d07922fc7a14fe30ffda7b4`. The first two-view edition is preserved at `17f93a3`. [Matched before and after](comparison.jpg) · [Crop and file hashes](comparison.json)

In the original trial QNX 8 approved forklift travel and steering. A host-controlled mast supported the free 33 kg loaded pallet on both tines, with the runners 0.428 m above the floor at the photographed sample. The host regulated the 70.964 kg Scout's balance at 100 Hz. These recorded roles apply to the mixed-floor trial. [Measured results and control ownership](../../../endurance-v2/mixed-floor/README.md)

The new northern stations use a registration of +31.20 m east and +21.10 m north. Route approvals belong to the square dispatch study. The pictures show the site design and the placed equipment. [Native route evidence](../../../endurance-v2/square-dispatch/)

From the repository root, verify the archive or reproduce the captures on a supported Isaac Sim 6.2 workstation.

```sh
python -m isaac_bridge.capture_square_factory --check
python -m isaac_bridge.compare_square_editions --check
python -m operator_ui.export_factory_square
node isaac_bridge/export_square_factory_stage.mjs <project-python> <chrome> submission/Factory-Square.html build/square-rtx/final-model.json.gz
<isaac-python> isaac_bridge/capture_square_factory.py --scene build/square-rtx/final-model.json.gz --out build/square-rtx-repeat
python -m isaac_bridge.capture_square_factory --check --out build/square-rtx-repeat
```

To regenerate the comparison from a checkout containing the historical Git object, run `python -m isaac_bridge.compare_square_editions` with Pillow installed.
