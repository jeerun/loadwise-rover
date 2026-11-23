# Four-corner load witness

Put the same reference mass at the center and 30 mm to the right of a stationary deck. Four independently calibrated vertical reactions give both the net weight and the horizontal location of the resultant load. This is an optional tabletop experiment for engineers reviewing a declared rack profile. The rover controller uses its existing declared parameters throughout.

**Available evidence.** The Uno R3 sketch compiled for ATmega328P. Two generated 1 kg load fixtures exercise the complete host reduction, including two bridges wired with negative polarity. All electrical and mechanical measurements on a physical deck are pending. Arduino CLI found zero connected ports during the recorded build. [Compiler receipt](../../results/witness-deck/compile.json) · [Fixture checks](../../results/witness-deck/selftest.json)

[Open the printable comparison of both placements](../../results/witness-deck/force-sheet.html)

| Input | Net vertical force from fixture | Center of pressure, x / y | Manually paired archived QNX route |
|---|---:|---:|---|
| Centered, synthetic | 9.8067 N | 0.00 / 0.00 mm | Raised centered, 5.98 s simulated. [Receipt](../../results/witness-deck/centered.json) |
| Shifted right, synthetic | 9.8067 N | 0.00 / −30.00 mm | Raised offset, 6.60 s simulated. [Receipt](../../results/witness-deck/shifted.json) |

The bench fixtures and the larger simulated rover have independent geometry and loads. The host verifies the archived QNX run identity, mission and trace hashes when it writes an analysis. It carries the selected profile into that reference explicitly. Calculated pressure location cannot distinguish two payloads at different heights with the same static horizontal projection. No bench frame has been sent to a QNX guest.

## Reproduce the software experiment

From the repository root, Python 3.10+ can regenerate all 20 fixture files in a temporary directory and compare them to Git. The test exercises the production calibration and analysis command lines.

```powershell
python hardware/witness-deck/check_witness.py --check
```

To analyze a single sample, choose an unused output filename. The command preserves existing reports and raw data.

```powershell
python hardware/witness-deck/witness.py analyze --csv results/witness-deck/shifted.csv --calibration results/witness-deck/calibration.json --profile raised_offset --out shifted-review.json
```

Each sample has raw counts, board and host timing, a checksum sidecar, and eight accepted frames in the terminal hold. Synthetic input files use the same format as a serial capture and explicitly record their origin. The four final forces and the center of pressure are suppressed when the terminal hold is invalid. Earlier rejected rows remain counted if acquisition later recovers.

## Proposed physical assembly

![Deck drawing with support centers and two reference placements](deck-layout.svg)

| Qty | Item | Assembly constraint |
|---:|---|---|
| 1 | Arduino Uno Rev3, USB-B data cable | 5 V logic, ATmega328P. Upload and electrical tests await a connected board. |
| 4 | Single-point or bending-beam, four-wire, full Wheatstone bridge cells | One identifiable cell per support. A candidate 5 kg capacity per cell comfortably covers the proposed 1 kg fixture only after checking deck weight, load distribution, mount and the actual part ratings. |
| 4 | HX711 breakouts with documented 5 V rails and RATE selection | One converter per bridge, channel A, gain 128, nominal 10 samples/s. Select a product with a wiring diagram and documented excitation compatibility with the cell. |
| 1 set | Rigid upper plate, level base, four mounts and load buttons | Proposed plate 240 × 190 mm. Put actual vertical support forces through the marked centers. Position holes, spacers and fasteners from the selected cell drawing. |
| 1 each | Reference mass with documented mass/uncertainty, ruler or caliper, level | Proposed bench test mass 1.000 kg. Record actual mass, measured support span and placement uncertainty. Include any holder in the tare or the weighed load. |

Use a level base. Fix each cell at its intended mounting end. Apply the vertical force to the specified loading end. Keep the upper plate clear of the enclosure, rock stops, cable ties and table. Any bypass can move the inferred point while the numbers look plausible. Label the physical front and left on both plates. The table lists the effective contact center for the proposed jig, viewed from above.

| Channel | x forward | y left | Uno DOUT input | Uno PD_SCK output |
|---|---:|---:|---:|---:|
| FL | +100 mm | +75 mm | D2 | D3 |
| FR | +100 mm | −75 mm | D4 | D5 |
| RL | −100 mm | +75 mm | D6 | D7 |
| RR | −100 mm | −75 mm | D8 | D9 |

With USB disconnected, connect each bridge's excitation and sense pairs to the matching E+, E−, A+, A− terminals of its own breakout according to the cell manufacturer. Wire colors vary. Connect all grounds together. On a breakout designed for 5 V, power its analog and logic supply pins per the board schematic and Uno supply budget, and strap RATE low for 10 SPS. Preserve the individual clocks and data pins. Before applying power, check bridge resistance, supply polarity, continuity and mounting orientation. A single converter with four half-bridges in one combined bridge cannot supply four independent reactions.

## Firmware and serial capture

Verified on Windows x86-64 using the official Arduino CLI 1.6.0 archive (release SHA-256 `2769b9b282ce597db9679d8ec14d726d57004ca4205ef4d7a795bf36b6cdc9d8`), `arduino:avr@1.8.8` and the bundled AVR GCC 7.3.0-atmel3.6.1-arduino7. An ordinary Arduino CLI installation can use the following commands. The recorded build used equivalent repository-local CLI, platform and cache paths. The receipt script builds and enumerates ports. It never flashes a board.

```powershell
arduino-cli core update-index
arduino-cli core install arduino:avr@1.8.8
python hardware/witness-deck/build_receipt.py --out witness-build.json
```

The sketch polls DOUT independently and makes 25 clock pulses per completed conversion. Four startup conversions settle before publication. At 115200 baud, each 125 ms CSV snapshot contains a frame sequence and board millisecond clock, followed by each corner's conversion count, last read time and signed 24-bit count. Clock pulses execute with interrupts temporarily masked to bound PD_SCK high time. Verify electrical timing at the board during bring-up. The PC appends elapsed host monotonic milliseconds. All time differences use their respective clock domains.

Install pySerial 3.5 in a project virtual environment for serial acquisition. The team verified installation and a software loopback. Running on physical hardware requires flashing the reviewed sketch to the identified Uno, then discovering its assigned port. The following physical commands are a bench handoff. Replace `COM7` with the real port. Use new files for each capture.

```powershell
python -m pip install -r hardware/witness-deck/requirements-serial.txt
python -m serial.tools.list_ports
python hardware/witness-deck/witness.py capture --port COM7 --seconds 6 --out zero.csv
```

1. **Zero in the calibration jig.** Mount all four unloaded cells in their intended orientation. Capture the final stable hold as `zero.csv`. This is the reference for the individual gains.
2. **Load one isolated cell at a time.** Apply the entire known reference load vertically at the intended loading point of FL, leaving the other three unloaded. Record `fl.csv`. Repeat for FR, RL and RR, using the correct corner mapping throughout. Simply placing a mass above an assembled corner distributes force across other supports and changes the calibration.
3. **Tare the assembled deck.** Install the empty plate, level it and capture `tare.csv`. Include fixed accessories. Measure front-to-rear and left-to-right contact-center spans.
4. **Calculate the signed slopes.** Substitute the measured mass and spans into the command below. It has been exercised on equivalent synthetic files. Keep all six raw CSV files and their companion `.meta.json` files.

```powershell
python hardware/witness-deck/witness.py calibrate --zero zero.csv --tare tare.csv --ref-fl fl.csv --ref-fr fr.csv --ref-rl rl.csv --ref-rr rr.csv --kg 1.000 --span-x-m 0.200 --span-y-m 0.150 --out bench-cal.json
```

5. **Measure a placement.** Place the reference with its known mass center over the mark, let it settle and keep it stationary through the end of capture. Save `holding.csv`. Analyze using the actual calibration and the intended profile. Read `accepted_static` and `reason` before using any force.

```powershell
python hardware/witness-deck/witness.py analyze --csv holding.csv --calibration bench-cal.json --profile raised_offset --out holding.json
```

## Reduction and rejection

For corner i, signed gain equals the change in reference counts divided by reference weight, using standard gravity 9.80665 m/s². Net reaction equals (observed counts − assembled tare counts) / signed gain. The horizontal point equals the sum of (reaction × support position) divided by total reaction. This static reduction assumes vertical parallel reactions and a level stationary plate. It describes added load relative to the empty-deck tare. It neither measures height nor predicts tip-over.

The reducer requires eight consecutive valid frames, each channel advancing, with a per-corner peak-to-peak range at most 0.20 N and a net load at least 0.50 N. It rejects ADC rails, missing values, conversion age above 200 ms, interchannel skew above 120 ms, sequence discontinuity, unsupported conversion cadence and host receive gaps. A final silence above 400 ms invalidates the hold. Compression below −0.05 N relative to tare or a point outside the support rectangle also invalidates the result. The accepted cadence tolerates independent 10 SPS converters and USB buffering. These are design choices awaiting bench characterization. A disconnected bridge can produce a plausible stable ADC output, so a firmware validity flag alone cannot verify an individual load cell.

## Bench acceptance to run before reporting a physical result

Record part numbers, mounting, cable map, reference mass and uncertainty, instrument resolution, loading position and fixture revision. With the *same* 1 kg nominal reference, perform three lift-and-replace trials at the center and three at the position (0, −30 mm). Preserve rejected reports and all raw data. Require each valid trial to recover net force within ±2% of measured mass × standard gravity, each axis within ±5 mm of its measured placement, and placement-to-placement range at each mark within 4 mm per axis. These initial budgets leave room for marking and tare error while resolving a 30 mm shift. Establish whether fixture and reference uncertainty fit the budgets before interpreting measurements. Also disconnect a converter's data connection and verify invalidation, reconnect and verify eight fresh frames for recovery. Check individual loaded-cell response and zero return after each change. There are zero physical acceptance trials in this release.

## Sources consulted on 2026-11-23

- Arduino documents the 5 V Uno Rev3 ATmega328P and board pinout. [Uno Rev3 hardware](https://docs.arduino.cc/hardware/uno-rev3/)
- The official CLI supports a standalone binary and Board Manager platform installation. [CLI installation guide](https://arduino.github.io/arduino-cli/1.6/installation/) · [Pinned release](https://github.com/arduino/arduino-cli/releases/tag/v1.6.0)
- AVIA Semiconductor specifies signed 24-bit data, rail codes, RATE, channel selection and serial clock timing in its HX711 datasheet. The actual breakout and cell still need part-specific wiring drawings. [HX711 datasheet, SparkFun-hosted copy](https://cdn.sparkfun.com/datasheets/Sensors/ForceFlex/hx711_english.pdf)
