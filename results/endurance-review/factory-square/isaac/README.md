# Transfer court cutaway

The plant occupies a 36 × 36 m square. Receiving A, infeed B, service C and packing D share the north bank. Outbound E and shipping F occupy the south bank. Two aisles cross the 6.20 m transfer court, with smaller openings for the Scout and wider portals around the ends of each bank. Nine new architectural openings were tested against the visible triangle meshes from both sides, at three heights and three lateral positions. All 162 rays cleared the structure. [Interactive floor](../../../../submission/Factory-Square.html) · [Registered geometry](../../../../sim/factory_square.json)

| Photograph | What to inspect |
| --- | --- |
| [36 × 36 m cutaway](square.jpg) | Follow the paired central lanes between the two banks. The large department codes face the court and repeat on the floor near each workcell. |
| [Packing D forklift](court.jpg) | Both fork tines engage the independent loaded pallet. Look for the original pallet wood, freight label, mast guides, tire contact shadows and access to the next room. |
| [Two-wheel Scout](scout.jpg) | Inspect the drive housing, tire and articulated handling arms at the service station. |

All three photographs were rendered directly at 3840 × 2160. The overview removes the optical roof to show both banks. The two eye-level photographs restore it and the work lights. Both use the measured machine poses from tick 499 at 10.00 s of `mixed-d6a58c1a61c2bafb`, placed in their square-layout service bays. The loaded carrier at the E/F gate retains its actual world position at command 528 of the separate Shipping F trial. [Machine inventory](../../../../sim/square_equipment.json) · [Original mixed-floor recording](../../../endurance-v2/mixed-floor/) · [Camera and source record](camera.json)

The painted epoxy pads, bay IDs, surface joints, overhead services and light fittings are editable Three.js geometry or coatings. The stage exporter uses the same visible triangles and recovers the linked machine textures. Each close-up records its perspective matrix, the machine's projected bounds, registered placement and source-recording hashes. The first two-view photographic edition remains in Git at `17f93a3`.

In the original trial QNX 8 approved forklift travel and steering. A host-controlled mast supported the free 33 kg loaded pallet on both tines, with the runners 0.428 m above the floor at the photographed sample. The host regulated the 70.964 kg Scout's balance at 100 Hz. These recorded roles apply to the mixed-floor trial. [Measured results and control ownership](../../../endurance-v2/mixed-floor/README.md)

The new northern stations use a registration of +31.20 m east and +21.10 m north. Route approvals belong to the square dispatch study. The pictures show the site design and the placed equipment. [Native route evidence](../../../endurance-v2/square-dispatch/)

From the repository root, verify the archive or reproduce the captures on a supported Isaac Sim 6.2 workstation.

```sh
python -m isaac_bridge.capture_square_factory --check
python -m operator_ui.export_factory_square
node isaac_bridge/export_square_factory_stage.mjs <project-python> <chrome> submission/Factory-Square.html build/square-rtx/final-model.json.gz
<isaac-python> isaac_bridge/capture_square_factory.py --scene build/square-rtx/final-model.json.gz --out build/square-rtx-repeat
python -m isaac_bridge.capture_square_factory --check --out build/square-rtx-repeat
```
