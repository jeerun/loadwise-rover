# Factory Relay

The 1080p screening file is `Judge/LoadWise-Factory-Relay.mp4` in the owner's private handoff. The judge experience starts with the [whole factory](https://loadwiserover.com/). The operator controls five orders on one map. Then a top-tier carton makes the case for two different vehicles. The final sequence follows the loss of a QNX process through to the host stop.

[English captions](LoadWise-Factory-Relay.srt) · [17 chapters](chapters.txt) · [Encoding and checksums](verified.json) · [QR artwork](../../one-map/LoadWise-Rover.png)

| Start | On screen | Try it |
| --- | --- | --- |
| 00:00 | Dispatch and stop one forklift. Follow four loads and the empty Scout. | [Try all 5 robots](https://loadwiserover.com/) |
| 00:50 | Compare two recorded pickups with one pallet off center. | [Truck B](https://loadwiserover.com/?pickup=offset) |
| 01:15 | Look up at the reach truck. What holds it on the floor? | [Rear ballast](https://loadwiserover.com/?relay=F-N2-L3-B5&view=balance) |
| 01:18 | Compare two host-controlled braking trials at different fork heights. | [Rear tires](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare&detail=tires) |
| 01:23 | Inspect the separate recorded native hold and first travel approval. | [QNX reply](https://loadwiserover.com/?relay=F-N2-L3-B5&view=qnx) |
| 01:29 | F-RT puts the small pallet on PT1. The carrier delivers to West. | [Run the relay](https://loadwiserover.com/?relay=F-N2-L3-B5) |
| 01:39 | Conveyor, empty Scout recovery, occupied crossing and motion authority | [Evidence index](../../../../docs/JUDGES.md) |
| 02:16 | The traffic manager exits in a separate recorded shift. Watch authority expire on the host. | [Traffic stop](https://loadwiserover.com/submission/Traffic-Stop.html) |
| 02:36 | Review the outcome across 18 shifts, then scan the map QR. | [Try the map](https://loadwiserover.com/) |

**Clock boundaries.** The rack handoff uses browser kinematics rendered by Isaac Sim. The magnified clearance and native decision come from separate archived Gazebo trials. The expiry sequence belongs to the factory shift. Its stop is independent of the operator's browser control. The film is an edit, with a new clock at each study.

## Inspect the candidate

From the repository root, run `python -m scripts.check_factory_relay_cut` for the recorded evidence or add `--media PATH_TO_JUDGE` to verify the actual MP4 and SRT pair. `python -m unittest scripts.test_check_factory_relay_cut` exercises the rejection paths. `Start-Here.html` lets the owner jump to eight scenes in the same file and check its digest locally.

The cut is 4,451 frames at 25 fps (178.04 s), leaving 1.96 s before three minutes. It preserves 3,871 decoded pictures from [One Map](../../one-map/master.json). Original frames 1,885 through 2,268 are replaced with the 580 frames in [six named spans](spans.json). The first 75.40 s, the later fault and the custom-domain end card are retained. All 300 end frames must decode to the factory map at both 640 and 1,280 pixels across. Re-scan the public upload after platform transcoding. The repository tracks verification data and editable source. Publication and submission remain with the owner.

## Reproduce with the team media

Use the [short's workstation setup](../film/#reproduce-the-short), the [complete delivery](../delivery/#reproduce) and the existing One Map media. The private ingredients are the original 1080p MP4, three original PCM stems (`narrator.wav`, `score.wav`, `ui.wav`), the 4K short and its silent rack-to-carrier plate, and the complete 4K delivery. Set `LW_PREVIOUS` to the folder containing the first MP4, `LW_SOURCE` to the stem folder, and `LW_OUTPUT` to the folder with the new 4K films. Use the same FFmpeg and libx264 build as the source for compatible H.264 parameter sets. Each source and stem must match its registered digest. For the extra five lines use the recorded [offline English voice](voice.json) and [pronunciation list](../delivery/terms.txt).

```powershell
$work = "build/factory-relay"
$base = "results/web-sweep/reach-balance"
$relay = "$base/relay"
$old = Join-Path $env:LW_PREVIOUS "LoadWise-One-Map.mp4"
New-Item -ItemType Directory -Path $work
python "$base/film/speak.py" $env:LW_VOICE "$relay/script.json" "$work/voice" --terms "$base/delivery/terms.txt"
python "$relay/sound.py" $env:LW_SOURCE "$work/voice" "$work/mix"
node "$relay/labels.cjs" "$work/labels"
python "$relay/join.py" $old $env:LW_OUTPUT "$work/mix" "$work/labels" "$work/assembly"
python "$relay/inspect_media.py" $old $env:LW_OUTPUT "$work/mix" "$work/assembly"
```

Each new encode gets its own folder and comparison report. The source check rejects a substituted angle, a missing caption, a changed QR destination and altered inherited frames. Keep earlier media and receipts when producing a new cut.
