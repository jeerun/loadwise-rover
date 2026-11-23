# Immediate team tasks

The role labels below are unassigned; the owner supplies actual names/handles.

| Priority / owner | Concrete first task | Acceptance |
|---|---|---|
| P0 / integration lead | Inspect the pack, host and Git; install supported host dependencies; run baseline; create/reuse private GitHub remote | Real build/test log, verified remote/visibility/commit, preserved source |
| P0 / QNX owner | Obtain legitimate toolchain/image access and execute the governor on QNX | Actual target identity, compiler commands and guest output |
| P0 / control owner | Review braking boundaries and reaction-delay assumptions | Inspected C++ behavior, meaningful checks, documented limitations |
| P0 / mechanics owner | Define one simple rover and three known rigid profiles | SI units, reviewed mass/COM/inertia/contact geometry and provenance |
| P0 / simulation owner | Establish finite dynamics and independent observations | Observed non-instantaneous acceleration/braking; model assumptions |
| P1 / integration lead | Implement bootstrap/preflight and host CI; test a fresh clone | Documented commands succeed from a clean clone; remaining access steps explicit |
| P1 / QNX + simulation | Agree versioned transport and close a minimal loop | State -> actual QNX decision -> finite host motion, correlated trace |
| P1 / mechanics + simulation + control | Run the first physics gate | Independent response and timestep checks; evidence-based scope decision |

After each accepted task, replace its row with the next executable task. Link a real issue/PR when one exists. Do not invent people, issue numbers, remote URLs or completed work.
