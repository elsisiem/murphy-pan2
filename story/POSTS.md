# Posts

The posts are scored on social traction (views and engagement on X). Post 1 goes out by 3:30 with the three-row trial clip, or the `/stage` counterfactual screen if the clip isn't ready. Edit in the numbers at 3:50 (X allows edits within 1 h), or post the numbers as the first reply.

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
Media: the three-row trial clip (baseline / placebo / control, same seeds), 10–15 s, with the P(failure) labels burned in. If the share clip isn't ready, use a screenshot of the counterfactual screen.

```
Anything that can go wrong, will. So we measured it.

Murphy: photograph a real site. PAN 2 plays out how it fails across seeds; a placebo-controlled test shows which fix works.

Fix averted {{FIX_K}}/{{FIX_N}}. Placebo: {{PLA_K}}/{{PLA_N}}.

@IFM_AI <REACTOR> @gxchris95
{{PUBLIC_URL}}
```
(About 265 characters with a 12-character Reactor handle. Before 3:50, drop the "Fix averted" line and post the numbers as a reply once they're frozen.)

Reply 1 (thread, numbers + method):
```
How it works: cause-only prompts (PAN 2 is never told the outcome), K seeds per arm, a blind critic that never sees the prompt, and a placebo arm that changes only the colour.
{{SCENES}} scenes, {{CLIPS}} clips. Critic agreement {{KAPPA}}. Full report: {{PUBLIC_URL}}/report
```
Reply 2 (dataset):
```
Every analysis also exports labelled failure/success pairs: same frame, same seeds, one clause apart. Murphy Pairs: {{PUBLIC_URL}}/dataset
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

Benchmark: {{SCENES}} real scenes, {{CLIPS}} clips. The fix averted the failure in {{FIX_K}}/{{FIX_N}} cases and the placebo in {{PLA_K}}/{{PLA_N}}.

Every run also becomes labelled failure/success pairs for training agents and robots (Murphy Pairs).

It's a simulation, not a safety certification, and a human still decides. But it means a site lead can look at the failure before the shift starts, not after.

Live: {{PUBLIC_URL}}

Thanks to IFM (Institute of Foundation Models, MBZUAI), Reactor, and the hosts B.E.L.L.E Community, Lenka Huang, Anna Hong and Kris Gao.

#PAN2 #WorldModels #AI #Safety
```

---

## Post 2 — attendees' wall (X, around 4:30, after people have tried it)
Media: a 2×2 grid of four attendee runs from `/wall` (the photo plus its P(failure) badge). Ask the people in it before posting their tables.
```
The room at the PAN 2 Build Day, analysed. Scan the QR and shoot your table, and a world model estimates how it fails and which fix holds, with a placebo arm.

Every run is on the wall:
{{PUBLIC_URL}}/wall

@IFM_AI <REACTOR> @gxchris95
```
(About 230 characters.)

LinkedIn variant: same text, plus "If you were there, your table is on the wall. Tag yourself."
