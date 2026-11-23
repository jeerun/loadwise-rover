# Record a native QNX proof

The QNX target owner runs this tool after building the project with the selected SDP compiler and independently verifying the guest's console IP and SSH host key. The runner uses the existing account, trusted host keys and OpenSSH public-key authentication in batch mode. Supply a literal IPv4 address. Private keys remain with OpenSSH. The generated guest needs a writable, executable /tmp, an SFTP subsystem, a POSIX shell, the QNX timeout utility and the permissions described in the [native session runbook](QNX_RUNTIME.md). QNX provides timeout through toybox. [QNX timeout reference](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/t/timeout.html)

## Run from the build checkout

Use the full commit that built the nine executables. Keep the q++ version, target and complete compiler transcript with the build. Use --build-log to put its SHA-256 into the receipt. The runner verifies that every listed build source is tracked at the declared revision and agrees with the current checkout. It reports exact hashes for the deployed binaries. The owner supplies the association between the build and that revision. Retain the compiler transcript for independent review.

The verified Windows build of revision f2413c10cdd758842cfff756c0c537591a55918b produced nine x86-64 executables with QNX q++ GCC 12.2.0. The SDK readelf identified /usr/lib/ldqnx-64.so.2 as the interpreter for every executable. [Compiler transcript](../results/qnx_crossbuild/compiler.txt) · [File hashes and dependencies](../results/qnx_crossbuild/build.json)

Revision 8be76ca62501e6b13e21f93643dcc7fd6b871168 updates the protocol test harness to allow two binary64 ULPs when comparing non-dyadic input literals across text conversions. The acceptance for exact stops, intervention reasons, state ordering and time limits stays exact. The LW1 and LW2 daemon SHA-256 digests matched their first builds. The revised build includes a separately compiled optional executable for the original 124-check suite. [Rebuild transcript](../results/qnx_crossbuild/native-check-fix/compiler.txt) · [Exact build inputs and output digests](../results/qnx_crossbuild/native-check-fix/build.json)

From a sourced SDP cmd.exe, build the optional tenth executable alongside runtime/build.py output. This command was verified on Windows.

~~~bat
q++ -Vgcc_ntox86_64 -std=c++17 -D_QNX_SOURCE -O2 -Wall -Wextra -Iinclude src/governor.cpp tests/governor_tests.cpp -o build/gcc_ntox86_64/governor_tests
~~~

Use the following PowerShell command with the verified guest. Set the shell variables to the verified guest address, authorized account, existing OpenSSH identity path and per-image known_hosts file. A custom SSH port or existing private key can be selected with --ssh-port or --identity-file. The build directory comes from runtime/build.py --qnx-target. Run from the repository root with a fresh output path.

~~~powershell
$builtRevision = "8be76ca62501e6b13e21f93643dcc7fd6b871168"
.\.venv\Scripts\python.exe runtime/target_proof.py --guest $guestIPv4 --user $guestAccount --arch x86_64 --bundle build/gcc_ntox86_64 --source-revision $builtRevision --identity-file $identity --known-hosts $imageKnownHosts --qnx-ssh-sha2 --build-log results/qnx_crossbuild/native-check-fix/compiler.txt --out results/native-repeat-001 --starter-suite --dock --faults
~~~

Supply the actual build revision and transcript for future builds. --known-hosts selects a per-image file whose entry must match this IP and SSH port. The runner checks the matching public-key entry offline and disables global known_hosts fallback on all transfers and sessions. Omitting the option selects the default trusted OpenSSH files. Omit --build-log if the transcript is retained separately. Select aarch64 only for a matching gcc_ntoaarch64le build and verified ARM64 guest. The project currently targets an x86-64 VirtualBox guest. The runner requires an existing trusted host-key entry for the supplied IP and port. If an SSH key has changed, the target owner must confirm it against the guest console through their normal SSH setup.

The Windows target owner observed Corrupted MAC with the default UMAC negotiation to the generated guest. The --qnx-ssh-sha2 option selects AES-256-CTR and HMAC-SHA2-256-ETM for every SSH and SCP call. The target owner verified this combination with a real authenticated QNX connection. Use the default algorithm negotiation for images where it works.

## Proof sequence and receipts

1. Validate each named ELF's class, byte order and machine. Check the two fixture files against the reviewed checkout. Query only uname -s, -r, -m and -p over SSH. The OS must be QNX 8.x and the processor must match the selected target. QNX distinguishes the hardware name from the processor architecture. [QNX uname reference](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/u/uname-target.html)
2. Create an owner-only, unique /tmp/run-lw-* directory on that guest. Transfer nine project executables and two fixture files. Download those files to a temporary host directory and compare all eleven SHA-256 digests before granting execute permissions. The guest directory remains available for owner inspection.
3. Record Hello QNX and six legacy governor decisions covering normal motion, a speed limit, braking, separate stale inputs and invalid data. With --starter-suite, run the optional original 124-check executable on the authenticated guest and require exit 0. Its historical output contains the literal “host only” on all platforms. Use the QNX identity, deployment digest and actual exit to attribute execution. Check the two protocol suites and the six-line route/steering corpus. For that corpus the maximum absolute numeric discrepancy permitted is 1e-8, and categorical outputs must agree with the committed host reference.
4. Execute the reply-blocked timeout fixture. Require its marker proving receipt before the server stalls, a matching ETIMEDOUT, and 80–500 ms measured on the guest. Execute the receiver supervision fixture. Retain both the forced pre-READY receiver failure and the actual termination of the live receiver. These checks exercise distinct failure mechanisms. [Fixture and supervision design](QNX_RUNTIME.md#native-isolation-and-timing)
5. With --dock, launch the deployed LW1 governord on the supplied guest IP and an ephemeral UDP port. Its READY marker must contain this run ID, qnx-pulse and distinct governor/receiver PIDs. The host runs the existing external 1-D mission against that endpoint. Require all four recorded predicates, including bounded stopping clearance of 0.25–0.42 m at ≤0.03 m/s, and preserve its original integration.json and trace.csv. A guest-side 24-second timeout bounds the service lifetime, with two more seconds before a forced kill. The host separately bounds each SSH operation. This is an ordinary docking mission. Producer-loss or guest-freeze claims need a separate moving fault trial with target-side evidence.

6. With --faults, start a separate LW1 process and client, using the receipt run ID suffixed with -f and a separately allocated UDP port. The host executes the existing fault schedule, including an actual host planner process termination and restart, stale observations, delayed commands, a host pause, and operator rearm. At tick 325 the host deliberately disconnects the link to the live external governor. The fault-specific READY, integration.json, trace.csv and file digests identify this trial independently from the dock.

Open proof.json even when the process exits nonzero. It records each completed step, host elapsed seconds, configured timeout, available exit code, validated identity, run ID, actual native program output and binary digests. SSH/SFTP failures use diagnostic categories to avoid publishing private machine or account information. A target-side timeout and the guest's own elapsed_ms use the guest clock. SSH round-trip times use the host monotonic clock. The optional dock's CSV correlates the host, simulation and governor clocks through session, sequence and tick. Each attempt uses new local and remote directories. No previous proof is overwritten.

## Verification available before guest access

On Windows, the following offline tests passed. They reject an incompatible executable before any subprocess, a non-QNX identity before remote directory creation, a mismatched architecture or release, sensitive transport diagnostics and incorrect reference outputs. Two additional pinning tests reject missing/empty files and a wrong-port entry, then verify that the actual OpenSSH configuration selects a supplied file whose path includes spaces. The decimal regression accepts a one-ULP difference in the CLEAR nominal and rejects a three-ULP difference or a nonzero stop command. The recorder also finalizes unexpected host exceptions before propagating them, preserving the exception class and finish time in the receipt. Nine offline tests passed.

~~~powershell
.\.venv\Scripts\python.exe -m unittest -v runtime.test_target_proof
~~~

The actual Windows host governor and route CLI matched the runner's six legacy cases and six reference route/steering decisions. An empty bundle returned exit 1 before issuing any command. Reusing its output directory returned exit 2 and preserved the receipt. Windows OpenSSH's offline configuration expansion accepted strict host-key checking and batch mode. Trial04 records actual native execution, docking and fault qualification. [Full gate with retained attempts](QNX_INTEGRATION_GATE.md) · [Guest and closed-loop receipt](../results/qnx_native/trial04/proof.json)

## Dedicated VM freeze fixture

Run this only in the target owner's exclusive session. Supply the precise UUID of the dedicated project VM. The program verifies the authenticated QNX identity and deployed route_governord SHA-256 against the prior proof, then matches the Ethernet address of the guest's IPv4 interface to that exact registered running VM. The receipt records successful identity checks and omits network and machine identifiers. The QNX networking guide documents the address fields used for the match. [QNX interface example](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.io_sock/topic/start_io-sock.html)

~~~powershell
.\.venv\Scripts\python.exe runtime/freeze_fixture.py --vm-uuid $projectVmUuid --proof results/qnx_native/trial04/proof.json --guest $guestIPv4 --user $guestAccount --identity-file $identity --known-hosts $imageKnownHosts --out results/qnx_freeze/repeat01
~~~

The LW2 service operates a straight, finite 1-D host model on a 20 ms step. Once the rover is moving, a separate host process calls VBoxManage controlvm pause and verifies the paused state. After 1.2 seconds it resumes the same VM in a finally block and checks that it is running. The parent process independently checks restoration on exit. The host actuator and UDP sender keep running throughout. Seven predicates require continued state sends, expiry with positive measured speed, finite braking to rest while paused, no newer guest decision during that expiry, a renewed authorization requirement after resume, and restored motion with a fresh generation. The trace, packet journal, pause-window times and verified guest process receipt allow independent review. VM freeze timings use the host monotonic clock. [Oracle VirtualBox command reference](https://docs.oracle.com/en/virtualization/virtualbox/7.2/user/vboxmanage.html)

Offline unit checks exercise a mismatched VM UUID or network interface, an already-paused machine and restoration after an ambiguous pause result. A host power loss can interrupt the fixture and its cleanup process. If they report an unverified final state, the target owner can inspect the same UUID and issue the documented controlvm resume command if it is still paused.
