# Murphy Pairs

Minimal counterfactual video pairs built from real photographs with PAN 2 (Reactor), for physical failure analysis.

## What it is
One record per hazard. Each record holds four short clips of the same photo, from the same
seed unless noted, differing by one clause of the prompt:

| arm | prompt | seed | expected |
|---|---|---|---|
| hazard | cause only (ends at contact) | s | failure |
| fix | one fact changed (move / tie down / barrier) | s | success |
| placebo | one irrelevant fact changed (colour, label) | s | failure |
| reseed | fix prompt | s + 500 | success |

`diff.from` / `diff.to` is the exact swapped clause. Every clip carries a blind critic's label
(`failure` = broke, `success` = held, `unclear`) with cited frames, plus PAN 2's own caption
prediction (`pan2_predicted`) so caption/video disagreement can be studied. `tier` is
verified / inconclusive / broken.

## Current contents
9 scenes, 21 hazards, 56 clips. Break rate 15/21 (71.4%);
fix averted 9/12 (75.0%); placebo averted 2/12 (16.7%);
verified 7/12 (58.3%); critic A/B agreement 37/42 (88.1%).
Multi-seed (K seeds per arm, Wilson 95% intervals), 2 runs: P(failure | baseline) 1.00 [0.34, 1.00] (2/2); P(failure | placebo) 1.00 [0.34, 1.00] (2/2); P(failure | fix) 0.50 [0.10, 0.91] (1/2); effect +0.50 [-0.27, +0.91]; critic A/B Cohen's kappa n/a (n=0).

## Intended use
Failure prediction, reward models for physical outcomes, and testing whether a vision-language
model can tell which of two futures is the safe one when the visible difference is a single fact.

## Limits
Clips are simulated by a world model, not recordings of real events. Labels come from LLM critics
(not humans) and can be wrong; the placebo arm exists to expose confounds, and where it also holds the
record is marked inconclusive. Physics is coarse. Not a safety certification. Photos remain under
their original licences (see scenes/manifest.json).
