# agents/measure.py: deterministic motion juror

A third, non-LLM juror next to the blind critics A (Sonnet) and B (Opus). It answers one question with arithmetic: did the pixels around the watched object move more than camera motion explains?

## Method
1. Decode the clip, resize to 640 px wide. Region of interest (ROI) = square of `box_frac` (0.25) of frame width centred on the attack pin.
2. Camera compensation: ORB keypoints (1500) taken only outside the ROI (ROI plus 10% padding masked out), brute-force Hamming matches, RANSAC homography last-frame -> first-frame. `camera_drift` = mean displacement of 4 corners + centre under that homography, as a fraction of frame width.
3. `diff_frac`: warp the last frame by the homography, take blurred gray abs-diff vs the first frame inside the ROI, fraction of pixels above 28/255.
4. `flow`: Farneback optical flow between 25 evenly spaced frames; per step, ROI mean magnitude after subtracting the median flow of the area outside the ROI (global motion). Summed over the clip, in percent of ROI width.
5. `motion_score = 0.5*min(diff_frac/0.20,1) + 0.5*min(flow/20,1)`.

## Thresholds (fit on bench/qa/labels.json, the 44 human-audited clips; 38 have a video and a decided label)
- score < 0.12: held. score >= 0.31: broke. In between: unclear.
- `camera_drift` > 0.08: unclear (the labelled set never exceeds 0.04, so this limit is a guard, not fitted).
- `displaced` = score >= 0.31.
Accuracy is reported in runs/_qa/measure.json (generated) and on /report (Measured gate). It is in-sample: two thresholds fitted on 38 clips. Expect it to drop out of sample.

## Jury rule (tools/measure_all.py)
Votes = critic A, critic B, CV, counting only broke/held. Admit if at least 2 agree and agreeing votes outnumber dissenters; otherwise send to human review (also when fewer than 2 jurors have decided).

## Limits
- Cannot tell which object moved: any motion inside the ROI counts (a forklift driving through, a person, boxes elsewhere in the box). Warehouse clips are the weak domain: small boxes inside a 25% ROI, and moving vehicles produce false "broke".
- Cannot see a fall that stays inside the ROI at low contrast, or an object that leaves and returns.
- Generated video has scene drift (new objects appear, textures re-render) that reads as motion; the unclear band absorbs part of this, not all.
- Big camera moves (zoom, parallax) break the planar homography; the drift gate only partly catches them.
- A gate, not a judge: use it to reject hallucinated verdicts, not to replace the critics.
