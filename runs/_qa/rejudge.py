"""Re-judge the hand-labelled audit clips with the current agents/critic.py and compare (QA L7).
Run from repo root: /home/hatem/pan2hack/venv/bin/python runs/_qa/rejudge.py"""
import json, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, ".")
from agents import critic
R = Path("runs"); L = json.load(open(R / "_qa/labels.json"))
def job(key):
    rid, arm = key.split("/")
    d = json.load(open(R / rid / "run.json"))["arms"][arm]
    att = dict(d.get("attack_for_critic") or {})
    if not att:  # e2e-site-1 (old schema): watch/trigger from the run's attack a1 or hazard id
        run = json.load(open(R / rid / "run.json")); hid = arm.split("_")[1] if arm.startswith("hazard_") else "a1"
        att = next(a for a in run["attacks"] if a["id"] == hid)
    if "pin" not in att:
        run = json.load(open(R / rid / "run.json"))
        a = next((a for a in run["attacks"] if a["id"] == att.get("id")), None)
        att["pin"] = a and a.get("pin")
    old = (d.get("critic") or {})
    try:
        new = critic.judge(str(R / rid / f"{arm}.mp4"), att)
    except Exception as e:
        new = {"verdict": "error", "what_happened": str(e)[:200]}
    return key, old.get("verdict") or d.get("verdict"), old.get("raw_verdict"), d.get("pan2_label"), new
with ThreadPoolExecutor(8) as ex:
    res = list(ex.map(job, L))
out = []
for key, old, oldraw, pan2, new in res:
    out.append({"clip": key, "truth": L[key][0], "note": L[key][1], "critic_old": old, "critic_old_raw": oldraw,
                "critic_new": new.get("verdict"), "critic_new_raw": new.get("raw_verdict"), "conf_new": new.get("confidence"),
                "pan2": pan2, "new_what": new.get("what_happened")})
json.dump(out, open(R / "_qa/rejudge.json", "w"), indent=1)
for o in out:
    print(f"{o['clip']:40s} truth={o['truth']:5s} old={o['critic_old']}/{o['critic_old_raw']} new={o['critic_new']}/{o['critic_new_raw']} c={o['conf_new']} pan2={o['pan2']}")
