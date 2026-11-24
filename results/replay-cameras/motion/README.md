# The QNX turn

[Watch the 11.96-second film](QNX-Turn.mp4) · [Frame-by-frame sources and decisions](receipt.json)

[![QNX approved motion on the matched turn](matched-turn.jpg)](QNX-Turn.mp4)

Two trials entered the same left turn with the same 30 kg raised-offset load, vehicle and proposed speed. At 2.64 seconds of Gazebo time both processes had issued command 164 against state 131. The adaptive QNX governor approved 0.99049 m/s with reason TURN. Gazebo measured 0.98214 m/s. The nominal policy approved 3.15 m/s, measured 2.17631 m/s and crossed the recorded rollover threshold. The adaptive rover subsequently docked at 6.56 s. Sequence numbers are local to each run. The labels and receipt include both run IDs.

## What the clip shows

| Clip seconds | Scene | Physical time (s) |
| --- | --- | --- |
| 0.00–2.08 | Adaptive departure, following camera | 0.00–2.04 at 1× |
| 2.08–5.24 | Fixed-camera split, then a held comparison frame | 1.64–2.64 at 0.5×, hold at 2.64 |
| 5.24–7.32 | Nominal rollover seen from the inspection camera | 1.80–2.64 at 0.5×, hold at 2.64 |
| 7.32–11.96 | Adaptive approach and final stop | 2.68–6.56 at 1×, hold at 6.56 |

Each displayed decision came from the native trial packet archive, checked against its originating sample, applied command and active host lease. A host fallback label appears before the first valid command. The terminal shot in each run remains frozen at its final physical observation. Rendered poses are exact samples at 20 or 40 ms spacing. Both matched views use the same world-space camera and optics. The recording supplies all physical motion. Isaac rendered the images with its timeline paused. [Source reconstruction](../README.md) · [Native command join](../../../isaac_bridge/command_witness.py)

Original geometry and materials add a braced cargo rack, latches, chassis trim, warehouse lighting and markings. Compare the [previous](../before-motion-follow.jpg) and [finished](departure.jpg) frames at 1.24 s. The final [dock view](docked.jpg) retains the measured stop pose. The before frame has SHA-256 `825bc1d0bdfc03d6d17f812a06e826aa51eeb9b7255d91b9b26f3d2d6e334bcb`. The final poster hashes are in the receipt. The close inspection view prioritizes the chassis during the rapid tip. Use the fixed-camera split to see the entire rack at the terminal observation.

## Verify or regenerate

The following portable check ran without Isaac, an RTX GPU or a QNX guest. It reads the MP4 duration, checks the movie and poster hashes, verifies the recorded source files, and compares every one of the 378 displayed decisions with the original trial. A full FFmpeg decode also returned exit 0. Manual inspection covered samples from each second of the encoded clip and the full matched turn. The result contains 299 H.264 video frames at 1920 × 1080 and 25 fps, from 295 distinct camera/policy/time inputs. There is no audio track. Encoder output was 4,805,951 bytes.

```powershell
python -m isaac_bridge.check_motion
```

The two replay USDC files, matching receipts and Windows GPU environment come from the [camera setup](../render.md). These commands ran on the lead workstation from the project root. The editor used Python with Pillow 12.1.1 and the FFmpeg 9.1 executable supplied by the locked Gazebo environment. Choose a new cache and output directory for a repeat. Raw intermediate stills stay under the ignored build directory.

```powershell
& "$env:USERPROFILE/isaac62/python.bat" isaac_bridge/render_motion.py capture --work build/isaac-motion-finish-01
$ff = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/.pixi/envs/default/Library/bin/ffmpeg.exe'
& ./build/figure-env/Scripts/python.exe isaac_bridge/render_motion.py edit --work build/isaac-motion-finish-01 --out results/replay-cameras/motion --ffmpeg $ff
```

The NVIDIA RTX renderer ran on a Windows desktop with a GeForce RTX 5080 and driver 596.49. The five independent [still benchmarks](../render.md) measure synchronous static captures. The movie's presentation rate is fixed by the editor. Live Isaac or QNX control-loop timing needs separate evidence.
