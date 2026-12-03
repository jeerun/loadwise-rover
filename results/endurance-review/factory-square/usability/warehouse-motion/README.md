# Packing D in motion

[Watch Forklift 01 lift and depart](packing-motion.mp4). The uncut 15.10-second browser recording follows the 33 kg pallet from the side and then from the moving forklift. The shift ran at normal speed. Its route from Packing D to Shipping F uses recorded QNX admission #99 from [the square route journal](../../../../endurance-v2/square-dispatch/report.json). The lift and travel are browser kinematics.

| Same vehicle at the packing door | Earlier build | Updated build |
| --- | --- | --- |
| Factory map | [View the parked truck](packing-parked-before.jpg) | [View the parked truck](packing-parked-after.jpg) |
| Onboard camera | [View the packing bay](packing-front-before.jpg) | [View the packing bay](packing-front-after.jpg) |

Both builds used the same 1600 × 1000 CSS viewport, FL1 coordinates (49.5, 16.12) m, heading, mast position and map projection. The onboard camera has the same eye, aim and 100° horizontal field of view. The visible image is 1202 × 799 CSS pixels. In the updated build the camera draws at that resolution, up from 812 × 540. Packing D's roof was visible during an actual onboard draw and hidden after returning to the overhead map. [Moving pallet](packing-moving.jpg)

## Browser measurements

One matched run per build used desktop Chrome 158 on the workstation’s RTX 5080 via ANGLE D3D11. The recorder sampled 2.8-second intervals at the same stages of the delivery while collecting compositor frames. The map count observes completed map draws. The camera count observes changes in the source frame ID. These short intervals characterize this workstation and route.

| Observed during the matched runs | Earlier | Updated |
| --- | ---: | ---: |
| Moving front camera, delivered updates/s | 9.52 | 60.15 |
| Moving front camera, 95th-percentile gap | 113.7 ms | 21.0 ms |
| Map during lift and departure, completed draws/s | 114.01 | 119.30 |
| Map during lift and departure, 95th-percentile gap | 9.4 ms | 8.8 ms |

The standalone H.264 film is a separate run of the updated build. FFmpeg encoded 906 frames at 60 fps using the most recently available compositor image at each presentation timestamp. Chrome delivered 987 compositor images. The film used 768 distinct source frames. The browser delivered a new front-camera image approximately 60 times per second in the matched moving interval. [Capture receipt](receipt.json)

## Reproduce

Run the following from the repository root with Node, desktop Chrome, Python and FFmpeg/libx264 installed. In PowerShell set `$python`, `$chrome` and `$ffmpeg` to their executable paths. `$old` and `$new` select the two immutable operator releases. The commands extract the original bytes and drive each page using the same map controls.

```powershell
$old = 'c73560424eb6ffac8741696f3d1055766d0bf16b'
$new = 'f6a3c9f9ffa2878288c84094600af3b352833642'
$oldHash = 'a52cb89d3cf0c69eef93efb34da5b8dd48315f49dd225bc3fb05880e6b91adb9'
$newHash = '9c05b1c744a25503022dee9ff244c2a3d975e270ab3fe7b74ee8bd1ee7a4ea55'
New-Item -ItemType Directory -Force build | Out-Null
& $python -c "import pathlib,subprocess,sys; pathlib.Path(sys.argv[2]).write_bytes(subprocess.check_output(['git','show',sys.argv[1]+':submission/Fleet-Orders.html']))" $old build/motion-before.html
& $python -c "import pathlib,subprocess,sys; pathlib.Path(sys.argv[2]).write_bytes(subprocess.check_output(['git','show',sys.argv[1]+':submission/Fleet-Orders.html']))" $new build/motion-after.html
node operator_ui/capture_fleet_motion.mjs $python $chrome build/motion-before.html build/motion-before $ffmpeg $oldHash 25
node operator_ui/capture_fleet_motion.mjs $python $chrome build/motion-after.html build/motion-after $ffmpeg $newHash 25
node operator_ui/capture_fleet_motion.mjs $python $chrome build/motion-after.html build/motion-film $ffmpeg $newHash 60
& $python operator_ui/check_fleet_motion_capture.py --before build/motion-before --after build/motion-after --film build/motion-film --old-commit $old --new-commit $new --out build/motion-review
```

To verify the submitted pictures, film, recorded QNX route identity, matched geometry and frame measurements against the current operator page, run `python operator_ui/check_fleet_motion_capture.py --check`. This offline check reads the saved evidence and runs without Chrome, a GPU or a QNX guest.
