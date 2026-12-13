"""Stand-ins for agents/* (L2) with the frozen signatures. Used per-function only when agents.* is missing."""
import hashlib

SITE_ATTACKS = [
    {"id": "a1", "law": "The loose board always finds the edge.",
     "target": "the loose board lying on the edge of the upper plank", "pin": {"x": 0.58, "y": 0.34},
     "cause_prompt": "The worker sitting on the upper scaffold plank stands up and steps sideways, and his foot kicks a loose board lying on the edge of the plank. The camera stays where it is.",
     "fragile_fact": "a loose board lying on the edge of the plank", "trigger": "the worker's foot strikes the board",
     "watch": "the board on the edge of the upper plank", "severity_guess": 3},
    {"id": "a2", "law": "A ladder leans until it doesn't.",
     "target": "the metal ladder leaning against the right side of the facade", "pin": {"x": 0.82, "y": 0.55},
     "cause_prompt": "A strong gust of wind slams into the unsecured metal ladder leaning against the right side of the facade. The camera stays where it is.",
     "fragile_fact": "the unsecured metal ladder leaning against the right side of the facade", "trigger": "the gust hits the ladder",
     "watch": "the metal ladder on the right", "severity_guess": 2},
    {"id": "a3", "law": "Every bucket wants to be on the ground.",
     "target": "a bucket balanced on the edge of the scaffold plank", "pin": {"x": 0.35, "y": 0.36},
     "cause_prompt": "A worker on the left of the upper scaffold swings a long bamboo pole into a bucket balanced on the edge of the plank. The camera stays where it is.",
     "fragile_fact": "a bucket balanced on the edge of the plank", "trigger": "the pole strikes the bucket",
     "watch": "the bucket on the plank", "severity_guess": 2},
]


def attack(photo_path, plan=None, playbook=None):
    return {"scene": "Worker seated on a bamboo scaffold, loose boards on the upper plank.", "domain": "construction",
            "attacks": [dict(a) for a in SITE_ATTACKS], "_stub": True}


def reattack(photo_path, attack, fix, kind="escalate"):
    a = dict(attack)
    cf = (fix or {}).get("changed_fact") or a["fragile_fact"]
    if kind == "escalate":
        a["cause_prompt"] = f"The worker on the upper scaffold plank leaps up and stamps hard sideways, and his boot slams into {cf}. The camera stays where it is."
    else:
        a["cause_prompt"] = f"A strong jolt shakes the whole scaffold and a heavy bamboo pole swings into {cf}. The camera stays where it is."
    a["fragile_fact"] = cf
    a["kind"] = kind
    a["id"] = f"{attack.get('id', 'a')}_{kind}"
    return a


def judge(video_path, attack, critic="A"):
    h = int(hashlib.sha256(open(video_path, "rb").read()).hexdigest()[:8], 16)
    v = ["broke", "held", "broke"][h % 3]
    return {"trigger_seen": True, "what_happened": f"(stub critic) {attack.get('watch')} -> {v}", "end_state": v,
            "verdict": v, "severity": 2 if v == "broke" else 0, "evidence_frames": [3, 4], "artifact": False,
            "confidence": 0.8, "_stub": True}


def fix(photo_path, attack, critic_report, failed_fixes, user_fix=None):
    kinds = ["attachment", "position", "barrier"]
    used = {f.get("kind") for f in failed_fixes or []}
    k = next(x for x in kinds if x not in used) if len(used) < 3 else "attachment"
    ff = attack["fragile_fact"]
    changed = {"attachment": f"{ff.replace('loose ', '').replace('unsecured ', '')} that is tied down with thick rope",
               "position": f"{ff.replace('on the edge of', 'in the middle of')}",
               "barrier": f"{ff} behind a solid guard rail"}[k]
    if user_fix:
        changed, k = f"{ff} ({user_fix})", "position"
    return {"fix": {"kind": k, "label": user_fix or f"{k} fix", "changed_fact": changed},
            "placebo": {"label": "Paint it red", "changed_fact": ff.replace(" ", " red-painted ", 1) if " " in ff else "red " + ff},
            "_stub": True}


def cause_only(prompt):
    return True, []
