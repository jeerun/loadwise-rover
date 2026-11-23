#!/usr/bin/env python3
"""Read-only availability check. Does not install tools or print credentials."""
import json
import platform
import shutil


def main():
    tools = {name: bool(shutil.which(name)) for name in
             ("g++", "clang++", "make", "python3", "qcc", "QCC",
              "qemu-system-x86_64", "qemu-system-aarch64", "gz")}
    result = {
        "os": platform.system(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "available": tools,
        "host_starter_prerequisites_found":
            (tools["g++"] or tools["clang++"]) and tools["make"] and tools["python3"],
        "qnx_toolchain_found": tools["qcc"] or tools["QCC"],
        "gazebo_command_found": tools["gz"],
        "note": "Availability does not validate versions, licenses, compatibility or target execution."
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
