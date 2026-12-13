# Submission form answers (do not submit from here)

Form: https://docs.google.com/forms/d/e/1FAIpQLSdFEavNmyPbd-ti0I6o3Z5Mx2OS-o5dI6yuReb0ga0nvVQlYg/viewform
Fields read from the live form on 13 Dec 2026, 15:15. Closes at **5:00 PM sharp**. One submission per team. Required fields are marked *.

| # | Field | Answer |
|---|---|---|
| 1 | Team Name * | Murphy |
| 2 | Team Lead Full Name * | <FULL NAME> |
| 3 | Team Lead Email * | <EMAIL> |
| 4 | Team Lead LinkedIn URL | <LINKEDIN URL> |
| 5–13 | Member 2–4 name / email / LinkedIn | leave blank (solo, with a fleet of Claude Code agents) |
| 14 | Project Name * | Murphy |
| 15 | One-line Description * | A counterfactual risk-analysis engine on PAN 2: photograph a real place, estimate how it fails, and prove which change prevents it with a placebo-controlled test. |
| 16 | Track * | 🤖 Build an application — something a person or AI agent would use, with PAN 2 doing the simulating |
| 17 | Project Description * | see below (paste as is) |
| 18 | Pitch Deck Link * | https://fishing-watching-performer-biotechnology.trycloudflare.com/runs/_deck/murphy_deck.pdf |
| 19 | Demo Video Link * | https://fishing-watching-performer-biotechnology.trycloudflare.com/runs/_deck/murphy_demo.mp4 |
| 20 | GitHub / Code Repo Link | <GITHUB_REPO_URL> |
| 21 | Social Media Post Link (X or LinkedIn) * | <POST_URL> (the X post from POSTS.md, Post 1) |

**Link durability.** The deck and video links go through the trycloudflare tunnel, which dies when the laptop or server stops, and judging (top-6 pick) happens after 5:00. If there is time, upload `story/deck/murphy_deck.pdf` and `story/video/murphy_demo.mp4` to Google Drive or YouTube (unlisted, "anyone with the link") and use those links in fields 18 and 19 instead. Keep the tunnel links in the description as the live app.

## 17 · Project Description (paste)

Murphy turns one photo of a real workplace into a Job Hazard Analysis backed by measured evidence.

What it does: a planner agent reads the photo and proposes three hazards as cause-only prompts. PAN 2 is told the cause, never the outcome, and a lint blocks outcome words. FastPAN2 rolls each cause forward from the photo (the photo is frame 0) on 3 seeds, and a blind critic that never sees the prompt, caption or arm judges every clip from its frames. Failure becomes a probability with a 95% interval. For the worst hazard, Murphy runs a controlled counterfactual on the same seeds: the baseline, a placebo (an irrelevant change such as paint colour) and a real control, each one clause apart. Effect = P(fail | placebo) − P(fail | control). It then sweeps trigger intensity (dose–response) and runs an adversary that searches for causes that defeat the control. The output is an OSHA-style JHA with the evidence clips attached.

Hero run (VERIFIED): a bamboo scaffold with a loose aluminium ladder. Baseline 3/3 seeds fail, placebo 2/2, "cage the ladder to the wall" 0/3, effect +1.00 [+0.14, +1.00]. Caged, it holds up to moderate force and fails at severe; an escalated attack broke it in 1 of 2 seeds, and flanking attacks never did.

Benchmark (12 openly licensed scenes, 6 domains, 183 clips): the fix averted 19/26 failures and the placebo 7/26 (+46 pp). Pooled over all runs: +30 pp, 95% CI [12, 46]. Two blind critics agree at Cohen's κ 0.64; against human frame-by-frame labels the critic is right on 42/44 clips, PAN 2's own caption on 28/44.

What we learned about PAN 2 (feedback for IFM): its caption disagrees with its own video on 29% of clips; a placebo on the same seed still "averts" 27%, so seed variance is real; barriers and relocation render, but lids and ropes are ignored. We publish the REFUTED runs too: only 3 of 11 benchmark controls reached VERIFIED.

Who it's for: site, warehouse and lab leads (a tested JHA from a phone photo before the shift; a human still decides), and robotics/agent teams (every run exports Murphy Pairs, labelled failure/success clips one clause apart).

Live: https://fishing-watching-performer-biotechnology.trycloudflare.com/stage/?run=hero-construction-v2 · Report: https://fishing-watching-performer-biotechnology.trycloudflare.com/report/ · JHA: https://fishing-watching-performer-biotechnology.trycloudflare.com/wall/jha.html?id=hero-construction-v2 · Dataset: https://fishing-watching-performer-biotechnology.trycloudflare.com/dataset/
Built in one day by one person directing a fleet of Claude Code agents, on PAN 2 / FastPAN2 via Reactor. Simulation, not a safety certification.
