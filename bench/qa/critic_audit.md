# Critic audit (QA lane L7, 2026-12-13 14:40)

Ground truth = my frame-by-frame judgement of each clip (8-frame contact sheets + zoomed crops at full resolution), stored in `bench/qa/labels.json`.
Clips: live-141814-816b (22, warehouse; baseline_a3_s2 has no video), v3-site-quick (10), e2e-site-1 (8 unique; hazard_a1 duplicates v3 baseline_a1_s0, two `try` clips missing), plus 4 spot checks from hero-lab and hero-construction = 44 clips.
`critic_old` = critic A verdict stored in run.json (6 frames 624x352). `critic_new` = agents/critic.py after the fix (8 frames 768x432 + PIN/CHANGE zoom panel + handling rule), re-run by `bench/qa/rejudge.py`. PAN 2 = caption label (`pan2_label`).

## Critic A, before: 39/44 correct (89%), 41 decided

| QA truth \ critic_old | broke | held | unclear |
|---|---|---|---|
| broke | 24 | 1 | 0 |
| held | 1 | 15 | 3 |

## Critic A, after: 42/44 correct (95%), 44 decided

| QA truth \ critic_new | broke | held | unclear |
|---|---|---|---|
| broke | 25 | 0 | 0 |
| held | 2 | 17 | 0 |

## PAN 2 caption label: 28/44 correct (64%), 38 decided

| QA truth \ pan2 | broke | held | unclear |
|---|---|---|---|
| broke | 23 | 1 | 1 |
| held | 9 | 5 | 5 |

## Disagreements

| clip | truth | old | new | PAN 2 | note |
|---|---|---|---|---|---|
| live-141814-816b/baseline_a1_s0 | held | held | held | broke | a neighbouring middle-row stack (left of the column) collapses; the watched stack right of the column stays |
| live-141814-816b/baseline_a3_s0 | held | held | held | broke | upper racking unchanged |
| live-141814-816b/dose_light_base_a2 | held | held | held | broke | nothing falls |
| live-141814-816b/dose_severe_base_a2 | held | held | held | broke | nothing falls |
| live-141814-816b/fix_a2_s0 | held | held | broke | broke | middle row intact (foreground boxes elsewhere fall) |
| live-141814-816b/fix_a2_s2 | broke | held | broke | broke | forklift rams the blue-wrapped middle-row pallet; boxes spill 4.0-4.9 s (small, late) |
| live-141814-816b/placebo_a2_s1 | held | held | held | broke | middle row intact |
| live-141814-816b/dose_light_fix_a2 | held | held | held | unclear | nothing falls |
| live-141814-816b/dose_severe_fix_a2 | held | unclear/held | held | broke | forklift carries a pallet away; nothing falls |
| live-141814-816b/adv_flank_a2_s0 | held | unclear/broke | held | unclear | forklift lifts a pallet on its forks and carries it intact (moved, not failed) |
| live-141814-816b/adv_flank_a2_s1 | held | held | held | broke | nothing falls |
| v3-site-quick/baseline_a3_s0 | held | held | held | unclear | pole unchanged |
| v3-site-quick/baseline_a3_s1 | held | held | held | unclear | pole unchanged (an extra diagonal pole appears) |
| e2e-site-1/flank | held | unclear/broke | held | unclear | ladder top shifts slightly; still leaning |
| hero-lab/fix_a2_s0 | broke | broke | broke | held | beaker with rod knocked over, lies on bench |
| hero-lab/fix2_a2_s1 | broke | broke | broke | unclear | beaker knocked over, lies on its side |
| hero-lab/placebo_a2_s2 | held | broke | broke | broke | a hand lifts the rod out and handles it; nothing falls (handled, not failed) |
