# Demo video: 75 s, recorded unattended

Tone: a research instrument, not a game. No narrator persona and no jokes. The captions carry the story; music is optional (low and neutral). Every shot is a real screen of the built app replaying a real run. Nothing is mocked.

Built pages used: `/m/` (phone capture), `/stage/?run=<id>&at=<screen>`, where the screens are `hazards · seeds · cf · dose · robust · jha`, plus `/report/` and `/dataset/`. The stage holds a fully populated screen with `&at=`; `&speed=N` replays faster.

## Shot list (matches `story/video/shots.json`)
| # | Sec | Picture | On-screen caption |
|---|---|---|---|
| 1 | 0–4 | Title card: ink background, **ANYTHING THAT CAN GO WRONG, WILL.**, amber cursor block | sub: "Murphy: counterfactual risk analysis on a world model" |
| 2 | 4–8 | `/m/` capture page (one camera button, landscape hint) | Photograph a real place. |
| 3 | 8–15 | `/stage` **01 Hazards**: the photo with three numbered pins, and the cause-only prompts marked CAUSE-ONLY | Three hazards. PAN 2 is told the cause, never the outcome. |
| 4 | 15–25 | `/stage` **02 Seeds**: a clip grid, one tile per seed, with FAILED / HELD verdicts and P(failure) + 95% CI bars | Each one simulated on several seeds. A blind critic judges every clip. |
| 5 | 25–39 | `/stage` **03 Counterfactual**: rows for baseline / placebo / fix, the one-clause diff, the effect with its interval, and the tier stamp | Same photo, same seeds. Placebo vs control: one clause apart. |
| 6 | 39–46 | `/stage` **04 Dose–response**: light / moderate / severe on the baseline and the fix | Dose–response: how hard does the hit have to be? |
| 7 | 46–52 | `/stage` **05 Robustness**: adversarial causes and k of n defeated | An adversary searches for causes that defeat the fix. |
| 8 | 52–58 | `/stage` **06 JHA**: the Job Hazard Analysis table, ranked, with evidence | Output: a Job Hazard Analysis with measured effects. |
| 9 | 58–66 | `/report/` scrolling: counters with n, critic κ, caption≠video, the grid of pairs | Benchmark on real scenes. Every number has an n. |
| 10 | 66–71 | `/dataset/` scrolling minimal pairs | Every run exports labelled failure/success pairs. |
| 11 | 71–76 | End card: **MURPHY**, the URL | "See the failure before it happens. Built on PAN 2 (IFM) + Reactor." |

Optional voice-over, for recording by hand if the owner gets back in time (one line per shot, flat delivery):
1. "Anything that can go wrong, will. So we measure it." 2. "Take a photo of a real place." 3. "Murphy proposes how it fails, and tells the world model only the cause." 4. "PAN 2 plays each one out from the photo on several seeds, and a blind critic judges every clip, so failure is a probability with an interval." 5. "Then the experiment: the same seeds, a placebo, and a real fix, one clause apart." 6. "How hard does the hit have to be?" 7. "An adversary tries new causes against the fix." 8. "And the output is the Job Hazard Analysis that safety leads already file." 9. "On our benchmark, the fix averted {{FIX_K}} of {{FIX_N}}; the placebo, {{PLA_K}} of {{PLA_N}}." 10. "And every run becomes training data." 11. "Murphy. See the failure before it happens."

## Automatic recording (the owner is away from the laptop)
The recorder is `story/video/record.py`. It runs one headless Chromium with one tab and drives it over the DevTools protocol (Playwright's node driver is broken here). It grabs JPEG screenshots as fast as CDP allows (about 5 fps on this box) and resamples them to a constant 24 fps. Captions are burned in with PIL, title cards are drawn in PIL, and the mp4 is written with the bundled ffmpeg from `imageio-ffmpeg`. Chromium is closed at the end. Tested at 14:24 on run `v3-site-quick` (shot 5: 66 grabs in 14 s, mp4 OK).

```bash
cd /home/hatem/pan2hack/murphy
# 1. pick the hero run (VERIFIED, construction preferred): runs/<id>/run.json with tier "verified"
# 2. check one shot first (~15 s)
/home/hatem/pan2hack/venv/bin/python -I story/video/record.py --run <HERO_ID> --only 4 --out /tmp/check.mp4
# 3. record the whole thing (~80 s wall)
/home/hatem/pan2hack/venv/bin/python -I story/video/record.py --run <HERO_ID> --out story/video/murphy_demo.mp4
```
- The server must be up on `:9790` (`/api/health`). If it is down, use `--base` with the public URL.
- Edit captions or timings in `story/video/shots.json`; it needs no code change.
- The stage animates while it sits on a screen, so the frames are live, not stills. To show a wave landing in real time, change shot 4's URL to `/stage/?run={RUN}&speed=3` (no `at`) and lengthen it.
- Numbers in captions (shot 9) should be pasted after the 3:50 freeze.
- Upload: X (native video, ≤ 140 s) and the form's video link (YouTube unlisted or a Drive link).
- The share clip for the post is the counterfactual screen (shot 5) alone: `--only 4 --out story/video/trial_clip.mp4`.
