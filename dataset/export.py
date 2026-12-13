"""Murphy Pairs exporter. Reads runs/*/run.json and bench/results/*.json,
writes dataset/pairs.jsonl, CARD.md, murphy_pairs.zip, web/report/metrics.json,
web/dataset/pairs.json.   Usage: python dataset/export.py [--root DIR] [--extra DIR ...]
Tolerant of shape variants: a hazard may be run["hazards"][i] or run["attacks"][i];
its arms live in h["arms"] or run["arms"][hid]; each arm: prompt, seed, video|clip, critic{verdict,...},
critic_b{verdict}, pan2_predicted, pan2_label."""
import argparse, glob, json, os, shutil, sys, zipfile, time
from pathlib import Path

ARMS = ["hazard", "fix", "placebo", "reseed"]
LABEL = {"broke": "failure", "held": "success", "unclear": "unclear"}


def jload(p):
    try:
        return json.load(open(p))
    except Exception:
        return None


def verdict_of(c):
    if isinstance(c, str):
        return c
    if isinstance(c, dict):
        return c.get("verdict")
    return None


def find_video(arm, base):
    v = arm.get("video") or arm.get("clip") or arm.get("path") or arm.get("file")
    if isinstance(v, dict):
        v = v.get("path") or v.get("url")
    if not v:
        return None
    v = str(v).split("?")[0]
    cands = [Path(v), base / v, base / "clips" / Path(v).name]
    for c in cands:
        if c.is_file():
            return c
    return None


def normalize_real(run, src_path, root):
    """Real orchestrator shape: run['arms'] flat name->arm, run['trials'] with arms{hazard,fix,placebo,reseed}."""
    base = Path(src_path).parent
    arms = run.get("arms") or {}
    atk = {a.get("id"): a for a in (run.get("attacks") or [])}
    scene = run.get("scene_id") or run.get("id") or base.name
    out, used = [], set()

    def mk(name, a):
        v = a.get("verdict") or verdict_of(a.get("critic")) or "unclear"
        crit = a.get("critic") if isinstance(a.get("critic"), dict) else {"verdict": v}
        cb = (a.get("critics") or {}).get("B")
        vp = a.get("video_path")
        vid = Path(vp) if vp and Path(vp).is_file() else find_video(a, base)
        return {"prompt": a.get("prompt", ""), "seed": a.get("seed"), "pan2_predicted": a.get("pan2_predicted") or "",
                "pan2_label": a.get("pan2_label") if isinstance(a.get("pan2_label"), str) else (a.get("pan2_label") or {}).get("label") if a.get("pan2_label") else None,
                "critic": crit, "critic_b": cb, "label": LABEL.get(v, "unclear"), "_vid": str(vid) if vid else None}

    def mkrec(aid, names, t):
        at = atk.get(aid, {})
        rec = {"scene": scene, "domain": run.get("domain") or "unknown", "image": (base / "photo.jpg").as_posix() if (base / "photo.jpg").is_file() else "",
               "hazard_id": aid if not t else f"{aid}_t{t['n']}", "run": run.get("id") or base.name, "batch": run.get("batch"),
               "cause": at.get("cause_prompt", ""), "law": at.get("law", ""),
               "diff": (t or {}).get("diff") or {"from": at.get("fragile_fact", ""), "to": ""},
               "placebo_diff": (t or {}).get("placebo_diff") or {"from": "", "to": ""},
               "fix_label": ((t or {}).get("fix") or {}).get("label", ""), "placebo_label": ((t or {}).get("placebo") or {}).get("label", ""),
               "fix_kind": ((t or {}).get("fix") or {}).get("kind", ""), "tier": (t or {}).get("tier"), "arms": {}}
        for k, n in names.items():
            if n in arms and not arms[n].get("superseded") and arms[n].get("verdict"):
                rec["arms"][k] = mk(n, arms[n]); used.add(n)
        return rec if "hazard" in rec["arms"] else None

    covered = set()
    for t in run.get("trials") or []:
        r = mkrec(t["attack_id"], t["arms"], t)
        if r:
            out.append(r); covered.add(t["attack_id"])
    for n, a in arms.items():
        if a.get("role") == "hazard" and not a.get("superseded") and a.get("attack_id") not in covered and a.get("verdict"):
            r = mkrec(a["attack_id"], {"hazard": n}, None)
            if r:
                out.append(r); covered.add(a["attack_id"])
    return out


def normalize(run, src_path, root):
    if isinstance(run.get("arms"), dict) and ("trials" in run or "waves" in run):
        return normalize_real(run, src_path, root)
    return normalize_legacy(run, src_path, root)


def normalize_legacy(run, src_path, root):
    """Yield hazard records (without copied media) from one run / bench-result dict."""
    base = Path(src_path).parent
    scene = run.get("scene_id") or (run.get("scene") if isinstance(run.get("scene"), str) else None) or run.get("id") or base.name
    domain = run.get("domain") or (run.get("scene") or {}).get("domain") if isinstance(run.get("scene"), dict) else run.get("domain")
    domain = domain or "unknown"
    image = run.get("image") or run.get("photo") or ""
    if not isinstance(image, str):
        image = ""
    batch = run.get("batch")
    hazards = run.get("hazards") or run.get("attacks") or []
    attacks = {a.get("id"): a for a in (run.get("attacks") or []) if isinstance(a, dict)}
    fixinfo = run.get("fix") or {}
    out = []
    for i, h in enumerate(hazards):
        hid = h.get("id") or h.get("attack_id") or f"a{i+1}"
        atk = attacks.get(hid, {})
        arms = h.get("arms") or (run.get("arms") or {}).get(hid) or {}
        if not arms.get("hazard"):
            continue
        hf = h.get("fix") or (fixinfo if "fix" in fixinfo or "placebo" in fixinfo else {}) or {}
        fx = hf.get("fix") if isinstance(hf.get("fix"), dict) else hf
        pl = hf.get("placebo") or {}
        frag = h.get("fragile_fact") or atk.get("fragile_fact") or ""
        diff = h.get("diff") or {"from": frag, "to": (fx or {}).get("changed_fact", "")}
        pdiff = {"from": frag, "to": (pl or {}).get("changed_fact", "")}
        rec = {
            "scene": scene, "domain": h.get("domain") or domain, "image": image,
            "hazard_id": hid, "run": run.get("id") or base.name,
            "batch": h.get("batch") or batch,
            "cause": h.get("cause") or h.get("cause_prompt") or atk.get("cause_prompt") or arms["hazard"].get("prompt", ""),
            "law": h.get("law") or atk.get("law", ""),
            "diff": diff, "placebo_diff": pdiff,
            "fix_label": (fx or {}).get("label", ""), "placebo_label": (pl or {}).get("label", ""),
            "fix_kind": (fx or {}).get("kind", ""),
            "tier": (h.get("tier") or run.get("tier") or {}) if isinstance(h.get("tier") or run.get("tier"), str) else ((h.get("tier") or run.get("tier") or {}).get("tier") or (h.get("tier") or run.get("tier") or {}).get("value")),
            "arms": {}, "_src": {},
        }
        for a in ARMS:
            ar = arms.get(a)
            if not ar:
                continue
            v = verdict_of(ar.get("critic") or ar.get("verdict"))
            crit = ar.get("critic") if isinstance(ar.get("critic"), dict) else {"verdict": v}
            p2 = ar.get("pan2_label")
            if not p2 and isinstance(ar.get("pan2_predicted"), dict):
                p2 = ar["pan2_predicted"].get("label")
            o = {"prompt": ar.get("prompt", ""), "seed": ar.get("seed"),
                 "pan2_predicted": ar.get("pan2_predicted") if isinstance(ar.get("pan2_predicted"), str) else (ar.get("pan2_predicted") or {}).get("text", ""),
                 "pan2_label": p2, "critic": crit,
                 "critic_b": ar.get("critic_b"), "label": LABEL.get(v, "unclear")}
            vid = find_video(ar, base)
            o["_vid"] = str(vid) if vid else None
            rec["arms"][a] = o
        if rec["tier"] is None:
            rec["tier"] = compute_tier(rec["arms"])
        out.append(rec)
    return out


def compute_tier(arms):
    g = lambda a: arms.get(a, {}).get("label")
    if "fix" not in arms:
        return None
    if g("hazard") != "failure":
        return None
    if g("fix") == "failure":
        return "broken"
    if "unclear" in (g("fix"), g("placebo"), g("reseed")) or g("placebo") == "success":
        return "inconclusive"
    return "verified" if g("placebo") == "failure" and g("reseed") in ("success", None) and g("fix") == "success" else "inconclusive"


def pct(a, n):
    return None if not n else round(100.0 * a / n, 1)


def metrics(recs):
    def lab(r, a):
        return r["arms"].get(a, {}).get("label")
    m = {"generated": time.strftime("%Y-%m-%d %H:%M:%S"), "scenes": len({r["scene"] for r in recs}), "hazards": len(recs)}
    clips = sum(len(r["arms"]) for r in recs)
    m["clips"] = clips
    judged = [r for r in recs if lab(r, "hazard") in ("failure", "success")]
    broke = [r for r in judged if lab(r, "hazard") == "failure"]
    m["break"] = {"n": len(judged), "k": len(broke), "pct": pct(len(broke), len(judged))}
    fx = [r for r in broke if lab(r, "fix") in ("failure", "success")]
    pl = [r for r in broke if lab(r, "placebo") in ("failure", "success")]
    both = [r for r in broke if lab(r, "fix") in ("failure", "success") and lab(r, "placebo") in ("failure", "success")]
    fk = sum(lab(r, "fix") == "success" for r in fx); pk = sum(lab(r, "placebo") == "success" for r in pl)
    m["fix_averted"] = {"n": len(fx), "k": fk, "pct": pct(fk, len(fx))}
    m["placebo_averted"] = {"n": len(pl), "k": pk, "pct": pct(pk, len(pl))}
    m["effect_pp"] = None if not fx or not pl else round(m["fix_averted"]["pct"] - m["placebo_averted"]["pct"], 1)
    tiered = [r for r in broke if r.get("tier")]
    vk = sum(r["tier"] == "verified" for r in tiered)
    m["verified"] = {"n": len(tiered), "k": vk, "pct": pct(vk, len(tiered))}
    rs = [r for r in broke if lab(r, "fix") == "success" and lab(r, "reseed") in ("failure", "success")]
    rk = sum(lab(r, "reseed") == "success" for r in rs)
    m["robust"] = {"n": len(rs), "k": rk, "pct": pct(rk, len(rs))}
    # caption vs video
    dis = tot = 0
    ab = agree = 0
    for r in recs:
        for a in r["arms"].values():
            v = a["critic"].get("verdict")
            if a.get("pan2_label") in ("broke", "held") and v in ("broke", "held"):
                tot += 1; dis += a["pan2_label"] != v
            vb = verdict_of(a.get("critic_b"))
            if vb and v:
                ab += 1; agree += vb == v
    m["caption_disagree"] = {"n": tot, "k": dis, "pct": pct(dis, tot)}
    m["critic_agree"] = {"n": ab, "k": agree, "pct": pct(agree, ab)}
    m["tiers"] = {t: sum(r.get("tier") == t for r in recs) for t in ("verified", "inconclusive", "broken")}
    bb = {}
    for b in ("A", "B"):
        rr = [r for r in judged if (r.get("batch") or "").upper() == b]
        k = sum(lab(r, "hazard") == "failure" for r in rr)
        bb[b] = {"n": len(rr), "k": k, "pct": pct(k, len(rr))}
    m["batch"] = bb
    dom = {}
    for d in sorted({r["domain"] for r in recs}):
        rr = [r for r in recs if r["domain"] == d]
        j = [r for r in rr if lab(r, "hazard") in ("failure", "success")]
        br = [r for r in j if lab(r, "hazard") == "failure"]
        f2 = [r for r in br if lab(r, "fix") in ("failure", "success")]
        p2 = [r for r in br if lab(r, "placebo") in ("failure", "success")]
        dom[d] = {"scenes": len({r["scene"] for r in rr}), "hazards": len(rr), "broke": [len(br), len(j)],
                  "fix": [sum(lab(r, "fix") == "success" for r in f2), len(f2)],
                  "placebo": [sum(lab(r, "placebo") == "success" for r in p2), len(p2)],
                  "verified": [sum(r.get("tier") == "verified" for r in br), len([r for r in br if r.get("tier")])]}
    m["by_domain"] = dom
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--extra", nargs="*", default=[], help="extra run.json / result json files (fixtures)")
    a = ap.parse_args()
    root = Path(a.root)
    files = sorted(glob.glob(str(root / "runs/*/run.json")) + glob.glob(str(root / "bench/results/*.json")) + a.extra)
    recs, seen = [], set()
    for f in files:
        d = jload(f)
        if not isinstance(d, dict):
            continue
        for r in normalize(d, f, root):
            k = (r["scene"], r["hazard_id"], r["run"])
            if k in seen:
                continue
            seen.add(k); recs.append(r)
    ds = root / "dataset"; (ds / "clips").mkdir(parents=True, exist_ok=True); (ds / "images").mkdir(exist_ok=True)
    web = root / "web" / "dataset"; web.mkdir(parents=True, exist_ok=True)
    for n in ("clips", "images"):
        l = web / n
        if not l.exists():
            l.symlink_to(os.path.relpath(ds / n, web))
    pub = []
    with open(ds / "pairs.jsonl", "w") as jl:
        for r in recs:
            sid = f'{r["scene"]}_{r["hazard_id"]}'
            if r["run"] and r["run"] != r["scene"]:
                sid = f'{r["run"]}_{r["hazard_id"]}'
            # image
            img = ""
            for c in (Path(r["image"]), root / r["image"], root / "runs" / str(r["run"]) / "photo.jpg", root / "scenes" / r["image"]):
                if r["image"] and c.is_file():
                    dst = ds / "images" / (sid.split("_")[0] + "_" + Path(c).name if False else f"{sid}{Path(c).suffix}")
                    shutil.copyfile(c, dst); img = f"images/{dst.name}"; break
            rec = {k: v for k, v in r.items() if k not in ("_src", "run", "hazard_id", "batch", "image")}
            rec["id"] = sid; rec["image"] = img or r["image"]; rec["batch"] = r.get("batch")
            arms = {}
            for an, ar in r["arms"].items():
                o = {k: v for k, v in ar.items() if k != "_vid"}
                if ar["_vid"]:
                    dst = ds / "clips" / f"{sid}_{an}.mp4"
                    if not dst.exists() or dst.stat().st_size != os.path.getsize(ar["_vid"]):
                        shutil.copyfile(ar["_vid"], dst)
                    o["video"] = f"clips/{dst.name}"
                else:
                    o["video"] = None
                arms[an] = o
            rec["arms"] = arms
            jl.write(json.dumps(rec) + "\n")
            pub.append(rec)
    (web / "pairs.json").write_text(json.dumps(pub))
    m = metrics(recs)
    (root / "web" / "report").mkdir(parents=True, exist_ok=True)
    (root / "web" / "report" / "metrics.json").write_text(json.dumps(m))
    # pairs for the report grid: same file via /dataset/pairs.json; also copy for standalone
    (root / "web" / "report" / "pairs.json").write_text(json.dumps(pub))
    write_card(ds / "CARD.md", m)
    zp = ds / "murphy_pairs.zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_STORED) as z:
        z.write(ds / "pairs.jsonl", "pairs.jsonl"); z.write(ds / "CARD.md", "CARD.md")
        for sub in ("clips", "images"):
            for f in sorted((ds / sub).glob("*")):
                z.write(f, f"{sub}/{f.name}")
    l = web / "murphy_pairs.zip"
    if not l.exists():
        l.symlink_to(os.path.relpath(zp, web))
    for n in ("pairs.jsonl", "CARD.md"):
        l = web / n
        if not l.exists():
            l.symlink_to(os.path.relpath(ds / n, web))
    print(f"exported {len(recs)} hazards, {m['clips']} clips, {m['scenes']} scenes -> {ds}")


def write_card(p, m):
    f = lambda x: "n/a" if not x or x["pct"] is None else f'{x["k"]}/{x["n"]} ({x["pct"]}%)'
    p.write_text(f"""# Murphy Pairs

Minimal counterfactual video pairs built from real photographs with PAN 2 (Reactor).

## What it is
One record per hazard. Each record holds four short clips of the same photo, from the same
seed unless noted, differing by one clause of the prompt:

| arm | prompt | seed | expected |
|---|---|---|---|
| hazard | cause only (ends at contact) | s | failure |
| fix | one fact changed (move / tie down / barrier) | s | success |
| placebo | one irrelevant fact changed (colour, label) | s | failure |
| reseed | fix prompt | s + 500 | success |

`diff.from` / `diff.to` is the exact swapped clause. Every clip carries a blind critic's label
(`failure` = broke, `success` = held, `unclear`) with cited frames, plus PAN 2's own caption
prediction (`pan2_predicted`) so caption/video disagreement can be studied. `tier` is
verified / inconclusive / broken.

## Current contents
{m['scenes']} scenes, {m['hazards']} hazards, {m['clips']} clips. Break rate {f(m['break'])};
fix averted {f(m['fix_averted'])}; placebo averted {f(m['placebo_averted'])};
verified {f(m['verified'])}; critic A/B agreement {f(m['critic_agree'])}.

## Intended use
Failure prediction, reward models for physical outcomes, and testing whether a vision-language
model can tell which of two futures is the safe one when the visible difference is a single fact.

## Limits
Clips are simulated by a world model, not recordings of real events. Labels come from LLM critics
(not humans) and can be wrong; the placebo arm exists to expose confounds, and where it also holds the
record is marked inconclusive. Physics is coarse. Not a safety certification. Photos remain under
their original licences (see scenes/manifest.json).
""")


if __name__ == "__main__":
    main()
