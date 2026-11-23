# Assets, attribution and access

The host baseline builds from the repository. The physics demonstrations use generated primitive geometry and the separately installed dependency environment. All required model parameters, small SDF worlds, source and compact measurements travel with the checkout. Optional video remains outside Git.

| Material | Origin and rights | Reproduction or access |
|---|---|---|
| GuardianLab starter | Supplied portable C++ source, Python experiment plant, tests and historical evidence. MIT notice credits GuardianLab contributors. | Original import `826463361ce957793607bcb70d267cfb73de4b3c`. Keep the copyright and license with copies. [License](../LICENSE) · [Starter contract](STARTER_CONTRACT.md) |
| Rover dimensions, rigid profiles and physical models | Project-defined primitive geometry. The 18 kg base and 30 kg box are engineering assumptions. COM and inertia follow from their declared dimensions and placement. | [Parameters](../sim/profiles.json) · [SDF generator](../sim/gazebo_world.py) · [Mechanical validation](MECHANICS.md) |
| Operator console, screenshots and traces | Project code renders data from executed simulations. Screenshots in the repository were captured from the local console. Codex assisted with source, tests, experiments, interface, documentation and rehearsal preparation during the kickoff. Human role owners review and maintain their modules. | [Screenshot of the measured route](../results/console_acceptance/landing-console.png) · [Browser evidence](../results/console_acceptance/browser.json) |
| Gazebo Harmonic, DART, MuJoCo and build tools | Third-party components installed under their respective terms. The environment manifest, lockfile, installed versions, package builds and license identifiers identify the dependencies. | [Pixi environment](../sim/gazebo-env) · [Installed package records](../results/physics_setup/versions.json) · [Setup](SETUP.md) |
| QNX SDP, Software Center and target image | QNX distribution under the applicable QNX terms. Each developer or authorized host owner obtains the required access individually. | Follow [QNX runtime setup](QNX_RUNTIME.md). Keep SDK distributions, images, activation material and credentials outside this repository. |

## Private rehearsal asset

| Field | Recorded value |
|---|---|
| Version / owner | Windows host rehearsal 1, November 23, 2026. Integration/experiments role maintains the recording. Project owner controls sharing and publication. |
| Intended local path | `assets/local/loadwise-rehearsal.mp4` (ignored by Git) |
| File | H.264, 1280 × 820, 24 fps, mono AAC, 148.000 s, 3,477,597 bytes |
| SHA-256 | `1e9b8c5d9362debac2de4dbc0bd50e9e15bce52c19ebe57ec057ac4bbc5a7fc3` |
| Source and attribution | 210 frames captured from the actual console across 15 scenes. English project captions were read by the installed Microsoft Zira Desktop voice. FFmpeg 9.1 encoded the frames and audio. The produced clip contains no music. |
| Access | Present in the producing local workspace. Shared asset-store URL pending owner selection. Teammates can regenerate a rehearsal from the tracked receipt and scripts. |
| Required for | Optional private review. All simulations, the operator UI, search/reduction/replay and evidence export run independently of the video. |
| Verification | Full video/audio decode succeeded and frame inspection confirmed readable captions. The recorded stream metadata and input experiment IDs are in the [manifest](../results/console_acceptance/rehearsal.json). [Regeneration commands](OPERATOR.md#local-judge-video-rehearsal) |

For future original CAD or final video, the asset owner records the upload version, digest, measured units/scale if applicable, actual team access URL, intended local path and permitted use here. Exchange code through Git branches and pull requests. Keep the working tree outside Drive, iCloud and OneDrive sync folders. Public video and source release require owner instruction.

## Private QNX demonstration candidate

| Field | Recorded value |
|---|---|
| Owner / version | Integration and experiments role, native candidate 1, 2026-11-23. Project owner controls access and publication. |
| Local path / access | `assets/local/loadwise-qnx-demo.mp4`, on the producing workstation under the Git-ignored asset directory. Remote asset-store URL pending owner selection. The source scripts can regenerate the clip from the tracked runs. |
| Streams / size | 162.000 seconds, 1280×820 H.264 at 24 fps, English mono AAC, 3,894,941 bytes |
| SHA-256 | `eea6ffb0eac8c783a0647d9ee03ce211c5d7459d27f6b98c6ce53ad25a34e708` |
| Source | 17 scenes, 200 real Chrome frames from the operator console. Includes QNX program output, actual native motion, producer-loss braking and freshly executed collision replay. English project captions and Microsoft Zira Desktop speech; FFmpeg 9.1 encoding. |
| Verification | Full video and audio decode succeeded. Extracted frames were inspected for legible two-line captions and QNX/host attribution. Owner editorial, rights and second-device review precede external publication. [Media receipt](../results/console_acceptance/native/video.json) · [Recording recipe](OPERATOR.md#native-judge-candidate) |
