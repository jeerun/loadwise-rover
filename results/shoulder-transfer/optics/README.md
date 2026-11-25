# A case in transit and at rest

At [11.60 s](carrying.jpg), both pads touch the 1 kg case. The case's lowest point is 222.20 mm above the two stand tops. At [26.80 s](delivered.jpg), the same case rests on stand B. Both pads are open, and the robot has withdrawn. The camera stays fixed between pictures, so the two separate support stands remain useful position references.

These 3840 × 2160 photographs use the primary 1 ms **HOST REFERENCE** experiment. Its 25 Hz poses independently locate the body, wheels, articulated arms, jaws, case and stands. The binary contact packets identify the object touching the case at each instant. The receiver is built from the seven measured SDF shapes. The other moving geometry and source stand are shared with the original industrial shoulder model on identical physical SDF subtrees. The room, finish hardware and lighting are optical dressing. [Physical trial and controls](../README.md) · [Camera and contact receipt](camera.json)

```powershell
& $env:ISAAC_PYTHON isaac_bridge/capture_station_transfer.py --output build/optics/new-transfer-portraits
python isaac_bridge/capture_station_transfer.py --verify results/shoulder-transfer/optics
```
