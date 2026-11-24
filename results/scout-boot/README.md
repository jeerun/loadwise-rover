# The scout service starts with the image

A second QNX 8.0 guest was built with `mkqnximage` from two snippet files in this repository. It boots with the scout's three executables installed and the status server running. **4.5 seconds after boot `/dev/loadwise/scout` existed, 20 seconds before the first login.** The governor from the image then gave up root, locked its process-manager abilities and answered the 2,900 recorded requests exactly as recorded. An image with an enforced security policy could not be produced on this virtual machine. That attempt is reported below. [Audit](audit.json) · [Raw record](no-policy/guest.txt.gz) · [Image script](../../runtime/scout_image.py)

The guest is named `loadwise-scout`. It is separate from the guest that holds the native evidence, and the script refuses that guest's directory and name.

## What the image adds

| File in the repository | Effect in the image |
|---|---|
| [system_files.custom](../../runtime/image/system_files.custom) | `scout_balance`, `scout_statusd` and `scout_probe` in `/system/bin`, mode 0555 |
| [post_start.custom](../../runtime/image/post_start.custom) | One line at the end of system startup: `scout_statusd -U 730:730 &` |

The executables read back from the booted guest have the SHA-256 digests of the build.

## The first session after boot

Quoted from the raw record. No one had logged in before these commands. Trailing spaces are removed.

```text
$ uname -sr -m; pidin info | head -2
QNX 8.0.0 x86pc
CPU:X86_64 Release:8.0.0  FreeMem:855MB/1023MB BootTime:Nov 24 02:09:34 UTC 2026
Processes: 26, Threads: 115

$ grep -n post_startup /proc/boot/startup.sh; grep -n scout_ /system/etc/startup/post_startup.sh
77: /system/etc/startup/post_startup.sh
14:scout_statusd -U 730:730 &

$ ls -l /dev/loadwise/scout
nr--r--r--  1 root root 0 2026-11-24 02:09 /dev/loadwise/scout

$ pidin -F "%a %b %N %p %J %B" | grep -E "scout_|pid"; pidin -p scout_statusd -F "%a %N %U %V"
     pid tid name               prio STATE          Blocked
  307222   1 scout_statusd       10r RECEIVE        1
  663577   1 pidin               10r REPLY          1
     pid name                      uid        gid
  307222 scout_statusd             730        730

$ cat /dev/loadwise/scout; scout_probe status
loadwise scout governor
state          no governor has published on this target
LWSSTATUS1 device=present state=0 governor_running=0 governor=0 intake=0 policy=none decisions=0 tick=0 phase=handling sample_time_s=0.000 wheel_torque_nm=0.000000 hinge_target_rad=0.000000 age_ns=0 served=2 copy=consistent

$ slog2info -b loadwise_status
Nov 24 02:09:38.461         loadwise_status.307222               events*     0  process 307222 serves /dev/loadwise/scout as user 730

$ date -u '+%Y-%m-%d %H:%M:%S UTC'
2026-11-24 02:09:59 UTC
```

## The governor without root

The session started the governor from the image with `scout_balance -U 731:731 --period-us 10000 --high-resolution` and gave it the recorded requests. Both of its processes do their set-up as root: the channel, the shared status block, locked memory and the timer. Then each calls `procmgr_ability()` to deny and lock every ability for a non-root process and changes to user 731. The intake keeps one ability, the high-resolution timer it arms every period. The process list was read seven seconds into the replay. The log shows its first three lines.

```text
$ pidin -F "%a %N %U %V" | grep scout_
  307222 scout_statusd             730        730
 1032220 scout_balance             731        731
 1040413 scout_balance             731        731

$ slog2info -b loadwise_scout | tail -12
Nov 24 02:10:00.710         loadwise_scout.1032220               events*     0  process 1032220 continues as user 731 with every ability locked
Nov 24 02:10:00.710         loadwise_scout.1032220               events      0  governor 1032220 ready: intake 1040413, reply timeout 100 ms
Nov 24 02:10:00.720         loadwise_scout.1040413               events*     0  process 1040413 continues as user 731 with one ability, the high-resolution timer
```

All 2,900 replies equal the recording. Four clients of user 732 read the status 318,577 times in two seconds during the replay and no copy was torn. [Where root is given up](../../runtime/scout_balance.cpp)

## What is still open without a security policy

Two attempts were made on purpose. Without a policy both get further than they should.

| Attempt | Result on this image |
|---|---|
| A process of user 732 connects to the governor's channel and sends four bytes | The kernel accepted the connection. The governor refused the message with `EINVAL` and logged `refused a 4 byte message from process 1101851` |
| The status server is started with another path, `-p /dev/loadwise/other` | The path appeared. The server starts as root, so it can attach any path before it gives up root |

A QNX security policy names which types may connect to which, and which path a type may attach. The image snippet already holds the line for that case: `on -T loadwise_status_t -u 730:730 scout_statusd`. It has not run.

## The attempt to generate a security policy

`mkqnximage --secpol=open` builds an image in which `secpolgenerate` records the rules a system needs. The same image directory was rebuilt that way with unchanged snippets and executables. That guest did not finish booting.

- The console stopped after `Starting Networking`. Three pictures taken minutes apart are identical, and typed keys were not echoed. [Console picture](policy-generation/console.png)
- No network address appeared, so no session was possible.
- On the host, the guest's process had used 412 processor seconds seven minutes after start: one virtual processor at full load.

One spinning virtual processor is the condition under which this virtual machine delivered no interrupts in the [interference series](../scout-interference/README.md). Which guest process spun was not found, so the cause is not established. No policy was generated and no image with an enforced policy exists. The image without a policy was rebuilt afterwards and is the one recorded here. [Attempt record](policy-generation/attempt.json)

## Build and boot it

The commands need the QNX SDP, VirtualBox and the operator's SSH key pair. `DIR` is a private folder outside Git. Never use the folder of the guest that holds the native evidence.

```powershell
.venv/Scripts/python.exe runtime/scout_image.py --session DIR prepare --public-key OPERATOR_KEY.pub
.venv/Scripts/python.exe runtime/scout_image.py --session DIR build
.venv/Scripts/python.exe runtime/scout_image.py --session DIR run
.venv/Scripts/python.exe runtime/scout_image.py --session DIR pin
.venv/Scripts/python.exe runtime/scout_image.py --session DIR capture --identity OPERATOR_KEY --out build/scout-boot-new --negative
```

`build` runs `mkqnximage --type=vbox --arch=x86_64 --hostname=loadwise-scout --ssh-ident=../identity/operator.pub --sshd-pregen=yes --secpol=no --policy=none`. `pin` pairs the address with the host key that was generated with the image, so nothing is trusted on first use. `stop` powers the guest off.

This check needs only Python 3.12 or newer and runs in host CI. It rereads the raw record and recomputes the audit.

```powershell
.venv/Scripts/python.exe runtime/check_scout_boot.py --check
```

## Scope

One VirtualBox guest on one Windows workstation. The status server starts at boot. The governor is started by a session, because its samples arrive over that session. The replay does not close the loop with the physics. Users 730, 731 and 732 are numbers chosen for this image. Its password file has no entries for them. Locking the abilities was shown by the governor continuing to work. No attempt was made to use a locked ability. Hardware and an enforced security policy remain untested.
