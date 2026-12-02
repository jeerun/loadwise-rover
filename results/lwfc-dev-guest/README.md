# LWFC policy development guest: session records

**Demonstration, not registered.** These are the redacted records of one session on `loadwise-lwfc-dev`, the separate QNX 8.0 policy development guest that [lwfc_image.py](../../runtime/lwfc/lwfc_image.py) builds and drives ([its README](../../runtime/lwfc/image/README.md)), recorded on 2026-12-01 and 2026-12-02 (host UTC). The integration orchestrator was the single guest-session owner and ran every command; these files are its records, passed through a redaction filter. Nothing here is registered evidence, and no figure here is compared with those of the 18 registered runs of [results/lwfc](../lwfc/README.md), which ran on the evidence guest `rover-8.0.6-v1` (`loadwise-rover`) without a policy and remain the evidence for control behaviour; their `controller/slog2info.txt` captures are only searched for one refused system message (below). *Earlier text (before the review of the development guest records):* "Nothing here is registered evidence, and nothing here is compared with the 18 registered runs of [results/lwfc](../lwfc/README.md), which ran on the evidence guest `rover-8.0.6-v1` (`loadwise-rover`) without a policy and remain the evidence for control behaviour." That guest and the scout guest were not used in this session.

[check_dev_guest.py](../../runtime/lwfc/image/check_dev_guest.py) checks every file and every figure below against the records (see [Check](#check)).

## The guest

The guest identified itself as `QNX 8.0.0 x86pc loadwise-lwfc-dev` before every push (`uname -s`, `-r`, `-m` and `-n` in all 7 push records). It is a VirtualBox VM: in checkpoint A, the first three lines of `pidin info`, all that each batch printed (`head -n 3`), named `Processor1` in 21 of 21 batches and reported `FreeMem:856MB/1023MB` at the first. Those lines do not give the number of processors. It boots the image that lwfc_image.py built at commit 7c43863: all 7 push records name the same preparation (`prepared_sha256` `a42c235e344f7887c652ee62a95ec70b8bc4accdb548ad2d06a8d463fff7eda0`) and build receipt (`build_receipt_sha256` `7a1d5a5a461270a968dd6089b72cdadefcc5d5bef76766deb817fe8f6cc680c0`), with `autostart` false. Those receipts stay in the session folder outside Git. lwfc_image.py builds only `mkqnximage --secpol=no` images, and `push` refuses an image that carries a policy of its own.

**Clocks.** Host UTC: `started_utc` and `finished_utc` of the push records, `host_utc` of `commands.jsonl`. These stamps have a resolution of one second, and the records do not say whether `host_utc` was taken when a command was sent or when it returned; the checker only requires them not to go backwards along the timeline. Host monotonic: `sent_ns` and `done_ns` of the push records; `host_ns_since_start`, `ssh_ms` and `scp_ms` of `normal-use.jsonl`; `host_seconds` of `commands.jsonl`. Host CPU time of the VM's process: `vbox_cpu_s_before` and `vbox_cpu_s_after`. Guest UTC: `date`, `saved-utc.txt`, the `BootTime` of `pidin info` and the slog2 time stamps. Guest CLOCK_MONOTONIC in ms: the third field of every `LWFC1` line. No time of one clock is subtracted from a time of another; host UTC stamps are only put in order.

## The pushes

The guest-session owner compiled every policy on the host with `secpolcompile -m -o <file>` of the QNX SDP 8.0, the two base texts first and then the push's add-ons in the order of the table, twice, to identical bytes. No compiled policy is in the repository, only its digest. Each push ran `lwfc_image.py push --mutable`: identity, copy, read back, `secpol -Q`, `ln -sPf <copy> /proc/boot/secpol.bin`, `secpolpush`, `secpol -Q`.

| Push | Record in `pushes/` | Add-ons after the two base texts | Bytes | Policy id | `secpol -Q` before | After the push |
|---:|---|---|---:|---|---|---|
| 1 | `push-p1-single-mutable-20261201t235718z.json` | none | 768 | `0x78e57ccd` | `0x00000000` | ssh exit 255; console: `0x78e57ccd` |
| 2 | `push-p1-single-sshd-mutable-20261202t000312z.json` | `sshd-privsep.v1.secpol` | 864 | `0x1250f1cf` | `0x00000000` | ssh exit 255; console (transcribed): `0x1250f1cf` |
| 3 | `push-p1-single-sshd2-mutable-20261202t000429z.json` | `sshd-privsep.v2.secpol` | 928 | `0x00425593` | `0x00000000` | ssh exit 255; console (transcribed): `0x00425593` |
| 4 | `push-p1-single-sshd3-mutable-20261202t000537z.json` | `sshd-privsep.secpol` | 976 | `0x58b11708` | `0x00000000` | `0x58b11708` |
| 5 | `push-p1-single-sshd3-probes-mutable-20261202t001635z.json` | `sshd-privsep.secpol`, `lwfc-probes.secpol` | 1184 | `0x5a15c85e` | `0x58b11708` | `0x5a15c85e` |
| 6 | `push-p1-single-sshd3-probes-gw-mutable-20261202t001834z.json` | `sshd-privsep.secpol`, `lwfc-probes.secpol`, `lwfc-gw-socket.secpol` | 1216 | `0x2e60b298` | `0x5a15c85e` | `0x2e60b298` |
| 7 | `push-p1-single-sshd3-probes-gw-mutable-20261202t002138z.json` | as push 6 | 1216 | `0x2e60b298` | `0x00000000` | `0x2e60b298` |

| Push | File | SHA-256 of the file and of the copy read back from the guest |
|---:|---|---|
| 1 | `p1-single-mutable.bin` | `93735841e2b1d22176e626213918ae6dcf18efe03b60ca0e4c8bc1ad836838eb` |
| 2 | `p1-single-sshd-mutable.bin` | `55ef0cd551efedd50c4eca35522858aa65f550b31238da3e554e311960f3f9b8` |
| 3 | `p1-single-sshd2-mutable.bin` | `c7bd5dfe8f2d7d4f7f4ad2e0d5e08aa39aea67f3dc8da6ce29ccb3b11cbf0b07` |
| 4 | `p1-single-sshd3-mutable.bin` | `e96d13e57522cd7239af5f076f548725265c4beff1ef0cbf3dcc1d41d32bea42` |
| 5 | `p1-single-sshd3-probes-mutable.bin` | `59d4c3e6c9ec6e80206640e325264aeffb548e8fa0dc6aa45df39012053a71e8` |
| 6 | `p1-single-sshd3-probes-gw-mutable.bin` | `854a258918b973fcb2bd3e20502025f01100fcad01d423400018bb8649a2757d` |
| 7 | `p1-single-sshd3-probes-gw-mutable.bin` | `854a258918b973fcb2bd3e20502025f01100fcad01d423400018bb8649a2757d` |

The source texts, with the LF SHA-256 that the checker compares with each repository file:

| Text | Repository path | LF bytes | LF SHA-256 | Pushes |
|---|---|---:|---|---|
| `default-permissive.secpol` | `runtime/lwfc/policy/default-permissive.secpol` (branch lwfc/policy-floor) | 958 | `04669acff3ad15e3fe72952942c7a3811d670d17f47b17900c02ab67dce3c3fd` | 1 to 7 |
| `lwfc-single.secpol` | `runtime/lwfc/policy/lwfc-single.secpol` (branch lwfc/policy-floor) | 2814 | `f4a86986c1772b7decbdc8455cf52979e85f6ee907d27c115acf8c821eb7a0d4` | 1 to 7 |
| `sshd-privsep.v1.secpol` | `results/lwfc-dev-guest/policy-history/sshd-privsep.v1.secpol` | 889 | `9e88f67f5d96c6de71364248ce9d86814a37c5256d083aee80db7fe20b90f13a` | 2 |
| `sshd-privsep.v2.secpol` | `results/lwfc-dev-guest/policy-history/sshd-privsep.v2.secpol` | 1412 | `b7933c609466535795defd9a917fa11966a04b545aec4bef9a5aeb866e989eb3` | 3 |
| `sshd-privsep.secpol` | `runtime/lwfc/image/policy/sshd-privsep.secpol` | 1865 | `137f3966438d8f10bdcbf09035e19a5d4187e57c83e408a9acf0c584bf66858c` | 4 to 7 |
| `lwfc-probes.secpol` | `runtime/lwfc/image/policy/lwfc-probes.secpol` | 1070 | `a0e3a7753060ded1bfa63da0b28e3727323867aaa0b6fe6cec23fafd998b9948` | 5 to 7 |
| `lwfc-gw-socket.secpol` | `runtime/lwfc/image/policy/lwfc-gw-socket.secpol` | 1326 | `76ba731af3b4d2b6caf1e02e102224383b0fd42f02e49d51ca3381609868f4eb` | 6, 7 |

The two base texts belong to the policy floor on branch lwfc/policy-floor, whose compile receipt `results/lwfc-policy/compile-receipt.json` binds them; the file of push 1 is that receipt's `p1-single-mutable`. The last version of the sshd add-on and the other two add-ons are in [runtime/lwfc/image/policy](../../runtime/lwfc/image/policy/); the first two versions of the sshd add-on are kept here in `policy-history/`, byte for byte as pushed.

The records of pushes 1 to 3 carry the outcome that lwfc_image.py wrote at commit 7c43863, `pushed; secpol -Q reported no policy id in the SDP 8.0 format`, and are kept as recorded. The tool now records such a push as one whose policy could not be read back over SSH because the next SSH login failed.

## The session in order

- **Push 1**, the two base texts alone: `secpol -Q` before the push read `policy id:0`; the link and `secpolpush` succeeded, and the next SSH login, `secpol -Q` after the push, exited 255. Through the VM console the guest-session owner then wrote these files into `/tmp` and fetched them after a reboot: at `Wed Dec  2 00:00:39 GMT 2026` guest UTC (`checkpoint-a/saved-utc.txt`), `secpol -Q` read `policy id:78e57ccd` (`checkpoint-a/secpol-Q.txt`), so the kernel held the pushed policy; `pidin -f a_n` listed 21 processes, 21 of them without a type (`checkpoint-a/pidin-types.txt`); and slog2 (`checkpoint-a/slog2info.txt.gz`) holds 3 sshd-session lines `fatal: unable to resolve privilege separation type:Security type invalid [preauth]`, at 23:57:22.969, 23:57:49.115 and 23:58:00.637 guest UTC. The QNX 8.0 sshd page says that with a policy in force the privilege separation child of sshd takes the type that a `derive_type <sshd's type> privsep <new type>` rule names, and neither base text has such a rule. A reboot (`mkqnximage --stop`, then `--run`) cleared the policy: push 2 read `policy id:0` before it.
- **Push 2**, adding `sshd-privsep.v1.secpol` (`derive_type default privsep sshd_privsep_t;`, since sshd runs without a type on this image): the next SSH login failed again. The console, transcribed from a screenshot that is kept outside Git because it shows host-only addresses, read `policy id:1250f1cf` and `fatal: procmgr_set_type_id failed:Security type invalid [preauth]`. The QNX 8.0 procmgr_set_type_id page gives ESECTYPEINVAL for a type that is not the source type of at least one allow, allow_attach or allow_link rule. Reboot.
- **Push 3**, with `sshd-privsep.v2.secpol` instead, which adds `allow sshd_privsep_t default:channel connect;`, a rule that restates what the policy language allows every type: the login failed again, and the console (transcribed) read `policy id:425593` and `fatal: setgroups: Operation not permitted [preauth]`. Reboot.
- **Push 4**, with `sshd-privsep.secpol`, the third version, instead, which adds `setgid: 15` and `setuid: 15` for `sshd_privsep_t`, for root only: the user and group sshd drops to, as the text records them from the image's passwd and group files. `secpol -Q` after the push, over a new SSH login, read `policy id:58b11708`.
- **Checkpoint A**, ten minutes of normal use under that policy (`checkpoint-a/normal-use.jsonl`): 21 batches, started at 0.015 s to 600.000 s on the host monotonic clock (`host_ns_since_start`), each within 0.015 s of a multiple of 30 s. Each batch was a new SSH login that ran a batch of commands, followed by an scp round trip of a file. ssh exited 0 in 21 of 21 batches (375 to 469 ms), the copy came back equal in 21 of 21, stderr was empty in 21 of 21, and `secpol -Q`, the first line of every batch, read `policy id:58b11708` in 21 of 21. The tenth line, which the guest-session owner's batch printed as the number of sshd `fatal` lines in slog2, was `0` in 21 of 21; the batch's command text is not part of the record. The guest's `date` went from `Wed Dec  2 00:06:07 GMT 2026` to `Wed Dec  2 00:16:08 GMT 2026`, with `BootTime:Dec 02 00:05:28 UTC 2026` in 21 of 21 batches. The host CPU time of the VM's process went from 5.8125 s before the first batch to 38.609375 s after the last: 32.8 s. A virtual processor that spun through those ten minutes would have used about one host CPU second per second; the record shows nothing of the kind.
- **Push 5**, adding `lwfc-probes.secpol`: `secpol -Q` read the policy of push 4 before and the new one after, so a mutable policy was replaced at runtime.
- **smoke-1** (`smoke-1/`), the set started under the policy of push 5: `secpol -Q` read `policy id:5a15c85e` before the start and again before push 6. The start command, run in a subshell under `nohup` (`commands.jsonl`; the address after `--bind` is redacted), was `on -T lwfc_t /system/bin/lwfc_super --run-id smoke-1 --bin-dir /system/bin --run-dir /tmp/lwfc-smoke-1 --port 47210 --bind <ipv4> --duration-s 300`. In `super.out`: `START`, then `LOCKDOWN` with `denied_root_abilities=23` and `result=0`; `READY` from lwfc_traffic, lwfc_cell.door_f, lwfc_cell.lift_w, lwfc_cell.conveyor_b and lwfc_statusd, none from lwfc_gw. lwfc_gw logged `ERROR lwfc_gw <pid> socket,errno=1` at attempts 1, 2 and 3, then `OUT_OF_SERVICE` with `clear_with=SIGUSR1`, and io-sock logged `check_ability: client pid=<pid> rejected for ability=network/jailroot` for each of those 3 pids (the slog2 excerpt of the second command). `pidin -f a_n` then listed 6 processes of type `lwfc_t`, none of them lwfc_gw, and `proc/boot/pidin` without a type.
- **Push 6**, adding `lwfc-gw-socket.secpol` (`ability network/jailroot;` and `allow lwfc_t self:ability { network/jailroot };`) while the set of smoke-1 ran. `kill -USR1` of lwfc_super gave `RESET` with `latches_cleared=1`; lwfc_gw was spawned again at attempts 4, 5 and 6, and io-sock rejected each of those 3 pids for network/jailroot again (`smoke-2/slog2info.txt.gz`), so it was latched out of service again. These lwfc_gw processes are children of the lwfc_super that took its type under the policy of push 5, and they inherit its abilities, which were fixed when it took that type: a re-push does not reach a running set, which needs a restart (as smoke-2 did). That `kill -USR1` came after this push rests on the guest-session owner's account that the commands ran one after another: the one-second host UTC stamps of the push record and of `commands.jsonl` do not establish that order by themselves. `kill` of lwfc_super then stopped lwfc_statusd, lwfc_cell.conveyor_b, lwfc_cell.lift_w, lwfc_cell.door_f and lwfc_traffic in that order, each with `EXIT` and `status=exit:0`, then `END`; `pidin -f a_n | grep -c lwfc_` printed `0`.
- **smoke-2** (`smoke-2/`), a new set under the policy of push 6: `secpol -Q` read `policy id:2e60b298` before the start (`--duration-s 900`). `START`, then `READY` from all 6 children, lwfc_gw with `udp_port=47210,bind=one_interface`; `pidin -f a_n` listed 7 processes of type `lwfc_t`, and no io-sock rejection names smoke-2's lwfc_gw (pid 7282718). Probes that read `/dev/lwfc/fleet` (the second command): untyped root shell: `exit=0` with the table; on -T lwfc_probe_t: `exit=1`; on -T lwfc_probe_peer_t: `exit=0` with the table; on -u 732:732 (untyped, not root): `exit=1`. stderr holds 2 lines `cat: /dev/lwfc/fleet: Operation not permitted`, one for each of the 2 probes that exited 1. ESTOP and RESUME written to `/dev/lwfc/control` (`estop_exit=0`, `resume_exit=0`): lwfc_traffic logged `OP` with `result=ACCEPTED` for ESTOP and RESUME. `kill -9` of the door cell (pid 7282715): `DEATH` of `lwfc_cell.door_f` with `status=signal:9`, then `SPAWN` with `attempt=2` and `READY`; `pidin -f a_n` listed the new pid 7479323 as `lwfc_t`, 7 processes of type `lwfc_t` in all. Stopped with `kill`: `END`, and `pidin -f a_n | grep -c lwfc_` printed `0`.
- A reboot, then **control-1** (`control-1/`): `secpol -Q` read `policy id:0`. The same set, started without `on -T`: `/system/bin/lwfc_super --run-id control-1 --bin-dir /system/bin --run-dir /tmp/lwfc-control-1 --port 47210 --bind <ipv4> --duration-s 600`; `grep -c READY` counted 6, and `pidin -f a_n` listed 7 LWFC processes, 7 of them without a type. `on -u 732:732 cat /dev/lwfc/fleet` exited 0 (`cat_exit=0`). So the refusal of that untyped, non-root probe in smoke-2 came from the policy: the QNX 8.0 abilities page lists `channel_connect`, to connect to a channel of another process that has a type, as a privileged ability, which untyped root holds by default and a non-root process does not. Stopped: `END`, `0` left.
- **Push 7**: the file of push 6 once more, in the boot of control-1.
- The **G2 demonstration session** followed on this guest: runtime/lwfc/demo_terminal.py on branch film/demo-terminal, commit d320222, folder `results/lwfc/demo/policy-20261202t002253z/` on that branch. Its records are there, not here, and this folder's checks do not read them.

In smoke-1 and smoke-2 the start shell's `SHELL_PID` is not lwfc_super's `START` pid (6463511 and 6483993 in smoke-1, 7241751 and 7262233 in smoke-2): the set was started in a subshell under `nohup`. The G2 session started it with `exec on -T` (that folder).

lwfc_traffic's `STOP` line reports `refused=0` in smoke-1, smoke-2 and control-1, whose output went to `super.out`. The guest-session owner traced the refusal that lwfc_traffic reported in the G2 session (that folder) to a system message that, with no policy at all, appears in `controller/slog2info.txt` of 18 of the 18 registered runs, each at least once: `refused a system message: type 0x106, 16 bytes from pid <lwfc_super>`. It is not the policy's doing.

## What the redaction changed

The guest-session owner gave the raw SHA-256 of the guest's own files. The copies here, decompressed where gzipped, compare with them as follows:

| Committed copy | Bytes (uncompressed) | Raw SHA-256 of the guest's file | Equal to it |
|---|---:|---|---|
| `checkpoint-a/secpol-Q.txt` | 19 | `3e9de7d6` (only the first 8 hex digits were noted) | the first 8 hex digits are |
| `checkpoint-a/saved-utc.txt` | 29 | `8fc66b2b` (only the first 8 hex digits were noted) | the first 8 hex digits are |
| `checkpoint-a/pidin-types.txt` | 2376 | `0d9bc448` (only the first 8 hex digits were noted) | the first 8 hex digits are |
| `checkpoint-a/slog2info.txt.gz` | 145840 | `feca2969` (only the first 8 hex digits were noted) | no: redacted |
| `smoke-1/super.out` | 31654 | `d502543e07da0f92b3d647e3c7645b49e913f7fefb4460e606c8ba25f3c880cf` | yes |
| `smoke-1/traffic.journal.gz` | 312624 | `d79a270d52da4c7994e3a2aedc14d94edf4d65c4ed8739ac694f9145f1ceb0ce` | yes |
| `smoke-2/super.out` | 22018 | `0c935432c150b46a69d81f0ddf8f21dd9ae4079da5cb6ae26f37a720a3a9f061` | yes |
| `smoke-2/traffic.journal.gz` | 182444 | `a8f9fe0777b0ac17d7527543d5e4330e63ebcf39f6d26b9f4371f867cff62dc5` | yes |
| `smoke-2/slog2info.txt.gz` | 155218 | `97865a14366aad371019e92dfe0d601f1741e8eb53190fb6eaf70947035e65d7` | no: redacted |
| `control-1/super.out` | 7355 | `9e3121028629d129b75f1fbab19c25caaa795764b7c76d72fc1995d87284e1f7` | yes |

The redaction changed both slog2 captures, which hold 17 `<ipv4>` and 4 `<fingerprint>` markers; the slog2 capture of smoke-2 was 155380 bytes on the guest (`ls -l` in `smoke-2/commands.jsonl`) and is 155218 bytes after redaction. In `commands.jsonl` the address after `--bind` is redacted too. The other copies equal the guest's files, the three small console files of checkpoint A as far as the noted digits show.

The filter left dhcpcd's `DUID` and `IAID` in both slog2 captures: the DUID ends in the link-layer (MAC) address of the guest's virtual network card, and the IAID repeats its last four bytes. On review, this branch masked every hex digit of the 2 `DUID` and 2 `IAID` values as `x`, one for one, so the sizes above stand and only the SHA-256 of the two copies changed; the manifest keeps the SHA-256 of the filter's copies as `masked_from_sha256`.

## What this folder does not show

- **No plant, no registered run, no timing claim.** No plant ran and no vehicle moved. The period, latency and journal figures in `super.out` and `traffic.journal.gz` are guest CLOCK_MONOTONIC statistics of an idle set on a development VM and support no claim.
- **Untyped root is outside the policy.** Every process other than the LWFC set had no type in every `pidin` capture, `pidin` itself included: the captures over SSH are filtered with `grep` to the LWFC processes and `pidin`, which the root shell over SSH started, and checkpoint A's console capture, taken while SSH logins failed, shows no SSH session. *Earlier text (before the review of the development guest records):* "Every process other than the LWFC set had no type in every `pidin` capture, the root shells over SSH included." They keep root's default abilities, `channel_connect` and `settypeid` among them; under the policy the untyped root shell read `/dev/lwfc/fleet` (smoke-2).
- **The set ran as root:** all 18 `READY` lines of the three runs report `uid=0`.
- **One type for the whole set.** Every LWFC process is `lwfc_t`, so there is no separation between roles.
- **A `--secpol=no` image.** The policy is pushed at runtime, and no system service has a type.
- **Development add-ons.** `sshd-privsep.secpol`, `lwfc-probes.secpol` and `lwfc-gw-socket.secpol` were written for this guest only: sshd's privilege separation on a `--secpol=no` image, two probe types for stock tools, and io-sock's `network/jailroot` for `lwfc_t`. They are not part of the policy floor.
- **The policy floor misses `network/jailroot`.** Its receipt-bound texts (`runtime/lwfc/policy/` on branch lwfc/policy-floor) have no rule for io-sock's custom ability, so with them alone lwfc_gw cannot open its socket (smoke-1).
- **Transcriptions.** The console lines after push 2 and push 3 are transcriptions of screenshots kept outside Git, not captured files.
- **The batches of checkpoint A.** Their command text and the size of the scp file were not recorded; the meaning of the tenth line rests on the guest-session owner's account.
- **IOUSB lines.** io-sock repeats `iousb0: IOUSB rw connect failed` (170 in checkpoint A's slog2 capture, 169 in smoke-2's). The guest-session owner saw them without a policy too and takes them for behaviour of the image; no capture without a policy is kept here, so this folder does not show that.

## Files

| Path | What |
|---|---|
| `manifest.json` | each push (record, file, bytes, SHA-256, policy id, mutable, the ordered source texts with their LF SHA-256 and repository paths, the compile argv, the console reading), the reboots between pushes and the timeline they sit in, and each run's folder and files with the raw SHA-256 of the guest's file and whether the copy equals it |
| `SHA256SUMS` | the raw SHA-256 of every other file here |
| `pushes/` | the push records (schema `loadwise-lwfc-policy-push/1`) as `lwfc_image.py push` wrote them |
| `policy-history/` | `sshd-privsep.v1.secpol` and `sshd-privsep.v2.secpol`, byte for byte as pushed |
| `checkpoint-a/` | what the console saved after push 1 (`secpol-Q.txt`, `saved-utc.txt`, `pidin-types.txt`, `slog2info.txt.gz`) and the normal-use batches after push 4 (`normal-use.jsonl`) |
| `smoke-1/`, `smoke-2/`, `control-1/` | `commands.jsonl` (every command with its exit, host UTC, host seconds and redacted output), `super.out` (the output of lwfc_super and its children), and `traffic.journal.gz` or `slog2info.txt.gz` where they were fetched |

Large logs and journals are gzipped losslessly; the manifest records their uncompressed bytes and SHA-256. The `.gitattributes` here keeps every file byte for byte on every platform.

## Check

```
python -B runtime/lwfc/image/check_dev_guest.py --check
python -B runtime/lwfc/image/check_dev_guest.py --negative
python -B -m unittest discover -s tests -p test_lwfc_dev_guest.py -v
(cd results/lwfc-dev-guest && sha256sum --check SHA256SUMS)
```

`--check` verifies SHA256SUMS; that no file names an address, a link-layer address, a workstation path, an SSH key fingerprint or key material; the manifest against the push records, chained along a timeline that must place every push, every console reading, the normal-use batches and every run command; each source text against its repository file; the copies against the guest's digests and sizes; and every figure of this README, each of which is one of the checker's claims rendered from the files. Every push number of this README is part of a claim, and so are the ten minutes of checkpoint A; any other digit fails the check unless it belongs to a name (a file, a type such as x86pc, a run that the manifest lists), to commit 7c43863 or d320222, or to QNX 8.0, SDP 8.0 or Python 3.12. Other number words and the prose around the claims are not checked. *Earlier text (before the review of the development guest records):* "`--check` verifies SHA256SUMS; that no file names an address, a workstation path, an SSH key fingerprint or key material; the manifest against the push records, chained along the timeline and its reboots; each source text against its repository file; the copies against the guest's digests and sizes; and every figure of this README, each of which is one of the checker's claims rendered from the files (a digit outside them fails the check)." With the QNX SDP 8.0 `secpolcompile` installed it compiles each pushed policy twice from the source texts in a temporary folder and compares bytes and policy id with the record. Without the SDP, or without the policy floor's files in the checkout (`--sources-root DIR` names another checkout that holds them), it says that it skipped those parts. `--negative` requires each of a set of changed in-memory copies to fail for its own reason.

If a source text changes later, keep the compiled version: move it to `policy-history/` and point the manifest at it, as for the first two versions of the sshd add-on.
