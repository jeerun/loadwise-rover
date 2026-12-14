# Assets, attribution and access

## Factory Relay

The current judging candidate is **LoadWise-Factory-Relay.mp4** in the owner's separate
`Judge/` directory. The [edit record](../results/web-sweep/reach-balance/relay/)
identifies the 1080p MP4, [captions](../results/web-sweep/reach-balance/relay/LoadWise-Factory-Relay.srt)
and [source shots](../results/web-sweep/reach-balance/relay/spans.json). It keeps the dispatch,
multi-robot and process-loss scenes from [One Map](../results/web-sweep/one-map/).
The replacement sequence uses project renders of a rack handoff, a comparison of two host
braking trials and the lowering command in a separate QNX run.

The inserted English [voice record](../results/web-sweep/reach-balance/relay/voice.json) names
Kokoro-82M v1.0, af_heart and the model source. The model stays outside the checkout.
The team generated the instrumental track in code. The [camera build](../results/web-sweep/reach-balance/delivery/)
uses the existing Isaac installation. The wheel camera and print detail checks inspect optical
outputs. Neither adds sensor readings to the physics logs.

The [kit verifier](TEAM_ONBOARDING.md#verify-factory-relay) checks an external upload
against its receipt and English captions. The public archive retains earlier study clips.
Keep the final upload separate from the archive, GPU caches and raw voice assets.

## Vehicle materials and earlier studies

The interactive carrier uses team-authored pressed-metal lift covers, bearing caps, mudguards, hub fasteners, lamp lenses and an equipment plate. Three procedural material tiles supply enamel, brushed metal and rubber finishes. Each wheel face follows its wheel link and each guard follows its steering carrier. The four lift members and tray take their transforms from the recorded Shipping F arrangement. The practice camera adds short-range contact shading on the floor. These optical details carry no new payload or collision rating. [Carrier finish](../operator_ui/static/square_carrier_finish.js) · [Shipping aisle scene](../operator_ui/static/square_aisle_finish.js) · [Matched camera results](../results/endurance-review/factory-square/aisle/camera.json)

The square overview uses a team-authored floor survey and editable Three.js geometry. Two translated northern workcells and the southern E/F banks retain the metre scale of the source assets. The equipment register ties the forklift, Scout, arm, service carrier and other fixtures to the appropriate studies. The 4K images combine the surveyed fixtures, parked equipment and sampled poses from the recorded workcells. The native route study has its own guest session. [Equipment register](../sim/square_equipment.json) · [Square scene builder](../operator_ui/static/square_factory_optics.js) · [Camera and render facts](../results/endurance-review/factory-square/isaac/camera.json)

Shipping F adds a surveyed loading bay, a powered vertical door, an outbound sorter, a manifest bench and a parked delivery truck. The project includes editable sources for the building, parked vehicle and moving workcell. The truck is scenery. Door, lock, service stop, curtain test bar and cargo carrier follow the recorded rigid bodies. The desktop map, mobile view and RTX photographs identify their source recordings and cameras. [Survey](../sim/shipping_f.json) · [Editable bay](../operator_ui/static/shipping_f_optics.js) · [Editable truck](../operator_ui/static/shipping_f_van.js) · [Browser screenshots](../results/endurance-review/shipping-door/browser/browser.json) · [RTX capture](../results/endurance-review/shipping-door/isaac/README.md)

The mobile energy dock has two sets of images. The offline player renders recorded links with WebGL, including separate rigid bodies for the outgoing and incoming packs. The 4K Isaac photograph uses the same optical model and a single recorded insertion pose. Each capture identifies its camera, source run and renderer. [Interactive camera checks and images](../results/endurance-review/mobile-battery/browser.json) · [Isaac photograph and reproduction commands](../results/endurance-review/mobile-battery/isaac/README.md)

The packing-apron photos come from a registered Gazebo pose rendered in Isaac at 3840 × 2160. The original receiving-hall materials and their existing attributions apply. The offline factory map uses baked meshes from that scene, editable Three.js outbound equipment, and the archived Gazebo workcell transforms. The facility overview registers stationary layouts from different commissioning runs. The individual station timeline selects one source run. [Original camera, pose and GPU record](../results/endurance-review/mixed-floor/camera.json) · [Station geometry](../operator_ui/static/outbound_equipment.js) · [Walkthrough frame sources](../results/endurance-review/mixed-floor/tour/receipt.json)

The workcell Scout uses an original editable shoulder-and-drive assembly. One baked link-local mechanism supplies the Three.js inspection and the three 3840 × 2160 Isaac viewpoints. All photographs retain their Gazebo run identity, camera and material hashes. [Sources, geometry and camera receipts](../results/shoulder-transfer/service-finish/README.md)

The Scout’s powder coat, rubber and brushed metal use original procedural normal and roughness maps. The material manifest identifies which surfaces use each finish and the hashes of the maps. [Editable material generator](../operator_ui/bake_scout_finishes.py) · [Material definitions](../assets/factory-optics/rover-finish-v1/materials.json)

The industrial Scout photographs and film use the original registered bearing meshes and recorded Gazebo link poses. The service-floor cameras identify the exact cable and ramp contacts. [Articulated Scout capture](../results/scout-shoulder-v2/OPTICAL.md) · [Service-floor camera and sources](../results/industrial-floor-course/camera.json)

The factory material library uses a photographed workshop light probe and CC0 concrete and plywood images. The rotary-jaw Scout uses original procedural link-local geometry. Isaac and Three.js consume the same mesh archive. [Texture licenses and hashes](../assets/factory-optics/README.md) · [Rotary optics and capture](../results/scout-pivot-grip/OPTICAL.md)


The current station map, part carrier and warehouses use team-authored geometry. The physical model, visual model and camera records are available separately so a reviewer can change the appearance and still identify the plant that generated each measurement. [Dispatch desk](../submission/index.html#floor) · [Model and physical gates](../results/endurance-v2/physics/README.md)

| Asset | Origin, build and use |
|---|---|
| Packing annex | Original procedural layout of a roller bed, three packing benches, two material racks and four pallet positions. The orbit geometry, the opening in the east wall and the equipment footprints in the 2D plan share a layout in metres. Its separate hash identifies the preview. The registered station cameras still depict their original floor. [Layout dimensions](../operator_ui/factory_annex.json) · [Editable furnishings](../operator_ui/static/factory_annex.js) |
| Packing fleet film and photographs | Team-authored vehicle surfaces, wheels, cases, fixtures and architecture with the licensed shop lighting and surface maps cited above. The doorway trial supplies the recorded transforms for every vehicle and wheel. The static architecture photographs use the surveyed factory geometry. [Shot list and regeneration](../results/endurance-review/packing-map/README.md) · [Frozen run inputs](../results/endurance-v2/portal-fleet/) |
| Receiving shelf and powered outfeed | The plated storage table, roller bed, twin-slide drive and removable orange case use original procedural geometry registered to measured collision bodies. Both movies animate twelve recorded bodies. The roller shell represents the contact-driven conveyor model. [Two transfers and capture workflow](../results/endurance-review/STATION_HANDOFF.md) |
| Line-side carrier, removable orange case and locked tray | Original procedural body, wheel, knuckle, enclosure and cassette meshes. The browser exporter packs the same link-local surfaces for all three load placements. The canonical model supplies the dimensions. The parametric CAD assemblies and build inputs are included. [Vehicle geometry](../isaac_bridge/endurance_vehicle.py) · [Browser exporter](../operator_ui/export_endurance_assets.py) · [CAD](../cad/endurance/) |
| Dispatch floor and receiving stations | Team-authored digital floor plan and station selection use the two registered route endpoints. Warehouse props provide scale and identify work areas. [Warehouse furnishings](../operator_ui/static/factory_hall.js) · [Floor renderer](../operator_ui/static/factory_map.js) · [Station definitions](../sim/factory_destinations.json) |
| Trial photographs and four policy/load films | Team captures of measured Gazebo world poses in Isaac Sim 6.2.0. The manifest records sources, lenses, checksums and the original command and pose samples. The seven photographs and four films are native 1920 × 1080. [Capture guide](../results/endurance-review/README.md) · [Media manifest](../results/endurance-review/media.json) |
| Passing-bay photograph and film | Original receiving-aisle dressing follows the six physical boundary volumes. Both carriers contribute nine measured links per frame. Isaac photographed QNX traffic sequence 273 and rendered the 76-frame film. [Geometry, receipt and reproduction](../results/endurance-review/passing-bay/README.md) |
| Competition cut | The English edit ties measured trials and command records to shots. The MP4, SRT and source receipt are supplied together. [Film](../submission/Factory-Transfer.mp4) · [Captions](../submission/Factory-Transfer.srt) · [Source receipt](../results/endurance-film/receipt.json) |

The project license covers original team code and assets. Bundled dependencies retain their license notices. Teams provide their own entitled QNX and Isaac installations to reproduce native and GPU runs. [Project license](../LICENSE) · [Native setup](ENDURANCE_NATIVE.md) · [NVIDIA licensing and capture notes](ISAAC.md)

## Shared dependencies and historical assets

The five **lift-height review films** use the team's existing cargo AMR, forklift, warehouse geometry and materials. Isaac Sim 6.2.0 photographed and filmed the machines from recorded Gazebo world poses. The engineers' close-up shows the onboard tray, sliding shoes, paired lifting links, through-shafts and diagonal damper. The filmed tilt and height come from the measured base, tray and cargo transforms. The linkage uses those transforms as its geometric endpoints. Each H.264 clip plays offline at 1920 × 1080 and 25 fps. The original forklift skin and five texture checksums are available for a fresh capture. [Films and image provenance](../results/lift-height-review/README.md) · [Render manifest](../results/lift-height-review/media.json) · [Asset restoration](../isaac_bridge/prepare_lift_assets.py) · [Linkage geometry](../isaac_bridge/lifting_hardware.py)

The raised-offset rack in the Warehouse Turn and Overhead cameras uses original procedural side plates, deck attachments and a cargo cradle. The camera files link this visual design to the existing rigid-payload run. The archived rod-frame photographs remain available for inspection at the same instant. [Rack geometry and capture provenance](../results/rack-cassette/README.md) · [Earlier camera](../results/editorial-cameras/turn.jpg)

The offline console embeds the original Barlow Condensed SemiBold by the Barlow Project Authors. The TrueType font and its SIL Open Font License 1.1 are retained in the repository and in the standalone HTML. The font SHA-256 is `7b619d14bc2327509a9ef32b0890f709626f7ecc9ff61191c2a4314c5499d2d9`. [Upstream file at the retrieved revision](https://github.com/google/fonts/blob/89f5431ff0db41bd2fe3f7ba21a723a01622428b/ofl/barlowcondensed/BarlowCondensed-SemiBold.ttf) · [Redistributed license](../operator_ui/vendor/barlow-condensed/OFL.txt)

The transfer benches, body and gripper skins, perforated fixture supports, service cabinets, floor markings, road tables, axle casings, camera lighting and machine-crossing actors are original project geometry. Product photographs and stills in the vehicle atlas use the measured link transforms from the indicated recording. The control journals remain the source for physical outcomes. The offline 3D viewer includes the upstream MIT notice for Three.js r160. [Redistributed license](../operator_ui/vendor/three-r160/LICENSE) · [Gallery provenance](../results/vehicle-atlas/README.md) · [Scout geometry review](../results/scout-visuals/rig/README.md)

Vehicle Studio includes the original procedural warehouse and LoadWise vehicle surfaces. The portable renderer uses Three.js r160, redistributed with its MIT license. The compressed rig stores the baked vehicle geometry, local attachment frames, material channels and the project’s own floor/plate textures. No hosted texture service is required to inspect a recording. [Three.js r160 source](https://github.com/mrdoob/three.js/tree/r160) · [Redistributed license](../operator_ui/vendor/three-r160/LICENSE) · [USD bake](../operator_ui/export_studio_assets.py)

The [four-wheel camera package](../results/replay-cameras/render.md) uses original procedural geometry, markings and finishes. The [film](../results/replay-cameras/motion/QNX-Turn.mp4) was rendered in Isaac Sim from the time-stamped links in two Gazebo runs. Camera, stage, source trajectory and output checksums accompany the shots. Team-owned source for the set, cameras and materials is in [replay_stage.py](../isaac_bridge/replay_stage.py) and [finish.py](../isaac_bridge/finish.py). Reproduction uses a separately installed Isaac runtime. The recorded photographs and film play offline.

The four-wheel [Core Trials film](../results/core-film/README.md) uses original project footage, an English voice track and charts derived from recorded runs. Its receipt identifies all 17 cuts and their sources. The optional [USD replay generator](../isaac_bridge/replay_stage.py) authors the warehouse shelves, boxes, floor markings and five cameras procedurally. Generated stages are local build products. NVIDIA binaries, caches, example assets and bundled skills remain outside the repository. [Camera provenance](../results/replay-cameras/README.md) · [Vendor dependency and license](ISAAC.md)

The [blind-corner field test](../submission/Blind-Corner-Field-Test.mp4) combines project-owned pickup footage, a recorded QNX terminal, two separately simulated blind-corner trajectories and a distinct rack rollover experiment. The two overhead vehicles follow their own Gazebo poses. The [film receipt](../submission/Blind-Corner-Field-Test.json) identifies each source, scene and hash. Windows English speech supplies the narration. [Offline deliverable](../submission/Blind-Corner.html) · [Reproduction inputs](../results/blind-corner/EXPERIMENT.md)

The [18-second aisle-crossing clip](../submission/Aisle-Crossing.mp4) uses the project's measured cart, pallet and fork transforms and English Windows speech narration. The physics fixture and cart visuals are team-authored. Each scene links to its native run, pose hash and simulation interval in the [media receipt](../submission/Aisle-Crossing.json). [Offline replay and screenshot verification](../results/crossing/browser.json)

**Earlier rover film.** The integration role maintains the project-produced English H.264/AAC film, its checksum receipt and the animated preview in this repository (public since December 2). The 3D images project measured Gazebo link transforms onto the verified SDF geometry. The QNX guest supplies the motion commands and the terminal output. Microsoft Zira Desktop supplies narration. The earlier 164 s cut decoded through all 3,936 video frames. The 173 s cut adds three takeover trials and the timestep sensitivity finding. The interactive HTML and gallery use the same measured link transforms. Its standalone asset opens without an SDK or internet connection. [Offline browser check](../results/takeover/offline-browser.json) The four STEP assemblies and playfield are project assets. [Film](../submission/LoadWise-Rover.mp4) · [Media receipt](../submission/LoadWise-Rover.json) · [Motion data](../results/robot_motion/README.md) · [CAD provenance](../cad/README.md)

The host baseline builds from the repository. The physics demonstrations use generated primitive geometry and the separately installed dependency environment. All required model parameters, small SDF worlds, source and compact measurements travel with the checkout. The playable demos and compact study films are in Git.

| Material | Origin and rights | Reproduction or access |
|---|---|---|
| GuardianLab starter | Supplied portable C++ source, Python experiment plant, tests and historical evidence. MIT notice credits GuardianLab contributors. | Original import `826463361ce957793607bcb70d267cfb73de4b3c`. Keep the copyright and license with copies. [License](../LICENSE) · [Starter contract](STARTER_CONTRACT.md) |
| Rover dimensions, rigid profiles and physical models | Project-defined primitive geometry. The 18 kg base and 30 kg box are engineering assumptions. COM and inertia follow from their declared dimensions and placement. | [Parameters](../sim/profiles.json) · [SDF generator](../sim/gazebo_world.py) · [Mechanical validation](MECHANICS.md) |
| Operator console, screenshots and traces | Project code renders data from executed simulations. Screenshots in the repository were captured from the local console. The kickoff used AI-assisted tools for source code, tests, experiments, the interface, documentation and rehearsal preparation. Human role owners review and maintain their modules. | [Screenshot of the measured route](../results/console_acceptance/landing-console.png) · [Browser evidence](../results/console_acceptance/browser.json) |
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

## Native judge cut and original rehearsal

The front-page comparison figure projects canonical profile geometry at one scale and plots all nine measured within-block differences. The generator reads the checked-in profile parameters and comparison records. The integration role maintains this locally generated PNG alongside the underlying data. [Figure](../results/qnx_curved_replicates/payload-tradeoff.png) · [Generator](../gazebo_bridge/plot_tradeoff.py) · [Measurements](../results/qnx_curved_replicates/comparison.json)

| Earlier private artifact | Version 2 |
|---|---|
| Owner / access | Integration and experiments role. Project owner controls distribution. On the producing workstation at `assets/local/loadwise-rover-judges.mp4`. A shared asset-store URL awaits owner selection. |
| SHA-256 / bytes | `8d20769cc3e952c1fd5c63da99c171548382699994926d16d5dc7dde60f6156d`, 3,922,334 bytes |
| Streams | 161.000 seconds, 1280×820 H.264 at 24 fps, narrated English mono AAC with burned-in captions |
| Provenance | 17 scenes with 165 Chrome source frames from the local operator console and checked-in scientific figure. Native program output, 18 governed curved missions, selective producer termination and a fresh host replay. Microsoft Zira Desktop narration and FFmpeg 9.1 encoding. |
| Verification | Full A/V decode and 3,864 decoded frames verified. Scientific figure, motion trace, captions, producer identity and loss attribution inspected on representative frames. [V2 receipt and exact sources](../results/console_acceptance/native/judges-v2.json) · [Regeneration](OPERATOR.md#native-judge-candidate) |

### Original native rehearsal

| Field | Recorded value |
|---|---|
| Owner / version | Integration and experiments role, original native rehearsal, 2026-11-23. Project owner controls access and publication. |
| Local path / access | `assets/local/loadwise-qnx-demo.mp4`, on the producing workstation under the Git-ignored asset directory. Remote asset-store URL pending owner selection. The original receipt identifies its inputs and captions. |
| Streams / size | 162.000 seconds, 1280×820 H.264 at 24 fps, English mono AAC, 3,894,941 bytes |
| SHA-256 | `eea6ffb0eac8c783a0647d9ee03ce211c5d7459d27f6b98c6ce53ad25a34e708` |
| Source | 17 scenes, 200 real Chrome frames from the operator console. Includes QNX program output, actual native motion, producer-loss braking and freshly executed collision replay. English project captions and Microsoft Zira Desktop speech; FFmpeg 9.1 encoding. |
| Verification | Full video and audio decode succeeded. Extracted frames were inspected for legible two-line captions and QNX/host attribution. Owner editorial, rights and second-device review precede external publication. [Media receipt](../results/console_acceptance/native/video.json) · [Recording recipe](OPERATOR.md#native-judge-candidate) |

## Pallet handling media

The supplemental [21-second narrated clip](../submission/Forklift-Pickup.mp4) and [lift animation](../submission/forklift-lift.gif) use team-generated Gazebo shapes, seven recorded link transforms and the English Windows speech voice. Open CASCADE generated two additional colored STEP assemblies from the experimental geometry. Each media scene identifies its source run, poses and simulation interval. [Clip receipt](../submission/Forklift-Pickup.json) · [CAD round trip](../results/forklift/cad.json)

The field-report footage comes from the team's forklift and QNX recordings and offline viewers. The encoder assigns each scene to source media time or a simulation interval with measured run IDs. All required artwork, sound and readings are included with the private source tree. The four-corner layout is team-authored. [Field-report source manifest](../submission/LoadWise-Field-Report.json) · [Witness deck](../hardware/witness-deck/README.md)

The suspension STEP assemblies use the actual rolling rover mass model and a measured mid-grade pose. The illustrative guides are labeled separately. The exported solids were read back using Open CASCADE. [Assembly data, dimensions and validation](../cad/leveling/README.md)

The practice renderer builds the yard, the exterior beyond the loading door and the rover from original meshes. The same world lights the interior and exterior. The offline game generates industrial surface markings and signs locally. The practice clip and its cover come from the final interactive scene. [Art sources](../results/driving-game/art.json) · [Capture record](../results/driving-game/capture.md)


The compact scout geometry, wheel meshes in the practice yard, physical fixtures, camera views and measured scout-replay graphics are generated from team source. The offline scout needs no external image, network service or optional CAD. Its raw SDF, Gazebo link poses, contact packets, parameters and trace digests ship with the replay. [Viewer and reproducibility](../results/scout-transfer/viewer/README.md)

The UHD warehouse uses original, procedurally generated color and roughness maps for kraft cartons and wooden pallets. Shelf labels are rasterized from the aisle and bay identifiers with Pillow's bundled Aileron Regular. The project distributes rendered pixels and generator source. The installed renderer, its fonts and vendor asset libraries stay on the workstation. Each UHD trial records the digests of its 32 generated texture files. [Stockroom generator](../isaac_bridge/stockroom_finish.py) · [Pillow font documentation](https://pillow.readthedocs.io/en/stable/reference/ImageFont.html#PIL.ImageFont.load_default)
