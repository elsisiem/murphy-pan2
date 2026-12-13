"""python -I -m server.run_headless <photo> [--plan ..] [--quick] [--priority hero|live|bench] [-K 3] [--critics A,B]
[--user-fix ..] [--no-dose] [--no-adv] [--all-hazards] [--run-id ..]"""
import argparse, asyncio

from server.orchestrator import run_scene


def _e(e):
    return "-" if not e or e.get("p") is None else f"{e['k']}/{e['n']} p={e['p']:.2f} [{e['lo']:.2f},{e['hi']:.2f}]"


def summary(d):
    L = [f"run {d['id']}  status={d['status']}  {d.get('elapsed_s')} s  clips={d['clips_used']}  K={d.get('K')}",
         f"scene: {d.get('scene')}  [{d.get('domain')}]"]
    for r in d.get("hazards", []):
        L.append(f"  #{r['rank']} {r['hazard_id']} risk={r['risk']} sev={r['severity']} P(fail)={_e(r)}  {(r.get('target') or '')[:60]}")
    for hid, ests in d.get("estimates", {}).items():
        for role, e in ests.items():
            if role != "baseline":
                L.append(f"  {hid} {role:16s} {_e(e)}  " + " ".join(f"{s['seed']}:{(s['verdict'] or '?')[0]}" for s in e["seeds"]))
    for t in d.get("trials", []):
        e = t.get("effect") or {}
        L.append(f"trial {t['n']} [{t['hazard_id']}/{t['role']}] ({t.get('control_class')}) {t['diff']['from']!r} -> {t['diff']['to']!r}")
        L.append(f"   effect={e.get('effect')} [{e.get('lo')},{e.get('hi')}]  tier={t['tier']}  {t['reason']}")
    if d.get("dose"):
        L.append(f"dose: {d['dose']['text']}")
    if d.get("robustness"):
        L.append(f"robustness: {d['robustness']['text']}")
    L.append(f"evaluation: {d.get('evaluation')}")
    L.append(f"tier={d.get('tier')}  jha={d.get('jha')}")
    if d.get("error"):
        L.append(f"ERROR: {d['error']}")
    L.append(f"run.json: runs/{d['id']}/run.json")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("photo"); ap.add_argument("--plan"); ap.add_argument("--quick", action="store_true")
    ap.add_argument("--priority", default="hero"); ap.add_argument("--user-fix"); ap.add_argument("-K", type=int)
    ap.add_argument("--critics", default="A"); ap.add_argument("--no-memo", action="store_true")
    ap.add_argument("--no-dose", action="store_true"); ap.add_argument("--no-adv", action="store_true")
    ap.add_argument("--all-hazards", action="store_true"); ap.add_argument("--run-id"); ap.add_argument("--hero")
    a = ap.parse_args()
    d = asyncio.run(run_scene(a.photo, plan=a.plan, priority=a.priority, critics=tuple(a.critics.split(",")),
                              quick=a.quick, K=a.K, user_fix=a.user_fix, memo=not a.no_memo, run_id=a.run_id,
                              dose=False if a.no_dose else None, adversarial=False if a.no_adv else None,
                              all_hazards=a.all_hazards or None, hero=a.hero))
    print(summary(d))


if __name__ == "__main__":
    main()
