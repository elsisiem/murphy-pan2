# Posts

The posts are scored on social traction (views and engagement on X). Numbers are final (frozen 15:10). Benchmark numbers are scoped as "12 real scenes"; the pooled all-runs figure (+30 pp [12, 46]) matches the `/report` headline. Fill in `<REACTOR>` before posting.

## Handles (checked 13 Dec 2026)
| Who | X handle | Verified how |
|---|---|---|
| IFM (Institute of Foundation Models, PAN 2) | **@IFM_AI** | linked in the footer of ifm.ai |
| MBZUAI (IFM's parent) | @mbzuai | linked in the footer of ifm.ai/pan; optional tag |
| Kris Gao (event host) | **@gxchris95** | X link on the Luma event page (luma.com/3gtnhmf6), under the host list |
| Reactor | **UNVERIFIED: get it from the event slides or Discord before posting** | reactor.inc, docs.reactor.inc and the press releases list no X account; don't guess |
| B.E.L.L.E Community (presenting host) | none found on X | Luma lists Instagram @belle.community and LinkedIn linkedin.com/company/belle-community |
| Lenka Huang, Anna Hong (hosts) | none found on X | LinkedIn only: linkedin.com/in/lenka-h-72700945, linkedin.com/in/anna-hong-00a18538 |

Tag these on X: `@IFM_AI` `<Reactor handle>` `@gxchris95`. On LinkedIn, tag the company pages for IFM/MBZUAI, Reactor and B.E.L.L.E Community, plus Lenka Huang and Anna Hong.

---

## Post 1 — X (≤ 280; URL counts as 23)
Media: the demo video (https://fishing-watching-performer-biotechnology.trycloudflare.com/runs/_deck/murphy_demo.mp4, 86 s; X allows ≤ 140 s), or the counterfactual screen alone (`record.py --only 4`).

```
Anything that can go wrong, will. We measured it.

Murphy: photograph a real site. PAN 2 plays out how it fails; a placebo-controlled test shows which fix works.

12 real scenes: fix averted 19/26 failures, placebo 7/26.

@IFM_AI <REACTOR> @gxchris95
https://fishing-watching-performer-biotechnology.trycloudflare.com
```
(274 characters with the 9-character `<REACTOR>` placeholder; a handle up to 15 characters still fits.)

Reply 1 (thread, method + numbers):
```
How it works: cause-only prompts (PAN 2 never hears the outcome), 3 seeds per arm, a blind critic that never sees the prompt, and a placebo that changes only the colour.
All runs pooled: fix cuts failure 30 pp [95% CI 12–46]. Critic κ 0.64.
https://fishing-watching-performer-biotechnology.trycloudflare.com/report
```
Reply 2 (what we learned about PAN 2):
```
What we learned about PAN 2, for @IFM_AI:
• its caption disagrees with its own video on 29% of clips
• a placebo on the same seed still "averts" 27%
• cages and relocation render; lids and ropes are ignored
We publish the REFUTED runs too.
```
Reply 3 (dataset):
```
Every analysis also exports labelled failure/success pairs: same frame, same seeds, one clause apart. Murphy Pairs: https://fishing-watching-performer-biotechnology.trycloudflare.com/dataset
```

## Post 1 — LinkedIn
```
Anything that can go wrong, will. Today at the IFM × Reactor PAN 2 Build Day, I tried to measure it.

Murphy is a counterfactual risk-analysis engine built on PAN 2, IFM's open world model. You photograph a real workplace, and Murphy:

• proposes the ways it could fail, and tells PAN 2 only the cause, never the outcome
• simulates each one from your photo across several seeds, and estimates P(failure) with a 95% interval
• tests a fix against a placebo on the same seeds, with exactly one clause changed between them
• sweeps how hard the hit has to be, then searches for new causes that defeat the fix
• writes it all up as a Job Hazard Analysis, the document safety leads already file, with the evidence clips attached

A blind critic judges every clip without seeing the prompt. Two critics from different models judge the benchmark, and we publish how often they agree, as well as how often PAN 2's own caption disagrees with its video.

Benchmark: 12 openly licensed real scenes in 6 domains, 183 clips. The fix averted the failure in 19/26 cases and the placebo in 7/26 (+46 pp). Pooled over every run we made today, the fix lowers the failure rate by 30 pp (95% CI 12 to 46). The two critics agree at Cohen's κ 0.64, and in a hand audit the critic matched human labels on 42/44 clips.

What we learned about PAN 2: its caption disagrees with its own video on 29% of clips, a placebo on the same seed still "averts" the failure 27% of the time, and barriers and relocation render while lids and ropes are ignored. We publish the runs that came back REFUTED too.

Every run also becomes labelled failure/success pairs for training agents and robots (Murphy Pairs).

It's a simulation, not a safety certification, and a human still decides. But it means a site lead can look at the failure before the shift starts, not after.

Live: https://fishing-watching-performer-biotechnology.trycloudflare.com
Demo video: https://fishing-watching-performer-biotechnology.trycloudflare.com/runs/_deck/murphy_demo.mp4

Thanks to IFM (Institute of Foundation Models, MBZUAI), Reactor, and the hosts B.E.L.L.E Community, Lenka Huang, Anna Hong and Kris Gao.

#PAN2 #WorldModels #AI #Safety
```

---

## Post 2 — attendees' wall (X, around 4:30, after people have tried it)
Media: a 2×2 grid of four attendee runs from `/wall` (the photo plus its P(failure) badge). Ask the people in it before posting their tables.
```
The room at the PAN 2 Build Day, analysed. Scan the QR and shoot your table, and a world model estimates how it fails and which fix holds, with a placebo arm.

Every run is on the wall:
https://fishing-watching-performer-biotechnology.trycloudflare.com/wall

@IFM_AI <REACTOR> @gxchris95
```
(About 230 characters.)

LinkedIn variant: same text, plus "If you were there, your table is on the wall. Tag yourself."
