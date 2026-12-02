# LWFC policy development guest

**Everything here is a demonstration, not registered evidence.** This folder and [lwfc_image.py](../lwfc_image.py) build a new, separate QNX 8.0 VirtualBox guest, `loadwise-lwfc-dev`, to demonstrate a kernel-enforced QNX security policy for the LWFC processes. Nothing built, booted, pushed or recorded with it is registered evidence. The 18 registered runs of [results/lwfc](../../../results/lwfc/README.md) ran on another guest without a policy, and they remain the evidence for control behaviour. Its numbers are never compared with theirs.

The guest lives in the owner-approved folder `%LOCALAPPDATA%\LoadWise\qnx-vm\lwfc-policy-dev-v1`, which is outside Git. The tool refuses the folders and host names of the guests that hold evidence: `rover-8.0.6-v1` (`loadwise-rover`) and `scout-service-v1` (`loadwise-scout`). It also refuses any key or file inside those folders, and a session folder inside the repository. It is modelled on [scout_image.py](../../scout_image.py), which built the scout guest of [results/scout-boot](../../../results/scout-boot/README.md).

What a folder contains is checked too, not only its name. Every subcommand refuses an image folder that:

- holds any VM folder in `local/vbox_files` other than `loadwise-lwfc-dev`, or a settings file other than `loadwise-lwfc-dev.vbox` in it. The SDP's `vbox_postbuild` takes the VM name from the first `local/vbox_files/*/*.vbox` and runs `VBoxManage modifyvm` on that name, renaming it to the host name; `stopimage` powers that VM off. A VM folder copied from another guest's image would change or stop that guest's VM;
- has `output` or `local/vbox_files` but no `local/options`, which mkqnximage saves before it builds;
- is reached through a link, or links `local`, `output`, `local/options` or the folders below `local` elsewhere.

## What the image adds

The image is built by `mkqnximage --secpol=no`. That is the only setting that has booted on this VirtualBox host: the `--secpol=open` image hung. `prepare` copies these snippets into `image/local/snippets/`.

| Snippet | Effect in the image |
|---|---|
| [ifs_files.custom](ifs_files.custom) | `secpol` and `secpolpush` in the IFS (`/proc/boot`). A `--secpol=no` image leaves them out. |
| [system_files.custom](system_files.custom) | The five registered ELFs, unchanged, in `/system/bin`, mode 0500 for root. `prepare` refuses any ELF whose SHA-256 differs from `registered_build.elf_sha256` of [plan.json](../../../results/lwfc/plan.json). |
| [post_start.custom](post_start.custom) | Only with `prepare --autostart`. This template is filled in and runs at the end of boot. First it runs `secpolpush`. Only if that push succeeds does it run `on -T <type> /system/bin/lwfc_super --run-id demo-... --bin-dir /system/bin --run-dir /tmp/lwfc-<run> --port 47210 --duration-s <s>`, with all output written to `/tmp/lwfc-<run>/`. |

With `build --policy-in-image`, mkqnximage compiles the policy text given to `prepare --policy` into the IFS as `/proc/boot/secpol.bin`. It compiles without `-m`, so that policy is immutable. Without that option the image carries no policy, and `push` installs one at runtime.

## Command sequence for the orchestrator

These steps are for the single guest-session owner only. Run them on an idle host with one guest running at a time. They need:

- the QNX SDP 8.0 in `%USERPROFILE%\qnx800` (or `--sdp DIR`);
- VirtualBox with its host-only network;
- the registered bundle in `build/gcc_ntox86_64/lwfc` (or `--bundle DIR`);
- a new ed25519 key pair outside Git that ssh can use in batch mode.

The public key goes to `prepare`. The private key's path goes to `pin` and `push`. The tool never opens that file and never copies it. Every guest-facing step prints what it will run before it runs. With `--dry-run` it runs nothing and writes nothing.

```bat
set S=%LOCALAPPDATA%\LoadWise\qnx-vm\lwfc-policy-dev-v1
python runtime/lwfc/lwfc_image.py --session %S% prepare --public-key %S%\keys\operator.pub
python runtime/lwfc/lwfc_image.py --session %S% build --dry-run
python runtime/lwfc/lwfc_image.py --session %S% build
python runtime/lwfc/lwfc_image.py --session %S% run
python runtime/lwfc/lwfc_image.py --session %S% pin --identity %S%\keys\operator
```

`build` runs exactly `mkqnximage --type=vbox --arch=x86_64 --hostname=loadwise-lwfc-dev --ssh-ident=../identity/operator.pub --sshd-pregen=yes --secpol=no --policy=none --noprompt --build`. With `--policy-in-image` it passes `--policy=local/loadwise/policy` instead. It never passes `--secpol=open` or `--secpol=secure`. It then checks the files mkqnximage generated: `ifs.build`, `system.build`, `post_startup.sh` and `local/options`. If a check fails, the build fails.

mkqnximage rewrites `local/options` and `output/` before it builds. Before it runs, `build` therefore replaces `build.json` with a receipt whose status is `started` and whose exit status is empty, and removes the previous `build.log`. A build that dies (a timeout, Ctrl-C) leaves that receipt, never the previous one; a timeout is recorded as such. `run`, `pin` and `push` accept only a finished build of the current preparation whose checks passed, and only while `local/options` still holds that build's host name, `--secpol` and `--policy`.

`run`, `stop` and `pin` call `mkqnximage --run=-h`, `--stop` and `--getip`. `pin` pins the image's own host key from `local/misc_files/ssh_host_ed25519_key.pub` as one hashed entry in `identity/known_hosts`, so nothing is trusted on first use. It then writes `%S%\operator-local.json` in the format of [guest.py](../guest.py)'s loader, with two more keys: `hostname` (`loadwise-lwfc-dev`) and `label` (`demonstration, not registered`). `guest.py` ignores those two keys. `pin` loads the file back through `guest.py` before it replaces an earlier one; a file that does not load is removed.

Use that file with [run_shift.py](../run_shift.py) only together with `--pilot`, which writes to `build/lwfc-dev/<run>/` and labels the run a development pilot. Without `--pilot`, `run_shift.py` files the run in `results/lwfc` as a registered guest run, and its guest check tests only `uname -s` and `uname -r`, not the host name. No run on `loadwise-lwfc-dev` is registered evidence. `pin` prints this warning too.

### Checkpoint A: push a mutable policy at runtime

Compile the policy text on the host inside `qnxsdp-env.bat`, keep the output outside Git, then push it:

```bat
secpolcompile -m -o %S%\policy\p1-single-m.bin <P1 add-on>.secpol <single-type policy>.secpol
python runtime/lwfc/lwfc_image.py --session %S% push --identity %S%\keys\operator --policy-bin %S%\policy\p1-single-m.bin --mutable --out build/lwfc-policy-dev/push-<UTC>.json --dry-run
python runtime/lwfc/lwfc_image.py --session %S% push --identity %S%\keys\operator --policy-bin %S%\policy\p1-single-m.bin --mutable --out build/lwfc-policy-dev/push-<UTC>.json
python runtime/lwfc/lwfc_image.py --session %S% info
python runtime/lwfc/lwfc_image.py --session %S% stop
```

The base texts are those of the policy floor: `default-permissive.secpol` (P1) and `lwfc-single.secpol` under `runtime/lwfc/policy/` on branch lwfc/policy-floor. On this guest every new SSH login needs the sshd add-on in [policy/](policy/) once any policy is in force; see [Add-ons and compile order](#add-ons-and-compile-order). *Earlier text (before the development guest session):* "The policy texts are not part of this branch. Examples are `default-permissive.secpol` (P1) and `lwfc-single.secpol` of the policy-floor work under `runtime/lwfc/policy/`."

Before anything runs, `push` reads the policy id that `secpolcompile` wrote into the file (see the notes from the SDP below). The id's most significant bit marks an immutable policy, and the declaration must agree with it:

- `--mutable` for a policy compiled with `-m`;
- `--immutable` for one compiled without `-m`, which stays in force until the guest reboots.

`push` refuses a file that is not a compiled policy, a policy compiled with `secpolcompile -p 0` (id 0 apart from the immutable bit: loaded without appearing to be, so `secpol -Q` could not confirm the push), and an image built with `--policy-in-image`.

`push` uses only the owner configuration that `pin` wrote for this session. That file must:

- carry the `hostname` and `label` keys of `pin`;
- name root on port 22 and the `--identity` key;
- name this session's `identity/known_hosts`, whose one hashed entry must pin the image's own host key for exactly the configured address.

`identity/pin.json` must also exist. A configuration copied from another guest's folder, or edited since `pin`, is refused before any ssh or scp runs.

Over the pinned SSH configuration, `push` does the following, in order:

1. `uname -s && uname -r && uname -m && uname -n`. The guest must report QNX 8.0 and `loadwise-lwfc-dev`.
2. Copy the file to `/tmp/<file>` and read it back. The SHA-256 must match.
3. `secpol -Q` (before the push).
4. `ln -sPf /tmp/<file> /proc/boot/secpol.bin`.
5. `secpolpush`.
6. `secpol -Q` (after the push).

It stops at the first failed step that matters, so a policy that was not linked is never pushed. Every command goes into the `--out` file with its exit status, its redacted output and host monotonic ns. That file must be new, and it is refused under `results/lwfc`. The same file records:

- the file's policy id and whether it marks the policy as immutable;
- the policy ids that `secpol -Q` reported before and after the push;
- whether the id after the push is the file's, and whether its immutable bit matches the declaration.

The push counts as done (`"outcome": "pushed"`, exit 0) only when `secpol -Q` reports exactly the file's id after it. On the development guest it did so after every push whose next SSH login worked: procnto reported the id stored in the file. Any other id, or output in another format, is recorded as it came and exits 1. *Earlier text (before the development guest session):* "That procnto reports the id stored in the file is what the SDP's `secpol` suggests; it has not been observed on a guest yet."

An ssh or scp exit status 255 (OpenSSH: the connection or the login failed) is recorded as `SSH login failed (exit 255)`. Before `secpolpush` it stops the push at that step, `secpol -Q` before the push included: `stopped at <step>: SSH login failed (exit 255)`. At the `secpolpush` step itself the connection may have failed after the policy went in, so the tool then also says that the policy may already be in force and that the guest's console shows `secpol -Q`. After `secpolpush`, the outcome reads `pushed; the next SSH login failed (ssh exit 255), so the policy now in force could not be read over SSH` and the push exits 1: that is how a policy that sshd's privilege separation child cannot use shows itself, and the guest's console still shows `secpol -Q`. Any other failure of `secpol -Q` after the push is named as such; only an answer that exits 0 without an id in the SDP 8.0 format is called a format mismatch.

Then use the guest normally for ten minutes, as the plan's checkpoint A says. If the guest stops answering, power it off with `stop` and keep the record. The tool does not start the LWFC set under a type after a push; any such start is a manual demonstration step.

### The development guest session

**Demonstration, not registered.** The guest-session owner ran this sequence on `loadwise-lwfc-dev` in one session. Its redacted records, with a manifest and every figure, are in [results/lwfc-dev-guest](../../../results/lwfc-dev-guest/README.md), and [check_dev_guest.py](check_dev_guest.py) checks them; the figures live there, not here. In short:

- With the two base texts alone, `secpolpush` succeeded but every new SSH login failed, because sshd's privilege separation child takes the type that a `derive_type <sshd's type> privsep <type>` rule names. Two more pushes failed on the next two causes: the derived type needs a rule of its own, and then setuid and setgid for sshd's user and group. The third version of [sshd-privsep.secpol](policy/sshd-privsep.secpol) works, and the guest's console showed that the kernel held each pushed policy.
- Checkpoint A passed under that policy: ten minutes of new SSH logins and scp round trips, each reading the pushed policy id, with the VM's process far below one busy host processor.
- A mutable policy was then replaced at runtime, with [lwfc-probes.secpol](policy/lwfc-probes.secpol) added. The set ran under `on -T lwfc_t`; lwfc_gw could not open its socket until [lwfc-gw-socket.secpol](policy/lwfc-gw-socket.secpol) granted io-sock's `network/jailroot`, and only a set started after that push could use it. A probe type without a rule to connect to `lwfc_t` was refused, and so was an untyped non-root process, which a run without a policy then let through.

### Add-ons and compile order

[policy/](policy/) holds, byte for byte as pushed, the three add-ons of the development guest; results/lwfc-dev-guest keeps the first two versions of the sshd add-on in `policy-history/`. They are development add-ons for this guest only, not part of the policy floor. Every pushed policy was compiled with `-m` after the policy floor's two base texts, with the add-ons in this order (each push used the add-ons it needed, in this order; the manifest of results/lwfc-dev-guest records each argv):

```bat
secpolcompile -m -o <file> default-permissive.secpol lwfc-single.secpol sshd-privsep.secpol lwfc-probes.secpol lwfc-gw-socket.secpol
```

| Add-on | Rules | Why |
|---|---|---|
| [sshd-privsep.secpol](policy/sshd-privsep.secpol) | `type sshd_privsep_t;`, `derive_type default privsep sshd_privsep_t;`, a connect rule for channels of type `default`, and setgid and setuid for sshd's user and group, root only | With any policy in force, sshd's privilege separation child takes the derived type; on this `--secpol=no` image sshd itself has none. |
| [lwfc-probes.secpol](policy/lwfc-probes.secpol) | `lwfc_probe_t` (no rule to connect to `lwfc_t`) and `lwfc_probe_peer_t` (may connect), each with `prot_exec` and `map_fixed` only | Probe types for stock tools started with `on -T`, to show the kernel deciding a connection to an LWFC channel. |
| [lwfc-gw-socket.secpol](policy/lwfc-gw-socket.secpol) | `ability network/jailroot;` and `allow lwfc_t self:ability { network/jailroot };` | io-sock refuses a root client's socket without its custom ability `network/jailroot`, and the policy floor has no rule for it. In the single-type policy every LWFC process gets it. |

### Optional: start the set at boot

```bat
python runtime/lwfc/lwfc_image.py --session %S% prepare --public-key %S%\keys\operator.pub --policy <P1 add-on>.secpol <single-type policy>.secpol --autostart --super-type <type> --duration-s 1800
python runtime/lwfc/lwfc_image.py --session %S% build --policy-in-image
python runtime/lwfc/lwfc_image.py --session %S% run
python runtime/lwfc/lwfc_image.py --session %S% pin --identity %S%\keys\operator
```

`--super-type` defaults to `lwfc_super_t`. `prepare` refuses a type that the policy does not declare, because `on -T` would then fail at boot. The run id defaults to `demo-boot-<UTC>` and must start with `demo-`. `--duration-s` defaults to 3600 and must be between 60 and 5400. After boot, `/tmp/lwfc-<run>/` on the guest holds:

- `boot.txt`, with the guest's UTC time;
- `secpolpush.txt`, with the exit status and `secpol -Q`;
- `super.out`, the lines of `lwfc_super` with guest CLOCK_MONOTONIC ms;
- the traffic journal.

A folder left by an earlier boot is renamed, never overwritten. Fetch these files over the owner configuration and keep them as recorded. Unless its text carries the sshd add-on of [policy/](policy/), a policy pushed at boot would refuse every new SSH login, so these files could not be fetched over the owner configuration: in the development guest session, each runtime push whose text lacked the working version of that add-on was followed by a failed SSH login. No policy was pushed at boot in that session. `pin`, `run` and `stop` do not log in over SSH (`pin` reads the image's host key and runs `mkqnximage --getip`), and `push` refuses an image built with `--policy-in-image`. *Earlier text (before the review of the development guest records):* "A policy pushed at boot refuses every new SSH login, `pin` and `push` included, unless its text carries the sshd add-on of [policy/](policy/), as the development guest session showed."

## What is recorded where

| File | Content |
|---|---|
| `image/local/loadwise/prepared.json` | ELF digests compared with the plan, snippet LF and image digests, the policy sources and their digests, the autostart command, and the tool's LF digest |
| `image/local/loadwise/build.json`, `build.log` | The mkqnximage command and exit status, the image options, the checks of the generated files, and the compiled policy's digest (host UTC) |
| `image/local/loadwise/runs.ndjson` | Host UTC time and exit status of every `run` and `stop` |
| `identity/known_hosts`, `identity/pin.json` | The hashed host entry and the pin receipt |
| `operator-local.json` | The owner configuration, with `hostname` and `label` beside the keys of `guest.py`. It is the only file that holds the guest's address. Never print it, commit it or copy it into a record. `run_shift.py` may use it only with `--pilot`. |
| `push --out` | The push record (schema `loadwise-lwfc-policy-push/1`) |

Every printed line passes the runner's `guest.redact()`. Every record the tool writes, except `operator-local.json`, passes `guest.has_address()`. The inputs in `local/loadwise/` are copied unchanged: the ELFs byte for byte, the policy text with LF line ends. Clocks are kept apart. Receipts use host UTC. Push steps use host monotonic ns of the tool's own process. Guest UTC and guest CLOCK_MONOTONIC stay in the guest's files. No plant runs, and no time from one clock is subtracted from another.

Never commit the session folder, keys or `operator-local.json`. A compiled policy enters the repository only with the owner's consent.

## Limits

- **Untyped root is outside the policy.** Every process started before the push has type 0 and keeps root's default abilities, including `channel_connect` and `settypeid`. That covers all of the image's own services, the root console and every SSH shell. Such a process can connect to typed LWFC channels and can run `on -T` into any type.
- **It is a `--secpol=no` image.** It is not a `--secpol=secure` image. A snippet adds `secpolpush` and `secpol`. The policy is pushed at runtime (`push`) or at the end of boot (`--autostart`), and no service other than LWFC gets a type.
- **The set runs as uid 0.** The registered ELFs run as root, and `-U` is not used.
- **There is no separation between roles.** The registered `lwfc_super` spawns its children without a type, so they inherit its type. Only a single-type policy, or a `default_spawn_type` rule (untested), fits the unchanged ELFs. Per-role types need code changes, which are outside this demonstration.
- **A policy compiled into the image is immutable.** It stays in force until the guest reboots. P2 (no rules for type `default`) also blocks `ln -sP` and untyped path attaches after the push. Re-pushing during development therefore needs a mutable build with the P1 add-on, or a reboot.
- **At boot no plant is paired.** `lwfc_gw` listens on every interface, the vehicles stay at home, and the cells report stale observations while idle. `--duration-s` bounds the run and the journal on `/data`.
- **The VM under a policy was seen in one session only.** In checkpoint A of the development guest session, ten minutes of normal use under a pushed policy left the VM's process far below one busy host processor: it did not spin a virtual processor as the `--secpol=open` image did ([results/lwfc-dev-guest](../../../results/lwfc-dev-guest/README.md)). One session of light use on a single-processor VM says nothing about other loads. *Earlier text (before the development guest session):* "**The VM's behaviour under a policy is untested.** Nobody knows yet whether a push or an enforced policy makes this VirtualBox VM spin a virtual processor, as the `--secpol=open` image did. Checkpoint A tests that."
- **A re-push needs a restart of the set.** The abilities of `lwfc_super` are fixed when it takes its type with `on -T`, and its children inherit them. A policy pushed while the set runs does not reach it: in the session, `lwfc_gw` respawned after the push that granted `network/jailroot` was still refused, and only a set started after that push could open its socket. Stop the set and start it again after every push.
- **The policy floor misses `network/jailroot`.** The receipt-bound texts of `runtime/lwfc/policy/` (branch lwfc/policy-floor) have no rule for io-sock's custom ability, so `lwfc_gw` cannot open its socket under them alone. [lwfc-gw-socket.secpol](policy/lwfc-gw-socket.secpol) adds it for the development guest only.
- **The add-ons are development add-ons.** The three texts in [policy/](policy/) were written for this `--secpol=no` guest and are not part of the policy floor.

## Notes from the SDP 8.0 mkqnximage scripts

These scripts were read, not run, under `%USERPROFILE%\qnx800\host\common\mkqnximage` and `host\common\bin\mkqnximage`.

- **`opt_scripts/opt_secpol`.** For every `--secpol` value other than `no`, `configure_secpol_files` writes `bin/secpol`, `bin/secpolpush` and a setuid `secpollaunch` into `output/option_files/ifs_files.opt_secpol`. `configure_secpol_start` puts `secpolpush` into `ifs_start.60.opt_secpol`. With `--secpol=no` none of this happens. That is why `ifs_files.custom` carries the first two lines.
- **`opt_scripts/opt_policy`.** It runs `secpolcompile -o output/build/secpol.bin <file>` without `-m`. It adds `[-optional] secpol.bin=output/build/secpol.bin` to the IFS unless `--secpol` is `open` or `develop`, so it is added with `--secpol=no` too.
- **`bin/mkqnximage`.** It copies every file in `local/snippets/` into `output/option_files/` and concatenates each group `<prefix>.*`. The groups include `ifs_files`, `system_files` and `post_start`. It copies `inputs/<group>.custom`, a comment-only template, into `local/snippets/` when that file is missing. That is why `prepare` deletes its own `post_start.custom` when `--autostart` is not given. Every snippet passes through `preprocess`, which runs the C preprocessor with `-traditional-cpp`.
- **`inputs/ifs.build`.** It includes the `ifs_files` group after `[-autolink]`, with `[+optional]` in force, so a missing tool would be left out silently. `build` therefore first checks that the SDP has both. With `--union=yes`, the default, `__IFS_PATH__` is `/proc/boot`.
- **`inputs/system.build` and `inputs/post_startup.sh`.** They include the `system_files` and `post_start` groups. `inputs/startup.sh` runs `/system/etc/startup/post_startup.sh` last.
- **`/tmp`.** It links to `/data/var/tmp`, which survives a reboot (`var/tmp/keep_files`).
- **`date`, `mkdir` and `mv`.** toybox provides them in `/system/bin`.
- **The help pages.** `secpolpush` needs the policy at `/proc/boot/secpol.bin`. `secpol -Q` prints a 32-bit id whose most significant bit marks an immutable policy. `on -T` looks the type up in `/proc/boot/secpol.bin`; `-S` names another file.
- **`target/qnx/x86_64/bin/secpol`.** It was read with objdump, not run. `secpol -Q` prints `policy id:%x`: the id in hex without `0x`, followed by ` (immutable)` when its most significant bit is set. If the query fails, it prints `Failed to query policy id:<error>` to stderr and exits 1. `push` parses exactly this format.
- **Compiled policies.** A file written by `secpolcompile` starts with the magic `SECP`, the version 1 and the number of blobs. One entry (magic, offset, size) per blob follows, as little-endian 32-bit words. Each blob starts with its magic. In the `PMA1` blob the next word is the policy id, which `secpol` prints as `policy_id` with `immutable` or `NOT immutable`. Two policies compiled during the policy research and kept outside Git, one with `-m` and one without, each carry one id in their `PMR1`, `PMA1` and `DRVT` blobs. The top bit of that id is clear in the `-m` policy and set in the other.

## Host checks of this tool

- `python -m unittest discover -s tests -p test_lwfc_image.py -v` runs [tests/test_lwfc_image.py](../../../tests/test_lwfc_image.py) with a mocked subprocess, a fake mkqnximage and a fake image folder.
- `python runtime/lwfc/image/check_dev_guest.py --check` and `--negative` check the records of the development guest session in [results/lwfc-dev-guest](../../../results/lwfc-dev-guest/README.md), with [tests/test_lwfc_dev_guest.py](../../../tests/test_lwfc_dev_guest.py). Where the QNX SDP 8.0 `secpolcompile` is installed, `--check` also compiles each pushed policy again from the texts and compares bytes and policy id; without it, or without the policy floor's texts in the checkout (`--sources-root` names another checkout), it says that it skipped that.
- The three snippets, `post_start.custom` filled in, were passed through the SDP's own `ntox86_64-cpp -traditional-cpp` the way `preprocess` calls it. They came out byte for byte unchanged.
- A hashed `known_hosts` entry made like `pin`'s, for a documentation address, was found by `ssh-keygen -F` of Windows OpenSSH 9.5 and of Git's OpenSSH.
- The SDP's `secpolcompile` compiled a four-line stand-in policy on the host, in a scratch folder outside Git, and `push`'s reader took the ids from the files. With `-m` the id was 0x1ece992d, the same in a second compilation. Without `-m` it was 0x9ece992d: the same id with the top bit set. With `-p 7` the ids were 0x00000007 (`-m`) and 0x80000007; with `-p 0` they were 0 and 0x80000000.

No mkqnximage, VirtualBox or guest command was run for these host checks. The image and the push have since run on the development guest, in the session that results/lwfc-dev-guest records. *Earlier text (before the development guest session):* "No mkqnximage, VirtualBox or guest command was run for these checks. Neither the image nor the push has run on a guest yet."
