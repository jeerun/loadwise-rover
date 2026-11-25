# Start here

Open `submission/index.html` locally in Chrome or Edge. The factory desk includes a whole-hall 3D map, separate storage and line-feed receivers, recorded QNX decisions and physical outcomes for a secured 30 kg case. A teammate can inspect it offline. [Dispatch floor](submission/index.html#floor) · [Watch the English film](submission/Factory-Transfer.mp4) · [Judge's guide](docs/JUDGES.md)

1. Select **Receiving B**, the **680 mm** deck and **offset right**. Compare the nominal rollover at 2.92 s with the payload-aware docking at 5.72 s. [Camera evidence](results/endurance-review/README.md)
2. Open **Traffic** and compare a rolling pass with a stop and release. Both carriers delivered in each trial. The rolling pair arrived 1.76 simulated seconds sooner. [Results](results/endurance-v2/traffic/README.md) · [Watch the passing bay](results/endurance-review/passing-bay/passing-bay.mp4)
3. Follow the guest's commands through to the wheels, or verify the data using Python from the repository root. [Native QNX build and run](docs/ENDURANCE_NATIVE.md) · [Factory study and portable commands](results/endurance-v2/README.md)
4. Follow the case after arrival. **Receiving A** stores it on a shelf. **Receiving B** feeds it to a production line. At B, its measured motion continues under a separate conveyor permit after the pusher retracts. Each handling trial restarts at its recorded arrival and retains the original docking run ID. [Where does the case go?](submission/index.html#shelftransfer) · [Physical records](results/endurance-v2/shelf/README.md)

## Team handoff

1. Clone the private project using the URL and steps in [Team onboarding](docs/TEAM_ONBOARDING.md).
2. For a portable start run `python operator_ui/export_endurance.py --check`. Use the host bootstrap for compiled development. An assigned target owner can also rebuild, boot and run QNX. [Setup](docs/SETUP.md)
3. Review your module in [Current status](docs/STATUS.md) and [Next actions](docs/NEXT_ACTIONS.md). Use your own branch and the [teammate prompt](CODEX_TEAMMATE_PROMPT.txt) for continuing work.
4. Keep project files, pull requests, issues, help text and submission material in English. The owner may request progress updates in Thai in private conversation.

The supplied GuardianLab baseline and historical pack validation remain in the repository. The original pack manifest describes the initial archive. The release source archive contains the current project revision.
