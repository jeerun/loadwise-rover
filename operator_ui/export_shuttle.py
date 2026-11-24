"""Export the measured 48 kg transfer-shuttle crossing as a self-contained offline replay."""
import argparse
import base64
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.export_crossing import STATIC, check, read_json, sha256, trial, write_page
from operator_ui.export_sim_library import sdf_shapes

BASE = ROOT / "results/shuttle-crossing"

def studio_shell():
    """Use the same licensed engine, vehicle mesh, warehouse and mechanism modules as the main studio."""
    shell = (STATIC/"sim_library.html").read_text(encoding="utf-8")
    vendor = ROOT/"operator_ui/vendor/three-r160"
    check(sha256(vendor/"three.min.js") == "170c6789f43217c96b3170f4b42fafe135de7f7cd48497a4218f9757ee1d49fa",
          "Unexpected Three.js source")
    modules = ("studio_scout.js","studio_scout_rig.js","studio_mechanics.js","studio_station.js",
               "studio_environment.js","studio_leveling.js","sim_library.js")
    script = "\n".join((STATIC/name).read_text(encoding="utf-8") for name in modules)
    # The parent owns transport and history for the embedded viewer. Its clock addresses every 50 Hz sample.
    hook = 'history.replaceState(null,"","#"+record.directory);'
    check(script.count(hook)==1,"Review embedded viewer history handling")
    script = script.replace(hook,"")
    # Fit both observed vehicles in this crossing view. The studio normally frames a single rover.
    hook = 'if(corners.length)new T.Box3()'
    check(script.count(hook)==1,"Review crossing camera bounds")
    script = script.replace(hook, 'if(groups.cart){const p=groups.cart.position;'
                            'for(const x of [-.29,.29])for(const y of [-.41,.41])for(const z of [.08,.58])'
                            'corners.push(V(x,y,z).add(p));} '+hook)
    hook = 'if(k==="overview"){az='
    check(script.count(hook)==1,"Review warehouse camera presets")
    script = script.replace(hook,'''if(record.family==="Transfer shuttle"){
      const view={follow:[-1.37,.24,1.15],overview:[-1.48,1.36,2.9],route:[-1.12,.86,5.5]}[k];
      [az,el,dist]=view;dirty=true;draw();return;
    } '''+hook)
    style = (STATIC/"sim_library.css").read_text(encoding="utf-8") + """
        html,body,main,#stage{height:100%;min-height:0;width:100%;overflow:hidden;margin:0;display:block}
        .mast,aside,footer,.stage-heading,.camera-controls{display:none}"""
    slots = {"JS":script,"CSS":style,"ENGINE":(vendor/"three.min.js").read_text(encoding="utf-8"),
             "LICENSE":(vendor/"LICENSE").read_text(encoding="utf-8"),"CASES":"__SHUTTLE_CASES__",
             "ART":base64.b64encode((STATIC/"studio-assets.json.gz").read_bytes()).decode()}
    for key,value in slots.items():
        shell=shell.replace("{{"+key+"}}",value)
    bridge=(STATIC/"shuttle_warehouse_child.js").read_text(encoding="utf-8")
    return base64.b64encode(shell.replace("</body>",f"<script>{bridge}</script></body>").encode()).decode()


def build(out, verify=False):
    plan = read_json(BASE / "plan.json")
    records = {}
    for case, distance in plan["frozen_cases"].items():
        record = trial(BASE / f"qnx-{case}-2ms", case)
        mission = record["mission"]
        check(mission["crossing_actor"] == "shuttle" and mission["experiment_plan_sha256"] == sha256(BASE/"plan.json")
              and mission["actor_mass_kg"] == plan["actor"]["mass_kg"] and mission["reveal_gap_m"] == distance,
              f"Wrong crossing actor or experimental range in {case}")
        world = (BASE/f"qnx-{case}-2ms"/"world.sdf").read_bytes()
        record["studio_shapes"] = sdf_shapes(world,record["poses"]["link_order"])
        records[case] = record
    check(len({r["mission"]["run_id"] for r in records.values()}) == len(records), "Duplicate native recording")
    html = (STATIC/"crossing.html").read_text(encoding="utf-8")
    html = html.replace('Aisle crossing ·', 'Transfer shuttle ·').replace('Aisle <em>crossing</em>', 'Transfer <em>shuttle</em>')
    html = html.replace('A 30 kg delivery meets cross traffic. Follow the cart, the brake command and the moving load.',
                        'A loaded fork rover meets a 48 kg pallet-transfer shuttle. Compare early visibility with a blind approach.')
    html = html.replace('<button data-case="clear" aria-pressed="false">Clear aisle</button>', '')
    html = html.replace('transfer cart', 'transfer shuttle').replace('Cart footprint gap', 'Shuttle footprint gap')
    html = html.replace('Gazebo replay</span>', 'Recorded replay · Gazebo + QNX</span>')
    html = html.replace("img-src data: blob:;", "img-src data: blob:; frame-src blob:;")
    html = html.replace("</head>","""<style>
    .stage>#warehouse{position:absolute;inset:0;width:100%;height:100%;border:0}
    .viewlabel,.views{z-index:1}.stage .mode-select{position:absolute;z-index:2;bottom:10px;left:12px;
    display:flex;gap:2px;padding:2px;border-radius:5px;background:#e9ede6;color:#153a30}
    .mode-select button{border:0;border-radius:3px;padding:4px 8px;font-size:11px;background:transparent}
    .mode-select button[aria-pressed=true]{background:#193a33;color:white}
    @media(min-width:761px){.stage{height:clamp(335px,40vh,450px)}}
    @media(max-width:500px){.viewlabel{font-size:8px!important}.views button{font-size:10px!important}}
    </style></head>""")
    html = html.replace('<span class="viewlabel">','''<iframe id="warehouse" title="Orbit the recorded transfer shuttle" hidden></iframe>
    <div class="mode-select" aria-label="Rendering"><button id="warehouse-mode" disabled aria-pressed="false">
    Warehouse 3D</button><button id="diagram-mode" aria-pressed="true">Diagram</button></div><span class="viewlabel">''')
    html = html.replace('<script type="module">','<script type="application/octet-stream" id="warehouse-shell">'+studio_shell()+'</script><script type="module">')
    controls = (STATIC/"crossing.js").read_text(encoding="utf-8")
    controls = controls.replace('The cart’s reflective markings are painted on its measured body for this replay.',
                                'The 48 kg transfer shuttle follows a force-driven rail. Its two belt decks and housing come from the recorded world. The physics solver uses the declared 0.58 × 0.82 × 0.50 m rigid envelope.')
    controls = controls.replace('Cart detected','Shuttle detected').replace('The cart ', 'The shuttle ').replace('the cart ','the shuttle ')
    controls = controls.replace('Tine contacts cart','Tine contacts shuttle').replace('Tine / cart ·','Tine / shuttle ·')
    controls = controls.replace('LoadWise-Crossing-', 'LoadWise-Shuttle-')
    controls = controls.replace('scene.draw(trial.poses.frames[index]);plot();',
                                'if(!window.shuttleWarehouse?.displayed)scene.draw(trial.poses.frames[index]);plot();'
                                'window.shuttleWarehouse?.synchronize(selected,index,view);')
    controls += "\n" + (STATIC/"shuttle_warehouse.js").read_text(encoding="utf-8")
    write_page(out, verify, records, html, controls)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT/"submission/Shuttle-Crossing.html")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    build(args.out, args.check)
