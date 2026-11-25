# Shipping F door crossing

The same four-wheel carrier, raised 30 kg case and five-section door appear in three views of one measured instant. At 10.56 s, the carrier overlaps the light curtain and the raised leaf is mechanically latched. The original QNX process granted 0.660 m/s at command 528. Gazebo measured 0.659 m/s and 0.840 m between the top of the load and the bottom of the leaf. [Physical run and command journal](../../../endurance-v2/shipping-door/nominal/) · [Interactive replay](../../../../submission/Shipping-F.html)

| Aisle approach | Carrier front | Shipping floor |
| --- | --- | --- |
| [Doorway photograph](passage.jpg) | [Carrier photograph](carrier.jpg) | [Dispatch photograph](dispatch.jpg) |

Isaac Sim renders the paused observations on the workstation GPU. Each image has 3840 × 2160 pixels, with 256 requested path-tracing samples per pixel and motion blur and depth of field disabled. Each truck part is original optical scenery. The truck stays parked south of the travel aisle. The camera record retains each original link pose, the measured clearances, the native reply, the viewport bounds and image hashes. [Camera record](camera.json)

The portable archive check runs from the repository root.

```sh
python -m isaac_bridge.capture_shipping_door --check
```

To reproduce the photographs, rebuild the local offline replay. The first command below prints the registered shutter tick. The export errors if a carrier or shutter link has moved relative to its recorded physical pose.

```sh
python -m isaac_bridge.capture_shipping_door --tick
python -m operator_ui.export_shipping_door
node isaac_bridge/export_shipping_door_stage.mjs <project-python> <chrome> 528 build/shipping-isaac/model.json.gz
<isaac-python> isaac_bridge/capture_shipping_door.py --scene build/shipping-isaac/model.json.gz --out build/shipping-isaac-repeat
python -m isaac_bridge.capture_shipping_door --check --out build/shipping-isaac-repeat
```
