# Factory parts carrier replay

The carrier moves a latched, known 30 kg parts case through a warehouse bend. The QNX 8.0 governor ran on the guest and supplied the final approved motion command. Gazebo Sim 8 with DART advanced the vehicle. Isaac Sim 6.2 on the host RTX 5080 photographed the recorded link transforms.

## What to watch

| Files | Physical sample or window | Readout |
| --- | --- | --- |
| [Adaptive](adaptive-crossing.mp4) and [nominal](nominal-crossing.mp4) | 0.96–2.92 s, 50 frames each | The same raised, right-offset case and same stationary camera. Both policies start in the same scenario and each follows its own physical trajectory. |
| [Rollover endpoint](rollover.jpg) | Nominal at 2.92 s | The terminal sample measured 62.29° roll and triggered the recorded rollover predicate. The opposite-aisle lens shows the raised wheels and rack joints. The stationary film shows the secured case. |
| [Raised turn](hero.jpg), [side](side.jpg), [top](overhead.jpg) | Adaptive at 2.54 s, command 183 | The controller approved 1.544 m/s. Base, four steering carriers and four wheels use the recorded 1 ms plant sample. |
| [Low turn](low-hero.jpg), [side](low-side.jpg), [top](low-overhead.jpg) | Adaptive at 2.40 s, command 174 | The low, centred case received 2.282 m/s. The photo shows the rack in its folded, locked configuration. |
| [Low load](low.mp4) and [raised offset](high.mp4) | 0.80–4.76 s, 100 frames each | Both use an identical chassis-follow camera and 25 Hz sample times. The selected load remains fixed for each trial. |

Each still uses native 1920×1080 path tracing with a 128-sample setting. The motion clips use the native 1920×1080 RTX real-time renderer with DLAA, 25 fps and no simulation clock advancement in Isaac. The fixed camera renders both steering policies in one coordinate system. The three inspection lenses deliberately frame the selected payload. The nominal endpoint camera fits the overturned assembly.

The receiving racks, lane markings, recessed diagnostic windows, printed docking mark, access panels, hub covers and pinned rack braces are original optical parts. Mechanical parameters and support contacts come from the [canonical plant](../../sim/endurance-v2.json). Each load profile selects a static locked configuration. The printed mark supplies visual orientation for the operator. The experiment uses known payload configurations.

## Reproduce and inspect

After obtaining the three referenced native journals, run these commands from the project root. Use the installed Isaac Python launcher and a local FFmpeg build with libx264 and its adjacent ffprobe executable. Choose a new output directory for every capture.

```powershell
& "$env:ISAAC_SIM_ROOT/python.bat" isaac_bridge/capture_endurance.py --output build/factory-recapture --ffmpeg "$env:FFMPEG"
python isaac_bridge/check_endurance_media.py --folder build/factory-recapture --ffmpeg "$env:FFMPEG"
python isaac_bridge/check_endurance_framing.py --folder build/factory-recapture
```

The last command requires Python with OpenUSD. The byte and timing check uses Python 3.11 or newer and runs on a teammate's computer without Isaac, an NVIDIA GPU or QNX. Omit the optional `--ffmpeg` flag to check file hashes, provenance and all 300 physical frame joins with the Python standard library alone. The browser asset regenerates from the same optical USD authoring code with `python operator_ui/export_endurance_assets.py` in an OpenUSD/NumPy environment.

[media.json](media.json) records the input paths, QNX identities, file digests, optical source digests, exact event times, native sample/command IDs and per-frame motion decisions. [visibility.json](visibility.json) records conservative whole-vehicle viewport clearance for both stationary-camera clips. The underlying [native campaign](../endurance-v2/native/) retains the original observations, decisions and outcomes.
