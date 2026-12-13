# Bug-bash, QA lane L7 (2026-12-13 14:55). Screenshots in runs/_qa/*.png (chromium headless, 1920x1080; /m at 390x844)

## P1 (visible in the demo)
1. /report is stale and contradicts itself. The header says "3 scenes · 16 clips · updated 14:25:11", and the headline cards
   (2 of 3 averted, +66.7 pp, "single-seed pairs") come from the old single-seed v2 framing. The multi-seed table below
   shows +40 pp [-16, 73]. Regenerate the report from the current runs and drop or relabel the single-seed cards. (owner: L6)
2. The verified counters disagree. Stage footer: "198 clips simulated and judged. 3 controls verified". /report: "Verified
   rate 33%, 1 of 3". The stage counts every trial with tier=verified across all runs, including the e2e-site-1 test run
   and bench runs. Choose one definition and source both pages from it. (owner: L1 server/app.py _counter + L6)
3. The JHA "Task" and "Work area" rows repeat the same sentence on every run (hero-construction, hero-construction-v2).
   (owner: L6 web/wall/jha.html or agents/jha.py)
4. JHA evidence thumbnails all look like the first frame, so broke and held are told apart only by border colour. Use the
   critic's evidence frame (evidence_frames[-1]) or the zoom crop runs/<id>/<arm>_zoom.jpg. (owner: L6)
5. Stage hero buttons: "Office desk" has no completed run (run_id null), and "Lab bench" points to the REFUTED hero-lab.
   Point the buttons at VERIFIED runs, or hide those two. Construction now points to hero-construction-v2 (VERIFIED,
   runs/_heroes.json updated by L7). (owner: L1/L3)

## P2
6. /wall with a cold load and no virtual time sits on "Loading." for more than 25 s in headless chromium, both on the tunnel and
   on localhost. It renders once given virtual time. load() awaits every jha.json (one fetch per run, 15+) before it paints
   any row. Paint the rows from /api/runs first, then fill in the JHA details. (owner: L4)
7. /wall RUN column is cut to 14 characters, so "hero-construct" appears for both hero-construction and hero-construction-v2.
   (owner: L4)
8. The /wall list is dominated by running bench rows ("running · street"). Filter priority=bench, or sort done heroes first.
   (owner: L4)
9. JHA control card reads "Hazard a1 · 3 Engineering control". The stray "3" is the hierarchy rank with no label. (owner: L6)
10. The JHA dose table shows "severe baseline n/a" when that single seed was unclear, but the summary sentence still makes a
    threshold claim. Say "severe: undecided". (owner: L1 _dose text)
11. Method/limits text said "six frames". Fixed by L7 in server/orchestrator.py (eight frames + zoom); it takes effect on new runs
    after a server restart.

## P3 / data quality (not UI)
12. The agent memo (runs/_agentcache) had no version, so changing critic.py or fixer.py was silently masked for cached
    clips. Fixed by L7 (VERSION in the key); needs a server restart.
13. The PAN 2 caption label is wrong on 9 of 19 true holds (it narrates the prompt). Present the caption-vs-video rate as
    "caption overclaims", not as evaluation noise.
14. Spend: runs/_spend.json reads 227+ clips, mostly bench (well over the ~120 budget). 22 failed renders.

## OK
- /m at 390x844: clean, single CTA, no overflow.
- /stage idle at 1920x1080: clean, with no game framing left.
- /wall/jha.html: complete JHA (hazards, controls, dose, adversarial, evaluation, limits, sign-off), and print works.
