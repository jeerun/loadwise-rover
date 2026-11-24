# Scout viewport trials

The photographed lift shows the guided-hand scout holding its 4 g specimen at 6.00 s. The QNX recording supplies 27 measured link poses. The wheel tread rotates with each wheel quaternion. The optical windows, service plate and wheel caps are surface details. The gripper finish follows the original Gazebo boxes, with its chamfered edges kept inside their measured dimensions. The floor-course model carries the wheel-only chassis. [Lift before the surface change](before-hands.jpg) · [Same trial, sample and camera after the change](Scout-QNX-hands.jpg) · [Loaded fall at 17.48 s](Scout-QNX-mechanism.jpg)

The first photograph came from the standalone page at commit `c98a9b11315ff00967812b730ca3b59f55371b24`. Its JPEG SHA-256 is `41ddd0ace544cf1facec496672972713d958443f2492482cbca29906316fb4fb`. Chrome verified five screen states across four offline pages. The report binds each set of displayed poses to the embedded simulation journal. Scout-Transfer retains its metric section and plan drawings. [Browser observations](browser.json)

Two new Gazebo host sessions exercised the factory crossing and cable. Two further bench sessions exercised closed and open hands. The bench check matched all 14 displayed link poses at six sampled times. The raw journal hash in each receipt covers the decompressed NDJSON. Each branch of the study retains its own controller attribution. [Factory captures](live/live.json) · [Bench captures](workbench/browser.json) · [Live journals and sampled times](runs/index.json)

The factory clearance audit covered 825 visual solids across 34,706 Gazebo frames from 14 trials. Its camera test checked 7,242 sampled camera sweeps plus 19,380 frames of continuous tracking. The loaded-fall replay was also exercised through its standalone and local-server entry points. The renewed film contains 273 screen captures spanning 0.01–29.00 s of one uninterrupted measured trial. [Clearance audit](../scout-live/clearance-review/artwork.json) · [Camera audit](../scout-live/camera-audit/camera.json) · [Offline browser checks and film digest](../scout-combined/view/offline.json)

Reproduce from the repository root with Python, Node and Chromium. The commands below were run on Windows with the existing project environment and Google Chrome.

```powershell
$py = '.venv/Scripts/python.exe'
$browser = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
node operator_ui/check_scout_finish.mjs $py $browser build/scout-screen-repeat
node operator_ui/check_scout_art_clearance.cjs --check
node operator_ui/check_factory_camera_geometry.mjs
& $py operator_ui/check_combined_browser_evidence.py
```
