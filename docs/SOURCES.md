# LoadWise Rover / GuardianLab — source register

**Checked:** 2026-11-22. These are source observations and project rationale, not a statement that this repository has executed the referenced software. Recheck event rules before submission and compatibility before installation.

## Competition

### R1 — QNX Global Hackathon homepage

https://qnx.devpost.com/

The organizer permits applications/components running on QNX 8.0, including QEMU, and eligible host tools supporting QNX development. Robotics & Medical is a listed category. Public source, a license, build/run instructions, description, a public YouTube demonstration under three minutes, and genuine QNX evidence are required. The Robotics winner is listed at US$4,000 and the QNX-specific technology bonus at US$3,500. These are possible awards, not expected outcomes.

### R2 — Official rules

https://qnx.devpost.com/rules

The stated submission deadline is 2026-12-15 at 14:00 Eastern Time. Judging has four equally weighted criteria: implementation, design, potential impact, and innovation/AI creativity. The QNX-specific bonus rewards meaningful use of platform capabilities. One overall award, one bonus, and community choice may be combined; category awards fall under overall awards.

Teams are permitted; an explicit numerical team cap was not found in the inspected public rules. Do not infer a guaranteed five-person maximum or unlimited size. Original contribution and appropriate intellectual-property rights are required. No explicit blanket permission or prohibition for generative coding assistance was found; that absence is not a new approval gate imposed by this project.

## Prior work and novelty limits

### P1 — Official QNX student project catalog

https://qnx.software/en/blog/2026/qnx-hackathon-projects-2026h1

QNX lists prior safety, robotics, fault-recovery, and other student projects, including moco, One Percent, and Project AMPM. Those broad themes already exist in this ecosystem. The catalog is not an exhaustive search or proof of originality for LoadWise Rover.

### P2 — moco / SafeGuard, creator-authored submission

https://devpost.com/software/gg-6zqrfd

The authors describe a robot motion arbiter with separation/stopping checks, stale-input handling, QNX isolation/messaging, timing instrumentation, and simulated motors. Their performance claims have not been independently reproduced here. Our contribution must go beyond another generic safety arbiter.

### P3 — One Percent, project README

https://github.com/pavanracharya/Q-eHack-2026-Finale/blob/main/README.md

The authors describe QNX service isolation, IPC, priorities, heartbeat supervision, fallback/restart, and fault-injection experiments. The README was retrieved through indexed primary-source content; no repository execution or performance verification was performed. Generic watchdog recovery is therefore insufficient differentiation by itself.

### P4 — Project AMPM, creator-authored submission

https://devpost.com/software/project-ampm

The team describes a networked multi-robot search-and-rescue demonstration with vision/marker localization, planning, manual override, and command-loss handling. The page records a QNX award. A larger robot count would not by itself establish a novel contribution.

### P5 — PalletGuard, creator-authored submission

https://devpost.com/software/palletguard

The authors describe camera-based detection of visible pallet instability and alerts in a predefined zone. They distinguish it from structural/load assessment and certification. It is related industrial-safety context, not a validated payload-dynamics controller.

### P6 — NIST mobile-manipulator stability measurements

https://www.nist.gov/publications/mobile-manipulator-stability-measurements

NIST reports physical experiments showing that elevated/cantilevered payload configurations can destabilize a mobile manipulator during navigation, including rollover and departure from its path. This supports the concrete load-change problem. It does not validate our simulator, governor, or any claimed reduction in real-world accidents.

### P7 — ETH payload-aware trajectory optimization research

https://crl.ethz.ch/papers/Payload-aware_Trajectory_Optimisation_for_Non-holonomic_Mobile_Multi-robot_Manipulation_with_Tip-Over_Avoidance.pdf

Kennel-Maushart and Coros present payload-aware planning with support-force and tipping constraints, including physical mobile-robot experiments. Their model includes restrictive quasi-static assumptions. This establishes relevant prior research and the need to disclose our own assumptions; LoadWise Rover does not claim to invent payload-aware motion or anti-tip control.

### P8 — VerifAI developer documentation

https://verifai.readthedocs.io/en/latest/

The toolkit's authors document simulation-based falsification, systematic testing, counterexample analysis, and related search workflows. GuardianLab's value is its specific integration and reproducible payload-change experiment, not the invention of automated failure discovery. No use or successful installation of VerifAI is claimed by this source citation.

## Implementation references

### T1 — QNX Everywhere release notes

https://qnx.com/developers/docs/qnxeverywhere/rel_notes.html

Official reference for the available QEMU target images, host constraints, package updates, and known issues. Select the documented package supported on the actual team host and record its version. This document deliberately does not freeze every teammate to an unverified SDK/host combination.

### T2 — QNX message-passing API

https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.sys_arch/topic/ipc_Message_API.html

Defines synchronous send/receive/reply and pulse mechanisms. Use it when deciding process boundaries and failure behavior. Native messaging availability is not proof that our code is bounded or that a stalled server cannot affect its clients.

### T3 — QNX TimerTimeout API

https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timertimeout.html

Reference for bounding supported blocking states, clock selection, and timeout semantics. Read the documented channel/unblock caveats before implementing supervision. A configured timeout is not a measured hardware response guarantee.

### T4 — Gazebo robot modeling tutorial

https://gazebosim.org/docs/harmonic/building_robot/

Explains SDFormat models, geometry, joints, inertial properties, and collision elements. This versioned tutorial is a modeling reference, not a requirement to install that release. Match syntax and APIs to the actual supported Gazebo installation.

### T5 — Gazebo differential-drive system reference

https://gazebosim.org/api/sim/8/classgz_1_1sim_1_1systems_1_1DiffDrive.html

Documents differential-drive configuration, wheel geometry, topics, odometry, and motion limits for that API version. Inspect the installed implementation before claiming that its commanded velocity or acceleration limits represent the intended force-limited payload physics. A command limit and an identified physical actuator are different model choices.

### T6 — MIT Underactuated Robotics: contact, CoP and ZMP

https://underactuated.mit.edu/humanoids.html

Russ Tedrake's notes derive relations between center-of-mass acceleration, contact forces, center of pressure and zero-moment point, including flat-ground simplifications and their assumptions. Use them to derive and review the restricted stability model. An analytic margin is not an independently measured rollover event, and the notes do not certify our wheeled-robot controller or justify ignoring unmodeled dynamics.

## Team setup references — checked 2026-11-23

- [GitHub CLI repository creation](https://cli.github.com/manual/gh_repo_create): supports creating a private repository from an existing local source and pushing commits. Verify account, destination, history and returned URL before using the result.
- [GitHub flow](https://docs.github.com/en/get-started/using-github/github-flow): branch-based changes, commits, pull requests and review provide the proposed team workflow.
- [GitHub large-file guidance](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github): check current file/storage constraints before adding large CAD/video assets or selecting LFS.
- [Desktop quickstart](https://learn.chatgpt.com/docs/quickstart): selecting a local folder supplies the project files for local work. This pack's START_HERE_TH.md uses that folder-based handoff.

These are setup references, not evidence that this pack created a GitHub repository, added collaborators or ran CI.

## Evidence and attribution policy

Store actual run configurations and logs with result artifacts. Cite a source for a platform fact, label a design choice as our proposal, and label measured results with the environment that produced them. Do not convert prior-project marketing claims into benchmark facts. Keep third-party licenses and attribution with reused assets/code; keep employer CAD, credentials, and proprietary QNX distribution files out of this public-source project.
