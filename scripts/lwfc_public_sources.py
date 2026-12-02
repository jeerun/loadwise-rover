"""Verify the public LWFC evidence edition, with optional independent checks against the original release."""
import argparse
import json
from html import escape
from pathlib import Path
import re

from scripts import lwfc_evidence as evidence

ROOT, REVISION = evidence.ROOT, evidence.REVISION
PLAN, DESIGN, EDITOR = evidence.PLAN, evidence.DESIGN, evidence.EDITOR
PUBLIC = "results/lwfc/public/"
ALIASES = {PLAN: PUBLIC + "plan.json", DESIGN: "runtime/lwfc/DESIGN.public.md"}
sha = evidence.sha


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def replace_once(text, pattern, replacement):
    updated, count = re.subn(pattern, replacement, text)
    if count != 1:
        raise ValueError(f"Expected exactly one match for {pattern}, found {count}")
    return updated


def design_note(digest):
    url = f"https://github.com/jeerun/loadwise-rover/blob/{REVISION}/{DESIGN}"
    return ("\n> Public reading copy. The product name in the registration attribution is omitted. "
            f"[Original design notes]({url}), SHA-256 \x60{digest}\x60.\n").encode()


def project(path, original):
    """Defined transformations of exact original files. No substitution applies to a measured or command field."""
    digest = sha(original)
    actor, pattern = "the AI integration assistant", r"the integration orchestrator \([A-Za-z]+\)"
    if path == PLAN:
        plan = json.loads(original)
        plan["status"] = replace_once(plan["status"], r"the integration orchestrator \([A-Za-z]+, (acting on [^()]+)\)",
                                      actor + r", \1")
        matrix = plan["fault_matrix_revision"]
        matrix["accepted_by"] = replace_once(matrix["accepted_by"], pattern, actor)
        plan["publication"] = {
            "scope": "Public reading copy. The assistant's product name is omitted from status and fault_matrix_revision.accepted_by.",
            "registered_original": f"https://github.com/jeerun/loadwise-rover/blob/{REVISION}/{PLAN}",
            "registered_original_sha256": digest,
        }
        return encoded(plan)
    if path == DESIGN:
        return replace_once(original.decode(), pattern, actor).encode() + design_note(digest)
    if path == EDITOR:
        text = replace_once(original.decode(), r'(?m)^GUARD = re\.compile\(r"[A-Za-z|]+"\)$',
                            "from scripts.lwfc_evidence import CaptureGuard, historical_editor\nGUARD = CaptureGuard()")
        return replace_once(text, r"(?m)^        verify\(a\)$",
                            '        if a.film:\n            verify(a)\n        else:\n'
                            '            historical_editor(ROOT, ["--ffmpeg", str(a.ffmpeg.resolve())] if a.ffmpeg else [],\n'
                            '                              os.environ.get("LWFC_ORIGINAL_ZIP"))').encode()
    if re.fullmatch(r"results/lwfc/film/screen/T[0-9]{2}-[a-z0-9-]+\.json", path):
        record = json.loads(original)
        record["guard"] = {
            ("pattern_sha256_utf8" if key == "pattern" else key): (sha(value.encode()) if key == "pattern" else value)
            for key, value in record["guard"].items()
        }
        record["publication"] = {"scope": "Public take receipt. Only the recorded filter vocabulary is represented by its SHA-256.",
                                 "captured_sha256": digest, "source_revision": REVISION}
        return (json.dumps(record, ensure_ascii=False, indent=1) + "\n").encode()
    raise ValueError(f"Unexpected public projection path: {path}")


def public_document(path, index):
    """Existing published URLs keep their byte-stable documents. The film cites the canonical design notes by line."""
    raw = (ROOT / path).read_bytes()
    evidence.require_public(index, path, raw)
    if path == DESIGN:
        note = design_note(index["files"][path]["original_sha256"])
        if not raw.endswith(note):
            raise ValueError("Missing original design citation")
        header, rest = raw[:-len(note)].split(b"\n", 1)
        raw = header + b"\n" + note + rest
    return ALIASES[path], raw


def public_replay_page(raw):
    from operator_ui.export_factory_control import static_lists
    index = evidence.evidence_index(ROOT)
    evidence.filmed_page(raw, index)  # The old page's full digest binds every run measurement.
    match = re.search(rb'<script id="runData" type="application/json">(.*?)</script>', raw, re.S)
    payload = json.loads(match[1])
    old_list = static_lists(payload)[1].encode("utf-8")
    claims = payload["run"]["registered_build"]["claims"]
    old_note = claims["note"]
    linked = {}
    for row in payload["sources"]:
        path = row["path"]
        if path in ALIASES:
            name, data = public_document(path, index)
            if (ROOT / name).read_bytes() != data or row["sha256_lf"] != index["files"][path]["public_sha256"]:
                raise ValueError(f"Public reading copy or source digest has drifted: {path}")
            row.update(path=name, sha256_lf=sha(data), what=row["what"] + " (public reading copy)")
            linked[name] = data
    if len(linked) != len(ALIASES):
        raise ValueError("Missing public source link")
    claims["note"] = replace_once(old_note, r"plan\.json: as registered",
                                  "plan.json: public reading copy of the registered plan")
    new_list = static_lists(payload)[1].encode("utf-8")
    data = json.dumps(payload, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c").encode()
    public = raw[:match.start(1)] + data + raw[match.end(1):]
    for before, after in ((old_list, new_list), (escape(old_note).encode(), escape(claims["note"]).encode())):
        if public.count(before) != 1:
            raise ValueError("Ambiguous source list or provenance note in the LWFC replay")
        public = public.replace(before, after)
    return public


def check_edition(root, index, originals=False, archive=None):
    for path in index["files"]:
        data = (root / path).read_bytes()
        evidence.require_public(index, path, data)
        if originals and project(path, evidence.original_bytes(root, path, archive)) != evidence.canonical(path, data):
            raise ValueError(f"The public document is not the specified projection of its original: {path}")
    receipt = evidence.film_receipt(root)
    if receipt["source_sha256_lf"] != index["files"][EDITOR]["original_sha256"]:
        raise ValueError("The original editor digest differs from the film receipt")
    for row in receipt["takes"].values():
        if row["receipt_sha256"] != index["files"][row["receipt"]]["original_sha256"]:
            raise ValueError(f"Original take digest differs from the film receipt: {row['receipt']}")
    for path, key in (("film", "sha256"), ("captions", "captions_sha256")):
        if sha((root / "submission" / receipt[path]).read_bytes()) != receipt[key]:
            raise ValueError(f"The recorded {path} differs from the film receipt")
    current = (root / evidence.PAGE).read_bytes()
    if sha(current) == evidence.PAGE_SHA256:
        raise ValueError("The offline replay still links original source-document digests; re-export it")
    evidence.filmed_page(current, index)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true", help="verify the public files, media and source documents")
    cli.add_argument("--originals", action="store_true", help="also verify all projections and run the frozen editor's check")
    cli.add_argument("--original-zip", type=Path, help="use the archived original source tree instead of Git objects")
    args = cli.parse_args()
    if args.original_zip and not args.originals:
        cli.error("--original-zip requires --originals")
    index = evidence.evidence_index(ROOT)
    check_edition(ROOT, index, args.originals, args.original_zip)
    for name in ALIASES:
        path, raw = public_document(name, index)
        if args.check:
            if (ROOT / path).read_bytes() != raw:
                raise SystemExit(f"Stale public reading copy: {path}")
        else:
            (ROOT / path).write_bytes(raw)
    print("Verified 17 public source representations, the footage, captions, and recorded shift page.", flush=True)
    if args.originals:
        evidence.historical_editor(ROOT, [], args.original_zip, independent=True)
        print(f"All public files independently derived from {REVISION}; original editor verified the film.")
    else:
        print("Original source-byte verification requires --originals with the pinned Git revision or --original-zip.")


if __name__ == "__main__":
    main()
