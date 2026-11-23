"""Measure a resting specimen from the pickup table's vertical Gazebo contact reaction."""
import math
import statistics
import struct
import xml.etree.ElementTree as ET

from gazebo_bridge.crossing_contacts import entity, fields, stamp

SOURCE = "source_table::source::support"
SPECIMEN = "specimen::specimen::loose"
START_S, END_S = .30, .80


def set_payload_mass(sdf, grams):
    if grams not in (2, 4, 5, 8):
        raise ValueError("Use a registered specimen mass.")
    tree = ET.fromstring(sdf)
    inertial = tree.find("world/model[@name='specimen']/link[@name='specimen']/inertial")
    mass = inertial.find("mass")
    original = float(mass.text)
    if original != .002:
        raise ValueError("Expected the canonical 2 g specimen")
    if grams == 2:
        return sdf
    mass.text = str(grams / 1000)
    for component in inertial.find("inertia"):
        component.text = format(float(component.text) * grams / 2, ".15g")
    return ET.tostring(tree, encoding="utf-8")


def vertical_force(wrench):
    # gz-msgs10 Wrench.force=2, Vector3d.z=4. Proto3 omits an exactly-zero component.
    force = dict(fields(wrench)).get(2, b"")
    z = dict(fields(force)).get(4, bytes(8))
    return struct.unpack("<d", z)[0]


def support_reactions(packet):
    # Sum the point wrenches in one named collision pair. Each timestamp is used once,
    # even when both monitored surfaces publish a copy of the same contact.
    for tag, contact in fields(packet):
        if tag != 2:
            continue
        entries = list(fields(contact))
        parts = dict(entries)
        names = [entity(parts[i])["name"] for i in (2, 3)]
        if set(names) != {SOURCE, SPECIMEN}:
            continue
        t = stamp(parts.get(1, b""))
        if t is None or not START_S <= t <= END_S:
            continue
        plate_field = 6 + names.index(SOURCE)
        plate, opposite = [], []
        for field, value in entries:
            if field == 7:
                sides = dict(fields(value))
                if 6 not in sides or 7 not in sides:
                    continue
                plate.append(vertical_force(sides[plate_field]))
                opposite.append(vertical_force(sides[13-plate_field]))
        if plate and abs(sum(plate)+sum(opposite)) < 1e-6:
            yield t, abs(sum(plate))


class PlatformScale:
    """Before grasp, Fz/g gives the resting mass on the horizontal pickup support."""
    def __init__(self, gravity_mps2):
        if not math.isfinite(gravity_mps2) or gravity_mps2 <= 0:
            raise ValueError("Expected positive vertical gravity")
        self.gravity = gravity_mps2
        self.index = 0
        self.reactions = {}
        self.result = dict(scale_status="settling", scale_force_n=None, scale_mass_g=None, scale_samples=0)

    def update(self, recorder, t_sim):
        if self.result["scale_status"] == "settling":
            with recorder.lock:
                fresh = recorder.packets[self.index:]
                self.index = len(recorder.packets)
            for packet in fresh:
                self.reactions.update(support_reactions(packet))
            if t_sim >= .90 and len(self.reactions) >= 12 and max(self.reactions)-min(self.reactions) >= .4:
                # A single transient DART contact impulse was observed near 0.51 s in the
                # original 2 g records. Keep all impulses and estimate the settled reaction.
                estimate = statistics.median(self.reactions.values())
                deciles = statistics.quantiles(self.reactions.values(), n=10, method="inclusive")
                spread_g = (deciles[-1] - deciles[0])*1000/self.gravity
                if spread_g <= .10:
                    self.result.update(scale_status="weighed", scale_force_n=estimate, scale_mass_g=1000*estimate/self.gravity)
            if t_sim > 2 and self.result["scale_status"] == "settling":
                self.result["scale_status"] = "unavailable"
            self.result["scale_samples"] = len(self.reactions)
        return self.result.copy()

    def report(self):
        return {**self.result, "gravity_mps2": self.gravity, "window_s": [START_S, END_S],
                "reaction_n_by_sim_s": sorted(self.reactions.items()),
                "method": "Median of unique, settled source/loose vertical contact reactions before grasp"}
