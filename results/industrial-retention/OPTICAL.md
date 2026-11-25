# Struts under load

The [deployment photograph](recovery.jpg) follows the measured two-strut recovery at 3.04 s. The body is pitched −58.915° and both spherical feet have recorded contact with the floor. The orange 1 kg case is a separate rigid body inside the raised keeper. The double lid straps and steel side walls travel with the chassis. The gripper jaws remain open.

The photograph follows the 1 ms **HOST REFERENCE** [retention trial](active-1ms/receipt.json). It records the source link poses in an Isaac Sim 6.2 path-traced factory scene. The keeper and independent lever dimensions come from [geometry.json](active-1ms/geometry.json). The optical guide rails illustrate the cart's world-fixed prismatic joint. The [camera receipt](recovery-camera.json) includes the selected pose hash, strut torques, vehicle pitch, case clearance, optical source and original physics artifacts.

```powershell
& $env:ISAAC_PYTHON isaac_bridge/capture_recovery_contact.py --output build/optics/recovery-complete-feet
python isaac_bridge/capture_recovery_contact.py --verify results/industrial-retention
```

## Fixed-camera recovery film

The [7.6-second film](motion/self-right.mp4) follows the approaching cart, the Scout's 92.20° fall, the two powered ground struts, wheel catch and upright hold. The [offline recovery viewer](../../submission/Recovery.html#self-right) can seek directly to each observed stage. The rig carries the free 1 kg case in its steel pocket throughout this run.

Each of the 190 frames uses one Gazebo observation at 25 Hz of simulation time. The clip opens at 0.04 s. Stable balance starts at 6.63 s and first appears in recorded picture 166 at 6.64 s. A fixed 37 mm camera shows the cart and all 15 moving links throughout. The [camera receipt](motion/camera.json) binds every picture to the source pose hash and the original force-and-contact trial. Host control supplies the torques in this experiment.

```powershell
& $env:ISAAC_PYTHON isaac_bridge/capture_self_right.py --output build/optics/self-right-take --ffmpeg $encoder
python isaac_bridge/capture_self_right.py --verify results/industrial-retention/motion --ffmpeg $encoder
```

Set `$encoder` to the installed FFmpeg executable with its sibling FFprobe. The verifier decodes the complete H.264 stream and checks its dimensions, duration in frames, motion during the fall, color integrity and every source pose.
