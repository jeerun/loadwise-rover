"""Replay the archived paired observations through the compiled host controller."""
import gzip
import json
import math
import subprocess

from gazebo_bridge.twin_mobile_world import RESULTS, plan, sha
from runtime.shipping_pick import require
from runtime.twin_mobile_pick import identity, paths, registration


def replay(folder, binary, host, expected_mode):
    trial = json.loads((folder / "trial.json").read_bytes())
    name = "native.json" if expected_mode == "QNX" else "controller.json"
    proof = json.loads((folder / name).read_bytes())
    raw = (folder / "wire.json.gz").read_bytes()
    require(trial["files"]["wire.json.gz"] == sha(raw) and trial["files"][name] == sha((folder / name).read_bytes()),
            "Journal or controller receipt differs from its trial")
    run, world = trial["run_id"], sha((folder / "world.sdf").read_bytes())
    require(world == proof["world_sha256"] == trial["world_sha256"] and world in host["world_hashes"]
            and proof["run_id"] == run and proof["mode"] == trial["mode"] == expected_mode
            and proof["wrong_world_exit"] == 6 and proof["invalid_pair_exit"] == 3 and proof["status"] == "complete",
            "Wrong workcell or incomplete command authority")
    for key in ("source_sha256_lf", "world_hashes", "header_sha256", "plan_sha256"):
        require(proof["build"][key] == host[key], "Host and recorded controller registrations differ")
    if expected_mode == "QNX":
        require(proof["guest_elf_sha256"] == proof["build"]["elf_sha256"] and proof["pid"] > 1
                and proof["guest_identity"]["system"] == "QNX", "Missing native workcell identity")
    journal = json.loads(gzip.decompress(raw))
    p = plan()
    count = round(p["duration_s"]/p["control_s"])
    require(len(journal) == trial["samples"] == count, "Incomplete measured trip")
    inputs = "".join(row["request"]+"\n" for row in journal)
    tested = subprocess.run([binary, run, world], input=inputs, text=True, capture_output=True, timeout=25, check=True)
    lines = tested.stdout.splitlines()
    require(len(lines) == count+2 and lines[0] == f"LWTM1 READY {run} {world} 0"
            and lines[-1] == proof["end"] == f"LWTM1 END {run} {count}", "Incomplete host replay")
    for seq, (line, row) in enumerate(zip(lines[1:-1], journal), start=1):
        generated, recorded = line.split(), row["command"].split()
        require(row["seq"] == seq and len(generated) == len(recorded) == 14
                and generated[:4] == recorded[:4] == ["LWTM1", "C", run, str(seq)], "Crossed paired command")
        for phase in (4, 9):
            require(generated[phase] == recorded[phase], f"Different decision in {run} sample {seq}")
            for col in range(phase+1, phase+5):
                require(math.isclose(float(generated[col]), float(recorded[col]), rel_tol=0., abs_tol=1e-10),
                        f"Different paired target or effort in {run} sample {seq}")
    print(f"{expected_mode} {run}: {count} paired drive and mast replies reproduced")
    return binary, run, world, journal[0]["request"]


def negatives(binary, run, world, first):
    args = [binary, run, world]
    forged = subprocess.run([binary, run, "0"*64], input=b"", capture_output=True, timeout=5)
    require(forged.returncode == 6 and not forged.stdout, "Unregistered world accepted")
    fields = first.split()
    malformed = []
    for index, value in ((1,"wrong-run"), (2,"0"*64), (3,"2"), (4,"0"),
                         (7,"nan"), (28,"2")):
        frame = fields.copy()
        frame[index] = value
        malformed.append((" ".join(frame)+"\n").encode())
    malformed.extend([(first+" extra\n").encode(), (first+" "*1536+"\n").encode(), first.encode(),
                      (first+"\x00extra\n").encode()])
    for data in malformed:
        result = subprocess.run(args, input=data, capture_output=True, timeout=5)
        require(result.returncode == 3 and result.stdout.decode("ascii").splitlines() ==
                [f"LWTM1 READY {run} {world} 0"], "Malformed frame produced an actuator command")
    print(f"Rejected an unregistered world and {len(malformed)} malformed paired observations")


def verify():
    folder, binary = paths(False)
    host = json.loads((folder / "build.json").read_bytes())
    header, models = registration()
    require(host["target"] == "host" and host["elf_sha256"] == sha(binary.read_bytes())
            and all(host[k] == v for k, v in identity(header, models).items()), "Rebuild the host controller")
    first = replay(RESULTS / "native", binary, host, "QNX")
    replay(RESULTS / "native-offset", binary, host, "QNX")
    replay(RESULTS / "host-2ms", binary, host, "HOST")
    negatives(*first)


if __name__ == "__main__":
    verify()
