# Offline web sweep and judge path

These two browser checks protect what a judge sees first. They exercise browser JavaScript and layout only. No QNX, Gazebo or Isaac code runs, and nothing here measures a vehicle.

## Every page, desktop and phone

`operator_ui/check_web_sweep.mjs` opens every `submission/*.html` page over `file://` with HTTP, HTTPS, WS and WSS blocked. It loads each page at 1280 × 900 and again at 390 × 844 with mobile and touch emulation. It also opens nine addresses that select a state on load. These include `Fleet-Orders.html?tour=1`, `Pallet-Rack.html?carton=F-N2-L3-B5&view=carry` and both the route decision and operator stop in Shift review. After the load event it waits at least 2.5 s on the desktop and 2 s on the phone, until 1.5 s pass without network activity, for at most 8 s.

A load fails on any of these:

- a JavaScript exception or a console error;
- a failed local load, or a `src`, `href` or `poster` in the live document, including frames, that names a missing file;
- any network request;
- a page wider than the viewport;
- no visible text, canvas, image, video or frame;
- a dialog.

Chrome cancels a media request when an element changes its source. A cancelled read of a file that exists is counted, not failed. Warnings are kept in the receipt but do not fail a page. The three.js r160 deprecation notice is one of them. The receipt records each page's SHA-256 and byte count. `--check` fails as soon as a page is added, removed or changed after the sweep, so rerun the sweep after any page export. Before this receipt was written, a temporary fixture page with an exception, a console error, a missing image and a 2,000 px element failed on both viewports. The sweep reported its exception, console errors, failed load, missing target and horizontal overflow. The fixture was then deleted. [Receipt](receipt.json)

```powershell
node operator_ui/check_web_sweep.mjs .venv/Scripts/python.exe "C:/Program Files/Google/Chrome/Application/chrome.exe"
node operator_ui/check_web_sweep.mjs --check
```

Commit the refreshed `results/web-sweep/receipt.json` with the page export. The pull-request check `python -m scripts.check_repo_hygiene --changed-since HEAD^1` compares the bytes and SHA-256 of each new or edited top-level submission page with that receipt. It reads the committed blobs even in a sparse checkout. The full evidence job checks the entire inventory and all recorded visits.

## The five-minute judge path

`operator_ui/check_judge_path.mjs` presses the controls of the five-minute path in [the judge's guide](../../docs/JUDGES.md#five-minute-path). It runs on the offline control room, the QNX proof page and, since December 1, the replay of the registered LWFC shift, on a 1440 × 900 desktop with the mouse and on a 390 × 844 touch screen. It reads the control-room strip and opens **What runs where**. It sends the prepared pallet to Shipping F and checks that the order's route is the recorded QNX reply in `results/endurance-v2/square-dispatch/report.json`. It opens carton F-N2-L3-B5 and waits for the rack workcell to report the run and world digest of the recorded QNX trial `matrix-pick-6b9d0d6f8e5bd174`. It lists **Factory orders**, opens **Evidence**, follows **See the QNX proof**, opens the route-admission evidence and returns with **Factory control room**. Since December 1 it then presses **Registered QNX shift**, checks that the replay of the registered run opens paused at its first incident with the ESTOP shown and the QNX decision in view, presses **Next incident**, jumps to the process set, opens the `pidin` tab and returns with **Factory control room**. Every bold label in that section of the guide must have been on screen. `--check` repeats the label comparison against the saved walk and the current pages. [Receipt](judge-path.json)

```powershell
node operator_ui/check_judge_path.mjs .venv/Scripts/python.exe "C:/Program Files/Google/Chrome/Application/chrome.exe"
node operator_ui/check_judge_path.mjs --check
```

Both receipts come from Chrome on the Windows workstation with its GPU. A physical phone, Safari and Firefox have not been tested.
