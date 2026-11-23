# Fresh private remote clone verification

On November 23, 2026, the team cloned `https://github.com/jeerun/loadwise-rover.git` over HTTPS into new temporary directories. The initial checkout contained no `.venv`, `build/` or local video. Git's untracked-inclusive status was empty. The clones used no Git object alternates.

## Native build and execution from private main

The November 23 handoff rebuilt and deployed the QNX binaries and closed the loop from a new clone at `7887f18`. It also checked the Windows host tools, seeded replay, Chrome evidence views and the physics bootstrap. Raw inputs, compiler transcript, guest outputs, per-tick traces, packet capture and the final clean Git status are preserved. [Integrated clean-clone handoff](native-candidate/README.md)

## Verified published Windows workflow

**PASS at `d5a1b43d5025e4bf13301faff1899033df4f3c29`**, the remote `main` commit containing the team README, setup instructions and operator console. A new verifier changed its own working directory to this fresh clone, removed inherited Python environment overrides, resolved the clone's interpreter by absolute path, and asserted both `sys.executable` and `sys.prefix` inside the new checkout-local venv. All commands exited zero.

* Both documented Windows PowerShell 5.1 bootstraps ran from the new checkout. The host bootstrap compiled and ran its C++17 smoke and regression suites. Explicit preflight, native host-service builds and the real-executable operator API checks passed.
* The seed-7 campaign executed nine scenarios across all three policies. Replaying the newly reduced case retained the adaptive collision at 5.60 simulated seconds. The live LW1 process docked without collision. [Run summary](verified-summary.json) · [LW1 process checks and timing](verified-dock/integration.json)
* A wheel-torque LW2 Gazebo mission docked the raised/centered load at 5.98 simulated seconds. The bounded capture retained all 1,064 datagrams. The packet audit correlated all 262 positive target samples with zero mismatched ticks. [Mission](verified-gazebo/mission.json) · [Actual trajectory](verified-gazebo/trace.csv) · [Datagrams](verified-gazebo/packets.csv.gz) · [Correlation audit](verified-packet-audit.json)
* A separate fresh Chrome profile launched the CLI server from the clone, displayed three policy outcomes and the selected 248-sample network trace, and downloaded a 148,806-byte evidence ZIP. The final untracked-inclusive Git status was empty.
* All 88 representative byte digests were rechecked against this checkout. A separate clean checkout of the same revision also resolved all 136 local targets in eleven team-facing Markdown files. [Hash inventory](hashes.json) · [Documentation audit](published-doc-links.json)

The test machine had working user-level GitHub access, LLVM-MinGW and the pinned Pixi/Gazebo environment. Both Python environments, generated worlds, application binaries and runtime test data were created in the fresh checkout. This is clean-source verification on Windows x64. It does not measure the duration of a first machine-wide dependency download or grant a teammate's account access. The transcript records the actual commands, compiler/Python versions, outputs and exit codes with local filesystem paths replaced by placeholders. [Published-workflow transcript](verified-windows.json)

## Earlier host measurements at 75c619c

| Step | Observed outcome |
|---|---|
| Host bootstrap and preflight | Windows x64, CPython 3.14.5, clang 23.1.6 from LLVM-MinGW, Git 2.55.0.windows.5. Compiled and executed a C++17 smoke binary, passed 124 C++ checks, 16 Python experiment tests and five route tests. |
| Runtime services | Built and ran the host protocol checks for the UDP control services. |
| GuardianLab 1-D campaign | Seven fixed plus two sampled cases, seed 7, three policies per case. A new execution of the reduced scenario reproduced the adaptive collision at 5.60 simulated seconds. [Replay parameters and outcomes](replay-observations.json) |
| Live LW1 mission | A separate Windows UDP governor drove the finite actuator and docked without a collision. All four mission checks passed. [Process record](live-dock/integration.json) · [Trace](live-dock/trace.csv) |
| Optional physics bootstrap | Pixi 0.84.2 resolved the locked environment. Gazebo Sim 8.10.0 stepped the generated model, and MuJoCo 3.10.0 advanced a model from a fresh checkout-local environment. |
| Curved LW2 network mission | A separately scheduled Windows producer governed the raised/centered load through Gazebo. It docked at 5.90 simulated seconds with 0.1769 m remaining and speed 0.0270 m/s. All seven checks passed. The bounded capture retained 1,027 datagrams, with zero omitted. [Mission](live-gazebo/mission.json) · [Trajectory](live-gazebo/trace.csv) · [Packets](live-gazebo/packets.csv.gz) |
| Operator console | The HTTP smoke exercised source-backed profiles, real search, reduced replay, ZIP integrity and invalid-token handling. A separate fresh Chrome 157 profile opened the actual CLI-launched loopback console, rendered 248 samples for the selected network policy and three comparison rows, and downloaded a 148,806-byte evidence ZIP. |
| Evidence bytes | Checked 42 Gazebo worlds, seven compressed packet captures, 13 independent physical trial traces and 26 historical starter CSV files against their recorded SHA-256 values. All 88 matched. [Per-file checks](hashes.json) |
| Final tree | `git status --porcelain=v1 --untracked-files=all` returned empty after the full trial and after the real browser inspection. |

The initial harness set the child working directory to the clone while passing a relative Python executable from a parent process running in the development checkout. On Windows, one nested test command exposed that interpreter path. The clone supplied the experiment scripts, compiled binaries, worlds and traces. We retain those measurements and use the explicit-interpreter rerun for self-contained onboarding verification. A second preliminary checkout exercised the published PowerShell 5.1 scripts. Transcripts replace local profile and checkout paths with placeholders. [Initial transcript](commands.json) · [Preliminary published-docs run](published-docs.json)

New teammates still need their own GitHub repository access. The QNX target owner also needs individually authorized myQNX entitlement, the installed SDP target toolchain, a bootable image and actual guest access. The fresh-clone runs executed on Windows. The video is an optional ignored local asset, regenerable from the tracked operator sources. [Team onboarding](../../docs/TEAM_ONBOARDING.md) · [Setup](../../docs/SETUP.md) · [QNX runtime](../../docs/QNX_RUNTIME.md)
