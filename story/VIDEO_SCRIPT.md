# Demo video: 86 s, recorded unattended

Tone: a research instrument, not a game. No narrator persona and no jokes. The captions carry the story; music is optional (low and neutral). Every shot is a real screen of the built app replaying a real run. Nothing is mocked.

Built pages used: `/m/` (phone capture), `/stage/?run=<id>&at=<screen>`, where the screens are `hazards · seeds · cf · dose · robust · jha`, plus `/report/` and `/dataset/`. The stage holds a fully populated screen with `&at=`; `&speed=N` replays faster.

## Shot list (as recorded 15:10, run `hero-construction-v2`; matches `story/video/shots.json`)
| # | Sec | Picture | On-screen caption |
|---|---|---|---|
| 1 | 0–4 | Card: **ANYTHING THAT CAN GO WRONG, WILL.** — Murphy: counterfactual risk analysis on a world model |  |
| 2 | 4–7 | `/m/` | Photograph a real place: here, a scaffold on a construction site. |
| 3 | 7–14 | `/stage/?run=hero-construction-v2&at=hazards` | Three hazards. PAN 2 is told the cause, never the outcome. |
| 4 | 14–22 | `/stage/?run=hero-construction-v2&at=seeds` | Each one simulated on 3 seeds. A blind critic judges every clip. |
| 5 | 22–34 | `/stage/?run=hero-construction-v2&at=cf` | Same photo, same seeds. Cage the ladder: fix 0/3 failed, placebo 2/2, baseline 3/3. |
| 6 | 34–41 | `/stage/?run=hero-construction-v2&at=dose` | Dose-response: caged, the ladder holds up to moderate force, fails at severe. |
| 7 | 41–48 | `/stage/?run=hero-construction-v2&at=robust` | Adversary: escalation broke the cage in 1 of 2 seeds; flanking attacks never did. |
| 8 | 48–54 | `/stage/?run=hero-construction-v2&at=jha` | Output: a Job Hazard Analysis with measured effects. |
| 9 | 54–61 | `/wall/jha.html?id=hero-construction-v2` (scrolling) | The JHA a safety lead files: control, hierarchy, effect vs placebo, evidence clips. |
| 10 | 61–67 | `/report/` | All runs pooled: the control cuts failure by +30 pp, 95% CI [12, 46]. |
| 11 | 67–73 | `/report/` (scrolling) | Benchmark, 12 scenes, 183 clips: fix averted 19/26, placebo 7/26. |
| 12 | 73–81 | Card: **WHAT WE LEARNED ABOUT PAN 2** — Feedback for IFM / Its caption disagrees with its own video on 29% of clips (44/150). / A placebo on the same seed still 'averts' 27%: seed noise is real. / Cages and relocation render. Lids and ropes are ignored. / We publish REFUTED runs. Only 3 of 11 benchmark controls VERIFIED. |  |
| 13 | 81–86 | Card: **MURPHY** — See the failure before it happens. / Built on PAN 2 / FastPAN2 (IFM) via Reactor. |  |

Output: `story/video/murphy_demo.mp4` (86 s, 1920×1080, 24 fps), copied to `runs/_deck/murphy_demo.mp4` (public at `/runs/_deck/murphy_demo.mp4`).

Optional voice-over, for recording by hand if the owner gets back in time (one line per shot, flat delivery):
1. "Anything that can go wrong, will. So we measure it." 2. "Take a photo of a real place." 3. "Murphy proposes how it fails, and tells the world model only the cause." 4. "PAN 2 plays each one out from the photo on several seeds, and a blind critic judges every clip, so failure is a probability with an interval." 5. "Then the experiment: the same seeds, a placebo, and a real fix, one clause apart." 6. "How hard does the hit have to be?" 7. "An adversary tries new causes against the fix." 8. "And the output is the Job Hazard Analysis that safety leads already file." 9. "On our benchmark, the fix averted 19 of 26; the placebo, 7 of 26. Pooled over all runs, 30 points, interval 12 to 46." 10. "And every run becomes training data." 11. "Murphy. See the failure before it happens."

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
