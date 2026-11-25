# Drive the factory

Open the public factory and choose **Drive the carrier**. The simulation runs in the browser on the visitor's device. It needs no account, VM or local service. Use the drive panel's keyboard or touch controls to steer through the factory. **Plan a route** opens the same 36 × 36 m floor with the recorded QNX dispatch choices. [Open the public factory](https://loadwise-factory-drive.biggersole5.chatgpt.site/) · [Open the local photographic entrance](../submission/Factory-Photographs.html)

The first photograph shows the 30 kg carrier at the registered Shipping F crossing, 10.56 s into its recorded trial. Use the camera strip to inspect the forklift and pallet from two angles, the articulated two-wheel Scout, or the whole court. **Inspect 4K** opens the selected original at one source pixel per display pixel. Drag, swipe or use the arrow keys to pan. **Fit** shows the complete frame, and **Original** opens the JPEG itself.

**Watch the browser drive** is a 6.6 s screen recording of the operator steering through the gate. The separate 18.76 s Shipping F walkthrough and **Inspect the door and fault trials** lead to the original gate journal and measured clearance. The other vehicle photographs use registered poses from the separate mixed-floor equipment study. [Driving preview](../results/endurance-review/factory-square/driving/gate-drive.mp4) · [Camera and pose registration](../results/endurance-review/factory-square/isaac/camera.json)

| Mode | Where it runs | What the operator can do |
| --- | --- | --- |
| Drive the carrier | Visitor's browser | Give steering and motion inputs to the local simulation |
| Route planner | Browser reading the released guest journal | Inspect 186 pre-recorded admissions and holds |
| Live presenter dispatch | Owner's workstation and local QNX guest | Submit a new route request and receive a newly computed decision |
| Shipping F | Browser replay of Gazebo and QNX records | Inspect a crossing, actuator jam and obstruction with original timelines |

The original offline pages work from the repository or extracted kit with the existing directory structure. The [presenter instructions](../results/endurance-v2/square-dispatch-live/README.md) describe the separate same-origin loopback service.

In driving practice the vehicle responds to keyboard or touch input. The fixed aisle cameras use registered Isaac Sim renders and depth images so factory surfaces can occlude the moving carrier. The public site fetches texture files on demand. For a local `file://` checkout, matching data-URI scripts carry the same image bytes.

## Stage the public site

From the repository root, run

```sh
python -m scripts.judge_photo_renditions --check
python -m scripts.judge_drive_assets --check
python -m scripts.stage_judge_site
python -m scripts.stage_judge_site --check
node operator_ui/check_judge_gallery.mjs --check
python -m http.server --bind 127.0.0.1 --directory build/judge-online/dist 8090
```

Open [the staged site](http://127.0.0.1:8090/). Deploy the **contents** of `build/judge-online/dist` to a static HTTPS host. The root landing also works under a project-directory prefix. The public site has no live QNX endpoint.

For the existing public deployment, open Site project `appgprj_6b06ec7d75908191aca47baf56f9074b` and update its separate source checkout. Replace only that checkout's `dist/` contents with the verified stage, publish the new revision to the existing project, and check the public URL above on a phone and a desktop.

The inventory is explicit in `scripts/stage_judge_site.py`. The stage contains the photographic entrance, square map with browser driving, and Shipping F replay. It includes the signed native-resolution factory views, their uncropped responsive previews, the gate poster, the walkthrough, redistribution notices and a digest manifest. Each public object fits within 24 MiB. The camera receipt binds the original JPEGs to their render sources and recorded poses. The rendition receipt identifies the smaller 1280 px and 192 px copies used on the landing. [Rendition sources](../results/endurance-review/factory-square/gallery/renditions.json)

The five-camera release uses camera receipt SHA-256 `4884dad1585e352048597b7448f87e616ccc69a02e6670081fb1a713832d9886`. Desktop and phone comparisons preserve both public landing designs at the same viewport. [Desktop comparison](../results/endurance-review/factory-square/gallery/comparison/desktop.jpg) · [Phone comparison](../results/endurance-review/factory-square/gallery/comparison/phone.jpg) · [Chrome image checks](../results/endurance-review/factory-square/gallery/browser/browser.json)

Eight lightweight station pages preserve the map's workcell links. They identify the original run and describe its scope. `scripts/judge_workcells.py` builds these summaries from registered experiment identities. The full offline review kit carries the original historical applications.

The portable stage check verifies the entire public inventory, page hashes, linked asset paths, original image and film receipts, per-object limit and total size. It scans the published pages and decoded embedded survey/dispatch records for private paths, credentials and private network addresses. A release directory containing an unregistered file fails the gate.
