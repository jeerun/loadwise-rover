# LoadWise Rover / GuardianLab — source register

### Outbound exchange controller · 2026-11-25

The QNX 8.0.0 x86_64 station executable uses a private channel and synchronous request/reply between intake and governor. A monotonic timer sends a pulse every 50 ms to the governor's receive loop. During a measured 650 ms input pause, the guest counted 13 pulses and latched the timeout. The source pins the Send/Reply IPC deadline to 100 ms. The host measures its authorization lease on a separate clock. [QNX SDP 8 timer_create](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timer_create.html) · [MsgReceive, messages and pulses](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgreceive.html) · [TimerTimeout and blocking states](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timertimeout.html) · [Actual guest fixture](../results/endurance-v2/battery-exchange/native-fixtures.json)

### November 25, 2026 UTC · Scout transfer IPC

The transfer intake combines send and reply timeout states immediately before its synchronous message. Its channel uses fixed priority. The host separately enforces each command's 60 ms lifetime against its originating observation in the host monotonic clock. The scene-identity challenge, bounded native intake and independent host action have separate records. [QNX 8.0 TimerTimeout](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timertimeout.html) · [QNX 8.0 ChannelCreate flags and unblock behavior](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/c/channelcreate.html) · [Transfer registration and recordings](../results/shoulder-transfer/QNX.md)

### November 25, 2026 UTC release check

The published deadline remains December 15 at 14:00 Eastern. The rules require a public repository with a detectable open-source license, identifiable QNX 8.0 build or target evidence, and a public YouTube demonstration. Section 4 asks for a video under three minutes. The current 160-second English factory cut fits that duration. [Official rules, section 4](https://qnx.devpost.com/rules) · [Factory film receipt](../results/endurance-film/receipt.json)

### November 24, 2026 recheck

Section 6 gives equal weight to technical implementation, product design, potential impact and innovation. For Robotics & Medical our demonstrations link a changed rack to a native motion decision and a measured mission outcome. The separate QNX-specific technology prize considers how the platform's capabilities serve the application. A tutorial bonus requires a URL for an entrant-authored tutorial teaching a QNX 8.0 task. [Official judging criteria and bonus terms](https://qnx.devpost.com/rules) · [Category and evidence requirements](https://qnx.devpost.com/)

The rules allow teams of eligible individuals and call for one authorized representative. They include an innovation/AI-creativity judging criterion and retain the entrants' originality, ownership and third-party permission obligations. Evaluate asset and contribution rights independently of that judging criterion. [Official rules, sections 3–5](https://qnx.devpost.com/rules)

The two selected bundled NVIDIA skills, `usd-articulation` and `isaac-sim-rendering`, declare Apache-2.0 and ship with the Windows 6.2.0 distribution. The stage/physics and camera workflows use the package-matched APIs. Only those two directories were copied to the user skills directory. All installed files matched the bundle by SHA-256, and a fresh Codex `skills/list` returned both with `enabled: true`. The broader installation, agent instructions and other skills were preserved. [Isaac Sim 6.2.0 source](https://github.com/isaac-sim/IsaacSim/tree/v6.2.0/skills)

- The Robotics & Medical category admits qualifying QNX 8.0 applications. The rules also admit qualifying host tools. Public licensed source, build and target details, and a public YouTube video are required for release. A prior project must explain significant work during the contest. The new-repository condition concerns the Ports category. Use the December 15, 14:00 Eastern deadline: 19:00 UTC, noon in Vancouver under BC's UTC−7 rule, and 02:00 December 16 in Bangkok. [Event](https://qnx.devpost.com/) · [Rules, sections 1–4](https://qnx.devpost.com/rules) · [BC timezone change](https://news.gov.bc.ca/releases/2026AG0013-000209)
- Windows SDP cross-development with the existing generated VirtualBox image remains the exercised route. WSL2/QEMU is a documented alternative with its own prerequisites. The separate self-hosted Developer Desktop uses Clang. Neither alternate was needed for these native trials. The GitLab group and OSS index were consulted as catalogs. No port was added as a runtime dependency. [SDP Quickstart](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.qnxsdp.quickstart/topic/about.html) · [QSTI/WSL codelab](https://qnx.github.io/codelabs/qsti-qemu-on-wsl/index.html) · [WSL2 and SDP](https://qnx.software/en/blog/2026/using-qnx-sdp-with-wsl2-on-windows) · [Developer Desktop](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.qdd/topic/dev_env.html) · [QNX projects](https://gitlab.com/qnx/projects) · [OSS dashboard](https://oss.qnx.com/)
- The QNX platform-facts reference at commit `52b43f8b6178a9c564cbcdd702c82d90e3fbde42` covers socket linking, timer pulses and native messaging. The selected skill is Markdown only. The inspected tree contains no root license file. Install it directly from upstream for local reference; its text is excluded from the team release. Codex's single-skill installer preserved existing skills and a fresh `skills/list` scan reported it enabled at user scope. [Pinned QNX skill](https://github.com/qnx/qnx-agent-skills/tree/52b43f8b6178a9c564cbcdd702c82d90e3fbde42/skills/qnx-platform-facts)
- Isaac Sim 6.2.0 is the Windows feasibility candidate. Use the release-matched requirements and bundled skills for the optional prototype. NVIDIA's broader skills catalog was inspected. The baseline needs no additional AI training stack. [Workstation installation](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/installation/install_workstation.html) · [Requirements](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/installation/requirements.html) · [License FAQ](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/common/license-faq.html) · [Bundled skills](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/development_tools/agent_skills.html) · [NVIDIA skills catalog](https://github.com/NVIDIA/skills)

On 2026-11-23 we rechecked sections 4 and 6 for the final simulation film. The entry uses Robotics & Medical, demonstrates the application operating on a QNX 8 guest, and includes public-release instructions for the source and the English video. Reviewers consider implementation, design, impact and innovation. The submission period closes December 15, 2026 at 14:00 Eastern. [Official requirements and judging criteria](https://qnx.devpost.com/rules)

The supplied pack reference register is dated 2026-11-22. Implementation references below were checked 2026-11-23. Execution evidence is linked in [status](STATUS.md).

## Sources consulted for the implemented route on 2026-11-23

The single-machine scout uses Gazebo Transport. Windows may ask about inbound access for its service helper. The installed unsigned Windows executable matched the libgz-transport13 13.5.0 package's SHA-256 in its local package manifest. [Gazebo Transport](https://gazebosim.org/libs/transport/) · [Microsoft firewall permissions](https://support.microsoft.com/en-gb/windows/security/firewall/risks-of-allowing-apps-through-windows-firewall)

* For the in-scene pickup scale we inspected the installed Gazebo Msgs 10 protobuf definitions and the upstream version-10 sources on 2026-11-23. Each contact can contain multiple point wrenches. The instrument sums the vertical reactions on the named pickup surface, checks their opposing pair and retains one result per simulation timestamp. Generated API pages were unavailable during this check. [Contact schema](https://raw.githubusercontent.com/gazebosim/gz-msgs/gz-msgs10/proto/gz/msgs/contact.proto) · [Joint wrench](https://raw.githubusercontent.com/gazebosim/gz-msgs/gz-msgs10/proto/gz/msgs/joint_wrench.proto) · [Wrench](https://raw.githubusercontent.com/gazebosim/gz-msgs/gz-msgs10/proto/gz/msgs/wrench.proto) · [Held-out calibration](../results/scout-live/scale-calibration/README.md)


* The event homepage and rules give December 15, 2026 at 14:00 EST, equivalent to 19:00 UTC. Rules sections 3–5 cover eligibility, original work, authorized third-party integrations, team representation, English-language materials, public licensed source, build/run instructions, evidence of QNX use and public YouTube footage under three minutes. The rules accommodate QNX components and qualifying host developer tools. We chose Robotics & Medical and native execution as our objective. No numerical team cap or blanket rule for AI coding assistance was found in the inspected text. [Event](https://qnx.devpost.com/) · [Rules](https://qnx.devpost.com/rules)
* The QNX Everywhere site and guide separate access to the non-commercial license from SDK installation. The request is followed by acceptance and deployment to the developer. Software Center uses the entitled package list. The official Windows installer listing reports 2.0.4 build 202501021438. [Everywhere](https://qnx.software/en/developers/get-started/qnx-everywhere) · [Guides](https://www.qnx.com/developers/docs/qnxeverywhere/index.html) · [Windows installer](https://www.qnx.com/download/feature.html?programid=79443) · [Installation notes](https://www.qnx.com/developers/articles/inst_6963_4.html)
* The SDP quickstart and 8.0.6 host matrix support cross-development on x86-64 Windows 11. 8.0.6 requires a new conservative installation. We used the developers.qnx.com release-notes copy when the alternate release-notes hostname could not be retrieved. mkqnximage documents VirtualBox on Windows and QEMU on Ubuntu. QSTI's Ubuntu 22.04/24.04 path and the separate clang-based self-hosted Developer Desktop are outside this Windows setup. The guest architecture is selected explicitly. [Quickstart](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.qnxsdp.quickstart/topic/install_host.html) · [Supported hosts](https://developers.qnx.com/developers/docs/relnotes8.0/com.qnx.doc.release_notes/topic/8.0.6_prod_release_notes/8.0.6_rn.html) · [Image generator](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/m/mkqnximage.html) · [Compiler](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/q/qcc.html)
* The Neutrino ChannelCreate, name_attach and TimerTimeout documentation governs the unblock semantics and target fixture. The direct-channel design was exercised by deliberately stalling the server after receive. The guest reported ETIMEDOUT in 101 ms. [Native runbook](QNX_RUNTIME.md) · [Native output](../results/qnx_native/trial04/proof.json)
* QNX documents separate machine and processor fields in uname and process-specific thread and timer views in pidin. The generated guest reported x86pc and x86_64 respectively. Per-trial process observations exposed the governor's monotonic 20 ms pulse timer. Oracle documents controlvm pause/resume; the Windows test recorded the confirmed pause window separately from the time spent issuing each hypervisor call. [QNX uname](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/u/uname-target.html) · [QNX pidin](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/p/pidin.html) · [Oracle VirtualBox 7.2](https://docs.oracle.com/en/virtualization/virtualbox/7.2/user/vboxmanage.html)
* The QNX GitLab group lists data-transfer-sample. We inspected its README and client/server C sources at b04fb6a59b5f66c3f01481c59cf7d0e8f68acf54. Its examples use an AArch64 QNX compiler and libsocket or Linux gcc. Apache 2.0 source headers and raw C struct transfer were inspected. LoadWise uses its own explicit wire encoding. [QNX projects](https://gitlab.com/qnx/projects) · [Sample revision](https://gitlab.com/qnx/projects/data-transfer-sample/-/tree/b04fb6a59b5f66c3f01481c59cf7d0e8f68acf54)
* The QNX OSS dashboard listed Asio 1.29.0 and 1.36.0-r1 for SDP 8 x86-64 with a passing build and no passing test indicator. The reviewed port commit's asio/README identifies 1.29.0, its license is Boost Software License 1.0 and the datagram header provides the socket interface. No Asio dependency was added. [OSS dashboard](https://oss.qnx.com/?search=asio) · [Port source](https://github.com/qnx-ports/asio/tree/c142007f88ef1f9c7b24a1cffe74dd11b17f779f)
* Gazebo documents an experimental Pixi installation on Windows. The pinned Harmonic deployment advanced a DART world through the Python fixture and applied finite joint forces. The independent MuJoCo 3.10.0 contact tests retain the softer-contact sensitivity trials. [Gazebo Windows](https://gazebosim.org/docs/harmonic/install_windows/) · [Simulation fixture](https://gazebosim.org/api/sim/8/python_interfaces.html) · [MuJoCo solver](https://mujoco.readthedocs.io/en/3.10.0/XMLreference.html#option-noslip-iterations) · [Installed versions](../results/physics_setup/versions.json)
* The [upstream LLVM-MinGW release](https://github.com/mstorsjo/llvm-mingw/releases/tag/20261117) provides the pinned UCRT x86-64 toolchain. The [Oracle VirtualBox downloads](https://www.virtualbox.org/wiki/Downloads) supply the Windows host hypervisor. Download and execution are tracked independently in [setup](SETUP.md).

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
- [Desktop quickstart](https://learn.chatgpt.com/docs/quickstart): selecting a local folder supplies the project files for local work. The current team uses the checkout and onboarding guide to resume assigned work.

These are setup references, not evidence that this pack created a GitHub repository, added collaborators or ran CI.

## Evidence and attribution policy

Store actual run configurations and logs with result artifacts. Cite a source for a platform fact, label a design choice as our proposal, and label measured results with the environment that produced them. Do not convert prior-project marketing claims into benchmark facts. Keep third-party licenses and attribution with reused assets/code; keep employer CAD, credentials, and proprietary QNX distribution files out of this public-source project.

## Pallet handling · 2026-11-23

For the crossing-cart monitor, Gazebo Sim 8 reads the publishing topic from its contact configuration and publishes on positive contact. We exercised the installed Harmonic Contact system, gz-transport13 C subscription API and gz-msgs10 Contacts schema. A separate drop fixture checked the first decoded entity pair against the installed protobuf compiler. Accessed 2026-11-23. [Gazebo Contact system source](https://github.com/gazebosim/gz-sim/blob/gz-sim8/src/systems/contact/Contact.cc) · [Transport C interface](https://github.com/gazebosim/gz-transport/blob/gz-transport13/include/gz/transport/CIface.h) · [Contact schema](https://github.com/gazebosim/gz-msgs/blob/gz-msgs10/proto/gz/msgs/contact.proto) · [Positive-control receipt](../results/crossing/contact-witness/witness.json)

For pallet handling we used SDFormat 1.9 prismatic joint limits and the Gazebo Sim 8 joint force API in the existing locked DART environment. Tines, carriage, payload and CAD geometry are team-authored primitives. The 30 kg box and the 89 kg loaded system are declared experimental parameters. Accessed 2026-11-23. [SDFormat joint specification](https://sdformat.org/spec/1.9/joint/) · [Gazebo Sim 8 joint API](https://gazebosim.org/api/sim/8/classgz_1_1sim_1_1Joint.html)

## Related work checked for the takeover experiment · 2026-11-23

CARLA's recorder supports recording and replaying actor movement. Scenic supports robot scenario modeling in Gazebo and works with the VerifAI toolkit. These projects establish precedents for replay and scenario exploration. Our specific engineering question is how an integer control-tick change affects docking and rollover on a declared rigid cargo rack. We compare the physical histories before intervention and preserve the measured outputs of each subsequent run. The entry makes no historical firstness claim. [CARLA recorder](https://carla.readthedocs.io/en/latest/adv_recorder/) · [Scenic](https://scenic-lang.org/) · [Official innovation and implementation criteria](https://qnx.devpost.com/rules)

## Related hardware reviewed on 2026-11-23

Active wheel extension and compression have established precedents in automotive suspension. The project tests the narrower cargo-handling question using matched locked and active axle runs, with finite travel, finite effort and two physics steps. [Porsche chassis and brakes](https://newsroom.porsche.com/en/press-kits/panamera/chassis-and-brakes.html)

Commercial instruments also measure pallet loading and center of gravity. The team's tabletop design uses four independent readings and an explicit manual association with a QNX experiment. The board build, parts, synthetic records and calibration procedure are in the [witness deck runbook](../hardware/witness-deck/README.md). [Interface smart pallet](https://www.interfaceforce.com/solutions/smart-pallet-solution-2/) · [Atrax center-of-gravity system](https://www.atraxgroup.com/products/atrax-centre-of-gravity-scale-system/)

## Comparing actions from a shared starting state

Sources reviewed on 2026-11-23. Both studies show earlier uses of counterfactual driving simulation.

- Hart and Knoll (2020) initialized three copies of a highway merge in the same state, then had one neighboring vehicle decelerate, maintain speed or accelerate. Figure 3 illustrates how changing that driver's behavior changes what the merging policy encounters. [Author paper, Fig. 3](https://mediatum.ub.tum.de/doc/1579020/1579020.pdf)
- Scanlon, Kusano, Engström and Victor compared an automated driver's response with a modeled attentive driver's response in reconstructed traffic conflicts. Their reference driver inherited the automated driver's behavior leading up to the conflict, which allowed the researchers to compare the evasive responses. [Waymo research paper](https://waymo.com/research/collision-avoidance-effectiveness-of-an-automated/)

## Rules recheck for the single page · 2026-11-23

Read in a browser on 2026-11-23. An automated fetch of the same address returned HTTP 403. The organizer can change these terms. [Official rules](https://qnx.devpost.com/rules)

- **Project.** A working software project that runs on or targets QNX 8.0, on any target hardware QNX supports, including QEMU. Robotics & Medical covers real-time applications where timing, safety or reliability is critical.
- **Repository.** Public on GitHub, GitLab or Bitbucket, with an open source license visible in the About section. It has to show that the project genuinely builds for or runs on QNX 8.0. Build and run instructions state the QNX version, the target and the toolchain.
- **Evidence of QNX use.** The description explains how the project uses QNX and identifies the relevant files, functions, output or demonstration. QNX-specific source and APIs, toolchains, build files, system images and a demonstration on QNX 8.0 are given as examples.
- **Film.** Under three minutes, public on YouTube, showing the project functioning on the device it was built for, without third-party trademarks or copyrighted music.
- **Judging.** A pass or fail first stage, then four equally weighted criteria: technological implementation, design, potential impact, and innovation and AI creativity. The design criterion asks for a complete, coherent product experience.
- **Bonus prizes.** Best use of QNX-specific technologies names native message passing, resource managers, microkernel architecture, startup and boot customization, real-time services and security policies. Best codelab or tutorial needs the address of a tutorial written during the submission period that teaches a task on or for QNX 8.0. A project can win one overall prize, one bonus prize and the community choice prize.
- **Dates.** Submissions close December 15, 2026 at 14:00 Eastern. Judging and community voting run January 15–29, 2027. Winners are announced on or around February 4, 2027. The project has to stay available for testing until judging ends.

## Who this is for · checked 2026-11-23

Each line was read on the publisher's own page in a browser on November 23, 2026. The figures describe trucks driven by people in the United States unless stated. No measured tip-over or load-loss rate for driverless trucks was found.

- **Deaths and injuries.** From 2011 to 2017, 614 workers died in forklift-related incidents in the United States. In 2017 forklifts were involved in 9,050 nonfatal injuries or illnesses with days away from work. [U.S. Bureau of Labor Statistics fact sheet, June 2019](https://www.bls.gov/iif/factsheets/fatal-occupational-injuries-forklifts-2017.htm)
- **How they happen.** Of 170 forklift deaths in the 1991–1992 Census of Fatal Occupational Injuries, the largest class was an overturned truck: 41 deaths, 24%. A worker struck by material accounted for 29, 17%. The data are thirty years old. No newer breakdown by cause was found. [OSHA, Powered Industrial Truck Operator Training; Final Rule, 63 FR 66238, Table 1](https://www.govinfo.gov/content/pkg/FR-1998-12-01/html/98-31283.htm)
- **Driverless trucks have their own safety standard.** ISO 3691-4:2023 gives safety requirements and verification for driverless industrial trucks and their systems. Only the title and the public abstract were read. [ISO 3691-4:2023](https://www.iso.org/standard/83545.html)
- **The market grows.** The International Federation of Robotics counts 117,500 professional service robots sold for transportation and logistics in 2025, 21% more than the year before. The class is wider than driverless trucks. [IFR press release, September 30, 2026](https://ifr.org/ifr-press-releases/news/global-sales-of-professional-service-robots-surge-24-percent)
- **QNX serves it.** QNX lists autonomous mobile robots among its robotics applications. QNX OS for Safety 8.0 is certified by TÜV Rheinland. This project uses the freely licensed QNX SDP 8.0, which is a different product and is not claimed to be certified here. [QNX robotics](https://qnx.software/en/industries/robotics) · [QNX OS and OS for Safety](https://qnx.software/en/software/products-and-solutions/qnx-os-and-os-for-safety)

A research pass also reported a NIOSH alert, a National Safety Council count for 2024, two hospital studies of specimen transport by robot and two further standards. Those pages were not reread for this section and are not cited by the entry.

## QNX references for the scout service · read 2026-11-23

Read in a browser on November 23, 2026. Each line states what the project took from the page.

- **Timers.** A tolerance below the tick, set with `TIMER_TOLERANCE` before the timer is first armed, makes a high-resolution timer and needs the `PROCMGR_AID_HIGH_RESOLUTION_TIMER` ability. `TIMER_PRECISE` has no effect in this release. [timer_settime(), QNX SDP 8.0 library reference](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timer_settime.html)
- **Security policy in an image.** `--secpol=open` runs the system with policy generation and `--secpol=secure` needs a policy. Services get a type with `on -T`, and the generated rules are read from `/dev/secpolgenerate/policy`. [Secpol and policy options](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.security.system/topic/manual/mkqnximage_secpol.html) · [Developing systems with a security policy](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.security.system/topic/manual/tuning.html)
- **Image snippets and options.** The snippet names, the entry syntax and the place of `post_start.custom` in the startup were read from the `mkqnximage` script and templates of the installed SDP, not from a web page.

## Two-wheel balancing

Reviewed on 2026-11-23. The underactuated cart-pole provides the reference for local feedback around an upright equilibrium. The scout uses a rolling axle and a finite wheel-motor reaction on its freely pitching chassis. Its own model parameters determine its pole-placement gains. [MIT Underactuated Robotics, cart-pole dynamics](https://underactuated.mit.edu/acrobot.html) · [Team derivation and measurements](../results/balance-scout/README.md)

The GPU proposal uses the explicit CUDA device in NVIDIA Warp. The public guide shows how initialization identifies CUDA hardware and how each kernel launch selects a device. The archived run identifies the Isaac Sim bundle as Warp 1.17.0 on cuda:0. The linked guide is the separately versioned public reference; launch compatibility was verified against the installed bundle. Consulted 2026-11-24. [NVIDIA Warp basics](https://nvidia.github.io/warp/stable/user_guide/basics.html)

On 2026-11-24 we pinned Three.js r160 for the offline orbitable vehicle viewer. The classic browser distribution can be embedded in a file opened directly from disk. The MIT notice travels with both the source and generated page. Bundled JS SHA-256 is `170c6789f43217c96b3170f4b42fafe135de7f7cd48497a4218f9757ee1d49fa`. [Versioned upstream release](https://github.com/mrdoob/three.js/releases/tag/r160) · [License at r160](https://github.com/mrdoob/three.js/blob/r160/LICENSE)

## QNX references for the LWFC film · read 2026-12-01

Read in a browser on December 1, 2026 (QNX SDP 8.0 documentation; the first page shows "Page updated: November 05, 2026"). Each line states what the film `submission/LoadWise-Factory-Control.mp4` takes from the page. The process names, pids and priorities it shows come from the recorded `pidin` of the registered run `results/lwfc/shift-a-20261201t124203z`, not from these pages.

- **System processes.** Every OS service runs as a standard process except those of procnto, which the page calls "the mandatory microkernel/process manager module". The page lists a native network manager and TCP/IP among such services and says device drivers can be started and stopped as standard processes. The film labels `procnto-smp-instr` as the microkernel and process manager and says that even the network stack is an ordinary process. [QNX 8.0 System Architecture: System processes](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.sys_arch/topic/intro_System_processes.html)
- **io-sock.** The page belongs to the High-Performance Networking Stack (io-sock) User's Guide and calls it "the io-sock networking stack": the `io-sock` command starts it, creates `/dev/socket`, and loads network drivers. The film labels the `io-sock` process in `pidin` as the QNX networking stack. [QNX 8.0 io-sock: Starting io-sock and Driver Management](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.io_sock/topic/start_io-sock.html)

## QNX references for the LWFC security policy floor · read 2026-12-01

Read on December 1, 2026 in the help installed with the QNX SDP 8.0 on the build host, and in its `mkqnximage` option script; the links are the qnx.com paths of those pages and were not opened online. Each line states what the project took from the page. Nothing from the SDP is copied into the repository.

- **Abilities.** `channel_connect`, `pathspace`, `mem_lock`, `priority`, `settypeid`, `io` and `high_resolution_timer` are privileged, and so are `signal` and the `xprocess_*` abilities. `public_channel`, `spawn` and `pgrp` are not. What each one covers:
  - `channel_connect`: connecting to another process's channel whose type ID is not 0.
  - `pathspace`: registering names with `resmgr_attach()`.
  - `priority`: a priority above the unprivileged range.
  - `settypeid`: a type identifier given to `posix_spawn()`.
  - `io`: I/O privileges through `ThreadCtl()`.
  - `high_resolution_timer`: a timer tolerance between 0 and the clock period.
  - `signal`: sending signals (`kill()`, `sigqueue()`) to a process of another user ID. `xprocess_debug`, `xprocess_mem_read` and `xprocess_query`: opening the `/proc/<pid>` files of a process of another user ID. The page gives `xprocess_able`, and the `ThreadCtlExt()` and clock and timer uses of `signal`, `xprocess_debug` and `xprocess_query`, for any other process, with no user-ID condition.
  - io-sock's `network/privport`: binding a privileged port.
  [Abilities, System Security Guide](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.security.system/topic/manual/abilities.html)
- **The policy language.** Types, ability grants (to root only unless `nonroot` is given), `channel connect` rules, `allow_attach` with an optional file-type prefix such as `mount:`, `allow_link` and `derive_type`. [Security policy language](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.security.system/topic/manual/secpol_language.html)
- **Untyped processes.** There is no default security policy. Processes started from the IFS start-up script appear to have type ID 0 and keep only the abilities that the OS assigns by default. By default a channel has the type of the process that creates it; an `allow_attach` rule can give a channel attached to a path another type. [Using security policies](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.security.system/topic/manual/using_security_policies.html)
- **The tools.** `secpolcompile` runs on the host. Its `-m` option makes a mutable policy that can be pushed more than once; without it the policy is immutable. `secpolpush` puts a compiled policy into effect, and the policy must be at `/proc/boot/secpol.bin`. `secpol -Q` queries the current policy identifier. `on -T` starts a process with a type. [secpolcompile](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/s/secpolcompile.html) · [secpolpush](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/s/secpolpush.html) · [secpol](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/s/secpol.html) · [on](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/o/on.html)
- **A policy pushed after boot.** The `secpolmonitor` example compiles a policy after the system boots and installs it with `secpolpush`. Its rules include `type default; allow_attach default /...; allow_link default /...;`. [secpolmonitor](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/s/secpolmonitor.html)
- **The image option.** The SDP's `mkqnximage` option script `opt_secpol` adds `secpol` and `secpolpush` to the image, and a `secpolpush` to its start, only when `--secpol` is not `no`. This was read from the installed script `host/common/mkqnximage/opt_scripts/opt_secpol`, not from a web page.
- **Names and connections.**
  - `name_attach()` registers a name under `/dev/name/local/`. That path space needs no `PROCMGR_AID_PATHSPACE`, but a public channel needs `PROCMGR_AID_PUBLIC_CHANNEL`.
  - `ConnectAttach()` fails with `EPERM` when the channel is private or the process lacks `PROCMGR_AID_CHANNEL_CONNECT`.

  [name_attach()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/n/name_attach.html) · [ConnectAttach()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/c/connectattach.html)
- **Types and abilities at spawn.**
  - A child that gets its type by inheritance also inherits its parent's procmgr abilities.
  - `posix_spawnattr_settypeid()` resets them to those the policy gives the type.
  - `secpol_posix_spawnattr_settypeid()` derives the child's type from the parent's type and a name.
  - A `procmgr_ability()` change is not inherited across a spawn by default (`PROCMGR_AOP_INHERIT_NO`).

  [posix_spawnattr_settypeid()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/p/posix_spawnattr_settypeid.html) · [secpol_posix_spawnattr_settypeid()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.security.system/topic/secpol_posix_spawnattr_settypeid.html) · [procmgr_ability()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/p/procmgr_ability.html)
- **procnto.**
  - `-P` sets the upper end of the unprivileged priority range; above it a process needs `PROCMGR_AID_PRIORITY`.
  - With the default `-bl`, a `procmgr_ability()` call on a locked ability does not fail.
  - `-d` and `-u` set the file-creation masks of the `/proc/<pid>` files.

  [procnto](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/p/procnto.html)
- **/proc.** A process of the same user ID with POSIX access has unrestricted access to another process's `/proc` files. Root has unrestricted POSIX access but needs abilities for processes of other user IDs, and the `xprocess_*` abilities grant that access selectively. [Controlling processes via the /proc filesystem](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.prog/topic/process_proc_filesystem.html) · [The /proc filesystem](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.security.system/topic/manual/proc_directory.html)
- **A name rule without a prefix.** The minimum rules for `secpolgenerate` on a secure system attach `/dev/name/local/_tracelog` with no file-type prefix. [System monitoring using secpolgenerate](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.security.system/topic/manual/using_secpolgenerate_secure_system.html)

*Earlier text of three passages of this section (pushed at `ed6c9d0`, corrected against the local pages after an independent review):* "the links give the same pages on qnx.com"; "`signal` and `xprocess_*`: apply only to processes of another user ID."; "A channel has the type of the process that creates it."

## QNX references for the LWFC policy development guest · read 2026-12-01 and 2026-12-02

Read on December 1 and 2, 2026 in the help installed with the QNX SDP 8.0 on the build host, while the policy development guest `loadwise-lwfc-dev` was set up; the links are the qnx.com paths of those pages and were not opened online. Each line states what the project took from the page. Nothing from the SDP is copied into the repository.

- **sshd under a policy.** With a security policy in force, sshd's privilege-separation child switches to a type derived from sshd's own type with the rule `derive_type sshd_type privsep new_type`. The development guest's sshd add-on (`runtime/lwfc/image/policy/sshd-privsep.secpol`) derives that type from `default`, the type of sshd on a `--secpol=no` image. [sshd](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/s/sshd.html)
- **Changing a process's type.** `procmgr_set_type_id()` fails with `ESECTYPEINVAL` for a type that is not the source type of at least one `allow`, `allow_attach` or `allow_link` rule, and after the change the process's abilities are entirely those its policy type grants. That is why the add-on gives the derived type one rule and the `setgid` and `setuid` abilities for the image's sshd user. [procmgr_set_type_id()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/p/procmgr_set_type_id.html)
- **Connecting to typed channels.** By default a process of any type may connect only to channels of type `default`, and a custom ability must be declared in the policy before a rule can grant it. [Security policy language](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.security.system/topic/manual/secpol_language.html)
- **io-sock's abilities.** io-sock's privileged operations are protected by procmgr abilities, preferably configured by the system integrator's security policy; the abilities page lists `network/privport`, `network/rawsocket`, `network/reuseport`, `network/ipsec` and `network/admin`. The ability `network/jailroot`, which the guest's io-sock required for `lwfc_gw`'s socket, is not on that page: its name comes from io-sock's own log lines on the guest (`results/lwfc-dev-guest/smoke-1/commands.jsonl` and `smoke-2/slog2info.txt.gz`). [Privilege control, io-sock](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.io_sock/topic/overview_Abilities.html) · [Abilities, System Security Guide](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.security.system/topic/manual/abilities.html)
