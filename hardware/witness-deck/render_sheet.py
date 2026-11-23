"""Render the two archived static holds as an offline, printable comparison."""
import argparse
import html
import json
from pathlib import Path

import witness as w


def read(path):
    return json.loads(path.read_bytes())


def trial(folder, filename, heading, calibration, colors):
    record = read(folder/filename)
    if not record["accepted_static"] or record["origin"] != "synthetic":
        raise ValueError("This fixture sheet only accepts valid synthetic holds")
    if record["calibration_sha256"] != w.digest(folder/"calibration.json"):
        raise ValueError("Calibration checksum mismatch")
    forces = record["corner_force_n"]
    total = record["total_force_n"]
    x, y = record["cop_xy_m"]
    span_x, span_y = calibration["support_span_m"]

    def point(x_m, y_m):
        return 160-140*y_m/span_y, 126-160*x_m/span_x

    cells=[]
    for cell, force in forces.items():
        pos = calibration["cells"][cell]
        cx, cy = point(pos["x_m"], pos["y_m"])
        label_x = cx-18 if cell[1]=="l" else cx+18
        align = "end" if cell[1]=="l" else "start"
        cells.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="8" fill="{colors}"/>'
                     f'<text x="{label_x:.1f}" y="{cy-3:.1f}" text-anchor="{align}">{cell.upper()}</text>'
                     f'<text x="{label_x:.1f}" y="{cy+16:.1f}" text-anchor="{align}">{force:.2f} N</text>')
    px, py = point(x, y)
    historical = record["manually_declared"]
    profile = html.escape(historical["declared_profile"].replace("_", " "))
    run_id = html.escape(historical["run_id"])
    return f'''<article><h2>{heading}</h2>
    <svg viewBox="0 0 320 250" role="img" aria-label="{heading}. Forces in newtons, x points forward, y points left.">
    <rect x="76" y="32" width="168" height="188" rx="4" fill="#f4f4ed" stroke="#77857a"/>
    <path d="M160 24v204M70 126h180" fill="none" stroke="#9ca89c" stroke-dasharray="4 4"/>
    <text x="160" y="16" text-anchor="middle">FRONT</text>
    {''.join(cells)}
    <path d="M{px:.3f} {py-8:.3f}l8 8-8 8-8-8z" fill="#bc572e" stroke="#763324"/>
    </svg>
    <dl><div><dt>Net added force</dt><dd>{total:.4f} N</dd></div>
    <div><dt>Pressure point x / y</dt><dd>{x*1000:.2f} / {y*1000:.2f} mm</dd></div>
    <div><dt>Valid hold</dt><dd>{record["used_frames"]} frames</dd></div></dl>
    <p class="receipt">Manually paired rover record<br><strong>{profile}</strong> · {historical["route_elapsed_sim_s"]:.2f} s simulated<br><code>{run_id}</code></p>
    <a href="{filename}">Open hold data</a></article>'''


def sheet(folder):
    cal=read(folder/"calibration.json")
    both=trial(folder,"centered.json","Centered",cal,"#326c5a")
    both+=trial(folder,"shifted.json","30 mm right",cal,"#326c5a")
    return f'''<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Four-corner load witness | LoadWise Rover</title>
<style>
*{{box-sizing:border-box}}html{{background:#eceee8;color:#202d26;font:16px/1.45 Arial,Helvetica,sans-serif}}
body{{max-width:920px;margin:32px auto;background:#fffefa;padding:clamp(18px,4vw,48px)}}
header{{border-bottom:2px solid #253d30;padding-bottom:18px}}h1{{font:normal clamp(32px,5vw,48px)/1.05 Georgia,serif;margin:0 0 12px}}
header p,footer p{{margin:0;max-width:72ch}}.pair{{display:grid;grid-template-columns:1fr 1fr}}
article{{min-width:0;padding:20px 25px 20px 0}}article+article{{padding:20px 0 20px 25px;border-left:1px solid #bcc6bb}}
h2{{margin:0;font:normal 24px Georgia,serif}}svg{{display:block;width:100%;max-height:265px;margin:14px 0}}
svg text{{font:12px monospace;fill:#28392c}}dl{{margin:0}}dl div{{display:flex;justify-content:space-between;border-top:1px solid #c8d0c3;padding:6px 0;gap:8px}}
dd{{font:14px/1.5 monospace;margin:0;text-align:right}}dt,.receipt,a,footer{{font-size:14px}}code{{font-size:12px;overflow-wrap:anywhere}}
a{{color:#215c46}}footer{{border-top:2px solid #253d30;padding-top:16px}}.legend{{color:#a34b28}}
@media(max-width:620px){{html{{background:#fffefa}}body{{margin:0}}.pair{{grid-template-columns:1fr}}article,article+article{{padding:20px 0;border-left:0}}article+article{{border-top:1px solid #95a396}}}}
@media print{{@page{{size:A4 portrait;margin:12mm}}html,body{{background:white}}body{{padding:0;margin:0;max-width:none}}.pair{{grid-template-columns:1fr 1fr}}article,article+article{{padding:15px}}article+article{{border-top:0;border-left:1px solid #aaa}}article{{break-inside:avoid}}a{{display:none}}}}
</style><main><header><h1>Four-corner load witness</h1>
<p>Two software-generated placements of the same 1 kg reference. Read the four net support reactions and locate the <span class="legend">◆ pressure point</span> on the proposed stationary deck.</p></header>
<section class="pair" aria-label="Fixture comparison">{both}</section>
<footer><p>Axes follow the deck: x forward, y left. The archived QNX route timings come from separate runs with manually declared payload profiles. Physical bench captures are pending.</p></footer></main></html>
'''


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    root=w.ROOT/"results/witness-deck"
    target=root/"force-sheet.html"
    data=sheet(root)
    if args.check:
        if target.read_text(encoding="utf-8")!=data:
            raise SystemExit("Force sheet does not match both hold receipts")
    else:
        target.write_text(data,encoding="utf-8",newline="\n")
    print("Verified" if args.check else "Rendered",target.name)


if __name__=="__main__":
    main()
