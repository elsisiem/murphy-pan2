# agents/ (L2): hazard ID, critic, fixer, dose sweep, JHA

Every LLM call goes through `llm.call_json(model, system, user_text, images, schema, effort="low")`.
- **Primary: anthropic SDK** (key from env or `/home/hatem/pan2hack/.env`). Uses structured outputs (`output_config.format` json_schema) and `effort` low. Sends no temperature, prefill or thinking config. Only text blocks are parsed; thinking blocks are ignored. Opus calls use `speed="fast"` (about 2x faster at 2x the price; set `MURPHY_FAST=0` to turn it off) and drop back to standard speed on 429/400. Photos are downscaled to ≤1280 px before upload. Timeout is 30 s with 1 SDK retry, and one more retry on a parse failure.
- **Fallback: headless `claude -p`** (used when there is no key) with `--json-schema --tools Read`. Images go in as file paths; 3 or more frames are tiled into one labelled sheet (`<video>_sheet.jpg`). Expect about 10 s per call.
- Models are in `llm.MODELS`: murphy, fixer and jha use `claude-opus-5-5`; critic A and the caption labeler use `claude-sonnet-5-5`; critic B uses `claude-opus-5-5`. Override any of them with `MURPHY_MODEL_<ROLE>`.
- Every result carries `_meta: {backend, model, latency_s, attempts}`.

## Interfaces (unchanged for L1; v3 additions marked +)
| call | returns |
|---|---|
| `murphy.attack(photo, plan=None, playbook=None)` | SCOPE §5 attack JSON. Each attack also has `lint{ok,bad_words}`, `law_no` (1..3) and `hazard` (same text as `law`); the top level has `dropped`. `law` is now a plain engineering hazard statement (v3), not a joke. |
| `murphy.reattack(photo, attack, fix, kind)` | One attack, `kind` escalate or flank, id `a1_esc` or `a1_flk`. The prompt contains `changed_fact` verbatim and `fragile_fact == changed_fact`. `fix` may be the full fixer output or just its inner fix. If the model fails twice it falls back to a deterministic prompt (`fallback: true`). |
| + `murphy.dose_variants(attack)` | `[{level: light/moderate/severe, cause_prompt, fragile_fact, lint, errors}]`. Every prompt contains `fragile_fact` verbatim, so swap in `changed_fact` to get the fix-arm sweep. |
| `critic.judge(video, attack, critic="A"/"B")` | SCOPE §5 critic JSON plus `frames` (6 jpgs saved as `<video>_f1..f6.jpg`, 624x352 at 0.2/1.2/2.2/3.2/4.2/4.9 s), `critic`, and `raw_verdict` when the house rule (confidence < 0.6 or artifact) turned the verdict into `unclear`. The critic sees only frames, watch and trigger. `evidence_frames` are 1-based. |
| `critic.label_caption(caption, watch=None)` | `"broke"`, `"held"` or `"unclear"` |
| + `critic.cohen_kappa(pairs, drop_unclear=False)` | `{kappa, n, agree, p_observed, p_expected}` for paired A/B verdicts (strings or critic dicts) |
| `fixer.fix(photo, attack, critic_report, failed_fixes, user_fix=None)` | `{fix:{kind, control_class(+), label, changed_fact}, placebo:{label, changed_fact}, diff, fix_prompt, placebo_prompt, user_fix, errors}`. `kind` is position, attachment or barrier; `control_class` is elimination, substitution, engineering or administrative. After a failed fix it must switch kind (validated, one retry). The placebo must keep every word of the fragile fact; if it can't, a deterministic placebo is used instead. |
| + `jha.write_jha(run)` | OSHA-style JHA narrative: `title, job_task, work_area, task_steps[], hazards[] (ranked), controls[], residual_risk, limits[], summary`. It uses only the numbers present in `run`. |
| `lint.cause_only(prompt)` | `(ok, bad_words)`: SCOPE outcome words and their inflections, plus stays/remains/knocks over. The camera sentence is exempt. |

`persona.py` was removed (SCOPE v3: no character, no jokes).

## Smoke test, 13 Dec, SDK backend
`/home/hatem/pan2hack/venv/bin/python -m agents.smoke [murphy|critic|fixer|jha|all]` → `agents/smoke_out.json`
- **Hazard ID** (site, warehouse, desk): 3 distinct targets each, all lint-clean, 27–35 words, `fragile_fact` an exact substring. Latency **6.5–6.9 s** with fast mode (8–14 s without).
- **Critic A** on existing clips, against the verdicts recorded in RESULTS.md: site_hazard broke ✓, warehouse_hazard2 broke ✓, desk_raw held ✓, site_fix held ✓. Confidence on the two site clips sits at 0.55–0.7, so a run can occasionally flip one to `unclear`; `raw_verdict` is kept when that happens. Latency **2–4 s** alone, 6–8 s with 8 calls in parallel. Medium effort gave no gain.
- **label_caption**: about 1 s. **Fixer**: 1.5–2.5 s; the kind switch after a failed fix is OK; the user fix "put a net under it" becomes barrier/engineering. **Reattack**: 2.6–3.6 s and contains the fix verbatim. **Dose sweep**: one call, about 3 s. **JHA**: about 11 s on `runs/e2e-site-1`.
- `claude -p` fallback (earlier, sonnet): about 11 s per call, of which about 4 s is CLI startup.
