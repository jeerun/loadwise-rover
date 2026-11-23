# Pocket fingers and a broad receiver

The preceding slotted fixture exposed two problems. A specimen could escape during forward travel, and its narrow destination offered little room to land. This final trial put a small heel and toe at opposite ends of each finger, reduced the length of the lip underneath each side, centered the initial reach, and closed the wrists gradually. It kept the 6 mm-wide source rail and restored the 42 mm-wide receiving table. The hands opened above the receiver, raised, and backed out. The specimen remained a free 2 g body throughout. [Registered design and proof windows](plan.json) · [Physical finger geometry](../../sim/scout_place_pocket.py)

| Integration step, both wrists closed | Minimum rise in lift proof | Final forward change | Receiver support during final proof |
| --- | ---: | ---: | ---: |
| 2 ms | 20.11 mm | 20.41 mm | 0% |
| 1 ms | 16.72 mm | 71.96 mm | 0% |

Both active trials raised the object and stayed upright. The object slipped before it could be deposited and ended on the floor in each recording. Both open-wrist controls left it on the first table. The two added end stops and revised choreography did not improve delivery in these runs. The [original active trials](../scout-place/README.md) both transferred the object to the second table. Each original trial missed a different part of the registered acceptance gate. [Independent audit](audit.json) · [2 ms object and wheel motion](both-2ms/trace.csv) · [1 ms solver events](both-1ms/contacts.json)

From the repository root, reproduce the offline audit without a Gazebo installation.

```sh
python gazebo_bridge/check_scout_place.py --study results/scout-place-pocket
```
