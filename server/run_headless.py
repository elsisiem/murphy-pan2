"""python -I -m server.run_headless <photo> [--plan ...] [--quick] [--priority hero] [--user-fix ...] [--critics A,B]"""
import argparse, asyncio, json, sys, time

from server.orchestrator import run_scene


def summary(d):
    L = [f"run {d['id']}  status={d['status']}  {d.get('elapsed_s')} s  clips={d['clips_used']}  stubbed_agents={d.get('agents_stubbed')}",
         f"scene: {d.get('scene')}  [{d.get('domain')}]"]
    for name, a in d["arms"].items():
        if a.get("superseded"):
            continue
        c = a.get("critic") or {}
        L.append(f"  {name:12s} seed={a['seed']:<5} {str(a.get('verdict')):8s} sev={c.get('severity')} conf={c.get('confidence')} "
                 f"cached={a.get('cached')} lat={a.get('latency_s')} lint={a['lint'].get('ok')} | {(c.get('what_happened') or a.get('error') or '')[:90]}")
    for t in d["trials"]:
        L.append(f"trial {t['n']} [{t['attack_id']}] {t['diff']['from']!r} -> {t['diff']['to']!r}  tier={t['tier']} ({t['reason']})")
    L.append(f"score MURPHY {d['score']['murphy']} · YOU {d['score']['you']}   tier={d['tier']}")
    L.append(f"concession: {(d.get('concession') or {}).get('text')}")
    if d.get("error"):
        L.append(f"ERROR: {d['error']}")
    L.append(f"run.json: runs/{d['id']}/run.json")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("photo"); ap.add_argument("--plan"); ap.add_argument("--quick", action="store_true")
    ap.add_argument("--priority", default="hero"); ap.add_argument("--user-fix")
    ap.add_argument("--critics", default="A"); ap.add_argument("--no-memo", action="store_true")
    ap.add_argument("--all-hazards", action="store_true"); ap.add_argument("--run-id")
    a = ap.parse_args()
    d = asyncio.run(run_scene(a.photo, plan=a.plan, priority=a.priority, critics=tuple(a.critics.split(",")),
                              quick=a.quick, user_fix=a.user_fix, memo=not a.no_memo, run_id=a.run_id,
                              all_hazards=a.all_hazards or None))
    print(summary(d))


if __name__ == "__main__":
    main()
