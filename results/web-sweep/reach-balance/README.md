# Why does the tall reach truck stay upright?

[Open the 3D comparison](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare) · [Show all four wheels](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare&detail=tires) · [Inspect the ballast](https://loadwiserover.com/?relay=F-N2-L3-B5&view=balance) · [Read the native command](https://loadwiserover.com/?relay=F-N2-L3-B5&view=qnx) · [Run the handoff](https://loadwiserover.com/?relay=F-N2-L3-B5)

![A carton leaves the top rack, moves to travel height, then comes to rest on a second pallet](delivery/load-path.svg)

The 3.14 m guides are fixed. Watch the **fork carriage** move. F-RT extracts the load straight back from the rack, lowers it and places it on the stationary PT1 carrier. The pallet seen under the lifted one at the transfer pad belongs to PT1. The truck stays in Shipping while the carrier takes the carton to West.

For the top corner of rack N2, the archived truck weighs 84 kg including 48 kg at the rear. The 12 kg carton and 4 kg rack pallet bring the total to 100 kg. The added mass sits ahead of the front axle. At the nominal rack position the combined mass projects **222.235 mm behind** that axle, assuming a centered load on level ground. In the calculation with the ballast mass removed it projects **61.856 mm beyond** the axle. Removing it is a hypothetical calculation. The recorded truck retained its ballast throughout.

[Check the truck at rest](tire/#a-stationary-check-before-the-turn) on the separate braking pad. At 1.40 s the rear pair carried 319.252 N. The gravity calculation using that pose predicts 319.249 N.

![The counterweight helps offset the cargo ahead of the front axle](tire/moments.svg)

## What changes while it moves?

| Question | Observation | Where to verify |
| --- | --- | --- |
| Do both rear wheels still carry weight as the forks pull back? | The smallest retained rear sum with all four wheel readings present was 179.928 N in this withdrawal. The finer host repeat gave 179.949 N. | [Original positions](placement.json) · [Archived wrenches](reactions.json) · [Plot](rear-reaction.svg) · [Closest sample](forces/desktop/minimum.jpg) |
| Why lower before turning? | The center drops by 521.4 mm between the two illustrated loaded poses. At the same recorded turn and brake request, the peak left rear tire gap was 2.306 mm raised and 0.031 mm lowered. Both finished upright. | [Wheel readings on the map](axles/) · [Compare the two stops](paired/) · [Six runs](stop/cases.json) · [One inspected tire](stop/wheel.jpg) |
| Did the pallet move too? | At 5.56 s the pallet had shifted 4.540 mm relative to the low truck's forks and 0.333 mm on the raised truck. Smaller tire clearance alone tells us little about the load on the forks. | [Compare displacement](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare&metric=pallet) · [Five browser layouts](channels/) · [Magnified tire and load readings](tire/) |
| What did QNX do? | In a separate native run, reply #75 at 1.50 s kept the speed target at zero. At #686, 13.72 s, the fork stroke had reached 0.455 m. QNX admitted the requested 0.65 m/s while the measured speed still rounded to 0.00 m/s. | [Where the weight sits](footprint/) · [Hold](footprint/desktop/hold.jpg) · [First grant](footprint/desktop/grant.jpg) · [Recorded commands](../../endurance-v2/shipping-loaded-turn/native-high/) |
| Who has the load? | At the handoff, the carrier first has support, then fork clearance, then permission to depart. These are three distinct events. | [One carton, two robots](delivery/) · [Browser order](local/delivery.json) |

The withdrawal measurements use a constant 16 kg across [30 separate rack trials](../../endurance-v2/shipping-pallet-matrix/). The [braking trials](../../endurance-v2/shipping-loaded-turn/) run on a separate level pad. Wheel clearance uses recorded geometry. Missing force packets stay unknown. A momentary gap does not establish a rollover. The map handoff is a kinematic demonstration with a separate release control. None of these results defines a hardware load rating.

### And after the brake?

The [four wheel records](tire/#did-the-truck-settle) extend through the last second. Every run ended upright with all four tire forces present at every final-window pose. The strip for the raised truck shows how the early gaps shrink. Empty readings remain unknown.

## Screen and reproduce

- [Factory Relay](relay/) follows the whole factory from dispatch to controller loss. [Could it tip?](film/) follows the upper carton, with separate shots for ballast, braking and the native command. The [portrait cut](portrait/) uses the short's time source and narration.
- [Film and measurement checks](../../../docs/TEAM_ONBOARDING.md#verify-reach-truck-balance) cover the registered archives. [The carrier walkthrough](delivery/#reproduce) includes the higher fidelity camera build, pallet fit and the transfer projection.
- The older release's root receipts record the single-truck view. The [paired release](paired/) adds the synchronized trial comparison and keeps both records available.
