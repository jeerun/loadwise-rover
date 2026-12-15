"""Exercise the size and branch-link guard on small throwaway repositories, including a partial clone."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

if __package__:
    from . import check_repo_hygiene as hygiene
else:
    import check_repo_hygiene as hygiene

IDENTITY = dict(GIT_AUTHOR_NAME="hygiene test", GIT_AUTHOR_EMAIL="hygiene-test@localhost",
                GIT_COMMITTER_NAME="hygiene test", GIT_COMMITTER_EMAIL="hygiene-test@localhost")
LIMITS = dict(tracked_limit=100, changed_limit=50)


def run(repo, *args):
    return subprocess.run(["git", "-c", "init.defaultBranch=main", "-c", "core.autocrlf=false", *args], cwd=repo,
                          check=True, capture_output=True, env=dict(os.environ, **IDENTITY)).stdout.decode().strip()


def commit(repo, files, message):
    for name, data in files.items():
        path = Path(repo, name)
        if data is None:
            run(repo, "rm", "-q", name)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        run(repo, "add", name)
    run(repo, "commit", "-q", "-m", message)
    return run(repo, "rev-parse", "HEAD")


class Hygiene(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name, "source")
        self.repo.mkdir()
        run(self.repo, "init", "-q")
        self.base = commit(self.repo, {"README.md": b"Clone main.\n", "data/big.bin": b"x" * 90,
                                       "docs/page.html": b"<a href='/r/tree/main'>main</a>\n"},
                           "base")

    def tearDown(self):
        self.tmp.cleanup()

    def blob(self, path):
        return run(self.repo, "rev-parse", "HEAD:" + path)

    def test_full_tree_limit_and_baseline(self):
        errors, warnings, summary = hygiene.check(self.repo, **LIMITS)
        self.assertEqual((errors, warnings, summary["files"], summary["largest_bytes"]), ([], [], 3, 90))
        commit(self.repo, {"data/huge.bin": b"y" * 101}, "grow")
        errors, _, _ = hygiene.check(self.repo, **LIMITS)
        self.assertEqual([path for path, _ in errors], ["data/huge.bin"])
        baseline = {"data/huge.bin": dict(bytes=101, blob=self.blob("data/huge.bin"))}
        errors, warnings, summary = hygiene.check(self.repo, baseline=baseline, **LIMITS)
        self.assertEqual((errors, [path for path, _ in warnings], summary["baseline_exempt"]), ([], ["data/huge.bin"], 1))
        commit(self.repo, {"data/huge.bin": b"z" * 101}, "change the exempt file")
        errors, warnings, _ = hygiene.check(self.repo, baseline=baseline, **LIMITS)
        self.assertEqual(([path for path, _ in errors], warnings), (["data/huge.bin"], []))

    def test_changed_files_use_the_lower_limit(self):
        commit(self.repo, {"data/new.bin": b"n" * 51, "data/small.bin": b"s" * 10, "README.md": None}, "change")
        errors, _, summary = hygiene.check(self.repo, base=self.base, **LIMITS)
        self.assertEqual([path for path, _ in errors], ["data/new.bin"])
        self.assertEqual((summary["files"], summary["limit_bytes"]), (2, 50))
        # The unchanged 90-byte file is over the change limit but outside this scope.
        self.assertNotIn("data/big.bin", [path for path, _ in errors])
        baseline = {"data/new.bin": dict(bytes=51, blob=self.blob("data/new.bin"))}
        self.assertEqual(hygiene.check(self.repo, base=self.base, baseline=baseline, **LIMITS)[0], [])

    def test_edited_submission_must_have_a_matching_sweep_even_in_a_sparse_checkout(self):
        page = "submission/Shift-Review.html"
        def sweep(data, size=None):
            return json.dumps({"schema": "loadwise-web-sweep/1", "pages": {
                "Shift-Review.html": {"sha256": hashlib.sha256(data).hexdigest(),
                                      "bytes": len(data) if size is None else size}}}).encode()

        base = commit(self.repo, {page: b"old", hygiene.SWEEP: sweep(b"old")}, "swept")
        commit(self.repo, {page: b"new"}, "export same number of bytes")
        # Only the two Git objects matter, even if neither file is on disk.
        for name in (page, hygiene.SWEEP):
            (self.repo / name).unlink()
        errors, _, _ = hygiene.check(self.repo, base)
        self.assertEqual([p for p, _ in errors], [page])
        self.assertIn("check_web_sweep.mjs", errors[0][1])
        commit(self.repo, {hygiene.SWEEP: sweep(b"new", 5)}, "bad byte count")
        self.assertEqual([p for p, _ in hygiene.check(self.repo, base)[0]], [page])
        commit(self.repo, {hygiene.SWEEP: sweep(b"new")}, "record again")
        self.assertEqual(hygiene.check(self.repo, base)[0], [])

    def test_new_submission_page_without_a_sweep(self):
        commit(self.repo, {"submission/New.html": b"new"}, "new page")
        for content in (None, b"{", b"[]"):
            if content is not None:
                commit(self.repo, {hygiene.SWEEP: content}, "malformed sweep")
            self.assertEqual([p for p, _ in hygiene.check(self.repo, self.base)[0]], [hygiene.SWEEP])

    def test_feature_branch_links(self):
        links = [b"git clone --branch feat/demo https://example.invalid/r.git", b"[x](https://example.invalid/r/tree/study/a)",
                 b"<a href=\"https://example.invalid/r/blob/fix/b/README.md\">", b"raw/refs/heads/feat/c/page.html",
                 b"--branch=study/d",
                 # Any other branch family is caught as well: integration, release and task branches.
                 b"[pilots](https://example.invalid/r/tree/lwfc/hardened/results/lwfc)",
                 b"git clone --branch release/rc1 https://example.invalid/r.git",
                 b"<a href='https://example.invalid/r/blob/web-land/hardened/docs/STATUS.md'>",
                 b"https://example.invalid/r/raw/refs/heads/release/rc1/submission/index.html",
                 b"https://example.invalid/r/commits/ci/land-main", b"[x](https://example.invalid/r/tree/mainline)",
                 b"https://example.invalid/r/tree/rc1"]
        allowed = [b"git clone --branch main https://example.invalid/r.git", b"https://example.invalid/r/tree/main/docs",
                   b"git switch -c feat/my-task", b"results/leveling-study/plan.json", b"native-check-fix/build.json",
                   b"https://example.invalid/r/blob/0c75caf/README.md",
                   b"[main](https://example.invalid/r/tree/main#readme) and [main.](https://example.invalid/r/tree/main).",
                   b"https://example.invalid/r/raw/refs/heads/main/submission/Drive-3D.html",
                   b"https://example.invalid/r/tree/0c75caf37252a43aa8eb1e79612915a678dbc9d3/results",
                   b"https://example.invalid/isaac/tree/v6.2.0/skills and https://example.invalid/dart/blob/v6.19.5/World.cpp",
                   b"https://example.invalid/three.js/blob/r160/LICENSE https://example.invalid/gz-sim/blob/gz-sim8/Contact.cc",
                   b"git clone --branch <branch> https://example.invalid/r.git and --branch $REF and --branch \"$REF\""]
        commit(self.repo, {"docs/links.md": b"\n".join(links + allowed) + b"\n", "notes.txt": links[0]}, "links")
        roomy = dict(tracked_limit=10_000, changed_limit=5_000)
        errors, _, summary = hygiene.check(self.repo, **roomy)
        self.assertEqual(sorted(path for path, _ in errors), sorted(f"docs/links.md:{n}" for n in range(1, len(links) + 1)))
        self.assertTrue(any("(--branch feat/demo)" in message for _, message in errors))
        self.assertTrue(any("(/tree/lwfc/hardened/results/lwfc)" in message for _, message in errors))
        self.assertTrue(any("(--branch release/rc1)" in message for _, message in errors))
        self.assertTrue(all("branch other than main" in message for _, message in errors))
        self.assertEqual(summary["pages"], 3)
        self.assertEqual(len(hygiene.check(self.repo, base=self.base, **roomy)[0]), len(links))

    def test_link_ref(self):
        self.assertEqual(hygiene.link_ref("main#readme"), "main")
        self.assertEqual(hygiene.link_ref("main."), "main")
        self.assertEqual(hygiene.link_ref("lwfc/hardened/x.md"), "lwfc")
        self.assertEqual(hygiene.link_ref("v6.2.0/skills"), "v6.2.0")

    def test_workstation_paths_in_receipts(self):
        bad = [b'{"url": "file:///C:/Users/someone/repo/submission/page.html"}',
               b'{"cwd": "C:\\\\Users\\\\someone\\\\repo"}', b'{"log": "/home/someone/repo/build.log"}',
               b'{"log": "/Users/someone/repo/build.log"}']
        good = b'{"preset": "submission/Fleet-Orders.html?camera=onboard-front#drive", "site": "https://example.invalid/home"}'
        files = {f"results/run/bad{i}.json": data + b"\n" for i, data in enumerate(bad)}
        files.update({"results/run/good.json": good + b"\n", "docs/setup.json": bad[0] + b"\n"})
        commit(self.repo, files, "receipts")
        roomy = dict(tracked_limit=10_000, changed_limit=5_000)
        errors, _, summary = hygiene.check(self.repo, **roomy)
        self.assertEqual(sorted(path for path, _ in errors), [f"results/run/bad{i}.json:1" for i in range(4)])
        self.assertTrue(all("workstation path" in message for _, message in errors))
        self.assertEqual(summary["receipts"], 5)
        self.assertEqual(len(hygiene.check(self.repo, base=self.base, **roomy)[0]), 4)
        # Large data files are not read as receipts.
        with mock.patch.object(hygiene, "RECEIPT_LIMIT", 10):
            self.assertEqual(hygiene.check(self.repo, **roomy)[0], [])

    def test_print_baseline_round_trip(self):
        commit(self.repo, {"data/huge.bin": b"y" * 101}, "grow")
        baseline_file = Path(self.tmp.name, "baseline.json")
        # Run the file directly so the check does not depend on how an interpreter resolves -m from its cwd.
        out = subprocess.run([sys.executable, str(Path(hygiene.__file__)), "--repo", str(self.repo),
                              "--print-baseline", "--changed-limit", "50"], cwd=self.tmp.name, capture_output=True,
                             check=True).stdout
        baseline_file.write_bytes(out)
        record = json.loads(out)
        self.assertEqual(sorted(record["files"]), ["data/big.bin", "data/huge.bin"])
        self.assertEqual(hygiene.main(["--repo", str(self.repo), "--baseline", str(baseline_file),
                                       "--tracked-limit", "100", "--changed-limit", "50"]), 0)
        self.assertEqual(hygiene.main(["--repo", str(self.repo), "--baseline", str(Path(self.tmp.name, "none.json")),
                                       "--tracked-limit", "100", "--changed-limit", "50"]), 1)

    def test_partial_clone_fetches_needed_blobs(self):
        commit(self.repo, {"docs/branch.md": b"[old](https://example.invalid/r/tree/feat/old)\n",
                           "data/huge.bin": b"y" * 101}, "second")
        run(self.repo, "config", "uploadpack.allowFilter", "true")
        run(self.repo, "config", "uploadpack.allowAnySHA1InWant", "true")
        clone = Path(self.tmp.name, "partial")
        run(self.tmp.name, "clone", "-q", "--no-local", "--filter=blob:none", "--no-checkout", "--depth=2",
            self.repo.as_uri(), str(clone))
        self.assertEqual((hygiene.promisor(clone), hygiene.promisor(self.repo)), ("origin", None))
        errors, _, summary = hygiene.check(clone, **LIMITS)
        self.assertEqual(sorted(path for path, _ in errors), ["data/huge.bin", "docs/branch.md:1"])
        version = tuple(int(part) for part in run(clone, "version").split()[2].split(".")[:2])
        if version >= (2, 45):  # GIT_NO_LAZY_FETCH identifies missing blobs; older Git fetches them lazily
            self.assertGreater(summary["prefetched"], 0)
        errors, _, summary = hygiene.check(clone, base="HEAD^1", **LIMITS)
        self.assertEqual(sorted(path for path, _ in errors), ["data/huge.bin", "docs/branch.md:1"])
        self.assertEqual(summary["prefetched"], 0)


if __name__ == "__main__":
    unittest.main()
