# Transfer court cutaway

The plant occupies a 36 × 36 m square. Receiving A, infeed B, service C and packing D share the north bank. Outbound E and shipping F occupy the south bank. Two aisles cross the 6.20 m transfer court, with smaller openings for the Scout and wider portals around the ends of each bank. Nine new architectural openings were tested against the visible triangle meshes from both sides, at three heights and three lateral positions. All 162 rays cleared the structure. [Interactive floor](../../../../submission/Factory-Square.html) · [Registered geometry](../../../../sim/factory_square.json)

| Whole site | Inside the transfer court |
| --- | --- |
| [36 × 36 m cutaway, 3840 × 2160](square.jpg) | [Packing D and its parked forklift, 3840 × 2160](court.jpg) |

The overview removes the optical roof to show both banks. The court photograph restores the roof and work lights. The forklift, two-wheel Scout, battery carrier and tooling arm use poses from their respective recorded trials as stationary exhibits. The loaded carrier at the E/F gate retains its actual world position at command 528 of the independent Shipping F trial. The eight display anchors and source receipts are available separately. [Machine inventory](../../../../sim/square_equipment.json) · [Camera and source record](camera.json)

The new northern stations use a registration of +31.20 m east and +21.10 m north. Route approvals belong to the square dispatch study. The pictures show the site design and the placed equipment. [Native route evidence](../../../endurance-v2/square-dispatch/)

From the repository root, verify the archive or reproduce the captures on a supported Isaac Sim 6.2 workstation.

```sh
python -m isaac_bridge.capture_square_factory --check
python -m operator_ui.export_factory_square
node isaac_bridge/export_square_factory_stage.mjs <project-python> <chrome> submission/Factory-Square.html build/square-rtx/final-model.json.gz
<isaac-python> isaac_bridge/capture_square_factory.py --scene build/square-rtx/final-model.json.gz --out build/square-rtx-repeat
python -m isaac_bridge.capture_square_factory --check --out build/square-rtx-repeat
```
