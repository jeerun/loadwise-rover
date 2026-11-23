# Factory replay artwork clearance

The replay now draws each lift carriage, forearm, pad face and supporting lip directly from its Gazebo link. The web-only span that crossed the table bracket has been removed. In the original 4 g recording the actual gripper cleared the receiving bracket by at least 4.14 mm. The earlier opaque sleeve visibly entered it by 3.53 mm. Both measurements use the same archived poses. [Per-solid investigation](README.md)

A second interference involved the parked carrier. In the 4 g run the front-left tire center was inside a decorative shelf plank at the first observation and remained there through 38.50 s. Moving the north rack 330 mm towards the wall clears the complete parked deck and its four wheels. Floor markings are painted polygons. The machine doors and trolley markings follow their physical faces with at most 0.06 mm of depth offset. The camera reads bounds directly from the warehouse and attached artwork.

The audit checked 615 fixed scenic primitives, the link-relative finishes and the moving specimen over 34,706 recorded frames across 14 runs. At 4 g and 8 g, both physics steps clear every fixed scenic prop. The moving link finish clears all eight physical pickup and receiver table solids. The armed study uses 100 Hz observations. Dispatch, terrain and both trolley policies use 25 Hz observations. Each swept bounding box encloses the shape during linear translation and shortest-arc quaternion rotation between frames. Excursions between the actual Gazebo samples remain unobserved.

Every tested route clears all fixed scenic props, including the parked carrier's wheel/rack witness. The remaining broad-phase overlaps occur on the physical cable/ramp, the straight policy's moving trolley and the 2 g / 2 ms failed mission's south machine housing. Collision attribution and contact forces come from the Gazebo records. The bounds test alone cannot establish contact. [Artwork audit and input fingerprints](artwork.json) · [Mass study](../payload-weights/README.md) · [Cart study](../crossing/README.md)

From the repository root with Node and Python available, rerun:

```sh
node operator_ui/check_scout_art_clearance.cjs --check
```
