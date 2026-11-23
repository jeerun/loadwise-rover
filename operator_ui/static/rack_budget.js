// A delivery budget scores archived dockings in simulation seconds.
(() => {
  function validate(seconds) {
    return Number.isFinite(seconds) && seconds > 0;
  }

  function assess(profile, seconds) {
    if (!validate(seconds)) throw new RangeError("Enter a positive, finite delivery budget.");
    const scores = {};
    for (const policy of ["conservative", "adaptive"]) {
      const within = profile.pairs.filter(pair => {
        const run = pair[policy];
        return run.outcome === "docked" && Number.isFinite(run.terminal_sim_s) &&
          run.terminal_sim_s <= seconds;
      }).length;
      scores[policy] = {within, total:profile.pairs.length};
    }
    return scores;
  }
  globalThis.rackBudget = Object.freeze({validate, assess});
})();
