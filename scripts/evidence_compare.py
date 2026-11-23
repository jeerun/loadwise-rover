"""Compare a reconstructed JSON record, allowing roundoff in finite floating-point calculations."""
import math


def check_record(saved, rebuilt):
    """Keep structure, text (including hashes), integers and booleans exact."""
    differences = []
    def compare(a, b, path):
        if type(a) is not type(b):
            raise ValueError(f"{path}: {type(a).__name__} / {type(b).__name__}")
        if isinstance(a, dict):
            if a.keys() != b.keys():
                raise ValueError(f"{path}: different fields")
            for key in a:
                compare(a[key], b[key], f"{path}.{key}")
        elif isinstance(a, list):
            if len(a) != len(b):
                raise ValueError(f"{path}: different lengths")
            for i, (left, right) in enumerate(zip(a,b)):
                compare(left, right, f"{path}[{i}]")
        elif isinstance(a, float):
            if not (math.isfinite(a) and math.isfinite(b) and
                    math.isclose(a, b, rel_tol=1e-14, abs_tol=1e-13)):
                raise ValueError(f"{path}: saved {a!r}, rebuilt {b!r}")
            if a != b and (not differences or abs(a-b)>differences[0][0]):
                differences[:] = [(abs(a-b),path,a,b)]
        elif a != b:
            raise ValueError(f"{path}: saved {a!r}, rebuilt {b!r}")
    compare(saved,rebuilt,"record")
    if differences:
        delta,path,a,b=differences[0]
        print(f"Largest roundoff {delta:.4g} at {path}: {a!r} / {b!r}")
