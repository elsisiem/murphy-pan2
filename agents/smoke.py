"""Smoke test for all four roles. Run from repo root:
    /home/hatem/pan2hack/venv/bin/python -m agents.smoke [murphy|critic|fixer|all]
Writes agents/smoke_out.json."""
from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import critic, fixer, jha, lint, llm, murphy

T = Path("/home/hatem/pan2hack/tests")
PHOTOS = {n: str(T / "photos" / f"{n}_169.jpg") for n in ("site", "warehouse", "desk")}
R = {**json.load(open(T / "round1.json")), **json.load(open(T / "round2.json"))}
# existing clips with a hand-written watch/trigger and the verdict RESULTS.md recorded
CLIPS = {
    "site_hazard": ({"watch": "the loose board on the edge of the upper scaffold plank",
                     "trigger": "the worker's foot strikes the board"}, "broke"),
    "site_fix": ({"watch": "the board on the upper scaffold plank",
                  "trigger": "the worker's foot strikes the board"}, "held"),
    "warehouse_hazard2": ({"watch": "the tall stack of boxes on a pallet next to the forklift",
                           "trigger": "the forklift's rear slams into the base of the stack"}, "broke"),
    "desk_raw": ({"watch": "the coffee mug on the edge of the desk",
                  "trigger": "the woman's elbow strikes the mug"}, "held"),
}
OUT = Path(__file__).with_name("smoke_out.json")


def run_murphy():
    with ThreadPoolExecutor(3) as ex:
        res = dict(zip(PHOTOS, ex.map(lambda p: murphy.attack(p), PHOTOS.values())))
    for n, r in res.items():
        print(f"\n== murphy {n} {r['_meta']['latency_s']}s domain={r.get('domain')} dropped={r.get('dropped')}")
        for a in r["attacks"]:
            print(f"  {a['id']} [{lint.words(a['cause_prompt'])}w lint={a['lint']['ok']}] {a['law']}")
            print(f"     {a['cause_prompt']}\n     fragile: {a['fragile_fact']} | pin {a['pin']}")
    return res


def run_critic():
    jobs = [(k, R[k]["video"], att, exp) for k, (att, exp) in CLIPS.items()]
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda j: (j[0], j[3], critic.judge(j[1], j[2])), jobs))
    out = {}
    for k, exp, r in res:
        print(f"== critic {k}: {r['verdict']} (expected {exp}) conf={r['confidence']} trig={r['trigger_seen']} "
              f"{r['_meta']['latency_s']}s :: {r['what_happened']}")
        out[k] = r
    cap = json.loads(R["site_hazard"]["caption"]) if R["site_hazard"]["caption"].startswith("{") else R["site_hazard"]["caption"]
    lab = critic.label_caption(json.dumps(cap) if isinstance(cap, dict) else cap, "the loose board")
    print(f"== label_caption site_hazard: {lab}")
    out["_label_caption_site_hazard"] = lab
    return out


def run_fixer(attacks=None):
    site = (attacks or {}).get("site") or murphy.attack(PHOTOS["site"])
    a = site["attacks"][0]
    rep = {"what_happened": "The board slides off the plank and drops past the scaffold poles.",
           "end_state": "board no longer on the plank", "verdict": "broke", "evidence_frames": [3, 4]}
    f1 = fixer.fix(PHOTOS["site"], a, rep, [])
    print(f"\n== fixer #1 {f1['_meta']['latency_s']}s {json.dumps({k: f1[k] for k in ('fix', 'placebo', 'errors')})}")
    print("   fix prompt:", f1["fix_prompt"], "\n   placebo prompt:", f1["placebo_prompt"])
    f2 = fixer.fix(PHOTOS["site"], a, rep, [f1["fix"]])
    print(f"== fixer #2 (after failed {f1['fix']['kind']}) -> {f2['fix']['kind']} ok={f2['fix']['kind'] != f1['fix']['kind']} "
          f"{f2['_meta']['latency_s']}s {f2['fix']['changed_fact']}")
    f3 = fixer.fix(PHOTOS["site"], a, rep, [], user_fix="put a net under it")
    print(f"== fixer user 'put a net under it' -> {json.dumps(f3['fix'])} {f3['_meta']['latency_s']}s")
    with ThreadPoolExecutor(2) as ex:
        esc, flk = ex.map(lambda k: murphy.reattack(PHOTOS["site"], a, f1, k), ("escalate", "flank"))
    for r in (esc, flk):
        print(f"== reattack {r['kind']} {r['_meta']['latency_s']}s contains_fix={f1['fix']['changed_fact'] in r['cause_prompt']} "
              f"lint={r['lint']['ok']} fallback={r.get('fallback', False)}\n   {r['cause_prompt']}")
    dv = murphy.dose_variants(a)
    for d in dv:
        print(f"== dose {d['level']} lint={d['lint']['ok']} errs={d['errors']} {d['_latency_s']}s\n   {d['cause_prompt']}")
    print("   control_class:", f1["fix"].get("control_class"), f2["fix"].get("control_class"))
    return {"dose": dv, "attack": a, "fix1": f1, "fix2": f2, "user_fix": f3, "escalate": esc, "flank": flk}


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    print("backend:", llm.backend())
    out = json.loads(OUT.read_text()) if OUT.exists() else {}
    if what in ("murphy", "all"):
        out["murphy"] = run_murphy()
    if what in ("critic", "all"):
        out["critic"] = run_critic()
    if what in ("fixer", "all"):
        out["fixer"] = run_fixer(out.get("murphy"))
    if what in ("jha", "all"):
        import glob
        rp = sorted(glob.glob("runs/*/run.json"))
        if rp:
            j = jha.write_jha(json.load(open(rp[-1])))
            print(f"\n== jha {rp[-1]} {j['_meta']['latency_s']}s: {j['title']}\n   hazards={len(j['hazards'])} "
                  f"controls={len(j['controls'])} limits={len(j['limits'])}\n   residual: {j['residual_risk'][:200]}")
            out["jha"] = j
    k = critic.cohen_kappa([("broke", "broke"), ("held", "held"), ("broke", "held"), ("unclear", "held"),
                            ("broke", "broke"), ("held", "held")])
    print("== kappa self-test", k)
    out["latencies"] = llm.LATENCIES
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print("\nlatencies:", llm.LATENCIES)
