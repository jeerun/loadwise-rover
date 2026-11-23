# Narrow aisle scout

Open [Scout-Transfer.html](../../../submission/Scout-Transfer.html) to see the two-wheel inspection scout midway through the machine gap. Press **Play** to follow its return, or choose a different experiment and drag the common time control. Each selection loads a separate Gazebo/DART recording. Both physics steps appear in the menu.

| Experiment | What to inspect |
| --- | --- |
| Factory passage | The loaded four-wheel carrier stays parked. The wheel-balanced scout travels to a station 2.50 m away and returns. It leaves 56 mm of side clearance in the 320 mm passage. During overlap beneath the carrier, the minimum vertical clearance is 22.03 mm at the 2 ms step. The 1 ms view uses the repeat with complete contact evidence. [Balanced dispatch audit](../../balance-scout/audit.json) |
| Aperture check | The rear-caster reference scout has a 208 mm outside width. At the 180 mm opening its fit check refuses dispatch. Bypassing the check produces contact between both scout wheels and the machine housings. Choose **Wall contact** to locate the solver event, which can fall between pose samples. [Caster and refusal audit](../audit.json) |
| Balance | Both cases start with a 7° lean. Observe axle travel and body pitch with feedback on, then turn feedback off in the trial selector to see the recorded fall. [Balance setup and results](../../balance-scout/plan.json) |
| Sample grip | Lower the test shelf beneath a loose 2 g specimen. Lipped fingers support it at both steps, with bilateral contact at all 101 proof samples. Open fingers let it drop. The original flat-pad pair retained it at 1 ms and lost it at 2 ms. [Lipped finger measurements](../../scout-hands-lipped/audit.json) · [Flat-pad measurements](../../scout-hands/audit.json) |
| Self-righting | Choose a forward or backward fall. With the recovery levers active, the scout returns upright at 4.92 s at 2 ms and 4.91 s at 1 ms in either direction. Both folded-lever comparisons remain down. [Recovery audit](../../scout-righting/audit.json) |
| Pick & place | Open [the lift](../../../submission/Scout-Transfer.html#pick-place). Scrub forward from 4.60 s with the drive request at zero, then choose **Transfer**, **Release** and **Final sample**. The gold 2 g specimen, both fingertips, both wheels and two fixed stands use their own measured link poses. Switch to the open-hand control or another recorded fixture design. Expand **Placement criteria and measured outcome** to inspect the support and withdrawal checks. [Original study](../../scout-place/audit.json) |

In the original wide-stand trial at 2 ms, the scout raised the sample 25.0 mm and moved it 153.8 mm along the floor axis. The receiver was its sole observed contact throughout the final proof. The fingers missed the required 6 mm withdrawal clearance. Peak observed sample speed of 19.62 mm/s exceeded the 18 mm/s settling limit. At 1 ms this fixture missed the scheduled lift requirement. **Wide stand · retract hands** replays these two outcomes. [Original pick-and-place evidence](../../scout-place/audit.json)

All four placement designs remain selectable at both physics steps, including the corresponding open-hand controls. Each independently audited design missed one or more requirements. The receiver, arm and wheel traces record the consequences of changing the withdrawal maneuver, narrowing the stand or adding physical end stops to the fingers. [Retreat](../../scout-place-retreat/audit.json) · [Narrow stand](../../scout-place-slotted/audit.json) · [Pocket fingers](../../scout-place-pocket/audit.json)

Wheel bars show joint encoder velocity in rad/s. Each adjacent number gives the applied wheel torque in mN·m. Positive wheel rotation drives the scout forward along +X. Both wheel bars use the same printed scale for the current phase. The axle velocity comes from the simulated links' world-frame velocity. A zero velocity request during lifting leaves the wheel feedback active to stabilize the freely pitching body. Dashed lines between solid collision shapes show the lifting and extending joint guides.

The parked carrier outline uses the measured base pose and the parked carrier's SDF dimensions. The individual scout wheels, shell, arms, loose object and support use the pose of each recorded link. Projecting the wheel spheres into an elevation can hide the far wheel. The two views use different scale bars. The scout studies ran separately with Windows host control. The [four-wheel Simulation Desk](../../../submission/Simulation-Desk.html) links the cargo rover's two chicane trials to native QNX command receipts.

## Reproduce the viewer check

These commands ran on Windows x64. They verify embedded measurements and original artifact hashes and open the shipped file with Chrome networking disabled. The browser audit checks the start, middle and end of each of 44 trajectories against the original world coordinates and quaternions. Its maximum component tolerance is 0.000000050001 after display-data rounding. For the 16 placement trials, the audit also compares the displayed encoder readings, torque, drive request, axle speed and pitch with the original CSV at four recorded moments. It checks that the mobile lift link opens at the expected phase and that the timeline fits on a 390 × 844 screen.

```powershell
.venv/Scripts/python.exe operator_ui/export_scout.py --check
node operator_ui/check_scout.mjs .venv/Scripts/python.exe "C:/Program Files/Google/Chrome/Application/chrome.exe" submission/Scout-Transfer.html build/scout-browser-review
```

[Browser receipt](browser.json) · [Dispatch](dispatch.png) · [Self-righting](righting.png) · [Grasp](grip.png) · [Mobile contact view](mobile.png) · [Wheel feedback during lift](pick-place.png) · [Settled placement trial](placed.png) · [Mobile wheel feedback](pick-place-mobile.png)
