# Private reviewer walkthrough

For the **current four-wheel candidate**, check out the [PR #44 review branch](../docs/TEAM_ONBOARDING.md), then open [LoadWise-Rover.html](LoadWise-Rover.html) locally. Watch [the English judging film](Core-Trials.mp4). Under **QNX results**, choose **Watch the loaded turn and inspect its QNX command**. Play the embedded clip, then record which policy requested a change at 2.64 s, the speed the rover actually reached, and which computer issued the approval. Open **Cargo Rover → Compare loads**, change one profile and export a decision. Record the branch revision, OS, browser and any playback or export failure in the team's existing review issue. These steps work from a private clone without the SDK or GPU simulator.

## Earlier field-report rehearsal

**Try the tight factory cell.** Open [Scout-Transfer.html](Scout-Transfer.html) from the extracted folder. Follow the smaller vehicle through the opening and back under the loaded carrier. Select the recovery experiment, scrub through full ground contact, then compare the wheel-only result. Check both available physics steps. Open **Pick & place** to compare the signed wheel motion during the lift with the commanded axle speed, then inspect the receiving table after release. For a native QNX route, open [Simulation Desk](Simulation-Desk.html) and jump to the late turn's contact at 2.964 s.

A teammate can run this on a second computer in about five minutes. Use the current private main submission kit from [Host verification](https://github.com/jeerun/loadwise-rover/actions/workflows/host.yml?query=branch%3Amain). Open the latest successful main run and download **LoadWise-Rover-Submission-Kit** under Artifacts. Extract the downloaded archive and then the kit ZIP inside.

1. Open `submission/LoadWise-Field-Report.mp4` in a local video player with sound. Watch the film once. Write down which computer issued the governed speed targets on the crossing runs and what two things changed for a loaded rover when the approach speed was limited.
2. Open `submission/Crossing-Timing.html` in Chrome or Edge. Inspect the later cart departure, find the first affected body and save the receipt. Note which computer ran that test.
3. Open `submission/Grade-Drive.html`. Scrub to the midpoint of the slope. Read the signed front and rear axle travel on the ascent and the descent. Describe one assumption that limits where the result applies.
4. Open `submission/Drive-3D.html`, start an autonomous delivery and take over once in the cockpit. Describe which machine crossed first and how the rover responded.
5. Add a reply on [team issue 5](https://github.com/jeerun/loadwise-rover/issues/5) with the kit revision from MANIFEST.json, OS/browser, your answers, the crossing receipt and the first detail that was unclear. Report a failed download or playback in the same thread.

A browser and media player are sufficient for this review. The maintainer's automated browser and fresh-clone checks are recorded separately. The human rehearsal is complete when someone submits their own observations from a second computer.

## Inspect the vehicles

Open [Vehicle Studio](Simulation-Library.html) directly or select **Open vehicle studio** in the warehouse. Select a recording, choose **Vehicle detail** and orbit the vehicle or scrub through the run. Switch on **Show source shapes** to inspect the unadorned model. The hands, wheels, fork carriage and suspension use the positions their individual recorded links supplied. Open the analysis link to inspect that study’s controls, criteria and outcomes. The playable browser yard is under **Drive**.
