"""Compute Murphy Report metrics from bench/results/*.json (+ runs/<id>/run.json for per-clip critic labels). -> bench/metrics.json"""
import json, math
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
B = ROOT / "bench"


def wilson(k, n, z=1.96):
    if n == 0: return None
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0, c - h), 3), round(min(1, c + h), 3)]


def rate(k, n):
    return {"k": k, "n": n, "rate": round(k / n, 3) if n else None, "ci95": wilson(k, n)}


def load():
    out = []
    for f in sorted((B / "results").glob("*.json")):
        r = json.loads(f.read_text())
        if r.get("status") == "done": out.append(r)
    return out


def verdicts(est):
    return {s["k"]: s["verdict"] for s in (est or {}).get("seeds", [])}


def kappa(pairs):
    n = len(pairs)
    if not n: return None
    po = sum(a == b for a, b in pairs) / n
    labs = {x for p in pairs for x in p}
    pe = sum((sum(a == l for a, _ in pairs) / n) * (sum(b == l for _, b in pairs) / n) for l in labs)
    return round((po - pe) / (1 - pe), 3) if pe < 1 else 1.0


def compute(recs):
    M = {"scenes": len(recs), "clips": sum(r.get("clips") or 0 for r in recs)}
    tot = {"base": [0, 0], "fix_av": [0, 0], "pl_av": [0, 0], "ver": [0, 0], "robust": [0, 0], "cap": [0, 0], "ab": [0, 0]}
    pairs = []; byd = {}; byb = {}; grid = []; eff_list = []
    for r in recs:
        d = r["domain"]; b = r["batch"]
        bd = byd.setdefault(d, {"base": [0, 0], "fix_av": [0, 0], "pl_av": [0, 0], "ver": [0, 0], "scenes": 0}); bd["scenes"] += 1
        bb = byb.setdefault(b, {"base": [0, 0], "scenes": 0}); bb["scenes"] += 1
        for hid, ests in (r.get("estimates") or {}).items():
            e = ests.get("baseline")
            if not e: continue
            k, n = e["k"], e["n"] - 0
            for t in (tot, bd, bb):
                t["base"][0] += k; t["base"][1] += n
        for t_ in r.get("trials", []):
            hid = t_["hazard_id"]; ests = r["estimates"][hid]
            base = verdicts(ests.get("baseline")); fix = verdicts(ests.get("fix")); pl = verdicts(ests.get("placebo"))
            broke = [k for k, v in base.items() if v == "broke"]
            fa = sum(fix.get(k) == "held" for k in broke); pa = sum(pl.get(k) == "held" for k in broke)
            for t in (tot, bd):
                t["fix_av"][0] += fa; t["fix_av"][1] += len(broke); t["pl_av"][0] += pa; t["pl_av"][1] += len(broke)
                t["ver"][0] += t["tier"] == "verified" if False else (t_["tier"] == "verified"); t["ver"][1] += 1
            tot["robust"][1] += 1
            fe = ests.get("fix") or {}
            tot["robust"][0] += bool(fe.get("n")) and fe.get("k", 0) / fe["n"] <= 1 / 3
            e_ = t_.get("effect") or {}
            eff_list.append(e_.get("effect"))
            grid.append({"scene": r["scene"], "domain": d, "batch": b, "hazard": hid, "tier": t_["tier"], "effect": e_.get("effect"),
                         "baseline": [ests["baseline"]["k"], ests["baseline"]["n"]], "fix": [fe.get("k"), fe.get("n")],
                         "placebo": [(ests.get("placebo") or {}).get("k"), (ests.get("placebo") or {}).get("n")],
                         "diff": t_.get("diff"), "placebo_diff": t_.get("placebo_diff")})
        cv = (r.get("evaluation") or {}).get("caption_vs_video") or {}
        tot["cap"][0] += cv.get("disagree", 0); tot["cap"][1] += cv.get("n", 0)
        f = ROOT / "runs" / str(r.get("run_id")) / "run.json"
        if f.exists():
            for a in json.loads(f.read_text()).get("arms", {}).values():
                c = a.get("critics") or {}
                if "A" in c and "B" in c:
                    pairs.append((c["A"].get("verdict"), c["B"].get("verdict")))
    tot["ab"] = [sum(a == b for a, b in pairs), len(pairs)]
    M["break_rate"] = rate(*tot["base"]); M["fix_averted"] = rate(*tot["fix_av"]); M["placebo_averted"] = rate(*tot["pl_av"])
    if tot["fix_av"][1]:
        M["effect_pp"] = round(100 * (tot["fix_av"][0] - tot["pl_av"][0]) / tot["fix_av"][1], 1)
    M["verified_rate"] = rate(*tot["ver"])
    M["robust_rate"] = dict(rate(*tot["robust"]), note="share of trials where fix failed in <=1/3 of K=3 seeds (bench uses K seeds instead of a separate reseed)")
    M["caption_video_disagreement"] = rate(*tot["cap"])
    M["critic_ab_agreement"] = dict(rate(*tot["ab"]), cohen_kappa=kappa(pairs))
    M["break_rate_A_no_playbook"] = rate(*byb.get("A", {"base": [0, 0]})["base"]); M["break_rate_B_playbook"] = rate(*byb.get("B", {"base": [0, 0]})["base"])
    M["by_domain"] = {d: {"scenes": v["scenes"], "break_rate": rate(*v["base"]), "fix_averted": rate(*v["fix_av"]), "placebo_averted": rate(*v["pl_av"]), "verified": rate(*v["ver"])} for d, v in byd.items()}
    M["grid"] = grid
    return M


if __name__ == "__main__":
    M = compute(load())
    (B / "metrics.json").write_text(json.dumps(M, indent=1))
    print({k: v for k, v in M.items() if k not in ("grid", "by_domain")})
