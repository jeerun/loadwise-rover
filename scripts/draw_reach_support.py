"""Draw three truck-local frames at one scale. No vehicle motion or contact prediction."""
import argparse
from html import escape

from operator_ui.export_delivery_review import OUT, RECEIPT, STUDY, studio
from operator_ui.reach_support import elevation, support_report
from isaac_bridge.reach_delivery import require

FIGURE = OUT/"load-path.svg"


def plot(job):
    ticket = studio.read(RECEIPT)
    slot, = (s for s in studio.read(STUDY/"analysis.json")["slots"] if s["id"] == ticket["unit_id"])
    report = support_report(job, ticket, slot)
    geom = report["geometry"]
    high, low, _, placed = report["cases"]
    mint, white, fog, amber = "#86ecd7", "#f2f6f7", "#b7c9d4", "#ffbd77"
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1360" height="904" viewBox="0 0 1360 904" '
        'role="img" aria-labelledby="title desc" font-family="Segoe UI,Arial,sans-serif">',
        '<title id="title">How the reach truck carries a high load</title>',
        '<desc id="desc">The fixed rails stay in place. Lowering the forks lowers the center of gravity. '
        'It moves back when PT1 takes the load. Three static calculations on level ground.</desc>',
        '<rect width="1360" height="904" fill="#101c26"/>',
    ]

    def label(x, y, text, size, color=white, weight=500, anchor="start"):
        parts.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" fill="{color}" font-size="{size}" '
                     f'font-weight="{weight}">{escape(text)}</text>')

    drop = high["model"]["z"]-low["model"]["z"]
    label(30, 40, f'LOADWISE   /   SHIPPING F    ·    {ticket["unit_id"]}', 19, amber, 650)
    label(1330, 40, "F-RT    /    STATIC ESTIMATE    ·    LEVEL FLOOR", 18, fog, 600, "end")
    label(30, 93, "The rails stay up. The weight comes down.", 43, white, 670)
    label(30, 131, f'The combined center of gravity (CG) drops {drop:.1f} mm before the turn. '
          f'It moves back when PT1 takes the {ticket["rack_kg"]} kg pallet and carton.', 22, fog)
    for i, (stage, row) in enumerate(zip(
            ("Top shelf", "Travel height", "Load on PT1"), (high, low, placed), strict=True)):
        origin = 30+442*i
        point = row["model"]
        label(origin, 187, stage, 26, white, 650)
        label(origin+416, 187, f'{row["time"]:.2f} s', 19, amber, 600, "end")
        parts.append(f'<g transform="translate({origin},205)">{elevation(geom, row)}</g>')
        label(origin, 750, f'{point["gap"]:.1f} mm', 32, mint, 670)
        label(origin+416, 750, f'{point["kg"]:g} kg', 29, white, 610, "end")
        label(origin, 780, "Behind front axle", 19, fog)
        label(origin+416, 780, "Truck total", 19, fog, 500, "end")
    parts.append('<path d="M30 806H1330" stroke="#426070"/>')
    label(30, 842, f'If the {geom["ballast"]} kg ballast mass is removed, the loaded CG projects '
          f'{-high["excluded"]["gap"]:.1f} mm past the front axle.', 22, amber, 600)
    label(30, 879, 'Model positions at selected browser times. Actual wheel lift is measured in a separate braking experiment.',
          19, fog)
    parts.append('</svg>')
    return ("\n".join(parts)+"\n").encode("utf8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    from scripts.check_delivery_review import inputs
    data = plot(inputs()[0])
    if args.write:
        with FIGURE.open("xb") as out:
            out.write(data)
    require(FIGURE.read_bytes() == data, "Different truck elevation")
    print("PASS", FIGURE.name, len(data), "bytes, 3 static poses with the registered load")
