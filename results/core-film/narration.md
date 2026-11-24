# Core trials narration

**0:00 · The delivery**  
For the regular delivery, a periodic QNX process governs this rover over the network. Here the same cargo rides low and the rover docks.

**0:09 · Rack geometry**  
Raising the load moves the combined center of mass from 0.284 to 0.671 meters. The offset rack shifts it 0.081 meters to the right.

**0:21 · Rollover trial**  
Only the offset rack rolled in this host stress test. Halving the physics step moved its sixty-degree crossing by twenty milliseconds.

**0:30 · Native QNX**  
Watch the commands execute inside the QNX guest. It identifies its operating system and processor, runs Hello QNX, then evaluates an actual braking case.

**0:40 · Turn entry**  
QNX slows the rover before the turn. In this run the adaptive policy docks in 5.98 seconds. The fixed conservative policy takes 6.60.

**0:50 · Paired trials**  
All eighteen governed missions docked. Across three paired blocks, adaptive saved a median of 1.66 seconds on the low load and 0.62 on the raised, centered load.

**1:02 · Offset rack**  
The offset rack gave no consistent gain. Adaptive was 0.06 seconds faster in two blocks and 0.08 seconds slower in the third.

**1:12 · Braking demand**  
Each completed mission still recorded 20 to 48 infeasible command samples. The report retains those alongside independent roll, clearance and docking measurements.

**1:22 · Blocked IPC**  
A QNX server stalled after receiving a request. Its reply-blocked client timed out after 101 guest milliseconds.

**1:30 · Producer loss**  
We terminated the moving QNX producer. The host expired its command 77 milliseconds after the stop request and braked the rover to rest.

**1:40 · Delayed takeover**  
The same thirty kilogram load enters the same corner twice. Adaptive control on QNX starts 40 milliseconds later on the right. Will both rovers dock?

**1:48 · Docks or rolls**  
Switch at 2.04 simulated seconds and the rover docks. Switch at 2.08 and it rolls. Both runs shared the same motion up to the first intervention.

**2:00 · Middle case**  
The middle run crossed the dock line upright. When we halved the physics step and repeated it with the host controller, it rolled. That timing needs more testing.

**2:08 · Failure search**  
A delayed command can outlive the reaction budget while the plant continues accelerating. The campaign keeps the collision and its trace.

**2:18 · Reduce events**  
The reducer removes events or halves their magnitudes. It accepts a change only when physical collision persists. Every attempted change remains visible.

**2:28 · Replay the case**  
Replay executes all three policies from the reduced scenario and original time step. The adaptive collision persists in this fresh run.

**2:37 · Export a run**  
Download the evidence to inspect the target receipt, deployed governor digest, exact session and physical trace. Each run preserves its measured outcome.
