# Shipping F rack photograph

`rack.jpg` is a native 3840 × 2160 Isaac Sim photograph of the two original Shipping F racks. Each rack holds five cartons on each of three shelves. The front labels use the same addresses as the fleet dispatch page. The camera is at (43.62, 1.48, 1.87) m, with a 25.2 mm lens on a 36 × 20.25 mm aperture. Isaac Sim 6.2.0-rc.14 rendered the photograph on an NVIDIA GeForce RTX 5080 using PathTracing, 256 samples per pixel, seven bounces and ISO 200.

The receipt registers 30 carton bodies, 30 strips of tape and 30 original labels against the Shipping F model, along with the four textured meshes that carry the carton artwork and beam addresses. The carton bases are at 0.341, 1.511 and 2.711 m. The receiving bench and conveyor occupy their original positions in front of the racks. The optical finish adds side and rear bracing, beam connectors and a photographed plywood grain. This is a static inventory view. The independent workcell lift and QNX travel records have their own receipts.

## Photo selection

`picks.json` contains all 30 addresses with the original world-space box dimensions and their projected front faces in full-resolution pixels measured from the top left. Use `pick_polygon_px` for pointer selection. The projected outlines in `front_corners_px` include parts of faces behind shelving or the bench.

The same render product captured camera-plane depth as unsigned little-endian 16-bit millimetres in `rack-depth.u16.gz`. The producer intersected each pixel ray with its carton’s printed face and retained the clear interior whose depth agreed within 4 mm. The 30 nonoverlapping rectangles contain **1,164,263 individually verified pixels**. Smaller rectangles indicate that less of that carton was visible. The full photograph contains no selection overlays.

## Reproduce

The portable check needs only standard Python. It independently projects the corners, validates the image and depth digests, checks every selectable pixel and verifies optical source and geometry registration.

```shell
python -m isaac_bridge.capture_shipping_stock --check
```

From the repository root, use the project Chrome launcher and the installed Isaac Sim Python for a fresh shutter. Substitute the paths for `PYTHON`, `CHROME` and `ISAAC_PYTHON`. On Windows the last is the Isaac distribution’s `python.bat`. Select an unused output directory.

```shell
node isaac_bridge/export_square_factory_stage.mjs PYTHON CHROME submission/Factory-Square.html build/shipping-stock-replay/hall.json.gz
node isaac_bridge/export_shipping_stock.mjs PYTHON CHROME build/shipping-stock-replay/stock.json.gz
ISAAC_PYTHON -m isaac_bridge.capture_shipping_stock --stage build/shipping-stock-replay/hall.json.gz --stock build/shipping-stock-replay/stock.json.gz --out build/shipping-stock-replay/final
python -m isaac_bridge.capture_shipping_stock --check --out build/shipping-stock-replay/final
```

The archived JPEG SHA-256 is `dcaa7064d80eb62461560139beea8a4e412cabd3c1de329ad9c546160be9a4c9`. The original page, artwork, optical sources, camera matrices and per-slot registrations are recorded in `camera.json`.
