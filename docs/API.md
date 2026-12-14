# Murphy server contract (L1, SCOPE_V3). Server: tools/server.sh start|stop|restart|status (127.0.0.1:9790, log runs/_server.log)

## HTTP
- POST /api/runs  multipart: photo (file) | hero (id); plan; full=1 (default is QUICK: K=2, no dose/adversarial, ~70 s); user_fix; priority  -> {id, run_id}
  Live/hero runs execute one at a time (queue); newest submitted becomes stage current.
- GET /api/runs -> [{id, status, tier, K, effect, domain, scene, photo, jha, share, ...}] newest first
- GET /api/runs/{id} -> run.json   |  GET /api/runs/{id}/events (SSE: replays past events, then live; ends after `done`)
- GET /api/replay/{id}?speed=1 (SSE, recorded clock, gaps capped 8 s, each event has replay:true)
- POST /api/runs/{id}/userfix (or /user_fix) {text}  -> tested as an extra control (K seeds) after the trial
- GET /api/stage/current -> {id, status, queue, last_done, fallback_run, heroes[{id,label,run_id}], public_url, counter}
- POST /api/stage/queue {id}  |  POST /api/stage/hero {hero, fresh?, full?} -> {run_id, replay} (cached hero runs: runs/_heroes.json; R-key fallback: runs/_fallback.json)  |  GET /api/qr  |  GET /api/spend
- Static: /stage /m /wall /report /dataset /shared (web/*, symlinks followed), /runs (runs/ files)

## Run layout: runs/<id>/
run.json, jha.json, photo.jpg (1248x704 crop), photo_orig.*, <arm>.mp4, <arm>_last.png, frames/<arm>_<0..5>.jpg

## Arms (run.arms[name]): name = <role>_<hazard>_s<k>
roles: baseline, placebo, fix, fix2 (after REFUTED, new kind), userfix, dose_light_base, dose_severe_base,
dose_light_fix, dose_severe_fix (1 seed; "moderate" = original cause, K seeds), adv_escalate, adv_flank (2 seeds).
Arm: {arm, role, hazard_id, k, seed, level, prompt, lint{ok,bad_words}, video, url, last_frame, frames[6],
      pan2_predicted, pan2_label, critic{verdict,severity,what_happened,evidence_frames,artifact,confidence,trigger_seen},
      critics{A,B} (bench), verdict broke|held|unclear, cached, latency_s, status}
Seeds: hazard i, seed k = 1000 + 97*i + 500*k; placebo/fix/userfix reuse the baseline seeds exactly.

## run.json top level
K, attacks[] (with seeds), hazards[] ranking {rank, hazard_id, p, lo, hi, k, n, severity, risk=p*severity},
estimates{hazard_id:{role: estimate}}, effects{"a1:fix": effect}, headline, trials[] {n, hazard_id, role, fix{kind,
control_class,label,changed_fact}, placebo, prompts, diff{from,to}, placebo_diff, arms{baseline[],placebo[],fix[]},
effect, tier, reason}, fix (= final headline trial), tier, dose, robustness, evaluation, jha (url), events[].

## SSE events {seq, t, type, data}
scene, attacks, wave{n,kind,arms}, clip_ready{arm,...}, verdict{arm,role,hazard_id,k,verdict,critic},
estimate{hazard_id, arm(role), k, n, p, lo, hi, unclear, pending, seeds[]} (after every verdict),
hazards{ranking}, headline{hazard_id}, fix{...trial}, effect{hazard_id, fix_role, p_placebo, placebo_ci, p_fix, fix_ci,
effect, lo, hi, tier, reason}, tier{n, hazard_id, role, tier, reason, effect}, dose{level, side, arm, verdict} and a final
dose{summary:true, levels[], baseline_threshold, fix_threshold, text}, robustness{causes[], defeated, n, text},
userfix{text}, report_ready{jha, tier, effect, dose, robustness, evaluation}, error{where, message}, done{status, tier, jha}.
Tiers: verified | inconclusive | refuted (| no_failure when nothing failed even after escalation).

## Python
from server.orchestrator import run_scene
await run_scene(photo, plan=None, priority="bench", playbook=None, critics=("A","B"), k=3, trial_scope="headline"|"all",
                dose=False, adversarial=False)
Gateway is global: any process other than the server proxies renders through POST /api/gateway/generate, so the
3-concurrent / 10-per-min limits hold across server, bench and headless runs. While a live run is active, bench keeps
1 slot and 1 token free for it (bench never delays live by more than one clip).
