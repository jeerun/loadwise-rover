# Reproduce the Windows VirtualBox target

On the project workstation, QNX Software Center 2.0.4 installed the entitled QNX SDP 8.0 packages. The installed Windows GCC reports 12.2.0. Software Center lists the image builder and compiler as GA8.0.6 components. The running kernel identifies itself as QNX **8.0.0**, hardware name **x86pc**, processor **x86_64**. Keep both version identifiers in reports. The guest runs on VirtualBox 7.2.22 with 2 virtual CPUs, 1024 MiB and a VirtIO host-only network interface. [Compiler transcript](../results/qnx_crossbuild/compiler.txt) · [First guest execution](../results/qnx_native/trial01/proof.json)

## Build and boot

The target owner uses a dedicated local directory outside Git and synced folders, with spaces omitted from the image path. The owner retains the generated SSH identity, host keys and virtual disks there. A new teammate uses their own authorized SDP and keys. On this machine the parent directory was under `%LOCALAPPDATA%\LoadWise\qnx-vm`. Under a new session directory create sibling folders `image` and `identity`. Generate an Ed25519 login key in `identity\rover-control` with OpenSSH. Pass its public .pub file to the image builder. These commands were executed on Windows, using the actual installed SDP path and the image directory as the current working directory.

```bat
call "%USERPROFILE%\qnx800\qnxsdp-env.bat"
mkqnximage --type=vbox --arch=x86_64 --hostname=loadwise-rover --ssh-ident=../identity/rover-control.pub --sshd-pregen=yes --build
mkqnximage --run=-h
mkqnximage --getip
```

The builder registers the VM and generates a per-image ED25519 host key. The owner's host-only DHCP server supplied the observed guest address. For a new run obtain it again with --getip. Experiments restart the governor and plant in a fresh session directory for each trial. Keep the image running between trials. For a deliberate VM shutdown after the session the documented command in the same image directory is `mkqnximage --stop`. [Official image generator](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/m/mkqnximage.html)

## Verify the connection

Pair the observed address with the algorithm and key blob from the image's **public** `local/misc_files/ssh_host_ed25519_key.pub`. The first two space-separated fields of this file form the key part of the OpenSSH known_hosts entry. The resulting single line is `<actual-IP> ssh-ed25519 <public-blob>`. Save it as ASCII in `identity/known_hosts`. This file pins the host. The separate `rover-control` identity authenticates the client.

With the default Windows OpenSSH negotiation the authenticated session initially failed with “Corrupted MAC on input.” On this installation AES-256-CTR plus HMAC-SHA2-256-ETM succeeded with the same pinned key and batch public-key login. The proof runner provides `--known-hosts`, `--identity-file` and `--qnx-ssh-sha2` for this exact combination. Keep strict host-key checking enabled. A scoped login returned QNX, 8.0.0, x86pc and x86_64 for the individual uname queries. The guest-side timeout utility resolved under /system/bin.

The generator recorded its development defaults `secpol=no` and `policy=none`. This is a private host-only development image. The project measures simulated vehicle behaviour and observed VM timing. The QNX kernel, image, credentials and toolchain remain local. [Native proof commands](TARGET_PROOF.md)
