"""Open a measured two-wheel pick-and-place run in the Gazebo Harmonic native 3D client."""
import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def with_scene(sdf_bytes):
    """Publish the existing scene and add one directional light for its native camera."""
    root = ET.fromstring(sdf_bytes)
    world = root.find("world")
    ET.SubElement(world, "plugin", filename="gz-sim-scene-broadcaster-system",
                  name="gz::sim::systems::SceneBroadcaster")
    sun = ET.SubElement(world, "light", type="directional", name="task_light")
    for key, value in (("pose", "0 0 2 0 0 0"), ("direction", ".3 .4 -1"),
                       ("diffuse", "1 1 1 1"), ("specular", ".3 .3 .3 1")):
        ET.SubElement(sun, key).text = value
    return ET.tostring(root, encoding="utf-8")


def camera_config(path):
    """Use upstream plugins from the installed Harmonic client with a scout-scale camera."""
    config = Path(sys.prefix) / "Library/share/gz/gz-sim8/gui/gui.config"
    text = config.read_text(encoding="utf-8").split("?>", 1)[-1]
    elements = ET.fromstring("<config>" + text + "</config>")
    plugins = {"MinimalScene", "GzSceneManager", "InteractiveViewControl", "CameraTracking", "WorldStats"}
    for node in list(elements):
        if node.tag == "plugin" and node.get("filename") not in plugins:
            elements.remove(node)
    elements.find("dialog").set("show_again", "false")
    elements.find("window/dialog_on_exit").text = "false"
    elements.find("window/width").text = "960"
    elements.find("window/height").text = "640"
    view = elements.find("plugin[@filename='MinimalScene']")
    view.find("camera_pose").text = ".17 -.355 .175 0 .235 1.73"
    view.find("background_color").text = ".24 .28 .31"
    path.write_bytes(b"\n".join(ET.tostring(node, encoding="utf-8") for node in elements))


def gui_command(config_path):
    # gz.bat delegates to Ruby. Launch its interpreter directly so we own the actual GUI PID.
    ruby = shutil.which("ruby")
    gz = Path(sys.prefix) / "Library/bin/gz"
    if not ruby or not gz.exists():
        raise RuntimeError("Run with the project Gazebo Pixi environment on Windows x64.")
    return [ruby, str(gz), "sim", "-g", "-v", "4", "--gui-config", str(config_path)]


def gui_environment(session):
    env = os.environ.copy()
    library = Path(sys.prefix) / "Library"
    env.update(GZ_PARTITION=session, GZ_IP="127.0.0.1", QT_QPA_PLATFORM="windows",
               QML2_IMPORT_PATH=str(library/"qml"), QT_PLUGIN_PATH=str(library/"plugins"),
               QT_QPA_PLATFORM_PLUGIN_PATH=str(library/"plugins/platforms"))
    return env


def close_gui(gui):
    if gui.poll() is not None:
        return
    import ctypes
    from ctypes import wintypes as W
    user = ctypes.windll.user32
    callback = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    user.EnumWindows.argtypes = [callback, W.LPARAM]
    user.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]
    user.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
    user.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]

    @callback
    def request_close(hwnd, _):
        pid = W.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == gui.pid:
            title = ctypes.create_unicode_buffer(128)
            user.GetWindowTextW(hwnd, title, len(title))
            if title.value == "Gazebo Sim":
                user.PostMessageW(hwnd, 0x10, 0, 0)
        return True

    user.EnumWindows(request_close, 0)
    try:
        gui.wait(timeout=4)
    except subprocess.TimeoutExpired:
        gui.terminate()
        gui.wait(timeout=4)


def run_native_worker(directory, case, step):
    # SceneBroadcaster on Windows needs one continuous Server.run while the
    # external scene manager is subscribed. Pace the original controller callback.
    from gazebo_bridge.scout_place_trial import targets, trial
    from sim.scout_place import make_world
    directory.mkdir(parents=True, exist_ok=False)
    pause, stop = directory/"pause", directory/"stop"
    pause.touch()
    origin = None
    last = 0.
    samples = 0
    session = None

    def publish(status, t, phase):
        record = {"session_id": session, "status": status, "time_s": t, "phase": phase}
        tmp = directory/"pending.json"
        tmp.write_text(json.dumps(record), encoding="utf-8")
        for attempt in range(12):
            try:
                os.replace(tmp, directory/"latest.json")
                return
            except PermissionError:
                if attempt == 11:
                    raise
                time.sleep(.005)

    class StopRequested(Exception):
        pass

    def paced(t, plan, hand, k):
        nonlocal origin, last, samples, session
        result = targets(t, plan, hand, k)
        if origin is None:
            session = os.environ["GZ_PARTITION"]
            origin = time.monotonic()-t
        if pause.exists():
            begin = time.monotonic()
            publish("paused", t, result[0])
            while pause.exists() and not stop.exists():
                time.sleep(.02)
            origin += time.monotonic()-begin
        if stop.exists():
            raise StopRequested()
        remaining = origin+t-time.monotonic()
        if remaining > 0:
            time.sleep(remaining)
        last, samples = t, samples+1
        if samples % 4 == 0:
            publish("running", t, result[0])
        return result

    try:
        trial(directory/"trial", case, step, reference=paced,
              world_factory=lambda dt: with_scene(make_world(dt)),
              source_extras=("scripts/scout_gazebo_gui.py",))
        state = "complete"
    except StopRequested:
        state = "stopped"
    publish(state, last, "terminal")
    (directory/"receipt.json").write_text(json.dumps({"status": state, "last_time_s": last,
        "physical_samples": samples, "case": case, "session_id": session}), encoding="utf-8")


def launch(out, case, step, paused):
    if os.name != "nt":
        raise RuntimeError("This native launcher was verified on Windows x64.")
    out.mkdir(parents=True, exist_ok=False)
    config, session_dir = out/"camera.config", out/"physics"
    camera_config(config)
    command = gui_command(config)
    worker_command = [sys.executable, __file__, "--worker", "--out", str(session_dir),
                      "--case", case, "--step", str(step)]
    gui = None
    with (out/"physics.log").open("wb") as physics_log, (out/"gui.log").open("wb") as gui_log:
        worker = subprocess.Popen(worker_command, cwd=ROOT, stdout=physics_log, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 25
            latest = session_dir/"latest.json"
            while not latest.exists() and worker.poll() is None and time.monotonic() < deadline:
                time.sleep(.05)
            if not latest.exists():
                raise RuntimeError(f"Physics did not publish its first state. See {physics_log.name}")
            first = json.loads(latest.read_bytes())
            env = gui_environment(first["session_id"])
            gui = subprocess.Popen(command, cwd=out, env=env, stdout=gui_log, stderr=subprocess.STDOUT)
            (out/"client.json").write_text(json.dumps({"pid": gui.pid, "session_id": first["session_id"]}), encoding="utf-8")
            print(f"Gazebo 3D session {first['session_id']}\nSession files: {session_dir}", flush=True)
            print("P toggles pause in this terminal. Q stops. Closing Gazebo also stops the run.", flush=True)
            # Wait for the actual Ogre camera before advancing the finite-duration mission.
            topic = Path(sys.prefix)/"Library/libexec/gz/transport13/gz-transport-topic.exe"
            ready = subprocess.run([str(topic), "-e", "-n", "1", "--json-output", "-t", "/gui/camera/pose"],
                                   env=env, capture_output=True, timeout=25)
            if gui.poll() is not None or not any(line.startswith(b"{") for line in ready.stdout.splitlines()):
                raise RuntimeError(f"Native camera did not publish. See {gui_log.name}")
            pause = session_dir/"pause"
            if not paused:
                pause.unlink(missing_ok=True)
            import msvcrt
            while worker.poll() is None:
                if gui.poll() is not None:
                    (session_dir/"stop").touch()
                elif sys.stdin.isatty() and msvcrt.kbhit():
                    key = msvcrt.getwch().lower()
                    if key == "q":
                        (session_dir/"stop").touch()
                    elif key in ("p", " "):
                        if pause.exists():
                            pause.unlink(missing_ok=True)
                        else:
                            pause.touch()
                time.sleep(.05)
            if worker.returncode:
                raise RuntimeError(f"Physics exited {worker.returncode}. See {physics_log.name}")
        finally:
            if worker.poll() is None and session_dir.is_dir():
                (session_dir/"stop").touch()
            try:
                worker.wait(timeout=7)
            except subprocess.TimeoutExpired:
                worker.terminate()
                worker.wait(timeout=5)
            if gui is not None:
                close_gui(gui)
    record = json.loads((session_dir/"receipt.json").read_bytes())
    print(f"Gazebo run {record['status']} at {record['last_time_s']:.2f} simulation seconds.", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, help="New session directory (default build/scout-native/<unique ID>)")
    cli.add_argument("--case", choices=("both", "open"), default="both")
    cli.add_argument("--step", type=float, choices=(.001, .002), default=.002)
    cli.add_argument("--start-paused", action="store_true", help="Hold physics until P in this terminal")
    cli.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = cli.parse_args()
    directory = (args.out or ROOT/"build/scout-native"/secrets.token_hex(6)).resolve()
    if args.worker:
        run_native_worker(directory, args.case, args.step)
    else:
        launch(directory, args.case, args.step, args.start_paused)

