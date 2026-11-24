"""Verify the record of the guest image that starts the scout status service at boot.

Everything in audit.json is derived here from the text the freshly booted guest printed. `--check`
needs only Python.
"""
import argparse
import datetime
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runtime.check_scout_interference import sections, session

STUDY = ROOT / "results/scout-boot"
MONTHS = {name: number for number, name in enumerate(("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1)}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def need(condition, message):
    if not condition:
        raise ValueError(message)


def moment(month, day, clock, year):
    hours, minutes, seconds = clock.split(":")
    whole = int(float(seconds))
    return datetime.datetime(int(year), MONTHS[month], int(day), int(hours), int(minutes), whole) + datetime.timedelta(seconds=float(seconds) - whole)


def output(part, name):
    """The lines a command printed, without the command line and the exit line."""
    return [line for line in part[name] if not line.startswith(("$ ", "[exit "))]


def boot(folder):
    record = json.loads((folder / "boot.json").read_bytes())
    need(record["artifact_sha256"] == {"guest.txt.gz": sha(folder / "guest.txt.gz")}, "The raw record changed")
    need(record["installed_equal_to_build"] and record["installed_sha256"] == record["prepared"]["binaries_sha256"],
         "The executables read back from the guest differ from the build")
    part = sections(gzip.decompress((folder / "guest.txt.gz").read_bytes()).decode("utf-8"))
    _, expected = session()
    replies = [line for line in part["replay"] if line.startswith("LWSCMD1 ")]
    need(replies == expected and record["replies"] == len(expected) and record["replies_equal_to_recorded"], "A reply differs from the recording")
    booted = re.search(r"BootTime:(\w{3}) (\d+) ([\d:]+) UTC (\d{4})", " ".join(output(part, "identity")))
    need(booted, "No boot time in the record")
    year = booted.group(4)
    booted = moment(booted.group(1), booted.group(2), booted.group(3), year)
    served = next(line for line in output(part, "log") if "serves /dev/loadwise/scout" in line).split()
    served_at = moment(served[0], served[1], served[2], year)
    first = datetime.datetime.strptime(output(part, "clock")[0], "%Y-%m-%d %H:%M:%S UTC")
    need(booted < served_at < first, "The status server did not start between boot and the first session")
    started = output(part, "started by the image")
    need(any(line.endswith("/system/etc/startup/post_startup.sh") for line in started), "startup.sh does not run the post-startup script")
    launch = next(line.split(":", 1)[1] for line in started if "scout_statusd" in line)
    users = {tuple(line.split()[1:4]) for line in part["users of the three processes"]}
    status_user, governor_user = str(record["users"]["status_server"]), str(record["users"]["governor"])
    need(users == {("scout_statusd", status_user, status_user), ("scout_balance", governor_user, governor_user)}
         and len(part["users of the three processes"]) == 3, "The three processes do not run as their own users")
    log = part["governor log"]
    need(any(f"continues as user {governor_user} with every ability locked" in line for line in log)
         and any(f"continues as user {governor_user} with one ability, the high-resolution timer" in line for line in log),
         "The governor or the intake did not report giving up root")
    need(output(part, "status before any governor")[1].strip() == "state          no governor has published on this target",
         "The device did not report an idle service before the first governor")
    clients = dict(item.split("=") for item in part["clients"][0].split(" ")[2:])
    need(int(clients["torn"]) == 0 and int(clients["reads"]) > 0, "A client read a torn status copy")
    stranger = next(line for line in part["a stranger connects to the governor"] if line.startswith("LWPOKE1 "))
    need("connect=accepted message=refused errno=22" in stranger and any("refused a 4 byte message" in line for line in log),
         "The governor did not refuse the stranger's message")
    other = part["the status server asks for another path"]
    need("other" in [line.strip() for line in other], "Expected the root-started server to attach the other path without a policy")
    return dict(captured_utc=record["captured_utc"], hostname=record["hostname"], security_policy=record["security_policy"],
                image_options=record["image_options"], snippets_lf_sha256=record["prepared"]["snippets_lf_sha256"],
                installed_sha256=record["installed_sha256"], boot_utc=booted.strftime("%Y-%m-%dT%H:%M:%SZ"),
                status_server_started_after_boot_s=round((served_at - booted).total_seconds(), 3),
                first_session_after_boot_s=round((first - booted).total_seconds(), 3), launch_line=launch.strip(),
                users=record["users"], replies=len(replies), replies_equal_to_recorded=True,
                status_reads_during_replay=int(clients["reads"]), torn_status_copies=0,
                without_a_policy=dict(stranger_connect="accepted", stranger_message="refused by the governor with EINVAL",
                                      status_server_other_path="attached, because it starts as root"),
                record=dict(path=f"results/scout-boot/{folder.name}/guest.txt.gz", sha256=sha(folder / "guest.txt.gz")))


def attempt(folder):
    record = json.loads((folder / "attempt.json").read_bytes())
    need(record["console_sha256"] == sha(folder / "console.png"), "The console picture changed")
    return dict(observed_utc=record["observed_utc"], image=record["image"], outcome=record["outcome"], interpretation=record["interpretation"],
                console=dict(path=f"results/scout-boot/{folder.name}/console.png", sha256=record["console_sha256"]))


def audit():
    return dict(schema="loadwise-scout-boot-audit/1", image=boot(STUDY / "no-policy"), policy_generation=attempt(STUDY / "policy-generation"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    result = audit()
    path = STUDY / "audit.json"
    if args.write:
        path.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    elif args.check and json.loads(path.read_bytes()) != json.loads(json.dumps(result)):
        sys.exit("The stored audit differs from the raw record: python runtime/check_scout_boot.py --write")
    image = result["image"]
    print(f"{image['hostname']}: status server {image['status_server_started_after_boot_s']} s after boot, first session at "
          f"{image['first_session_after_boot_s']} s, {image['replies']} replies equal to the recording, policy {image['security_policy']}")
    print("policy generation:", result["policy_generation"]["outcome"])


if __name__ == "__main__":
    main()
