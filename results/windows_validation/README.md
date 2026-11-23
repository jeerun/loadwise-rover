# Windows verification, 23 November 2026

Ran from the repository root on Windows 11 Home 10.0.26300, Intel Core Ultra 7 265F x86-64, 63.5 GiB OS-visible RAM. The kickoff disk check returned 1,089,211,199,488 free bytes. Windows reported a hypervisor present. No QNX image or running guest was available.

The compiler came from the upstream LLVM-MinGW UCRT x86-64 release 20261117. Its ZIP matched SHA-256 `4d002e330a0f703625aa5ccbc37e96f8f824413e163bfc7336774aabd2c3a412`. The bootstrap emits the compiler version and executes a new C++17 program. The saved console log replaces the local profile and checkout path with placeholders. The remaining lines contain the actual commands and outputs. The project venv used CPython 3.14.5.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/bootstrap.ps1
Get-Content results/windows_validation/cli-in.txt | .\build\governor_cli.exe adaptive
.\.venv\Scripts\python.exe bench/run_campaign.py --seed 7 --output results/windows_campaign
.\.venv\Scripts\python.exe bench/run_campaign.py --replay results/windows_campaign/reduced_scenario.json --no-reduce --output results/windows_replay
```

The exact inputs and corresponding five-field replies are in [cli-in.txt](cli-in.txt) and [cli-out.txt](cli-out.txt). The 124 C++ checks and 16 Python checks, including finite braking, passed in [bootstrap.txt](bootstrap.txt). Each campaign includes all outcomes and a source/executable digest. For a fresh run, choose a new output directory.

The starter archive's 69 manifest entries matched before import. Commit `826463361ce957793607bcb70d267cfb73de4b3c` preserves the supplied files and manifest. The seed-7 campaign and replay used source commit `38d51e4`.
