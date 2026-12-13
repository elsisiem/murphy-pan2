# Murphy — submission description

Numbers marked `{{...}}` are filled at 3:50 from `web/report/metrics.json` (run `python -I story/fill.py --metrics` for the deck; paste the same values here). Public URL: see `../PUBLIC_URL`.

## Name
**Murphy** — a counterfactual risk-analysis engine on a world model.

## Tagline (≤ 80 chars)
Photograph a real place. Estimate how it fails, and prove which fix prevents it.

## Short description (≤ 300 chars, for the form)
Murphy turns one photo of a real workplace into a Job Hazard Analysis with measured evidence. It runs each failure in PAN 2 from that photo over several seeds, then runs a placebo-controlled test to prove which single change prevents it. Every clip is judged by a blind critic.

## Long description
Safety leads already file a Job Hazard Analysis (JHA) before risky work: hazards, controls, ranked by judgement. Nobody gets to observe the failure, and nobody tests whether the chosen control changes the outcome. World models exist to "see what would happen before you act". Murphy uses PAN 2 to turn that guess into a measurement.

**How a run works**
1. **Hazards.** A planner agent reads the photo and proposes three hazards. Each one is a *cause-only* prompt: an actor, a violent trigger, and a named fragile fact ("kicks a loose board lying on the edge of the plank"). A lint rejects outcome words, so PAN 2 is never told what happens.
2. **Monte Carlo.** FastPAN2 rolls each cause forward from the photo (the photo is frame 0) on K seeds: 3 live, 5 in the benchmark. A blind critic watches six frames of each clip and answers failed / held / unclear, citing frames. It never sees the prompt, the caption or which arm it is judging. Output: P(failure) with a Wilson 95% interval.
3. **Controlled counterfactual.** For the headline hazard, a fixer proposes one changed fact (an elimination, engineering or administrative control) and a **placebo** that changes only an irrelevant attribute (the board painted red). Both prompts swap exactly one clause and run on the same seeds as the baseline. Effect = P(fail | placebo) − P(fail | control). Tiers: VERIFIED / INCONCLUSIVE / REFUTED.
4. **Dose–response.** The trigger intensity is swept (light / moderate / severe contact) on the baseline and on the control. This gives the control's failure threshold.
5. **Adversarial robustness.** An adversarial planner searches for new causes that defeat the control (escalate or flank), each tested on seeds. We report "k of n adversarial causes defeated".
6. **Output.** A JHA in the OSHA 3071 format (task, hazards ranked by P(failure) × severity, controls by hierarchy with measured effect sizes, evidence clips for each row, limits). It exports as HTML and JSON.

**Evaluation honesty layer.** Two blind critics from different model families judge every benchmark clip, and we publish their agreement (Cohen's κ). We also publish how often PAN 2's own caption disagrees with its video, which is why verdicts come from frames and not captions. Artifact flags and "unclear" verdicts score for nobody.

**The Murphy Report (benchmark).** The same pipeline runs headless over {{SCENES}} openly licensed real photos across construction, warehouse, office/lab and other domains: {{CLIPS}} clips. Headline: the control averted the failure in {{FIX_K}}/{{FIX_N}} cases and the placebo in {{PLA_K}}/{{PLA_N}}, an effect of {{EFFECT_PP}} percentage points. Critic agreement is {{KAPPA}} and caption–video disagreement is {{CAPDIS_PCT}}%. All of these are on `/report` with their n, including the failures.

**Murphy Pairs (tool path).** Each analysis also produces labelled minimal pairs: same frame, same seeds, one clause apart, with failure and success labels from the blind critic. This matches the event's own tool example, "a generator of success and failure clips for training agents". Intended uses: failure prediction, reward models, and testing whether a VLM can tell which of two futures is the safe one. `/dataset` lets you browse them and download `pairs.jsonl`, the clips and a dataset card. Limits: the clips are simulated and the labels come from a critic, not a person.

**Who it is for.** (1) Site, warehouse and lab leads, who can build a briefing from today's photo with tested controls, while a human still makes every decision. (2) Robotics and agent-learning teams, who need matched failure/success data from real scenes.

**Limits, stated plainly.** This is a simulation, not a safety certification, and every screen says so. From our own tests: soft verbs produce no event, attribute-only controls (a lid) are not rendered, the camera drifts wider, and small events in wide high shots are hard to judge. The planner avoids these cases, and the report shows our failures next to our successes.

## How PAN 2 is used
- **Model:** `reactor/fast-pan2` (FastPAN2) through the Reactor API, using `prompt_mode: "rewrite"` with 5 s clips. The photo is uploaded once per run and its `file_id` is reused.
- **Photo as start frame:** every clip begins at the user's photo, a 1248×704 crop.
- **Seeded counterfactuals:** baseline, placebo and control prompts are byte-identical except for one clause, and they run on the same seeds. This is what turns PAN 2 into an experimental apparatus.
- **Sampling:** seeds are treated as samples from PAN 2's predictive distribution. Failure becomes a probability with an interval.
- **Speed:** FastPAN2 rendered a 5 s clip in 15–20 s end to end in our tests, with 3 in parallel, so a full analysis (~23 clips) takes about 3 minutes. That speed is what makes Monte Carlo and a control arm possible live.
- **Caption as a signal:** PAN 2's rewritten caption (`result.json`) is stored as "PAN 2 predicted" and checked against the critic's reading of the video.
- **Gateway:** a single local gateway enforces 3 concurrent and 10 per minute, runs a priority queue (live > hero > bench), caches by (image, prompt, seed) and counts spend.

## Tech stack
- **World model:** PAN 2 / FastPAN2 (IFM) via Reactor.
- **Agents:** Claude (`claude-opus-5-5` for the hazard planner, fixer and adversary; `claude-sonnet-5-5` + `claude-opus-5-5` as blind critics A/B) with JSON-schema structured outputs.
- **Server:** Python, FastAPI, SSE event stream, a run store on disk (`runs/<id>/run.json`), a replayable event log.
- **Video:** OpenCV for frame extraction; imageio-ffmpeg for share clips.
- **Front end:** plain HTML/CSS/JS. `/stage` is the live analysis, `/m` is phone capture via QR, `/report` is the benchmark, `/dataset` is Murphy Pairs and `/wall` is the runs index.
- **Built by:** one person directing a fleet of Claude Code agents, each lane owning one part of the system.

## Links
- Live app: {{PUBLIC_URL}} (from `murphy/PUBLIC_URL`; trycloudflare tunnel, live during judging)
- Live stage: {{PUBLIC_URL}}/stage/
- Benchmark: {{PUBLIC_URL}}/report/
- Dataset: {{PUBLIC_URL}}/dataset/
- Demo video: {{VIDEO_URL}}
- Pitch deck: `story/deck/murphy_deck.pdf`
- Repo: {{REPO_URL}}
- Post: {{POST_URL}}
