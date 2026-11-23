# Factory camera clearance

At 37.20 s in the 4 g handling recording the axle is at x = 1.03003 m and the released specimen rests on receiver B. The former Orbit camera placed its eye inside the south machine housing. The same orbit request now chooses a higher angle that shows the scout and specimen. The two Chromium captures use the same physical frame. [Original camera](old-receiver-orbit.png) · [Corrected camera](fixed-receiver-orbit.png)

The camera protects the segment from its focus to its eye with a clearance large enough for the near clipping plane. It considers the current poses of the factory bodies, tables, housings, trolley and carrier. Decorative solid bounds follow their rendered links. The onboard test checks the mount-to-eye segment so the operator can see an approaching obstacle. Camera correction changes only display coordinates.

Run the numeric check from the checkout root. It uses the seven compressed pose journals in the standalone recording and separate segment–box intersection tests. The tests cover two viewport shapes, four Orbit bearings, Chase, Onboard and the armed Hands camera. They also check every published sample during continuous playback. Sphere and cylinder obstacles have conservative enclosing boxes. This evidence covers the supplied scenes and sampled viewpoints. [Counts, tested journal hashes and a receiver-frame witness](camera.json)

```powershell
node operator_ui/check_factory_camera_geometry.mjs
```
