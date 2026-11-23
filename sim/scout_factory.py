"""World descriptions for the drivable factory and the articulated handling fixture."""
from sim.scout_floor_scene import scene_from_world, world_bytes

COURSES = ("handling", "dispatch", "terrain", "crossing", "straight")


def factory_world(mode, step=None, mass_g=2):
    step = step or (.001 if mode == "handling" else .002)
    if mode == "handling":
        from sim.scout_floor_handling import handling_world
        from sim.scout_scale import set_payload_mass
        return set_payload_mass(handling_world(step), mass_g)
    return world_bytes(mode, step)


def factory_scene(mode, step=None, mass_g=2):
    scene = scene_from_world(factory_world(mode, step, mass_g))
    if mode == "handling":
        scene["trajectory"] = {"station_x_m": 1.03, "wall_interval_x_m": [.27,.87], "wall_gap_m": .32}
    scene["scenarios"] = list(COURSES)
    return scene
