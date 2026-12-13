// The reference pallet has already decoded these locally authored textures.
// Reuse the actual materials even when its original display is hidden.
function fleetPackingMaterials(world) {
  const seen = {};
  world.traverse(o => {
    if (!o.isMesh || !Array.isArray(o.material)) return;
    for (const m of o.material) {
      const surface=m.userData?.workshopSurface;
      if (surface && m.map) seen[surface]=m;
    }
  });
  return seen;
}
