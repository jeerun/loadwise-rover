# Pack validation — host only

The extracted starter was verified on 2026-11-23 in Linux x86_64 with Python 3.12.14.

- `make test` exited 0: **124 C++ checks and 16 Python tests passed**. The tests compiled and exercised the real portable C++ governor. Complete output is in `make_test.log`.
- `python3 scripts/check_environment.py` exited 0; its output is in `environment.json`. It found `g++`, `make` and `python3` on PATH. It did not find `clang++`, `qcc`, `QCC`, either checked QEMU executable, or `gz`.

This is host-side integrity evidence for the portable governor and simplified 1-D experiment. It does **not** validate QNX execution, Gazebo integration, tipping physics, hardware timing or safety certification. Tool presence alone does not validate versions, licensing or compatibility. Nothing was installed and no target was booted.
