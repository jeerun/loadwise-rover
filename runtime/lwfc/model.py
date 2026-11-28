"""The LWFC site model for the host side, read from include/lwfc/site_model.inc.

The .inc file is generated from the archived Transfer Court survey (results/endurance-v2/square-dispatch/site.json) by
runtime/lwfc/gen_model.py and compiled into the controller. The plant reads the same file so node, edge, station,
vehicle and cell names and indices agree with the controller. load() refuses a model whose recorded survey digest
differs from the survey on disk. Python 3.12 standard library only.
"""
import hashlib
import math
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
INC = ROOT / "include/lwfc/site_model.inc"
SITE = ROOT / "results/endurance-v2/square-dispatch/site.json"
CLASSES = ("carrier", "forklift", "scout")
DOOR, LIFT, CONVEYOR = 0, 1, 2


def lf_sha256(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _block(text, name):
    m = re.search(r"constexpr \w+(?: \w+)?\*? %s\[\d*\]=\{\n?(.*?)\n?\};" % re.escape(name), text, re.S)
    if not m:
        raise ValueError("site_model.inc has no table %s" % name)
    return m.group(1)


def _string(text, name):
    m = re.search(r'constexpr char %s\[\]="([0-9a-f]+)";' % re.escape(name), text)
    if not m:
        raise ValueError("site_model.inc has no string %s" % name)
    return m.group(1)


def _numbers(body):
    return [float(x) for x in body.split(",")]


class Model:
    def __init__(self, inc=INC):
        text = Path(inc).read_text(encoding="ascii")
        self.inc_sha256_lf = lf_sha256(inc)
        self.site_sha256 = _string(text, "site_sha256")
        self.site_sha256_16 = _string(text, "site_sha256_16")
        self.nodes = []  # (key, x, y)
        for m in re.finditer(r'\{"([a-z_0-9]+)",([-0-9.e]+),([-0-9.e]+)\},', _block(text, "nodes")):
            self.nodes.append((m[1], float(m[2]), float(m[3])))
        self.edges = []  # (key, a, b, length_m, gate)
        for m in re.finditer(r'\{"([a-z_0-9]+)",(\d+),(\d+),([-0-9.e]+),\{[^}]*\},(true|false)\},', _block(text, "edges")):
            self.edges.append((m[1], int(m[2]), int(m[3]), float(m[4]), m[5] == "true"))
        self.stations = []  # (key, node, class mask)
        for m in re.finditer(r'\{"([a-z_0-9]+)",(\d+),(\d+)\},', _block(text, "destinations")):
            self.stations.append((m[1], int(m[2]), int(m[3])))
        self.bounds = _numbers(_block(text, "bounds_xy_m"))
        self.disc_radius = _numbers(_block(text, "disc_radius_m"))
        self.class_load = re.findall(r'"([a-z]+)"', _block(text, "class_load"))
        self.pick_ms = [int(x) for x in _block(text, "pick_ms").split(",")]
        self.place_ms = [int(x) for x in _block(text, "place_ms").split(",")]
        self.fleet = []  # (id, class index, home station index, speed m/s)
        for m in re.finditer(r'\{"([A-Z0-9]+)",(\d),(\d+),([-0-9.e]+)\},', _block(text, "fleet")):
            self.fleet.append((m[1], int(m[2]), int(m[3]), float(m[4])))
        self.cells = []  # (name, kind, station index or -1, guarded edge indices)
        for m in re.finditer(r'\{"([a-z_]+)",(\d),(-?\d+),"([01]+)","([a-z_-]+)"\},', _block(text, "cells")):
            self.cells.append((m[1], int(m[2]), int(m[3]), [i for i, c in enumerate(m[4]) if c == "1"]))
        self.sidings = [int(x) for x in _block(text, "sidings").split(",")]
        if not (self.nodes and self.edges and len(self.fleet) == 5 and [c[0] for c in self.cells] == ["door_f", "lift_w", "conveyor_b"]
                and len(self.disc_radius) == 3 and all(len(c[3]) == 1 for c in self.cells)):
            raise ValueError("site_model.inc does not have the expected LWFC tables")
        self.node_index = {k: i for i, (k, _, _) in enumerate(self.nodes)}
        self.edge_index = {e[0]: i for i, e in enumerate(self.edges)}
        self.station_index = {s[0]: i for i, s in enumerate(self.stations)}
        self.vehicle_index = {v[0]: i for i, v in enumerate(self.fleet)}
        self.cell_index = {c[0]: i for i, c in enumerate(self.cells)}
        self._between = {}
        for i, (_, a, b, _, _) in enumerate(self.edges):
            self._between[(a, b)] = self._between[(b, a)] = i
        self.gate_edge = self.cells[DOOR][3][0]
        self.lift_edge = self.cells[LIFT][3][0]
        self.conveyor_edge = self.cells[CONVEYOR][3][0]
        self.lift_node = self.stations[self.cells[LIFT][2]][1]
        self.conveyor_node = self.stations[self.cells[CONVEYOR][2]][1]
        self.N = len(self.nodes)

    # ---- topology ---------------------------------------------------------------------------------------------
    def edge_between(self, a, b):
        return self._between.get((a, b), -1)

    def length(self, a, b):
        return self.edges[self._between[(a, b)]][3]

    def other_end(self, edge, node):
        _, a, b, _, _ = self.edges[edge]
        return b if a == node else a if b == node else -1

    def home_node(self, veh):
        return self.stations[self.fleet[veh][2]][1]

    def zone_name(self, zone):
        return self.nodes[zone][0] if zone < self.N else self.edges[zone - self.N][0]

    def zone_index(self, name):
        if name in self.node_index:
            return self.node_index[name]
        return self.N + self.edge_index[name]

    def xy(self, node):
        return self.nodes[node][1], self.nodes[node][2]

    def station_serves(self, station, cls):
        return (self.stations[station][2] >> cls) & 1 == 1

    def check_survey(self, site=SITE):
        digest = lf_sha256(site)
        if digest != self.site_sha256:
            raise ValueError("include/lwfc/site_model.inc was generated from a different survey; run runtime/lwfc/gen_model.py")
        return digest


def load():
    model = Model()
    model.check_survey()
    return model


def num(value, decimals):
    """The canonical LWFC1 decimal: printf %.*f, trailing zeros and a bare point removed, -0 written as 0."""
    s = "%.*f" % (decimals, value)
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


def finite(*values):
    return all(math.isfinite(v) for v in values)
