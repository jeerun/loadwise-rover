# Record a native QNX proof

The QNX target owner runs this tool after building the project with the selected SDP compiler and independently verifying the guest's console IP and SSH host key. The runner uses the existing account, trusted host keys and OpenSSH public-key authentication in batch mode. Supply a literal IPv4 address. Private keys remain with OpenSSH. The generated guest needs a writable, executable /tmp, an SFTP subsystem, a POSIX shell, the QNX timeout utility and the permissions described in the [native session runbook](QNX_RUNTIME.md). QNX provides timeout through toybox. [QNX timeout reference](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/t/timeout.html)

## Run from the build checkout

Use the full commit that built the nine executables. Keep the q++ version, target and complete compiler transcript with the build. Use --build-log to put its SHA-256 into the receipt. The runner verifies that every listed build source is tracked at the declared revision and agrees with the current checkout. It reports exact hashes for the deployed binaries. The owner supplies the association between the build and that revision. Retain the compiler transcript for independent review.

The following PowerShell command is prepared for the real guest. Set the shell variables to the address and account the target owner has already verified. A custom SSH port or existing private key can be selected with --ssh-port or --identity-file. The build directory comes from runtime/build.py --qnx-target. Run from the repository root with a fresh output path.

~~~powershell
$builtRevision = git rev-parse HEAD
.\.venv\Scripts\python.exe runtime/target_proof.py --guest $guestIPv4 --user $guestAccount --arch x86_64 --bundle build/gcc_ntox86_64 --source-revision $builtRevision --build-log build/qnx-compiler.txt --out results/native-trial-001 --dock
~~~

Omit --build-log if the transcript is retained separately. Select aarch64 only for a matching gcc_ntoaarch64le build and verified ARM64 guest. The project currently targets an x86-64 VirtualBox guest. The runner requires an existing trusted host-key entry for the supplied IP and port. If an SSH key has changed, the target owner must confirm it against the guest console through their normal SSH setup.

## Proof sequence and receipts

1. Validate each named ELF's class, byte order and machine. Check the two fixture files against the reviewed checkout. Query only uname -s, -r, -m and -p over SSH. The OS must be QNX 8.x and the processor must match the selected target. QNX distinguishes the hardware name from the processor architecture. [QNX uname reference](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/u/uname-target.html)
2. Create an owner-only, unique /tmp/run-lw-* directory on that guest. Transfer nine project executables and two fixture files. Download those files to a temporary host directory and compare all eleven SHA-256 digests before granting execute permissions. The guest directory remains available for owner inspection.
3. Record Hello QNX and six legacy governor decisions covering normal motion, a speed limit, braking, separate stale inputs and invalid data. Check the two protocol suites and the six-line route/steering corpus. For that corpus the maximum absolute numeric discrepancy permitted is 1e-8, and categorical outputs must agree with the committed host reference.
4. Execute the reply-blocked timeout fixture. Require its marker proving receipt before the server stalls, a matching ETIMEDOUT, and 80–500 ms measured on the guest. Execute the receiver supervision fixture. Retain both the forced pre-READY receiver failure and the actual termination of the live receiver. These checks exercise distinct failure mechanisms. [Fixture and supervision design](QNX_RUNTIME.md#native-isolation-and-timing)
5. With --dock, launch the deployed LW1 governord on the supplied guest IP and an ephemeral UDP port. Its READY marker must contain this run ID, qnx-pulse and distinct governor/receiver PIDs. The host runs the existing external 1-D mission against that endpoint. Require all four recorded predicates, including bounded stopping clearance of 0.25–0.42 m at ≤0.03 m/s, and preserve its original integration.json and trace.csv. A guest-side 24-second timeout bounds the service lifetime, with two more seconds before a forced kill. The host separately bounds each SSH operation. This is an ordinary docking mission. Producer-loss or guest-freeze claims need a separate moving fault trial with target-side evidence.

Open proof.json even when the process exits nonzero. It records each completed step, host elapsed seconds, configured timeout, available exit code, validated identity, run ID, actual native program output and binary digests. SSH/SFTP failures use diagnostic categories to avoid publishing private machine or account information. A target-side timeout and the guest's own elapsed_ms use the guest clock. SSH round-trip times use the host monotonic clock. The optional dock's CSV correlates the host, simulation and governor clocks through session, sequence and tick. Each attempt uses new local and remote directories. No previous proof is overwritten.

## Verification available before guest access

On Windows, the following offline tests passed. They reject an incompatible executable before any subprocess, a non-QNX identity before remote directory creation, a mismatched architecture or release, sensitive transport diagnostics and incorrect reference outputs.

~~~powershell
.\.venv\Scripts\python.exe -m unittest -v runtime.test_target_proof
~~~

The actual Windows host governor and route CLI matched the runner's six legacy cases and six reference route/steering decisions. An empty bundle returned exit 1 before issuing any command. Reusing its output directory returned exit 2 and preserved the receipt. Windows OpenSSH's offline configuration expansion accepted strict host-key checking and batch mode. Native toolchain, guest execution and target docking require a real trial receipt.
