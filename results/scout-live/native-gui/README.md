# Gazebo's native 3D client on Windows

The native client joined a fresh two-wheel scout trial over its private Gazebo Transport partition. The observer paused the running controller at 5.84 s and 11.23 s, recorded the actual Gazebo Sim window using Windows Graphics Capture and resumed the run. The 2 g specimen moved 140 mm in world X between those instants. The physical trial finished at 18.50 s. [Lift](lift.png) · [Transfer](transfer.png) · [Window receipt](receipt.json) · [Physical run](mission.json)

Run these commands from the repository root on the verified Windows x64 setup. Drag in the native 3D viewport to inspect the geometry. In the launching terminal, P toggles pause and Q ends the run. Closing Gazebo ends the session. The launcher keeps new physical records under build/scout-native and closes its own client at the end.

~~~powershell
$pixi = Join-Path $env:LOCALAPPDATA 'pixi/bin/pixi.exe'
$manifest = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/pixi.toml'
& $pixi run --locked --manifest-path $manifest python scripts/scout_gazebo_gui.py
~~~

The Windows GUI uses Ogre2, a close-range side camera and a separate Ruby-hosted Gazebo client. The simulation runs the 100 Hz wheel and hand control callback in one continuous Gazebo TestFixture run. A scene broadcaster and a directional light are the two additions to the canonical physical world. The release retains the exact world and all link poses for the two captured instants. Run `python scripts/scout_gazebo_gui_check.py` to verify the window captures and their measured positions. The [physical placement report](../../scout-place/README.md) assesses the manipulation criteria separately.

Gazebo documents the Windows binary installation and the separate-process limitation. [Gazebo Harmonic for Windows](https://gazebosim.org/docs/harmonic/install_windows/)

The camera receives asynchronous scene updates. The listed timestamps identify the paused controller sample paired with each image. Pixel-level transport latency was not measured. On this machine Qt's offscreen backend failed to create an OpenGL context. The launcher uses the Windows platform backend. Gazebo's screenshot plugin generated filenames containing colons, so the verification captured the client window through Windows Graphics Capture. A trial using repeated short server runs lost the native worker when the GUI attached. The continuous-run launcher completed its full physical horizon.

