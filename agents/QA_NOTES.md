# QA notes, lane L7 (2026-12-13 14:45)

## Critic audit (full tables: runs/_qa/critic_audit.md, labels runs/_qa/labels.json, re-run runs/_qa/rejudge.py)
- Critic A is NOT systematically wrong: 39/44 correct before the fix (24/25 failures caught, 15/19 holds), 42/44 after.
- The 8/19 "PAN 2 caption disagrees" in live-141814-816b are PAN 2's fault, not the critic's: the caption narrates the prompt
  ("the stack collapses") even when nothing falls. PAN 2 caption label is right on only 28/44 (9 of 19 true holds captioned
  as broke). Do not use the caption as ground truth; show it as a "caption overclaims" stat.
- Failure modes found (old critic):
  1. Small + late failure in a wide scene missed (fix_a2_s2: a pallet spills at 4.0-4.9 s; at 624x352 it is a few pixels).
     This one sat on the FIX arm, so it inflated the fix effect.
  2. "Moved/handled = broke" at low confidence: forklift lifts a pallet intact (adv_flank_a2_s0), ladder top shifts (e2e flank),
     hand lifts the glass rod out (hero-lab placebo_a2_s2). The 0.6 gate turned most into "unclear" (lost seeds, n shrinks).
  3. Wrong-object failures: PAN 2 often collapses a NEIGHBOURING stack (warehouse baseline_a1_s0). Critic correctly says held.
- Fix in agents/critic.py (VERSION=2): 8 frames 0.2..4.9 s at 768x432 (was 6 at 624x352) + one ZOOM image with before/after
  crops (F1,F4,F6,F8) around the attack pin (PIN row) and around the largest camera-drift-compensated change (ECC affine
  registration + diff; CHANGE row). Prompt: handled/carried/lifted intact = held; neighbouring object failing = held.
  Result 42/44: fixes all of mode 1-2 in the audit set; 2 remaining misses are arguable (foreground boxes vs watched row;
  hand tips the beaker). Latency ~40 s per clip on Sonnet (was ~20 s) because of more pixels.
- server/orchestrator.py: attack_for_critic now carries "pin"; agent memo key includes the agent module's VERSION so the
  new critic/fixer are not masked by runs/_agentcache (old memo had no version).

## Fixer (agents/fixer.py, VERSION=2)
- PAN 2 ignores thin ropes/clamps: construction hero "lash ladder top with rope" failed 2/3; lab "rod clamped in stand" was not
  rendered. warehouse_04 hero: "steel cage" fix2 held 3/3. Fixer now prefers solid barrier/cage > relocation > heavy attachment.
- Placebo sensitivity: warehouse_04 placebo (sticker) failed only 1/3 while baseline failed 3/3 on the same seeds, so the
  wording change alone moved PAN 2. That blocks VERIFIED (effect clause compares to placebo). Keep placebos to a short colour word.
