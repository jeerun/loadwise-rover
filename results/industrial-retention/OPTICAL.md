# Struts under load

The [deployment photograph](recovery.jpg) follows the measured two-strut recovery at 3.04 s. The body is pitched −58.915° and both spherical feet have recorded contact with the floor. The orange 1 kg case is a separate rigid body inside the raised keeper. The double lid straps and steel side walls travel with the chassis. The gripper jaws remain open.

The photograph follows the 1 ms **HOST REFERENCE** [retention trial](active-1ms/receipt.json). It records the source link poses in an Isaac Sim 6.2 path-traced factory scene. The keeper and independent lever dimensions come from [geometry.json](active-1ms/geometry.json). The optical guide rails illustrate the cart's world-fixed prismatic joint. The [camera receipt](recovery-camera.json) includes the selected pose hash, strut torques, vehicle pitch, case clearance, optical source and original physics artifacts.

```powershell
& $env:ISAAC_PYTHON isaac_bridge/capture_recovery_contact.py --output build/optics/recovery-complete-feet
python isaac_bridge/capture_recovery_contact.py --verify results/industrial-retention
```
