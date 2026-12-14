"""Hand-built fixture in SCOPE shapes from real clips -> dataset/fixture/*.json (use: export.py --extra dataset/fixture/*.json)."""
import json, glob, random
from pathlib import Path
R = Path(__file__).resolve().parents[1]; out = Path(__file__).parent / "fixture"; out.mkdir(exist_ok=True)
clips = sorted(glob.glob(str(R / "engine/cache/*/output.mp4")))
photos = {"construction": "site_169.jpg", "warehouse": "warehouse_169.jpg", "office": "desk_169.jpg"}
random.seed(4)
def crit(v, c=0.85): return {"trigger_seen": True, "what_happened": f"Fixture: object {'falls' if v=='broke' else 'stays put'}.", "end_state": "", "verdict": v, "severity": 2, "evidence_frames": [3, 4], "artifact": False, "confidence": c}
plans = [("site_03", "construction", "A", ["broke", "held", "broke", "held"], "verified"),
         ("site_04", "construction", "A", ["broke", "held", "held", "held"], "inconclusive"),
         ("wh_01", "warehouse", "A", ["broke", "held", "broke", "held"], "verified"),
         ("wh_02", "warehouse", "B", ["broke", "broke", "broke", "held"], "broken"),
         ("off_01", "office", "B", ["held", None, None, None], None),
         ("off_02", "office", "B", ["broke", "held", "broke", "held"], "verified")]
for sc, dom, batch, vs, tier in plans:
    hz = []
    for i in range(2):
        arms = {}
        for j, (an, v) in enumerate(zip(["hazard", "fix", "placebo", "reseed"], vs)):
            if v is None: continue
            vv = v if i == 0 else v
            arms[an] = {"prompt": f"The worker kicks the loose board on the plank. [{an}]", "seed": 1000 + 97 * i + (500 if an == "reseed" else 0),
                        "video": clips[(i + j + len(sc)) % len(clips)], "pan2_predicted": "The board slides off.", "pan2_label": random.choice(["broke", "broke", "held"]),
                        "critic": crit(vv), "critic_b": crit(vv if random.random() > .15 else "unclear")}
        hz.append({"id": f"a{i+1}", "law": "The loose board always finds the edge.", "fragile_fact": "a loose board lying on the edge of the plank",
                   "cause_prompt": "A worker kicks a loose board lying on the edge of the plank. The camera stays where it is.",
                   "fix": {"fix": {"kind": "attachment", "label": "Tie the board down", "changed_fact": "a board tied to the scaffold with thick rope"},
                           "placebo": {"label": "Paint it red", "changed_fact": "a loose red-painted board lying on the edge of the plank"}},
                   "arms": arms})
    (out / f"{sc}.json").write_text(json.dumps({"id": sc, "scene": sc, "domain": dom, "batch": batch, "image": str(R / "tests/photos" / photos[dom]), "hazards": hz}))
print("ok")
