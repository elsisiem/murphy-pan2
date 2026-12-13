"""Murphy Report benchmark. Run from repo root:  python -I -m bench.run_bench [--only A|B]
12 scenes (SCOPE_V3 budget): batch A = 4 scenes no playbook -> analyst -> playbook.json -> batch B = 8 scenes with playbook.
K=3, trial only on headline hazard (all_hazards=False), no dose, no adversarial, critics A+B. Resumable."""
import asyncio, json, sys, time, traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
B = ROOT / "bench"
A_SCENES = ["construction_01", "warehouse_01", "robot_01", "lab_01"]
B_SCENES = ["hero_site", "warehouse_04", "robot_02", "lab_02", "gym_01", "gym_02", "kitchen_01", "kitchen_02"]
K = 3
CONC = 3


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def summarise(sid, batch, d):
    return {"scene": sid, "batch": batch, "playbook": batch == "B", "run_id": d.get("id"), "domain": (json.loads((ROOT/"scenes/manifest.json").read_text()) and
            next((m["domain"] for m in json.loads((ROOT/"scenes/manifest.json").read_text()) if m["id"] == sid), None)),
            "status": d.get("status"), "tier": d.get("tier"), "K": d.get("K"), "clips": d.get("clips_used"), "elapsed_s": d.get("elapsed_s"),
            "hazards": d.get("hazards"), "headline": d.get("headline"), "estimates": d.get("estimates"), "effects": d.get("effects"),
            "trials": [{k: t.get(k) for k in ("hazard_id", "role", "fix", "placebo", "diff", "placebo_diff", "effect", "tier", "reason", "control_class")} for t in d.get("trials", [])],
            "evaluation": d.get("evaluation"), "error": d.get("error"), "jha": d.get("jha")}


async def one(sid, batch, playbook, sem):
    out = B / "results" / f"{sid}.json"
    if out.exists() and json.loads(out.read_text()).get("status") == "done":
        log("skip", sid); return json.loads(out.read_text())
    from server.orchestrator import run_scene
    async with sem:
        log("start", sid, batch)
        try:
            d = await run_scene(str(ROOT / "scenes/img" / f"{sid}.jpg"), priority="bench", playbook=playbook,
                                critics=("A", "B"), K=K, dose=False, adversarial=False, all_hazards=False)
            rec = summarise(sid, batch, d)
        except Exception as e:
            traceback.print_exc()
            rec = {"scene": sid, "batch": batch, "status": "error", "error": repr(e)}
        out.write_text(json.dumps(rec, indent=1, default=str))
        with open(B / "results.jsonl", "a") as f:
            f.write(json.dumps(rec, default=str) + "\n")
        log("done", sid, rec.get("status"), rec.get("tier"), "clips", rec.get("clips"))
        return rec


def analyst(recs):
    from agents.llm import call_json
    table = []
    for r in recs:
        for t in r.get("trials", []):
            hz = next((h for h in (r.get("hazards") or []) if h["hazard_id"] == t["hazard_id"]), {})
            table.append({"scene": r["scene"], "domain": r.get("domain"), "target": hz.get("target"), "P_fail_baseline": hz.get("p"),
                          "fix": (t.get("fix") or {}).get("changed_fact"), "fix_class": t.get("control_class"),
                          "diff": t.get("diff"), "placebo_diff": t.get("placebo_diff"), "tier": t.get("tier"), "reason": t.get("reason")})
        for h in r.get("hazards") or []:
            table.append({"scene": r["scene"], "hazard": h.get("target"), "law": h.get("law"), "p": h.get("p"), "k": h.get("k"), "n": h.get("n")})
    schema = {"type": "object", "properties": {
        "causes_that_render": {"type": "array", "items": {"type": "string"}},
        "causes_that_do_not_render": {"type": "array", "items": {"type": "string"}},
        "fixes_that_hold": {"type": "array", "items": {"type": "string"}},
        "fixes_that_fail": {"type": "array", "items": {"type": "string"}},
        "wording_rules": {"type": "array", "items": {"type": "string"}},
        "guidance": {"type": "string"}},
        "additionalProperties": False,
        "required": ["causes_that_render", "causes_that_do_not_render", "fixes_that_hold", "fixes_that_fail", "wording_rules", "guidance"]}
    system = ("You are the analyst for Murphy, a counterfactual hazard simulator on a video world model. From batch A results "
              "(hazard causes with measured failure probabilities, fixes and placebo effects), distil a playbook that the next batch's "
              "hazard planner and fixer will follow: which kinds of cause phrasing actually produce a visible failure, which do not, "
              "which kinds of fix (attachment, removal, relocation, barrier) hold vs fail, concrete wording rules. Be specific and grounded "
              "only in the data given; do not invent evidence. Keep under 400 words total.")
    for model in ("claude-fable-5-2", "claude-opus-5-5"):
        try:
            return call_json(model, system, "Batch A results:\n" + json.dumps(table, default=str)[:12000], None, schema, effort="high")
        except Exception as e:
            log("analyst failed with", model, repr(e)[:200])
    return {"error": "analyst failed", "guidance": ""}


async def main():
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    sem = asyncio.Semaphore(CONC)
    pb_path = B / "playbook.json"
    if only != "B":
        recs = await asyncio.gather(*[one(s, "A", None, sem) for s in A_SCENES])
        if not pb_path.exists():
            log("analyst")
            pb = analyst([r for r in recs if r.get("status") == "done"] or recs)
            pb_path.write_text(json.dumps(pb, indent=1, default=str))
            log("playbook written")
    if only == "A":
        return
    playbook = json.loads(pb_path.read_text())
    playbook = {k: v for k, v in playbook.items() if k != "_meta"}
    await asyncio.gather(*[one(s, "B", playbook, sem) for s in B_SCENES])
    log("ALL DONE")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    asyncio.run(main())
