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
22 scenes, 70 hazards, 119 clips. Break rate 38/65 (58.5%);
fix averted 14/22 (63.6%); placebo averted 6/23 (26.1%);
verified 5/23 (21.7%); critic A/B agreement 45/58 (77.6%).
Multi-seed (K seeds per arm, Wilson 95% intervals), 21 runs: P(failure | baseline) 0.88 [0.76, 0.94] (49/56); P(failure | placebo) 0.67 [0.54, 0.78] (37/55); P(failure | fix) 0.37 [0.26, 0.49] (24/65); effect +0.30 [+0.12, +0.46]; critic A/B Cohen's kappa n/a (n=0).

## Intended use
Failure prediction, reward models for physical outcomes, and testing whether a vision-language
model can tell which of two futures is the safe one when the visible difference is a single fact.

## Limits
Clips are simulated by a world model, not recordings of real events. Labels come from LLM critics
(not humans) and can be wrong; the placebo arm exists to expose confounds, and where it also holds the
record is marked inconclusive. Physics is coarse. Not a safety certification. Photos remain under
their original licences (see scenes/manifest.json).
