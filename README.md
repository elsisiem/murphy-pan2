# Murphy: counterfactual risk analysis on a world model

Photograph a real place. Murphy estimates how it fails and proves which fix prevents it, by running placebo-controlled experiments inside the PAN 2 world model. Built on PAN 2 / FastPAN2 (IFM) via Reactor at the IFM x Reactor PAN 2 World Model Build Day, San Francisco, 13 Dec 2026.

**[Live app](https://murphy-pan2.fly.dev/stage/) · [Demo video, 86 s](https://github.com/elsisiem/murphy-pan2/releases/download/v1.0/murphy_demo.mp4) · [Deck](https://github.com/elsisiem/murphy-pan2/releases/download/v1.0/murphy_deck.pdf) · [Benchmark report](https://murphy-pan2.fly.dev/report/)**

Across 12 real scenes and 183 clips, real fixes averted 73% of simulated failures and placebos averted 27%, an effect of +46 percentage points.

## Quickstart
```bash
git clone https://github.com/elsisiem/murphy-pan2 && cd murphy-pan2
python -m venv venv && venv/bin/pip install fastapi "uvicorn[standard]" httpx pillow anthropic \
    opencv-python-headless imageio-ffmpeg sse-starlette qrcode python-multipart numpy
printf 'REACTOR_API_KEY=...\nANTHROPIC_API_KEY=...\n' > .env    # never committed
PY=venv/bin/python tools/server.sh start                          # FastAPI on :9790
```
Open `http://127.0.0.1:9790/stage/` (live analysis), `/m` (phone capture), `/report` (benchmark), `/dataset` (Murphy Pairs) and `/wall` (runs and JHAs). Without an Anthropic key the agents fall back to the `claude -p` CLI.

Headless: `python -m server.run_headless <photo> [--quick]`. Benchmark: `python -m bench.run_bench`.

## Repository layout
| Path | What it holds |
| --- | --- |
| `engine/` | FastPAN2 client for the Reactor Generations API (upload, generate, poll, cache) |
| `gateway/` | Rate limit (3 concurrent, 10/min), priority queue, cache, spend counter |
| `agents/` | Hazard planner, blind critics, fixer, adversary, outcome-word lint, OpenCV measured gate, JHA writer |
| `server/` | FastAPI app, run orchestrator, SSE event stream |
| `web/` | Plain HTML/CSS/JS front ends: stage, phone, wall, report, dataset |
| `bench/` | Benchmark runner, metrics, human-label QA (`bench/qa/`) |
| `scenes/` | 24 openly licensed photos and the three hero photos |
| `dataset/` | Murphy Pairs export |
| `story/` | Deck source and video recorder |
| `docs/` | API contract, measured-gate notes, QA notes, long description |

## How it works
Safety leads already file a Job Hazard Analysis (JHA) before risky work: hazards, controls, ranked by judgement. Nobody gets to observe the failure, and nobody tests whether the chosen control changes the outcome. World models exist to "see what would happen before you act". Murphy uses PAN 2 to turn that guess into a measurement.

**How a run works**
1. **Hazards.** A planner agent reads the photo and proposes three hazards. Each one is a *cause-only* prompt: an actor, a violent trigger, and a named fragile fact ("the bamboo poles slam into the aluminium ladder leaning loosely against the wooden plank"). A lint rejects outcome words, so PAN 2 is never told what happens.
2. **Monte Carlo.** FastPAN2 rolls each cause forward from the photo (the photo is frame 0) on K = 3 seeds, live and in the benchmark. A blind critic watches eight frames of each clip and answers failed / held / unclear, citing frames. It never sees the prompt, the caption or which arm it is judging. Output: P(failure) with a Wilson 95% interval.
3. **Controlled counterfactual.** For the headline hazard, a fixer proposes one changed fact (an elimination, engineering or administrative control) and a **placebo** that changes only an irrelevant attribute (the ladder painted red). Both prompts swap exactly one clause and run on the same seeds as the baseline. Effect = P(fail | placebo) − P(fail | control). Tiers: VERIFIED / INCONCLUSIVE / REFUTED.
4. **Dose–response.** The trigger intensity is swept (light / moderate / severe contact) on the baseline and on the control. This gives the control's failure threshold.
5. **Adversarial robustness.** An adversarial planner searches for new causes that defeat the control (escalate or flank), each tested on seeds. We report how many adversarial seeds broke the control.
6. **Output.** A JHA in the OSHA 3071 format (task, hazards ranked by P(failure) × severity, controls by hierarchy with measured effect sizes, evidence clips for each row, limits). It exports as HTML and JSON.

**A worked example (hero run `hero-construction-v2`, VERIFIED).** A photo of a two-storey building wrapped in a bamboo scaffold. Hazard: a strong jolt sends the bamboo poles into an aluminium ladder leaning loosely against a plank. Baseline: 3/3 seeds fail. Placebo (paint the ladder red): 2/2 fail. Control, "cage the ladder to the wall" (an engineering control): 0/3 fail. Effect +1.00, 95% CI [+0.14, +1.00]. Dose–response: without the cage the ladder fails at moderate force; caged, it holds up to moderate and fails at severe. Adversarial test: an escalated cause broke the cage in 1 of 2 seeds, and the flanking cause never did. A second hero run, a warehouse aisle (`bench-142531-0ef0`), is also VERIFIED.

**Evaluation honesty layer.** Two blind critics from different model families judge every benchmark clip. They agree on 143/183 clips (78%, Cohen's κ 0.64). In a QA audit against human frame-by-frame labels, the critic matched on 42/44 clips (95%); PAN 2's own caption matched on 28/44. Across the benchmark, PAN 2's caption disagrees with its own video on 44/150 clips (29%). That is why verdicts come from frames and not captions. Artifact flags and "unclear" verdicts score for nobody.

**The Murphy Report.** The same pipeline runs headless over 12 openly licensed real photos in 6 domains (construction, gym, kitchen, lab, robot workcell, warehouse), K = 3, 183 clips.
- Benchmark, 12 scenes: 50/98 hazards failed (51%). The control averted the failure in 19/26 cases (73%) and the placebo in 7/26 (27%): an effect of +46 percentage points. 3 of 11 controls reached VERIFIED.
- All runs pooled (benchmark, hero and live runs, as the `/report` headline shows): the control lowers the failure rate by 30 pp, 95% CI [12, 46], over 21 runs (fix failed 24/65 clips, placebo 37/55).
- No playbook lift: the hazard planner broke 14/28 (50%) without the learned playbook and 36/70 (51%) with it. We report that as measured.

**What we learned about PAN 2 (feedback for IFM).**
- Its caption disagrees with its own video on 29% of benchmark clips.
- A placebo (a colour or a label, on the same seed) still "averts" the failure 27% of the time. Changing one word moves the rollout, so any single before/after clip is an anecdote; we report this as the noise floor.
- What renders: relocation (laid flat, moved away) and barriers (a bolted cage, a mesh guard). What is ignored: attribute-only changes such as a lid or a rope. Events need violent verbs, and the camera drifts wider over 5 s.
- The engine refuses to overclaim. A lab run came back REFUTED (clamping a glass rod: the fix failed 3/3, the placebo 2/3), and it is published next to the successes.

**Murphy Pairs (tool path).** Each analysis also produces labelled minimal pairs: same frame, same seeds, one clause apart, with failure and success labels from the blind critic. This matches the event's own tool example, "a generator of success and failure clips for training agents". Intended uses: failure prediction, reward models, and testing whether a VLM can tell which of two futures is the safe one. `/dataset` lets you browse them and download `pairs.jsonl`, the clips and a dataset card. Limits: the clips are simulated and the labels come from a critic, not a person.

**Who it is for.** (1) Site, warehouse and lab leads, who can build a briefing from today's photo with tested controls, while a human still makes every decision. (2) Robotics and agent-learning teams, who need matched failure/success data from real scenes.

**Limits, stated plainly.** This is a simulation, not a safety certification, and every screen says so. From our own tests: soft verbs produce no event, attribute-only controls (a lid, a rope) are not rendered, the camera drifts wider, and small events in wide high shots are hard to judge. The planner avoids these cases, and the report shows our failures next to our successes.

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
- Live app: https://murphy-pan2.fly.dev/stage/
- Full analysis (VERIFIED hero run): https://murphy-pan2.fly.dev/stage/?run=hero-construction-v2
- Benchmark report: https://murphy-pan2.fly.dev/report/
- Job Hazard Analysis for the hero run: https://murphy-pan2.fly.dev/wall/jha.html?id=hero-construction-v2
- Demo video (86 s, narrated): https://github.com/elsisiem/murphy-pan2/releases/download/v1.0/murphy_demo.mp4
- Pitch deck (PDF): https://github.com/elsisiem/murphy-pan2/releases/download/v1.0/murphy_deck.pdf
- X post: https://x.com/elsisiem/status/2132275727680798807
- Repo: https://github.com/elsisiem/murphy-pan2
