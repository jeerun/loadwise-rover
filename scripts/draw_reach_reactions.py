"""Render the observed straight pickups as a portable, editable engineering figure."""
import argparse
from html import escape
import json
from pathlib import Path

from scripts.check_reach_reactions import BANK, DONOR, OUTPUT, PLACEMENT, get, need, selected, sources

FIGURE = OUTPUT.with_name("rear-reaction.svg")
MINT, ORANGE, WHITE, MUTED = "#83ead2", "#ffb370", "#f2f5f6", "#b6c9d0"


def plot():
    record = json.loads(get(OUTPUT))
    poses = json.loads(get(PLACEMENT, record["placement_sha256"]))
    case = next(row for row in poses["trials"] if row["slot"] == DONOR)
    plan = json.loads(get(BANK/"plan.json"))
    trial, commands, forces = sources(case, plan)
    pull = next(row for row in record["trials"] if row["slot"] == DONOR)["phases"]["RETRACT"]
    lo, hi = pull["window_s"]
    minimum = pull["min_rear_time_ns"] / 1e9
    samples = [(t, f["rl"]+f["rr"]) for t, f in selected(forces, lo, hi)]
    need(len(samples) == pull["expected_10ms"] == pull["occupied_10ms"] and
         max(b[0]-a[0] for a, b in zip(samples, samples[1:])) < .010001 and
         abs(min(samples, key=lambda r: r[1])[0]-minimum) < 1e-9 and
         round(min(n for _, n in samples), 6) == pull["min_rear_n"], "Incomplete pull-out series")
    nearest = [r for r in commands if abs(float(r["time_s"])-minimum) < .010001]
    need(len(nearest) == 2 and all(r["phase"] == "RETRACT" for r in nearest), "Check command times")
    fine = record["fine"]["phases"]["RETRACT"]
    all_sets = [w for a in record["trials"] for w in a["phases"].values()]
    count = sum(w["complete"] for w in all_sets)
    need(all(w["expected_10ms"] == w["occupied_10ms"] and not w["incomplete"] for w in all_sets),
         "Revisit chart caption for missing data")
    low_case, low_phase = min(((r, phase) for r in record["trials"] for phase in r["phases"]),
                              key=lambda item: item[0]["phases"][item[1]]["min_rear_n"])
    bottom = low_case["phases"][low_phase]
    need(low_phase == "CARRY" and low_case["slot"] == "F-N1-L2-B2", "Unexpected minimum")
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1440" height="868" viewBox="0 0 1440 868" role="img" aria-labelledby="title desc">',
        '<title id="title">Rear wheel force at each tier during straight withdrawal</title>',
        '<desc id="desc">The recorded rear axle carried less load during initial withdrawal at higher tiers. '
        'All simultaneous samples in the inspected phases had positive rear reaction. The minimum over all '
        'loaded phases was during travel on a different pickup.</desc>',
        '<rect width="1440" height="868" fill="#101d26"/>',
        '<style>text{font-family:system-ui,Segoe UI,sans-serif;font-variant-numeric:tabular-nums}'
        '.mono{font-family:ui-monospace,Consolas,monospace}</style>',
    ]

    def label(x, y, value, size=20, color=WHITE, weight=500, align="start", mono=False):
        svg.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" font-weight="{weight}" '
                   f'text-anchor="{align}" class="{"mono" if mono else "sans"}">{escape(str(value))}</text>')

    def line(x, y, x2, y2, color="#314650", width=1, dash=""):
        svg.append(f'<path d="M{x:.2f} {y:.2f}L{x2:.2f} {y2:.2f}" stroke="{color}" stroke-width="{width}" {dash}/>')

    label(56,54,"LOADWISE  /  SHIPPING F  /  F-RT  +  16 KG",18,MINT,600,mono=True)
    label(1380,54,"RECORDED   ·   GAZEBO   /   QNX 8",17,MUTED,500,"end",True)
    label(54,121,"How much load stayed on the rear wheels?",45,WHITE,660)
    label(56,161,"30 straight rack pickups with a 12 kg carton, a 4 kg pallet and the same 84 kg truck.",23,MUTED)
    line(56,192,1384,192)
    label(56,237,"Minimum during pull-out",28,WHITE,620)
    label(56,272,"Range across 10 bays per tier  ·  N",19,MUTED)
    label(704,237,"The first half second",28,WHITE,620)
    label(704,272,DONOR+"   ·   combined rear force   /   N",18,MUTED,500,mono=True)
    line(646,228,646,595)
    length = 407
    for n in [0,100,200,300]:
        x=153 + length*n/300
        line(x,297,x,542)
        label(x,574,n,17,MUTED,450,"middle",True)
    for i, tier in enumerate([3,2,1]):
        vals = [r["phases"]["RETRACT"]["min_rear_n"] for r in record["trials"] if f"-L{tier}-" in r["slot"]]
        need(len(vals) == 10, "Missing bay")
        y = 337 + i*84
        edge = 153 + length*min(vals)/300
        outer = 153 + length*max(vals)/300
        label(56,y+7,f"Tier {tier}",22,WHITE,620)
        line(153,y,edge,y,MINT if i else ORANGE,18)
        line(edge,y,outer,y,WHITE,22)
        label(602,y-18,f"{min(vals):.2f} – {max(vals):.2f}",18,WHITE,550,"end",True)

    def X(t):
        return 766 + (t-lo)*1160

    def Y(n):
        return 538 - n*.54

    for n in (0,100,200,300,400):
        y=Y(n)
        line(766,y,1346,y)
        label(752,y+5,n,16,MUTED,450,"end",True)
    for i in range(6):
        t = lo+i*.10
        label(round(X(t)),574,f"{t:.2f}",16,MUTED,450,"middle",True)
    points=" ".join(f"{X(t):.3f},{Y(n):.3f}" for t,n in samples if t <= lo+.500001)
    svg.append(f'<polyline points="{points}" fill="none" stroke="{MINT}" stroke-width="3" stroke-linejoin="round"/>')
    x, y = X(minimum), Y(pull["min_rear_n"])
    line(x,y,x,538,ORANGE,1.5,'stroke-dasharray="6 5"')
    svg.append(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="6" fill="{ORANGE}"/>')
    line(x+9,y+3,925,y+22,ORANGE,1.5)
    label(937,round(y+29),f'{pull["min_rear_n"]:.2f} N at {minimum:.2f} s',22,ORANGE,650,mono=True)
    label(937,round(y+62),f'{fine["min_rear_n"]:.2f} N  ·  0.5 ms host repeat',17,MUTED)
    label(1380,598,"Trial time  /  s",15,MUTED,450,"end",True)
    line(56,622,1384,622)
    label(56,664,f'{count:,} four-wheel samples',25,MINT,650)
    label(56,701,"All four forces were present in each retained 10 ms interval",19)
    label(56,729,"during pull-out, height change and travel to the stand.",19)
    label(56,766,"The orange point falls between two QNX replies at",18,MUTED)
    label(56,793," and ".join(f'{float(c["time_s"]):.2f} s  (#{c["seq"]})' for c in nearest)+".",18,MUTED,mono=True)
    label(704,664,"Lowest across the three phases",25,WHITE,650)
    label(704,701,f'{low_case["slot"]} reached {bottom["min_rear_n"]:.2f} N as travel started after lowering,',19)
    label(704,729,f'at {bottom["min_rear_time_ns"]/1e9:.2f} s in that trial. The bar chart covers pull-out alone.',19)
    label(704,766,"These are sampled vertical reactions on a level floor.",18,MUTED)
    label(704,793,"They do not establish a turning limit or a hardware load rating.",18,MUTED)
    label(56,841,trial["run_id"]+"   /   "+record["model"],15,MUTED,450,mono=True)
    label(1384,841,"results/web-sweep/reach-balance/reactions.json",15,MUTED,450,"end",True)
    return "\n".join(svg+["</svg>",""]).encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", type=Path, help="Write an editable SVG to a fresh path")
    args = parser.parse_args()
    graphic = plot()
    if args.record:
        with args.record.open("xb") as out:
            out.write(graphic)
    else:
        need(graphic == get(FIGURE), "Different figure")
    print("PASS rear-axle figure", len(graphic), "bytes")
