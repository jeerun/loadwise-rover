# Could it tip? · portrait edition

![Eight frames from the 9:16 video](overview.jpg)

The 59.33 s portrait companion reuses the [short](../film/)'s 1,780 presentation times. At 5.78 s on the trial clock the two independently measured left rear gaps appear one above the other. At native reply #686 the speed target changes first. The measured speed still rounds to zero. [The QR opens the two trials](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare). The last image is a still from the map handoff.

The private MP4 contains open English captions for muted playback. It uses the same English synthesized narration and soundtrack as the 4K landscape version. Keep the 16:9 judge cut for the competition. No MP4 is added to the web page.

After [building the short](../film/#reproduce-the-short), use the same Node, Python and FFmpeg environment. The committed timeline pins the original JPEGs and sound master by hash. Use the retained matching inputs for this conform. Independently rendered samples require a new edit record even if their geometry matches.

```powershell
$dir = "results/web-sweep/reach-balance/portrait"
node "$dir/phone.cjs" $work "$work/vert2"
python "$dir/check.py" "$work/vert2"
python "$dir/check.py" "$work/vert2" --check
```

[The conform](conform.json) identifies every frame by the [source edit](../film/frames.json), records the active caption per frame and binds the output hash. [Independent decode](verified.json) checks visible subtitle presence and blank intervals, decoded sound equality, chapter titles and timing, and QR readback from every end-card frame after scaling to 360 × 640.
