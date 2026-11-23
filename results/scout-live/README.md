# Two-wheel factory scout

**Pick, carry & place** installs two independently raised, extended and closed wrists on the balancing scout. Its fingers move a loose rectangular specimen between two fixed supports through a 320 mm opening. Four **Wheel-only chassis** courses share the same factory viewer. Each fresh trial runs Gazebo Sim 8 / DART and its controller on the Windows host. The viewer renders the actual moving links. Wrists and fingers follow their measured links. Vehicle paint and building detail are display geometry. [Recorded factory](../../submission/Scout-Factory.html) · [Factory manipulation audit](handling/audit.json) · [Measured mass and balance](payload-weights/audit.json)

## Launch a fresh factory run

Two active side grippers close around the specimen. A short lower lip on each pad supports it from underneath. The pickup scale belongs to stationary support A. A full lifting platform would use a different contact geometry and has no matched trial here. [Watch the scale, grippers and aisle transfer](payload-view/live/Weigh-and-Carry.mp4)

Install the [locked Windows x64 Gazebo environment](../../docs/SETUP.md#headless-physics). From the checkout root run:

```powershell
.venv/Scripts/python.exe operator_ui/scout_live_server.py --world factory --open
```

Choose **Pick, carry & place**, set **Specimen** to a reference mass and press **Start run** or **Run selection**. The 1 ms handling world has 21 visible physical links. **Hands** frames both wrists. Drag to orbit, use the wheel to zoom or switch to **Chase** or **Onboard**. Pausing holds the state while moving the camera. **New run** resets the world, and Ctrl+C stops the service. The local mission console also launches the factory. To open a specific configuration, append `?course=handling&mass=4&start=1` to the printed factory URL.

The simulated pickup scale measures the settled vertical support force before contact with the hands. The reading stays on screen during transport. At 1 ms, measured masses rounded to 2.00, 4.00 and 8.00 g. During the same lift window, RMS body pitch was 1.122°, 0.786° and 1.122° respectively. Each cell is one run for that mass and physics step. [All six measurements](payload-weights/audit.json)

| Course | What to inspect |
| --- | --- |
| Pick, carry & place | Follow the driven wheels, closure and specimen height in the **Hands** view. At 1 ms the 2 and 4 g specimens finished supported by the receiver. The 8 g specimen missed the receiver support criterion at both steps. The 2 g specimen dropped in the 2 ms run. [Contact and step comparison](handling/audit.json) · [Mass study](payload-weights/audit.json) |
| Factory survey | The two-wheel scout balances out from beneath the parked carrier, stops for inspection and returns through the same opening. [Dispatch measurements](../balance-scout/README.md) |
| Cable and ramp | Both tires contacted the 3 mm-high cable jacket and both faces of the 5% ramp with its 9 mm crest. Solver contacts identify each wheel on the outbound and return trips at 1 ms and 2 ms. [Terrain evidence](../scout-floor-course/README.md) |
| Trolley · evade | In the revised 2 ms run the control samples reached 199.97°/s yaw rate. The conservative geometric gap reached a minimum of +20.06 mm. The solver logged zero scout–trolley contacts. The first turn cleared the trolley but missed the station. The revised turn qualified at both steps. [Crossing report](crossing/README.md) · [Audit](crossing/audit.json) |
| Trolley · hold course | The matched straight run recorded its first physical trolley contact at 8.382 s with a 2 ms step and 8.381 s with a 1 ms step. Pause near this event and inspect the reported contact time alongside the sampled envelope gap. [Matched results](crossing/audit.json) |

For a second computer, download the [standalone factory HTML](../../submission/Scout-Factory.html) and open it in Chrome or Edge with WebGL 2. **Recorded Gazebo run** identifies archived playback. Playback and camera changes work locally. The [MP4](factory-view/Factory-Crossing.mp4) is a capture of a live evasion run and requires only a video player.

## Two-hand pickup workbench

Choose **Live two-wheel pickup** in the mission console or run the following from the same configured Windows checkout.

```powershell
.venv/Scripts/python.exe operator_ui/scout_live_server.py --open
```

The workbench runs a separate fixture with a loose 2 g specimen and two fixed stands. Its Windows controller applies wheel torque and limited arm forces at 100 Hz. The WebGL viewport draws 14 Gazebo link poses. The native Gazebo desktop client can also attach to a fresh local pickup world. [Viewport clip](browser/Scout-Live.mp4) · [Physics records](physics/README.md) · [Gazebo desktop launcher, captures and run receipt](native-gui/README.md)

1. Select **Grasp sample** and click **Start simulation**. The clock shows simulated seconds. The orange block is the free specimen. The two stands are fixed in the world.
2. Pause at about 5.3 s. Drag to orbit both wheels and fingertips. Zoom with the wheel or the + and − controls. The poses and simulation clock hold while the camera moves. Compare the measured wheel rates with the reported axle motion during the lift.
3. Resume to 18.5 s. Select **Keep hands open** and click **New run**. Observe the specimen on its starting stand while the robot completes its programmed movements.
4. Use **Stop** to end a trial or **New run** to start a separate world. With the standalone launcher, Ctrl+C in the terminal closes the server and its current worker. The default session directory is under `build/scout-live`. Each fresh run saves its SDF, raw pose stream, final state and receipt there.

The observed closed-hand trial raised the specimen **25.5 mm** clear of the pickup support and moved it **153.8 mm** horizontally. Its open-hand control left the specimen at its original horizontal position. The fixed-table 2 ms case still misses two declared thresholds for withdrawal clearance and final settling. This bench uses host control. The four-wheel carrier has separate native QNX evidence. [Full placement criteria](../scout-place/README.md) · [Native carrier](../../docs/QNX_RUNTIME.md)

### Pickup verification

The 2 ms physics step, 10 ms controller period and 25 Hz pose stream use simulation time. The browser samples the latest published frame. Its recording uses measured simulation timestamps. Desktop and mobile-width tests exercised orbit, zoom, pausing, resuming, grasp selection and a fresh run. Seven displayed states from three worlds matched their physics journals. [Browser receipt](browser/browser.json) · [Physics audit and fresh-run commands](physics/README.md)
