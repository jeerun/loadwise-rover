# Four-wheel judging film

The [166-second film](../../submission/Core-Trials.mp4) follows the equal-mass cargo experiment from a measured rover turn through native QNX execution, independent host braking, and a GuardianLab failure replay. English speech and burned-in captions are included. The [sidecar captions](../../submission/Core-Trials.srt), [narration](narration.md) and [17-shot receipt](receipt.json) are ready for the team's release review.

| Film time | Evidence a reviewer can inspect |
| --- | --- |
| 0:00–0:21 | Recorded QNX-controlled rover motion, same-mass payloads, combined centers of mass |
| 0:21–0:30 | Body angles from the fresh four-wheel Gazebo stress fixture. The chart shows repeat 1 at 0.5 ms for each profile. The offset load crossed 60° at 3.56 simulated seconds |
| 0:30–0:40 | Previously recorded SSH commands running on the QNX 8.0 x86-64 guest |
| 0:40–1:22 | Fixed and adaptive docking, all 18 governed missions, an offset case where adaptation was slower, and reasons for the applied speed flags |
| 1:22–1:40 | An after-receive IPC timeout and loss of the native producer. Host expiry and braking use the host's own clock |
| 1:40–2:08 | Same-payload takeover timing, physical outcomes, and the intermediate case that changed at a smaller step |
| 2:08–2:46 | The separate host finite-dynamics campaign, local failure reduction, physical replay, and evidence export |

Every source scene was selected from the team's [original four-wheel film](../../submission/LoadWise-Rover.mp4), apart from the newly plotted [stress trials](../rollover_validation/report.md). The shot receipt retains the input video ranges, output ranges, evidence filenames and digests for each. Binary digests use the exact bytes. Text digests use LF line endings. The labels distinguish recorded target execution, replay of QNX decisions, and host-only stress experiments. All graphics use project-owned records. The existing English soundtrack is retained for its original shots; the additional sentence uses the installed Windows English speech voice. No external imagery or music was added.

## Inspect or regenerate

From the repository root, ordinary Python can check the published MP4 header, duration, hashes, source cuts, physical trace digests, and SRT intervals.

```powershell
python scripts/capture_core_film.py --check
```

The Windows edit was rendered with the existing Gazebo environment's FFmpeg 9.1, PowerShell 7 and installed Microsoft Zira Desktop voice. Regeneration uses empty scratch and output directories. This command was executed on the workstation.

```powershell
$ff = "$env:LOCALAPPDATA/LoadWise/gazebo-harmonic/.pixi/envs/default/Library/bin/ffmpeg.exe"
& ./.venv/Scripts/python.exe scripts/capture_core_film.py --ffmpeg $ff --work build/core-film-encode-v2 --out build/core-film-export-v2
```

FFprobe measured exactly 166.000 seconds, H.264 at 1536 × 864 and 24 frames/s, plus mono AAC. The output uses 7,681,067 bytes. Full audio/video decode exited 0. Packet inspection counted 3,984 video frames; the decoded audio contained 3,660,300 mono samples, with mean −20.8 dBFS and peak −2.7 dBFS.

The [inspected frames](inspected-chapters.jpg) come from 4, 15, 24, 33, 44, 55, 67, 76, 85, 94, 104, 114, 124, 135, 144, 153 and 162 seconds of the exported MP4. Full-resolution checks also covered the trace chart and QNX terminal. On a phone, use landscape playback to read the small console text. A second-device audio and caption review and a public upload remain with the team.
