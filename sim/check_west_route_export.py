"""Check the stored PT1 West route and its survey against a fresh build, on any platform.

``python -m sim.shipping_west_route --check`` requires both stored documents to equal a fresh build exactly.
The route's poses come from ``math.sin`` and ``math.cos``, and their last bit differs between the Windows C
runtime that wrote ``sim/shipping_west_route.json`` and glibc. The first GitHub run of the evidence job on
Ubuntu (pull request 55, head e21ee9c, run 46704224279, 2026-12-01) stopped there with "Stale export", while
the same command passes on the Windows workstation.

The module and both stored documents stay unchanged: their digests are bound by the West apron study and its
native QNX evidence. This check runs the module's own ``main`` with ``--check`` (and ``--negative`` when
given), so the build, the audit and the negative cases are exactly the module's. Only its final comparison of
each stored document with the fresh one is replaced. It passes when they have the same keys in the same order,
the same list lengths, the same strings, booleans, integers and value types, and every float within
``TOLERANCE`` (metres or radians) of the stored value. One field is compared differently: the survey's
``route_sha256_lf`` is the digest of the route encoding its build produced, so the stored survey must name the
digest of the stored route file, which the route comparison above holds to the fresh build. The largest float
difference of each document is printed.
"""
import argparse
import hashlib
import math
import sys

from sim import shipping_west_route as west
from sim.square_rail import ROOT, require

TOLERANCE = 1e-9
ROUTE_DIGEST = "route_sha256_lf"


def compare(stored, fresh, where="$"):
    """Return the largest float difference between two JSON values; raise ValueError on any other difference."""
    if type(stored) is not type(fresh):
        raise ValueError(f"{where}: stored {stored!r} and fresh {fresh!r} differ in type")
    if isinstance(stored, float):
        require(math.isfinite(stored) and math.isfinite(fresh) and abs(stored - fresh) <= TOLERANCE,
                f"{where}: stored {stored!r} and fresh {fresh!r} differ by more than {TOLERANCE:g}")
        return abs(stored - fresh)
    if isinstance(stored, dict):
        require(list(stored) == list(fresh), f"{where}: the keys differ")
        return max((compare(stored[key], fresh[key], f"{where}.{key}") for key in stored), default=0.)
    if isinstance(stored, list):
        require(len(stored) == len(fresh), f"{where}: {len(stored)} stored items, {len(fresh)} in the fresh build")
        return max((compare(a, b, f"{where}[{i}]") for i, (a, b) in enumerate(zip(stored, fresh))), default=0.)
    require(stored == fresh, f"{where}: stored {stored!r} and fresh {fresh!r} differ")
    return 0.


def compare_document(path, stored, fresh):
    if path == west.AUDIT:
        require(isinstance(stored, dict) and isinstance(fresh, dict) and list(stored) == list(fresh)
                and ROUTE_DIGEST in stored, "The survey's keys differ")
        route_lf = west.ROUTE.read_bytes().replace(b"\r\n", b"\n")
        require(stored[ROUTE_DIGEST] == hashlib.sha256(route_lf).hexdigest(),
                "The stored survey does not name the digest of the stored route file")
        stored = {key: value for key, value in stored.items() if key != ROUTE_DIGEST}
        fresh = {key: value for key, value in fresh.items() if key != ROUTE_DIGEST}
    return compare(stored, fresh)


class WithinTolerance:
    """Stands for a stored document in the module's ``read(path) == document`` and compares it as above."""
    __hash__ = None

    def __init__(self, path, stored, results):
        self.path, self.stored, self.results = path, stored, results

    def __eq__(self, fresh):
        self.results[self.path] = compare_document(self.path, self.stored, fresh)
        return True


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--negative", action="store_true", help="also run the module's negative cases")
    args = cli.parse_args(argv)
    original, results = west.read, {}

    def read(path):
        document = original(path)
        return WithinTolerance(path, document, results) if path in (west.ROUTE, west.AUDIT) else document

    saved_argv = sys.argv
    west.read = read
    try:
        sys.argv = ["sim.shipping_west_route", "--check", *(["--negative"] if args.negative else [])]
        west.main()
    finally:
        west.read, sys.argv = original, saved_argv
    require(set(results) == {west.ROUTE, west.AUDIT}, "The module's --check did not compare both stored documents")
    for path, difference in results.items():
        print(f"{path.relative_to(ROOT).as_posix()}: equal to a fresh build within {TOLERANCE:g} "
              f"(largest float difference {difference:.3g})")


if __name__ == "__main__":
    main()
