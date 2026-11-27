"""Cut the two matched QNX/Gazebo shutters and their measured pallet traces into a silent opener."""
import argparse
import bisect
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from operator_ui.export_twin_mobile_pick import ARCHIVE, OPTICS, ROOT, build_case, digest, read_json, require
from scripts.check_review_master import probe_media, tools_for


FILM = ROOT / "submission/Paired-Pickup.mp4"
RECEIPT = OPTICS / "film.json"
SIZE = (1280, 720)
FPS = 24
# Editorial clock. Every photograph is the same frozen simulation instant.
SHOTS = (("question", 3), ("aligned", 4), ("offset", 5), ("trace", 8))
END = FPS * sum(duration for _, duration in SHOTS)
BG, RULE = "#101b1e", "#445857"
INK, MUTE, AMBER, GREEN = "#f6f4e9", "#b7cac6", "#ffba71", "#93e3c7"


def source():
    report, plan = read_json(ARCHIVE / "report.json"), read_json(ARCHIVE / "plan.json")
    require(digest(ARCHIVE / "plan.json") == report["plan_sha256"] and
            digest(ARCHIVE / "acceptance.json") == report["acceptance_sha256"], "Stale trial registration")
    cases = {}
    for name, condition in (("native", "aligned"), ("native-offset", "offset-b")):
        cases[name] = build_case(name, condition, report["cases"][name])
    baseline, offset = cases.values()
    before, after = (read_json(OPTICS / case / "camera.json") for case in cases)
    shutter = after["seq"] - 1
    require(before["lens"] == after["lens"] and before["time_s"] == after["time_s"] == 7.2 and
            baseline["shutter"] == offset["shutter"] == shutter and baseline["elf"] == offset["elf"] and
            before["phases"] == {"a": "CARRY", "b": "CARRY"} and
            after["phases"] == {"a": "CARRY", "b": "OFFSET_HOLD"}, "Incompatible matched shutters")
    lanes = offset["lanes"]
    require(lanes["a"]["terminal_phase"] == "PARKED" and
            lanes["b"]["decision_counts"] == {"OFFSET_HOLD": len(offset["rows"])} and
            lanes["b"]["pallet_travel_m"] == 0 and lanes["a"]["pallet_travel_m"] > 0.8,
            "Recorded result no longer supports the edit")
    case_records = {}
    for name, case in cases.items():
        case_records[name] = dict(run_id=case["run_id"], camera_sha256=case["camera_sha256"],
                                  shutter_photo_sha256=read_json(OPTICS / name / "camera.json")["view"]["sha256"],
                                  trace_sha256=case["trace"], wire_sha256=case["wire"])
    story = dict(schema="loadwise-paired-pickup-film/1", film=FILM.relative_to(ROOT).as_posix(),
                 frame_rate=FPS, size=list(SIZE), frames=END, duration_s=END / FPS,
                 shots=[dict(shot=shot, frames=seconds * FPS) for shot, seconds in SHOTS],
                 shutter_s=after["time_s"], shutter_seq=after["seq"], cases=case_records,
                 qnx_elf_sha256=offset["elf"], report_sha256=digest(ARCHIVE / "report.json"),
                 offset_mm=round(1000 * plan["second_pallet_offset_m"]),
                 parked_s=lanes["a"]["phase_start_s"]["PARKED"], truck_b_holds=len(offset["rows"]),
                 palletized_load_kg=plan["palletized_mass_kg"],
                 scope="Two registered Isaac stills at a common shutter. Moving chart reads displaced-trial Gazebo samples. QNX 8.0 x86_64 virtual guest.")
    return story, offset["rows"]


class Editor:
    def __init__(self, story, rows, font_dir):
        from PIL import Image, ImageDraw, ImageFont
        self.image, self.draw, self.font_api = Image, ImageDraw, ImageFont
        self.story, self.rows = story, rows
        self.times = [row["t"] for row in rows]
        source_dir = Path(font_dir) if font_dir else (
            Path(os.environ.get("SystemRoot", "C:/Windows")) / "Fonts" if os.name == "nt"
            else Path("/usr/share/fonts/truetype/dejavu"))
        self.fonts = {}
        for role, names in {"label": ("consolab.ttf", "DejaVuSansMono-Bold.ttf"),
                            "body": ("segoeui.ttf", "DejaVuSans.ttf"),
                            "title": ("segoeuib.ttf", "DejaVuSans-Bold.ttf")}.items():
            face = next((source_dir / name for name in names if (source_dir / name).is_file()), None)
            if face is None:
                raise ValueError(f"Missing {role} typeface in {source_dir}; use --font-dir")
            self.fonts[role] = {size: ImageFont.truetype(str(face), size) for size in (20, 23, 26, 30, 46, 53)}
        self.photos, self.cameras = {}, {}
        for case in story["cases"]:
            camera = read_json(OPTICS / case / "camera.json")
            self.cameras[case] = camera
            with Image.open(OPTICS / case / camera["view"]["file"]) as photo:
                self.photos[case] = photo.convert("RGB").resize(SIZE, Image.Resampling.LANCZOS)
        self.static = {shot: self.photo(shot) for shot, _ in SHOTS[:-1]}
        self.chart = self.chart_layout()

    def label(self, draw, xy, text, size=23, role="body", fill=INK, anchor="la"):
        draw.text(xy, text, font=self.fonts[role][size], fill=fill, anchor=anchor)

    def top(self, draw, right):
        draw.rounded_rectangle((32, 21, 69, 51), radius=4, fill=AMBER)
        for k in range(3):
            x = 39 + k * 7
            draw.line((x, 42, x + 6, 30), fill=BG, width=3)
        self.label(draw, (83, 18), "LoadWise Rover", 26, "title")
        self.label(draw, (1246, 27), right, 20, "label", MUTE, "ra")

    def tag(self, d, case, actor, text, accent):
        # The short leader terminates on the top of the truck's registered projection.
        bounds = self.cameras[case]["actors"][actor]["image_bounds_uv"]
        tip_x = round(sum(pt[0] for pt in bounds) * SIZE[0] / 2)
        tip_y = round(bounds[0][1] * SIZE[1]) - 75 + 65
        font = self.fonts["label"][23]
        width = round(d.textlength(text, font=font)) + 28
        y = tip_y - 50
        d.rounded_rectangle((tip_x - 10, y, tip_x - 10 + width, y + 34), radius=4, fill=BG)
        d.line((tip_x, y + 33, tip_x, tip_y), fill=accent, width=2)
        d.ellipse((tip_x - 3, tip_y - 3, tip_x + 3, tip_y + 3), fill=accent)
        self.label(d, (tip_x + 3, y + 1), text, 23, "label", accent)

    def photo(self, shot):
        case = "native" if shot == "aligned" else "native-offset"
        frame = self.image.new("RGB", SIZE, BG)
        frame.paste(self.photos[case].crop((0, 75, 1280, 605)), (0, 65))
        d = self.draw.Draw(frame)
        self.top(d, "Recorded simulation   /   Matched camera")
        if shot == "question":
            title, subtitle = "One pallet is out of line.", "Can the other forklift still make its delivery?"
        elif shot == "aligned":
            title, subtitle = "Start with both pallets aligned.", "The same QNX program commands both forklifts to carry."
            self.tag(d, case, "forklift_a", "A  Carry", GREEN)
            self.tag(d, case, "forklift_b", "B  Carry", GREEN)
        else:
            title, subtitle = f"Shift pallet B sideways by {self.story['offset_mm']} mm.", "A carries its load. QNX holds B with empty forks."
            self.tag(d, case, "forklift_a", "A  Carry", GREEN)
            self.tag(d, case, "forklift_b", "B  Hold", AMBER)
        d.line((32, 599, 1247, 599), fill=RULE)
        self.label(d, (32, 602), title, 46, "title")
        self.label(d, (34, 668), subtitle, 26, fill=MUTE)
        self.label(d, (1246, 672), f"{self.story['shutter_s']:.2f} s", 23, "label", INK, "ra")
        return frame

    def chart_layout(self):
        panel = self.image.new("RGB", SIZE, BG)
        d = self.draw.Draw(panel)
        self.top(d, "Displaced pallet   /   Recorded Gazebo motion")
        self.label(d, (40, 83), "Did A finish the delivery?", 53, "title")
        self.label(d, (42, 163), "Pallet travel toward the receiver", 30)
        for mm in (0, 400, 800):
            y = self.point(0, mm / 1000)[1]
            d.line((143, y, 1230, y), fill=RULE, width=1)
            self.label(d, (125, y), f"{mm} mm", 20, "label", MUTE, "rm")
        for sec in (0, 5, 10, 15):
            x = self.point(sec, 0)[0]
            self.label(d, (x, 492), f"{sec} s", 20, "label", MUTE, "ma")
        for x, lane, tint in ((44, "Truck A", GREEN), (274, "Truck B", AMBER)):
            d.line((x, 561, x + 39, 561), fill=tint, width=5)
            self.label(d, (x + 53, 543), lane, 26, "title")
        d.line((40, 595, 1240, 595), fill=RULE, width=1)
        return panel

    @staticmethod
    def point(t, displacement):
        return (round(145 + t * 72), round(465 - displacement * 275))

    def motion(self, local):
        frame = self.chart.copy()
        d = self.draw.Draw(frame)
        # The six-second chart reveal compresses recorded time. Hold the final readout.
        sim = min(local / 6, 1) * self.story["parked_s"]
        idx = max(0, bisect.bisect_right(self.times, sim + 1e-8) - 1)
        row = self.rows[idx]
        for lane, color in (("b", AMBER), ("a", GREEN)):
            start = self.rows[0][lane]["pallet_x_m"]
            points = [self.point(r["t"], start - r[lane]["pallet_x_m"]) for r in self.rows[:idx+1:5]]
            point = self.point(row["t"], start - row[lane]["pallet_x_m"])
            d.line(points + [point], fill=color, width=5)
            x, y = point
            d.ellipse((x-6, y-6, x+6, y+6), fill=color)
        self.label(d, (1237, 547), f"{row['t']:.2f} s  /  simulation", 23, "label", MUTE, "ra")
        if local >= 6:
            title = f"A parked at {self.story['parked_s']:.2f} s."
            subtitle = "B stayed on hold. Its pallet remained in place."
        else:
            title = "B stays on hold."
            subtitle = "Follow the measured position of each pallet."
        self.label(d, (40, 600), title, 46, "title")
        self.label(d, (42, 668), subtitle, 26, fill=MUTE)
        return frame

    def frame(self, i):
        for shot, seconds in SHOTS:
            if i < seconds * FPS:
                return self.motion(i / FPS) if shot == "trace" else self.static[shot]
            i -= seconds * FPS
        raise IndexError(i)


def encode(editor, ffmpeg, path):
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{SIZE[0]}x{SIZE[1]}", "-r", str(FPS), "-i", "pipe:0", "-an", "-c:v", "libx264",
           "-preset", "medium", "-crf", "20", "-threads", "2", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
        for i in range(END):
            encoder.stdin.write(editor.frame(i).tobytes())
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("FFmpeg could not encode the opening film")


def check_film(story, probe, ffmpeg, path):
    media = probe_media(probe, path)
    require(len(media["streams"]) == 1, "Expected one silent video stream")
    stream = media["streams"][0]
    require(stream["codec_name"] == "h264" and stream["pix_fmt"] == "yuv420p" and
            [stream["width"], stream["height"]] == list(SIZE) and int(stream["nb_frames"]) == END and
            stream["r_frame_rate"] == f"{FPS}/1" and math.isclose(float(media["format"]["duration"]), END / FPS),
            "Film format or editorial timing changed")
    subprocess.run([ffmpeg, "-v", "error", "-xerror", "-i", str(path), "-f", "null", "-"], check=True)
    return {**story, "film_sha256": digest(path), "film_bytes": path.stat().st_size,
            "edit_sha256_lf": hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    cli.add_argument("--font-dir", type=Path)
    cli.add_argument("--ffmpeg", type=Path)
    args = cli.parse_args()
    ffmpeg, probe = tools_for(args.ffmpeg)
    story, rows = source()
    if args.check:
        found = check_film(story, probe, ffmpeg, FILM)
        require(read_json(RECEIPT) == found, "Rebuild the opening film or restore its source evidence")
    else:
        editor = Editor(story, rows, args.font_dir)
        with TemporaryDirectory(dir=FILM.parent, prefix=".paired-film-") as folder:
            temp = Path(folder) / FILM.name
            encode(editor, ffmpeg, temp)
            found = check_film(story, probe, ffmpeg, temp)
            temp.replace(FILM)
        RECEIPT.write_text(json.dumps(found, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"PASS {FILM.name} {END} decoded frames, {found['film_bytes']:,} bytes, {found['film_sha256']}")


if __name__ == "__main__":
    main()
