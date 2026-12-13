# Judge Q&A crib + live-demo runbook

## Q&A (answer in 2–3 sentences, then stop)

**"Isn't this just text-to-video?"**
The prompt PAN 2 gets is cause-only: it ends at the moment of contact, and a lint blocks outcome words. That box is on screen as "Told PAN 2". The failure is PAN 2's prediction from a photo it had never seen. Then one clause changes while seeds and frame stay fixed, and we measure the difference against a placebo. A text-to-video prompt has no control arm.

**"How do you know the fix caused it, not seed noise?"**
That is what the placebo arm is for. It runs on the same seeds with an irrelevant change (colour, a label). Effect = P(fail | placebo) − P(fail | control), with a 95% interval. VERIFIED only if the intervals separate, or the effect is ≥ 2/3 with every baseline seed failing. Otherwise the tier is INCONCLUSIVE, and we show it as such. On the benchmark the placebo "worked" {{PLA_K}}/{{PLA_N}} times; that is our noise floor, and it's published.

**"Only 3 seeds? Those intervals are wide."**
Yes, and the interval is shown, so the width is visible rather than hidden. Live runs use K = 3 because of the rate limit (10 clips/min); the benchmark uses K = 5. The tiers are deliberately conservative: a wide interval gives INCONCLUSIVE, never a false VERIFIED. More seeds is just more budget.

**"How do you know the critic is right?"**
It is blind to the prompt, the caption and the arm, it must cite frames, and it can say "unclear", which scores for nobody. On the benchmark two critics from different models judge every clip: Cohen's κ = {{KAPPA}}. We also publish how often PAN 2's own caption disagrees with its video ({{CAPDIS_PCT}}%), which is why verdicts come from frames.

**"Is the physics good enough for safety decisions?"**
No, and we never say it is. Every screen and the JHA carry "simulation, not a certification; a human decides", which matches IFM's own guidance. What it gives is evidence a safety lead would not otherwise have: the failure, seen in their own photo, and which control changed it. We also publish what breaks it: soft verbs, attribute-only fixes (a lid is ignored), small events in wide shots, and camera drift.

**"Couldn't an LLM just list the hazards?"**
Listing is step one, and a list is a guess. In our tests a plausible fix (a lid) never showed up in the video, while moving or tying the object did. The simulation is what tests the guess, and the placebo is what tests the simulation.

**"What's the dose–response for?"**
"Does the fix hold" has no single answer; it depends on how hard the hit is. We sweep the trigger (light / moderate / severe) on the baseline and on the control and report the threshold: "holds up to moderate, fails at severe". That is the answer a site lead actually needs.

**"Why PAN 2 specifically?"**
Four properties we rely on. Your photo is frame 0. Seeds give a reproducible paired comparison. Seeds also act as samples, so failure becomes a probability. And FastPAN2 is fast enough (15–20 s per clip, 3 in parallel) to run ~23 clips per analysis live. PAN 2's own caption is also used as a separate signal, and it gets checked against the video.

**"Who uses it?"**
First, a site, warehouse or lab lead, who gets a JHA with evidence from a phone photo before the shift. Second, robotics and agent-learning teams: every run yields Murphy Pairs, matched failure/success clips one clause apart with labels, which is the event's own "generator of success and failure clips" tool example.

**"What did you build today vs before?"**
All of it was built today, by one person directing a fleet of Claude Code agents: the gateway, agents, orchestrator, stage, phone capture, benchmark, report, dataset and this deck. The benchmark ran on openly licensed photos during the build.

**"What breaks it?"** Wide high shots where the event is tiny, objects at the frame edge, attribute-only fixes, and soft triggers. The planner is told to avoid them, the capture page coaches the photo, and `/report` shows our failures.

---

## Live-demo runbook (top 6, ~5 min; 17:45)

**Before (at 5:15–5:30)**
- [ ] `curl -s 127.0.0.1:9790/api/health`: ok. The public URL loads `/stage/` on a phone over mobile data.
- [ ] Shoot the judges' table in the room and let a full run finish. **This is the fallback run for this room.** Note its id.
- [ ] Hero runs are cached (construction first). Check the spend/credits at `/api/spend`.
- [ ] Two tabs only: `/stage/` (fullscreen, `F`) and `/report/`. Laptop on power, turbo off, nothing else running.
- [ ] The deck PDF is open on a second device in case the projector is the problem.

**Script**
1. (0:00) Open on the `/stage` idle screen. "Murphy is a counterfactual risk-analysis engine on PAN 2. It takes a photo of a real place and estimates how it fails, and which change prevents it."
2. (0:20) A judge scans the QR and shoots the table: landscape, stepped back, an object near a table edge mid-frame. Or we shoot it.
3. (0:40) Hazards screen: "PAN 2 gets the cause only, never the outcome. The lint proves it."
4. (1:00) Seeds screen: "Each hazard runs on several seeds. A blind critic, which never sees the prompt, judges every clip. So failure is a probability with an interval."
5. (1:40) Counterfactual screen: "Now the experiment. Same seeds: the baseline, a placebo, the fix. One clause apart." Let the rows land. **Stop talking.** Point at the effect interval and the tier.
6. (2:30) Dose and robustness: "How hard does the hit have to be, and can an adversary find a cause that beats the fix?"
7. (3:00) JHA screen: "This is the output, in the format safety leads already file."
8. (3:20) `/report`: "Across {{SCENES}} real scenes: the fix averted {{FIX_K}}/{{FIX_N}}, the placebo {{PLA_K}}/{{PLA_N}}. Critic κ {{KAPPA}}. Every run is also training data: `/dataset`."
9. (3:50) Close: "See the failure before it happens."

**Fallback ladder**
- A wave passes 60 s or errors: press **R**. The stage replays the room's run from 5:30, with a REPLAY badge. Say so: "This is the run we did of this table at 5:30."
- The live photo renders badly: press **1** for the construction hero.
- Network or tunnel down: everything in `runs/`, `/report` and `/dataset` plays from localhost.
- INCONCLUSIVE or REFUTED live: that is the method working. "The placebo did as well as the fix, so Murphy won't claim it. That is the point of a control arm."
