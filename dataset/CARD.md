# Murphy Pairs

Minimal counterfactual video pairs built from real photographs with PAN 2 (Reactor).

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
6 scenes, 12 hazards, 42 clips. Break rate 10/12 (83.3%);
fix averted 8/10 (80.0%); placebo averted 2/10 (20.0%);
verified 6/10 (60.0%); critic A/B agreement 37/42 (88.1%).

## Intended use
Failure prediction, reward models for physical outcomes, and testing whether a vision-language
model can tell which of two futures is the safe one when the visible difference is a single fact.

## Limits
Clips are simulated by a world model, not recordings of real events. Labels come from LLM critics
(not humans) and can be wrong; the placebo arm exists to expose confounds, and where it also holds the
record is marked inconclusive. Physics is coarse. Not a safety certification. Photos remain under
their original licences (see scenes/manifest.json).
