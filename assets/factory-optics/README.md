# Photographed factory materials

The offline factory uses a workshop light probe for metal reflections, a two-metre concrete floor scan for the slab and a half-metre plywood sample for pallet faces. The scene geometry and robot motion are authored separately. These are the original 1K files distributed by Poly Haven. Retrieved November 24, 2026. The authors released them under [CC0](https://polyhaven.com/license).

| Asset | Author | File and SHA-256 |
| --- | --- | --- |
| [Machine Shop 01](https://polyhaven.com/a/machine_shop_01) | Sergej Majboroda | [machine_shop_01_1k.hdr](https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/1k/machine_shop_01_1k.hdr) · `0c4b0aef41f93bd9f3ab598e8ca87c46813b67505d49331d42c86fde0f8d6b63` |
| [Concrete Floor 02](https://polyhaven.com/a/concrete_floor_02) | Rob Tuytel | [concrete_floor_02_diff_1k.jpg](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/concrete_floor_02/concrete_floor_02_diff_1k.jpg) · `6db84a6d87dc50508b9d134d6fbd2b7e876b8081a5f43a118a249ca18de73af5` |
| [Concrete Floor 02](https://polyhaven.com/a/concrete_floor_02) | Rob Tuytel | [concrete_floor_02_nor_gl_1k.jpg](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/concrete_floor_02/concrete_floor_02_nor_gl_1k.jpg) · `fcda391b57a816d646ae15544688be53790478da5cd48dbe514b3c6901415e61` |
| [Plywood](https://polyhaven.com/a/plywood) | Rob Tuytel | [plywood_diff_1k.jpg](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/plywood/plywood_diff_1k.jpg) · `800905650fc6cab2fe7c77c41851f8ea89669f1287ad5ce67c48f435654c0af8` |

The Three.js r160 RGBE decoder is stored unmodified in `operator_ui/vendor/three-r160/RGBELoader.js`. It uses the [Three.js MIT license](https://github.com/mrdoob/three.js/blob/r160/LICENSE). The offline exporter adapts its module import to the embedded copy of Three.js at build time.
## Passing-bay stockroom

The standalone Packing D crossing uses a 192 × 96 linear-light reduction of the square factory's registered Shipping F reflection probe. Its 384-pixel concrete albedo and tangent-space normal tiles derive from Rob Tuytel's CC0 Concrete Floor 02 above. The lighting is an appearance reference from the same facility. Rebuild the on-demand textures with `python -m operator_ui.court_materials --bake` (Pillow and NumPy). The export checks original and derived file hashes. [Material register](packing-crossing/materials.json)

The optical set uses original rack address cards, shipping labels and line plates. The floor albedo is a neutral coated finish derived from the CC0 concrete scan above. Its roughness texture follows the luminance of the same surface. The document labels and geometry use the project license. The concrete scan retains its CC0 provenance. Run the generator with Pillow in the project graphics environment. [Printable material source](../../operator_ui/bake_workcell_print.py) · [Released textures](workcell-print/) · [Editable warehouse](../../isaac_bridge/working_hall.py)

## Scout finish maps

The [linear-foot Scout material manifest](rover-finish-v1/materials.json) contains six original 512 × 512 linear-data PNGs under the project's MIT license. Powder coat, molded rubber and brushed metal each have an absolute roughness map and an OpenGL tangent-space normal map. The corresponding tile widths are 96, 80 and 96 mm. The brushed direction runs along V. The receipt records the encoded SHA-256 and uncompressed texel digest of each image.

Run `python -m operator_ui.bake_scout_finishes --check` to verify the original [procedural recipe](../../operator_ui/bake_scout_finishes.py) against the installed tiles. In the offline orbit view, the maps attach to the product's own link-local meshes and remain fixed as the wheels or sliders move.
