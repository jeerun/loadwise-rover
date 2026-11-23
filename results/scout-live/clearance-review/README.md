# Factory aisle clearance review

The original factory viewer drew a telescopic guide from the scout's body to each measured lift carriage. The left guide cut through the source table's transverse bracket in **all three displayed handling trials**. At 4 g, the same guide cut through the receiver bracket. The Gazebo world contains the carriage, forearm and finger solids, while the span between the chassis and the carriage was web artwork. The investigation preserves the original recordings. [Per-solid evidence](audit.json) · [Displayed recordings](../factory-recordings.json)

| Displayed trial | Physical scout to source bracket | Physical scout to receiver bracket | Minimum machine-housing clearance | Original drawn left lift sleeve at source | Original drawn left lift sleeve at receiver |
|---|---:|---:|---:|---:|---:|
| Handling 2 g, 1 ms | +5.47 mm | +4.90 mm | +55.49 mm | −8.01 mm at 9.33 s | +16.02 mm |
| Handling 4 g, 1 ms | +5.06 mm | +4.14 mm | +55.98 mm | −8.01 mm at 6.30 s | −3.53 mm at 30.28 s |
| Handling 8 g, 1 ms | +4.58 mm | +4.35 mm | +55.74 mm | −8.12 mm at 7.03 s | −8.09 mm at 26.95 s |
| Dispatch / floor course / crossing yield / straight, 2 ms | — | — | +56.00 mm rounded | — | — |

At 4 g, the original guide's **longitudinal centerline** lay inside the source bracket from 6.10 through 6.63 s and the receiver bracket from 29.70 through 31.31 s. The physical chassis passed below the cantilever. Each upright post sat 220 mm to the side of its table center. The minimum sampled robot-to-post distance bound was 110.00 mm. None of the sampled scout rigid-shape centers traversed a fixed table or housing center plane with its other two coordinates inside that solid.

The source tabletop did contact the specimen, as intended. Independently, the computed **physical finger ledge** and source tabletop overlapped by up to 0.943 mm during closure around 3.58–4.65 s. The left ledge and receiving surface reached 0.038 mm overlap in the 2 g run and 0.043 mm in the 4 g run. This is retained geometric penetration at the sampled poses. The table had no sensor reporting every finger/table pair. Positive packet evidence for the specimen/table interface does not measure a finger/table wrench.

The 4 g specimen tilted 3.79° at 33.10 s. Its final center was (1.1567, approximately 0, 0.1300) m and the specimen rested level on the receiver. Real receiver contact spanned 33.626–38.501 s. The 8 g specimen missed the receiver and came to rest on the floor. All three displayed handling runs recorded zero scout or specimen contacts with a machine housing. The separate straight-drive ablation struck the moving trolley, with 1,134 positive solver records for the scout shell/trolley pair. The historical 2 ms handling trials include a genuine cabinet impact in the 2 g trial. [All mass/step results](../payload-weights/README.md)

## Reproduction

From the repository root, use Python with NumPy. The locked Windows Gazebo installation provided NumPy 2.5.5 for this review.

```sh
python results/scout-live/clearance-review/check.py --check
```

The checker verifies the exact registered journal and SDF hashes, reconstructs each local collision shape from its Gazebo link pose, then tests oriented boxes on the 15 separating axes and spheres against boxes. A positive box result gives a lower bound on Euclidean separation. A negative value measures the least translation along a separating axis needed to clear the overlapping boxes. The script verifies known rotated, corner-separated and overlapping fixtures. For the historical artwork it reconstructs the exact square beams, sleeves and 0.4 mm rendering cutoff in revision `ae149cea78d2`, and clips each beam axis against the true bracket box.

The handling calculations use 3,850 recorded frames at 10 ms spacing per run. The remaining four scenarios use 651 frames at 40 ms spacing each. Continuous inter-sample clearance cannot be inferred from these samples alone. The archived 1 ms positive solver packets supply extra evidence for the specimen and machine sensors; contact counts can include repeated ticks of a single contact. The review covers both housings and all eight table solids. Floor fixtures and moving-trolley encounters retain their separate physical qualification. The guide measurements refer to the original artwork and serve as regression witnesses for its removal.

Two captures of the 4 g source departure use the same archived frame requested at 6.30 s. The corrected scene removes the graphic sleeve. [Prior view](../camera-review/pickup-before.png) · [Corrected view](../camera-review/pickup-after.png) · [Measured camera regression](../camera-review/after.json)
