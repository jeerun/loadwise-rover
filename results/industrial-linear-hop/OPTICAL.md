# Powered shoes, flight and wheel landing

Inspect the [grounded vehicle portrait and drive detail](production/studio/README.md) at 6.00 s, then use the [matched airborne views and film](production/README.md) to follow the feet through launch and retraction. The [offline viewer](../../submission/Recovery.html#finishReview) opens directly on the recorded vehicle portrait.

The [apex photograph](apex.jpg) places the 79.844 kg empty prototype at frame 46 (1.84 s) of the original 1 ms **HOST REFERENCE** trial. The lowest collision surface is 121.302 mm above the level floor in this exact camera frame. The finer solver record peaks at 122.978 mm at 1.822 s. The documented window with all parts clear spans 1.734–1.978 s. [Physical outcome](active-1ms/receipt.json)

The [camera sequence](jump-sequence.jpg) uses a single fixed perspective. From left to right the feet push at 1.68 s, the chassis and both shoes clear the floor at 1.84 s, and the tires meet the slab at 2.00 s. The small graduated fixture beside the rover rests on the same floor and has marks at 10 mm intervals. Its placement is optical. Ground contacts and vertical displacements come from Gazebo/DART.

The [capture receipt](apex-camera.json) records individual frame hashes, clearance, slider force and case-free link transforms. The 3840 × 2160 photograph and three native 1280 × 720 panels are direct Isaac Sim 6.2 path-traced captures. The robot's final position in each image comes from the stored transform of each physical link. The optical radial hardware, drawer panels, industrial surroundings and scale fixture supplement the source rigid collision geometry.

```powershell
& $env:ISAAC_PYTHON isaac_bridge/capture_recovery_contact.py --hop --output build/optics/linear-foot-clear
python isaac_bridge/capture_recovery_contact.py --hop --verify results/industrial-linear-hop
```

Point `ISAAC_PYTHON` at the workstation's Isaac launcher and choose a new output location when reproducing. The verifier runs with standard Python.
