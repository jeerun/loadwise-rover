# Drive the factory

Open [the photographic entrance](../submission/Factory-Photographs.html) and choose **Drive the carrier**. The public judge page runs the driving simulation in the browser on the visitor's device. It needs no account, VM or local service. Use the drive panel's keyboard or touch controls to steer through the factory. **Plan a route** opens the same 36 × 36 m floor with the recorded QNX dispatch choices.

Choose **Packing court**, **Whole factory** or **Two-wheel Scout** to inspect the scene. **Open original image** opens the full-resolution photograph. Farther down the page, the 18.76 s Shipping F walkthrough and **Inspect the door and fault trials** lead to the recorded gate controls and measured physical clearance.

| Mode | Where it runs | What the operator can do |
| --- | --- | --- |
| Drive the carrier | Visitor's browser | Give steering and motion inputs to the local simulation |
| Route planner | Browser reading the released guest journal | Inspect 186 pre-recorded admissions and holds |
| Live presenter dispatch | Owner's workstation and local QNX guest | Submit a new route request and receive a newly computed decision |
| Shipping F | Browser replay of Gazebo and QNX records | Inspect a crossing, actuator jam and obstruction with original timelines |

The original offline pages work from the repository or extracted kit with the existing directory structure. The [presenter instructions](../results/endurance-v2/square-dispatch-live/README.md) describe the separate same-origin loopback service.

## Stage the public site

From the repository root, run:

```sh
python -m scripts.stage_judge_site
python -m scripts.stage_judge_site --check
python -m http.server --bind 127.0.0.1 --directory build/judge-online/dist 8090
```

Open [the staged site](http://127.0.0.1:8090/). Deploy the **contents** of `build/judge-online/dist` to a static HTTPS host. The root landing also works under a project-directory prefix. The public site has no live QNX endpoint.

The inventory is explicit in `scripts/stage_judge_site.py`. The stage contains the photographic entrance, square map with browser driving, and Shipping F replay. It includes three 4K factory views, the gate poster, the 18.76 s walkthrough, redistribution notices and a digest manifest. Each public object fits within 24 MiB.

Eight lightweight station pages preserve the map's workcell links. They identify the original run and describe its scope. `scripts/judge_workcells.py` builds these summaries from registered experiment identities. The full offline review kit carries the original historical applications.

The portable stage check verifies the entire public inventory, page hashes, linked asset paths, original image and film receipts, per-object limit and total size. It scans the published pages and decoded embedded survey/dispatch records for private paths, credentials and private network addresses. A release directory containing an unregistered file fails the gate.
