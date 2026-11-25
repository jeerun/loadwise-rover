# Factory Transfer

The English judging film runs **2 minutes 8 seconds**. It follows a 30 kg parts case to two receiving stations, compares three motion policies, shows an observed rollover and controller termination, then follows two loaded carriers through a QNX-controlled passing bay. Each RTX scene renders recorded Gazebo observations. The native QNX and host events are attributed on screen. [Video](../../submission/Factory-Transfer.mp4) · [English SRT captions](../../submission/Factory-Transfer.srt) · [Chapter and evidence provenance](receipt.json) · [Decoded chapter samples](contact-sheet.jpg)

| Film time | Evidence |
|---|---|
| 00:21 | Receiving A and B trajectories for the raised, offset case |
| 00:33 | Matched low- and raised-case physical deliveries |
| 00:41 | QNX request, approved command and measured vehicle speed |
| 00:53 | Nominal rollover and payload-aware completion |
| 01:11 | Policy results for all three placements |
| 01:25 | Actual governor termination and finite host braking |
| 01:37 | Actual 18-link recorded pass and native lane admission |

The MP4 contains 3,200 H.264 frames at 1920 × 1080 / 25 fps and English AAC narration. All frames decoded; eleven technical and opening/closing views (twelve chapters in total) were sampled across the cut. Each chapter had audible narration. The explicit script, 26 caption intervals and current source hashes can be inspected offline. [Decoded audio and image checks](decoded.json)

```sh
python -m scripts.check_factory_film
```

The edit used the installed Pillow environment, Windows Microsoft Zira voice and FFmpeg. Use the same capture and evidence files for a rebuild. The opening dashboard photograph and its original browser receipt are preserved under `captures/`.

```powershell
python -m scripts.capture_endurance_film --prepare --work build/factory-transfer-cut
& .\operator_ui\narrate.ps1 -Capture build/factory-transfer-cut
python -m scripts.capture_endurance_film --work build/factory-transfer-cut --ffmpeg /path/to/ffmpeg.exe
python -m scripts.check_factory_film --ffmpeg /path/to/ffmpeg.exe --out build/factory-film-audit
```
