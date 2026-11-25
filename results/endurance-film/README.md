# Factory Transfer

The English judging film runs **2 minutes 40 seconds**. It follows a 30 kg parts case to two receiving departments, compares three motion policies, shows an observed rollover and real controller termination, and follows two loaded carriers through a QNX-controlled passing bay. The final handling chapters show separate post-dock runs on a passive shelf and a powered outfeed. Each RTX scene renders recorded Gazebo observations. The native QNX and host events are attributed on screen. [Video](../../submission/Factory-Transfer.mp4) · [English SRT captions](../../submission/Factory-Transfer.srt) · [Chapter and evidence provenance](receipt.json) · [Decoded chapter samples](contact-sheet.jpg)

| Film time | Evidence |
|---|---|
| 00:21 | Receiving A and B trajectories for the raised, offset case |
| 00:33 | Matched low- and raised-case physical deliveries |
| 00:41 | QNX request, approved command and measured vehicle speed |
| 00:53 | Nominal rollover and payload-aware completion |
| 01:11 | Policy results for all three placements |
| 01:25 | Actual governor termination and finite host braking |
| 01:37 | Actual 18-link recorded pass and native lane admission |
| 01:50 | Receiving A pusher transfers the free case to the shelf and the empty rover withdraws |
| 02:05 | Receiving B authorizes powered outfeed and rejects an occupied station |
| 02:22 | A separate carrier crosses the connected packing entrance, a cable cover and the 60 mm deck while three other loaded carriers wait. The fixed camera plays at the recorded pace and holds its final frame at the stop. [Continuous native-controlled trial](../endurance-v2/portal-fleet/README.md) · [Full camera sequence](../endurance-review/packing-map/studio/Passage.mp4) |

The MP4 contains 4,000 H.264 frames at 1920 × 1080 / 25 fps and English AAC narration. All frames decoded. The contact sheet samples every chapter, and the audio check measures the narrator's level across each chapter. Caption timestamps and the SHA-256 hash of each source are checked offline. [Decoded audio and image checks](decoded.json)

```sh
python -m scripts.check_factory_film
```

The edit used the installed Pillow environment, Windows Microsoft Zira voice and FFmpeg. Use the same capture and evidence files for a rebuild. The earlier cut's dashboard photograph and browser receipt are preserved under `captures/`.

```powershell
python -m scripts.capture_endurance_film --prepare --work build/factory-transfer-cut
& .\operator_ui\narrate.ps1 -Capture build/factory-transfer-cut
python -m scripts.capture_endurance_film --work build/factory-transfer-cut --ffmpeg /path/to/ffmpeg.exe
python -m scripts.check_factory_film --ffmpeg /path/to/ffmpeg.exe --out build/factory-film-audit
```
