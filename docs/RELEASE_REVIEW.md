# Private release review

**Owner decision before public visibility.** On November 27, 2026 the integration line at `84f67d6` held 329 commits. One consumer-provider email address appears as the Git author of 32 of them. All 32 are GitHub web-interface "Merge pull request" commits from November 23, committed by GitHub, and the private default branch already contains them. Publishing the existing history would disclose the address. The owner can accept that disclosure or authorize a separate public snapshot with an approved public author identity, preserved MIT attribution, the original evidence, and a manifest identifying the private source revision. Tracked receipts and documents cite commit SHAs from this history, so a snapshot with new history would leave those citations pointing at commits the public repository lacks. Turning on GitHub's private commit email setting before any further web merge keeps the count from growing. The private collaboration history can remain intact.

## Reproduce the file review

Run from the intended release checkout after fetching the private refs to be reviewed. The commands are read-only. The optional second form prints paths for classification and omits matching text and contact values.

```powershell
.\.venv\Scripts\python.exe scripts/release_audit.py
.\.venv\Scripts\python.exe scripts/release_audit.py --paths
```

**Rerun on November 27, 2026.** The scan covered the integration checkout at `64d47624311a59a7e049f024e1e9c0cfc977054b`: 8,096 tracked files, 4,775,417,582 bytes and no nonignored new files. It also read 10,219 historical file blobs and 337 commits across 104 local refs. The largest file is `submission/LoadWise-Rover.html` at 99,618,078 bytes, 5.0 MiB under GitHub's 100 MiB per-file limit. 111 working files exceed the 10 MiB review threshold, and 94 gzip journals expand beyond the scanner's 32 MiB inspection window. The working files and the historical blobs had zero private-key blocks, credential tokens, assigned secrets, embedded URL logins, authorization headers, license keys, registration fields, SSH public keys, credential file names or executable and SDK image names. The remaining hits were classified by path, without printing matched text:
- Email-shaped strings in 9 working files: NumPy matrix products such as `R@np.array` in eight Isaac bridge scripts, and the scanner's own exemption list. Another 74 files hold OpenSSH algorithm identifiers.
- User home paths: the offline practice-visibility receipt named a Windows user directory in four file URLs. That checkout prefix is now redacted. One hit remains in `scripts/stage_judge_site.py`, whose privacy guard lists the workstation's user name among its forbidden markers. 35 reachable blobs, including earlier versions of that receipt, contain user home paths. Only a history rewrite would remove them.
- Commit messages: 22 messages across all local refs contain email-shaped text. On the integration line at the scanned revision, 18 commits carry it, all in the `noreply` co-author trailer.
- Other: 3 project ZIP archives and 6 PNG charts whose only metadata chunk is the `Software` text keyword.

On November 23, 2026, the work-in-progress checkout based on `efcf9f4cad1ec71254e19067c0ff70285e1d06a1` had 881 tracked files and 38 nonignored new files, including this note. The scan also read 835 distinct historical file blobs across 34 local refs and 38 reachable commits, including commit/tag message checks. The largest working or historical file was 156,798 bytes. The local review threshold was 10 MiB per file. All 34 working-tree gzip journals were inspected after expansion.

The scan found zero private-key blocks, recognized provider secrets, embedded URL logins, executable or SDK image formats, registration documents or user home paths in the reviewed working files. Email-shaped hits in project code and evidence were OpenSSH algorithm identifiers. The scanner also contains public Git hosting service addresses as classifiers. All eight project screenshots had readable Windows OCR text with zero hits for the tested email, user-path and credential patterns, and no text/EXIF metadata chunks. Pattern matching and OCR do not establish rights or detect every possible disclosure. The 3,894,941-byte, 162-second candidate MP4 is Git-ignored and matched its tracked digest. [Scanner](../scripts/release_audit.py) · [Candidate receipt](../results/console_acceptance/native/video.json) · [Assets, licenses and provenance](ASSETS.md)

## Submission preparation

An earlier media review selected the 161-second English cut `loadwise-rover-judges.mp4`. It uses one correlated QNX campaign for the opening policy comparisons, shows every paired time difference and retains the offset case where adaptive took longer. The 162-second first cut remains as a rehearsal. The current robot-motion cut is included in the private source tree. [Current submission handoff](../submission/HANDOFF.md) [Earlier video receipt](../results/console_acceptance/native/judges-v2.json) · [Review and playback](DEMO.md)

The project owner can prepare a local ZIP from a reviewed commit with the following command. Run it from that Git checkout and choose a fresh output filename in an existing directory. The packager exports committed project files, checks the ZIP's CRCs and embedded source revision, and executes the native-evidence verifier from an independent extraction. The ZIP carries no Git author history. An eventual public repository can start at a reviewed snapshot using an owner-approved public identity. When rebuilding from such a new Git history, record its own build revision and preserve the original receipts for comparison.

```powershell
.\.venv\Scripts\python.exe scripts/package_source.py build/review-source.zip
```

For the earlier v2 handoff, the generated source archive was stored under `assets/local/loadwise-rover-source.zip`. Its source commit and SHA-256 are recorded in the adjacent `loadwise-handoff.json` after final private-main verification. An owner-approved public repository and YouTube URL are still required for the actual entry.

The official rules checked on November 23 list December 15, 2026 at 19:00 UTC as the deadline. The team representative selects Robotics & Medical, supplies the English description, and provides a public repository with a detectable open-source license, functional assets, build/run instructions, actual QNX version, target and toolchain. Judges need free access through the end of judging on January 29. Keep the tested VirtualBox target named explicitly and preserve the SDK entitlement instructions. Include the GuardianLab starter attribution and distinguish the hackathon additions. [Official rules, sections 1, 3–4](https://qnx.devpost.com/rules) · [Native proof](QNX_INTEGRATION_GATE.md) · [MIT license](../LICENSE)

The public YouTube video should run under three minutes and show the working target. The owner still needs to review rights for the narration and any third-party marks or other material, then instruct publication and submission. The rules first screen for fit and substantive QNX use, then assess implementation, design, impact and innovation/AI creativity with equal weight. The private candidate and judging brief show the actual target, physical experiment, product workflow and measured tradeoff. [Official rules, sections 4, 6–7](https://qnx.devpost.com/rules) · [Event overview](https://qnx.devpost.com/) · [Judging brief](JUDGES.md) · [Demo](DEMO.md)
