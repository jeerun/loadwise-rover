"""Build the Uno target and retain a compiler receipt. Requires the official AVR core."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

import witness as w


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", default="arduino-cli")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    def run(*arguments):
        process = subprocess.run([args.cli, *arguments], cwd=w.ROOT, capture_output=True, text=True)
        if process.returncode:
            raise RuntimeError(process.stderr or process.stdout)
        return process.stdout.strip()

    folder = "hardware/witness-deck/WitnessDeck"
    source = w.ROOT / folder / "WitnessDeck.ino"
    output = "build/witness-uno-output"
    command = ["compile", "--fqbn", "arduino:avr:uno", "--build-path", "build/witness-uno-build",
               "--output-dir", output, folder]
    version = run("version")
    platforms = json.loads(run("core", "list", "--format", "json"))["platforms"]
    avr = next(item for item in platforms if item["id"] == "arduino:avr")
    if avr["installed_version"] != "1.8.8":
        raise RuntimeError("Install the documented arduino:avr@1.8.8 before building")
    raw = run(*command)
    flash = re.search(r"Sketch uses (\d+) bytes .*?Maximum is (\d+) bytes", raw)
    ram = re.search(r"Global variables use (\d+) bytes .*?Maximum is (\d+) bytes", raw)
    if not flash or not ram:
        raise ValueError("Unrecognized Arduino CLI memory report")
    binary = w.ROOT/output/"WitnessDeck.ino.hex"
    discovered = json.loads(run("board","list","--discovery-timeout","2s","--format","json"))
    receipt = dict(schema="loadwise-witness-build/1", cli_version=version,
                   platform="arduino:avr@"+avr["installed_version"], fqbn="arduino:avr:uno",
                   command=["arduino-cli", *command], build_stdout=raw.splitlines(),
                   source=source.relative_to(w.ROOT).as_posix(),
                   source_lf_sha256=hashlib.sha256(source.read_text(encoding="utf-8").encode()).hexdigest(),
                   image_format="Intel HEX", image_sha256=w.digest(binary), image_bytes=binary.stat().st_size,
                   flash_bytes=int(flash[1]), flash_available_bytes=int(flash[2]),
                   static_ram_bytes=int(ram[1]), sram_available_bytes=int(ram[2]),
                   detected_ports=len(discovered["detected_ports"]), uploaded=False)
    w.save(args.out,receipt)
    print(raw)


if __name__ == "__main__":
    main()
