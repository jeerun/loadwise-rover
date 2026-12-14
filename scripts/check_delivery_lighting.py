"""Check the lighting of the 4K delivery across lens cuts, without using Kit."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1] / "results/web-sweep/reach-balance"
OUT = ROOT / "delivery"
BRIDGE = range(458, 1238)
LIMITS = {"studio": 3., "probe": 6., "flash": 6.}  # digital values on [0, 255]
SCOPE = ("Full-image mean RGB in code values. Single-frame excursions within cuts and matched lighting "
         "at the same camera poses only. Local shimmer and motion quality need separate visual inspection.")


def data(file):
    return json.loads(file.read_bytes())


def expect(test, reason):
    if not test:
        raise ValueError(reason)


def flash(left, middle, right):
    """Smallest jump on either side of a one-frame extremum. A monotone move returns zero."""
    return max(0., min(left, right)-middle, middle-max(left, right))


def measure(path, expected, size):
    from PIL import Image, ImageStat
    with path.open("rb") as p:
        expect(sha256(p.read()).hexdigest() == expected, f"Changed JPEG at {path.name}")
        p.seek(0)
        with Image.open(p) as picture:
            expect(picture.format == "JPEG" and picture.mode == "RGB" and picture.size == size,
                   f"Wrong image header at {path.name}")
            picture.draft("RGB", (size[0]//8, size[1]//8))
            return round(sum(ImageStat.Stat(picture).mean)/3, 4)


def measure_set(folder, label, record, small=False):
    indexed = {int(p.stem): p for p in folder.glob(label+"*/[0-9][0-9][0-9][0-9].jpg")}
    keys = record.get("frames") if isinstance(record.get("frames"), list) else record["images"]
    for n, _, digest in keys:
        if n not in indexed:
            # The complete motion ledger includes the shared handoff under its original names.
            if label == "film_" and len(keys) == 2107 and n in BRIDGE:
                continue
            raise ValueError(f"Missing exposure {label} {n}")
        file = indexed[n]
        yield n, file.parent.name.removeprefix(label), measure(
            file, digest, (1152, 648) if small else (3840, 2160))


def ledgers():
    return {"probe": data(OUT/"probe.json"), "gallery": data(OUT/"gallery.json"),
            "film": data(OUT/"film.json"), "bridge": data(ROOT/"optics/film.json"),
            "still": data(ROOT/"optics/gallery.json")}


def harvest(leg, middle, keys, proof=None):
    rows = [[n, lens, mu, None, None] for n, lens, mu in measure_set(leg, "film_", keys["film"])]
    rows.extend([n+BRIDGE.start, lens, mu, None, None]
                for n, lens, mu in measure_set(middle, "film_", keys["bridge"]))
    rows.sort()
    expect([r[0] for r in rows] == list(range(2107)), "Unregistered exposure")
    for folder, prefix, key, delta, ix in [(proof or leg, "trial_", "probe", 0, 3), (leg, "hero2_", "gallery", 0, 4),
                                           (middle, "hero_", "still", BRIDGE.start, 4)]:
        for n, lens, mu in measure_set(folder, prefix, keys[key], ix == 3):
            target = rows[n+delta]
            expect(target[1] == lens and target[ix] is None, "Unmatched reference camera")
            target[ix] = mu
    return rows


def summarize(rows, keys):
    expect(len(rows) == 2107 and [row[0] for row in rows] == list(range(2107)), "Unexpected image count")
    refs = {}
    for source, column, offset in (("probe", 3, 0), ("gallery", 4, 0), ("still", 4, BRIDGE.start)):
        k = keys[source]
        for n, _, _ in k["frames" if source != "still" else "images"]:
            refs[n+offset, column] = True
    expect(len(refs) == 141, "Expected 123 previews and 18 stills")
    counts = defaultdict(int)
    largest = {key: [0, -1.] for key in LIMITS}

    def observe(kind, n, value):
        if value > largest[kind][1]:
            largest[kind] = [n, round(value, 4)]
        expect(value <= LIMITS[kind], f"Check {kind} lighting at {n} ({value:.2f} code values)")

    for n, lens, current, probe, photo in rows:
        expect(isinstance(lens, str) and lens and 30 < current < 200, f"Blank or invalid frame {n}")
        counts[lens] += 1
        for i, key, mu in ((3, "probe", probe), (4, "studio", photo)):
            expect(((n, i) in refs) == (mu is not None), f"Missing or extra reference {n}")
            if mu is not None:
                expect(math.isfinite(mu) and 30 < mu < 200, "Bad reference")
                observe(key, n, abs(mu-current))
        if 0 < n < len(rows)-1 and rows[n-1][1] == lens == rows[n+1][1]:
            observe("flash", n, flash(rows[n-1][2], current, rows[n+1][2]))
    expected = {k.removeprefix("film_") for k in list(keys["film"]["cameras"]) + list(keys["bridge"]["shots"])}
    expect(set(counts) == expected and len(counts) == 19 and sum(a[1] != b[1] for a, b in zip(rows, rows[1:])) == 18,
           "Different editorial cuts")
    return {"schema": "loadwise-pt1-light/1", "scope": SCOPE, "limits": LIMITS, "peaks": largest,
            "cuts": counts, "inputs": {k: j["ordered_sha256"] for k, j in keys.items()},
            "columns": ["frame", "lens", "mean", "proof", "still"], "measurements": rows}


def check():
    report = data(OUT/"light.json")
    expect(report == summarize(report["measurements"], ledgers()), "Lighting receipt changed")
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--captures", nargs=2, type=Path, metavar=("DELIVERY", "HANDOFF"))
    cli.add_argument("--probe", type=Path, help="Only if the 1152 previews are in a separate directory")
    cli.add_argument("--write", type=Path)
    args = cli.parse_args()
    if bool(args.captures) != bool(args.write) or (args.probe and not args.captures):
        cli.error("Pass --captures with --write to measure a render, or no arguments to verify the record")
    if args.captures:
        keys = ledgers()
        report = summarize(harvest(*args.captures, keys, args.probe), keys)
        with args.write.open("x", encoding="utf8", newline="\n") as out:
            out.write(json.dumps(report, allow_nan=False, separators=(",", ":"))+"\n")
    else:
        report = check()
    print("PASS", len(report["measurements"]), "frames", report["peaks"])
