"""Murphy run state machine (SCOPE_V3: Monte Carlo over seeds, controlled counterfactual, dose sweep, adversarial robustness, JHA). See server/CONTRACT.md for run.json + events.

    from server.orchestrator import run_scene
    run = await run_scene("photo.jpg", plan=None, priority="bench", playbook=None, critics=("A",))
"""
import asyncio, hashlib, importlib, inspect, json, os, re, shutil, sys, time, traceback, uuid
from pathlib import Path

from PIL import Image

from gateway import pan
from server import stubs

REPO = Path(__file__).resolve().parent.parent
RUNS = REPO / "runs"
AGENT_CACHE = RUNS / "_agentcache"
LIVE_CAP = 32
FRAME_TIMES = (0.2, 1.2, 2.2, 3.2, 4.2, 4.9)
HOOKS: list = []  # fn(run, event) called after every emit (server adds share hook)


# ---------------------------------------------------------------- agents (L2) with stub fallback
def _agent(mod, name):
    try:
        m = importlib.import_module(f"agents.{mod}")
        f = getattr(m, name, None)
        if f:
            return f
    except Exception as e:  # noqa
        print(f"[orchestrator] agents.{mod}.{name} unavailable ({e!r}); using stub")
    return getattr(stubs, {"judge": "judge", "attack": "attack", "reattack": "reattack",
                           "fix": "fix", "cause_only": "cause_only"}[name])


def _file_hash(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()[:16]


async def _call(fn, *args, memo=None, **kw):
    """Call sync or async agent fn; optional disk memo keyed by `memo` (list of hashable parts)."""
    if memo is not None:
        ver = getattr(sys.modules.get(fn.__module__), "VERSION", None)  # QA L7: bump an agent's VERSION to drop its memo
        parts = [fn.__module__, fn.__name__, memo] + ([ver] if ver is not None else [])
        key = hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:24]
        f = AGENT_CACHE / f"{key}.json"
        if f.exists():
            try:
                return json.loads(f.read_text())
            except Exception:
                pass
    if inspect.iscoroutinefunction(fn):
        out = await fn(*args, **kw)
    else:
        out = await asyncio.to_thread(fn, *args, **kw)
    if memo is not None and isinstance(out, dict) and not out.get("_stub"):
        AGENT_CACHE.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(out))
    return out


def lint(prompt):
    try:
        ok, bad = _agent("lint", "cause_only")(prompt)
        return {"ok": bool(ok), "bad_words": list(bad)}
    except Exception as e:
        return {"ok": None, "bad_words": [], "error": str(e)}


# ---------------------------------------------------------------- prompt construction
def swap_fact(cause_prompt, fragile, changed):
    """fix/placebo prompt = cause prompt with fragile_fact swapped for changed_fact, byte-identical otherwise."""
    if fragile and fragile in cause_prompt:
        return cause_prompt.replace(fragile, changed, 1), True
    if fragile:
        i = cause_prompt.lower().find(fragile.lower())
        if i >= 0:
            return cause_prompt[:i] + changed + cause_prompt[i + len(fragile):], True
        # tolerate a leading article mismatch ("a loose board" vs "the loose board")
        core = re.sub(r"^(a|an|the)\s+", "", fragile, flags=re.I)
        i = cause_prompt.lower().find(core.lower())
        if core and i >= 0:
            ch = re.sub(r"^(a|an|the)\s+", "", changed, flags=re.I)
            return cause_prompt[:i] + ch + cause_prompt[i + len(core):], True
    # last resort: state the changed fact before the camera sentence
    cam = "The camera stays where it is."
    base = cause_prompt.replace(cam, "").rstrip()
    return f"{base} It is {changed}. {cam}", False


# ---------------------------------------------------------------- run state
class Run:
    REG: dict = {}

    def __init__(self, rid, photo_src, plan=None, priority="live", quick=False, user_fix=None, hero=None, opts=None):
        self.id = rid
        self.dir = RUNS / rid
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "frames").mkdir(exist_ok=True)
        self.t0 = time.time()
        self.subs: set = set()
        self.lock = asyncio.Lock()
        self.d = {"id": rid, "created": time.strftime("%Y-%m-%d %H:%M:%S"), "status": "queued", "priority": priority,
                  "quick": bool(quick), "plan": plan, "user_fix": user_fix, "hero": hero, "opts": opts or {},
                  "photo": None, "photo_orig": None, "scene": None, "domain": None, "attacks": [],
                  "arms": {}, "waves": [], "headline": None, "trials": [], "fix": None, "tier": None,
                  "K": None, "estimates": {}, "hazards": [], "effects": {}, "dose": None, "robustness": None,
                  "evaluation": None, "jha": None, "clips_used": 0, "events": [],
                  "error": None, "simulation_note": "Simulated on a world model and labelled by a blind critic. Not a safety certification."}
        Run.REG[rid] = self
        self.photo_src = None
        self._set_photo(photo_src)
        self.save()

    def _set_photo(self, src):
        src = Path(src)
        ext = src.suffix.lower() or ".jpg"
        orig = self.dir / f"photo_orig{ext}"
        if src.resolve() != orig.resolve():
            shutil.copyfile(src, orig)
        crop = self.dir / "photo.jpg"
        data, _ = pan._eng.prep_image(orig)
        crop.write_bytes(data)
        self.photo_src = str(orig)       # gateway hashes/uploads this (prep is deterministic)
        self.photo = str(crop)           # agents see the 1248x704 crop
        self.d["photo"] = self.url(crop)
        self.d["photo_orig"] = self.url(orig)

    def url(self, p):
        return "/runs/" + str(Path(p).resolve().relative_to(RUNS.resolve()))

    def save(self):
        tmp = self.dir / "run.json.tmp"
        tmp.write_text(json.dumps(self.d, indent=1, default=str))
        os.replace(tmp, self.dir / "run.json")

    def emit(self, typ, data=None):
        ev = {"seq": len(self.d["events"]), "t": round(time.time() - self.t0, 2), "type": typ, "data": data or {}}
        self.d["events"].append(ev)
        self.save()
        for q in list(self.subs):
            q.put_nowait(ev)
        for h in HOOKS:
            try:
                h(self, ev)
            except Exception as e:  # noqa
                print(f"[hook] {e!r}")
        return ev



# ---------------------------------------------------------------- clip + critic
def _extract_frames(video, out_stem):
    import cv2
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 24
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 121)
    outs = []
    for k, t in enumerate(FRAME_TIMES):
        cap.set(cv2.CAP_PROP_POS_FRAMES, min(int(t * fps), n - 1))
        ok, fr = cap.read()
        if not ok:
            continue
        fr = cv2.resize(fr, (624, 352), interpolation=cv2.INTER_AREA)
        p = f"{out_stem}_{k}.jpg"
        cv2.imwrite(p, fr, [cv2.IMWRITE_JPEG_QUALITY, 85])
        outs.append(p)
    cap.release()
    return outs




# ---------------------------------------------------------------- statistics
def wilson(k, n, z=1.96):
    if not n:
        return None, 0.0, 1.0
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / den
    return p, max(0.0, c - h), min(1.0, c + h)


def newcombe(e1, e2):
    """CI for p1 - p2 (Newcombe hybrid score) from two estimate dicts."""
    if e1.get("p") is None or e2.get("p") is None:
        return None, None, None
    p1, l1, u1, p2, l2, u2 = e1["p"], e1["lo"], e1["hi"], e2["p"], e2["lo"], e2["hi"]
    d = p1 - p2
    return d, d - ((p1 - l1) ** 2 + (u2 - p2) ** 2) ** 0.5, d + ((u1 - p1) ** 2 + (p2 - l2) ** 2) ** 0.5


def _r(x):
    return None if x is None else round(x, 3)


# ---------------------------------------------------------------- clip + critic
async def _clip(run: Run, arm: dict, critics=("A",), memo=True):
    """Render one arm through the gateway, emit clip_ready, judge, emit verdict. Mutates arm."""
    name = arm["arm"]
    arm["status"] = "rendering"
    run.d["clips_used"] += 1
    try:
        r = await pan.generate(run.photo_src, arm["prompt"], seed=arm["seed"], seconds=5,
                               priority=run.d["priority"], dest=run.dir / f"{name}.mp4")
    except Exception as e:
        arm["status"] = "error"; arm["error"] = str(e)[:500]; arm["verdict"] = None
        run.emit("error", {"arm": name, "where": "render", "message": str(e)[:500]})
        return arm
    frames = await asyncio.to_thread(_extract_frames, r["video"], str(run.dir / "frames" / name))
    arm.update(status="ready", video=run.url(r["video"]), url=run.url(r["video"]),
               last_frame=run.url(r["last_frame"]) if r.get("last_frame") else None,
               frames=[run.url(f) for f in frames], caption=r.get("caption"),
               pan2_predicted=pan.caption_last_event(r.get("caption")), rewrite_status=r.get("rewrite_status"),
               cached=r.get("cached"), latency_s=r.get("latency_s"), gen_latency_s=r.get("gen_latency_s"),
               clip_key=r.get("key"))
    run.emit("clip_ready", {k: arm.get(k) for k in ("arm", "role", "hazard_id", "attack_id", "k", "seed", "level",
                                                    "prompt", "video", "last_frame", "frames", "pan2_predicted",
                                                    "cached", "latency_s", "lint", "wave")})
    judge = _agent("critic", "judge")
    att = arm["attack_for_critic"]
    vh = _file_hash(r["video"])

    async def one(c):
        try:
            return c, await _call(judge, r["video"], att, c,
                                  memo=[vh, att.get("watch"), att.get("trigger"), c] if memo else None)
        except Exception as e:
            return c, {"verdict": "unclear", "what_happened": f"critic error: {e}"[:300], "confidence": 0,
                       "trigger_seen": None, "artifact": False, "error": True}

    async def label():
        try:
            lab = getattr(importlib.import_module("agents.critic"), "label_caption", None)
            if lab and arm.get("pan2_predicted"):
                return await _call(lab, arm["pan2_predicted"], att.get("watch"))
        except Exception:
            return None
    res, plabel = await asyncio.gather(asyncio.gather(*(one(c) for c in critics)), label())
    res = dict(res)
    rep = res[critics[0]]
    if rep.get("verdict") not in ("broke", "held", "unclear"):
        rep["verdict"] = "unclear"
    arm["critic"] = rep
    if len(critics) > 1:
        arm["critics"] = res
    arm["verdict"] = rep["verdict"]
    arm["pan2_label"] = plabel
    arm["status"] = "judged"
    run.emit("verdict", {"arm": name, "role": arm["role"], "hazard_id": arm.get("hazard_id"), "k": arm.get("k"),
                         "seed": arm["seed"], "level": arm.get("level"), "critic": rep, "critics": arm.get("critics"),
                         "verdict": rep["verdict"], "pan2_label": plabel})
    return arm


def _new_arm(run, name, role, attack, prompt, seed, wave, k=0, hazard_id=None, level=None, critic_attack=None):
    a = {"arm": name, "role": role, "hazard_id": hazard_id or attack.get("id"), "attack_id": attack.get("id"),
         "k": k, "seed": seed, "level": level, "prompt": prompt, "wave": wave, "lint": lint(prompt), "status": "pending",
         "attack_for_critic": {x: (critic_attack or attack).get(x) for x in ("watch", "trigger", "target", "id", "pin")}}
    run.d["arms"][name] = a
    return a


def estimate(run, hid, role, emit=True):
    arms = [a for a in run.d["arms"].values() if a["hazard_id"] == hid and a["role"] == role]
    k = sum(a.get("verdict") == "broke" for a in arms)
    n = k + sum(a.get("verdict") == "held" for a in arms)
    p, lo, hi = wilson(k, n)
    e = {"hazard_id": hid, "arm": role, "k": k, "n": n, "p": _r(p), "lo": _r(lo), "hi": _r(hi),
         "unclear": sum(a.get("verdict") == "unclear" for a in arms),
         "pending": sum(a.get("status") in ("pending", "rendering", "ready") for a in arms),
         "seeds": [{"arm": a["arm"], "seed": a["seed"], "k": a["k"], "verdict": a.get("verdict")} for a in
                   sorted(arms, key=lambda a: a["k"])]}
    run.d["estimates"].setdefault(hid, {})[role] = e
    if emit:
        run.emit("estimate", e)
    return e


async def _group(run, arms, critics, memo, on_each=None):
    """Run arms concurrently; after every verdict re-estimate its (hazard, role) and stream it."""
    async def one(a):
        await _clip(run, a, critics, memo)
        estimate(run, a["hazard_id"], a["role"])
        if on_each:
            on_each(a)
    await asyncio.gather(*(one(a) for a in arms))


def _wave_ev(run, kind, arms):
    n = len(run.d["waves"]) + 1
    run.d["waves"].append({"n": n, "kind": kind, "arms": [a["arm"] for a in arms]})
    run.emit("wave", {"n": n, "kind": kind, "arms": [{x: a.get(x) for x in ("arm", "role", "hazard_id", "k", "seed",
                                                                              "level", "prompt", "lint")} for a in arms]})
    return n


def _severity(run, att):
    sev = [(a.get("critic") or {}).get("severity") or 0 for a in run.d["arms"].values()
           if a["hazard_id"] == att["id"] and a["role"] == "baseline" and a.get("verdict") == "broke"]
    return max(sev) if sev else (att.get("severity_guess") or 1)


def _rank(run, attacks):
    rows = []
    for att in attacks:
        e = run.d["estimates"].get(att["id"], {}).get("baseline") or estimate(run, att["id"], "baseline", emit=False)
        sev = _severity(run, att)
        rows.append({"hazard_id": att["id"], "hazard": att.get("hazard") or att.get("law"), "target": att.get("target"), "p": e["p"],
                     "lo": e["lo"], "hi": e["hi"], "k": e["k"], "n": e["n"], "severity": sev,
                     "risk": _r((e["p"] or 0) * sev)})
    rows.sort(key=lambda r: (r["risk"] or 0, r["p"] or 0, r["severity"]), reverse=True)
    for i, r in enumerate(rows):
        r["rank"] = i + 1
    run.d["hazards"] = rows
    run.emit("hazards", {"ranking": rows})
    return rows


def _effect(run, hid, fix_role="fix", emit=True):
    est = run.d["estimates"].get(hid, {})
    pl, fx, bl = est.get("placebo"), est.get(fix_role), est.get("baseline")
    if not pl or not fx:
        return None
    d, lo, hi = newcombe(pl, fx)
    eff = {"hazard_id": hid, "fix_role": fix_role, "p_placebo": pl["p"], "placebo_ci": [pl["lo"], pl["hi"]],
           "p_fix": fx["p"], "fix_ci": [fx["lo"], fx["hi"]], "p_baseline": bl and bl["p"],
           "effect": _r(d), "lo": _r(lo), "hi": _r(hi), "n_fix": fx["n"], "n_placebo": pl["n"]}
    # tier (SCOPE_V3): VERIFIED if fix CI upper < placebo CI lower, or effect >= 2/3 with all baseline failing
    all_base = bool(bl and bl["n"] and bl["k"] == bl["n"])
    if fx["n"] and pl["n"] and (fx["hi"] < pl["lo"] or (d is not None and d >= 2 / 3 - 1e-9 and all_base)):
        tier, why = "verified", (f"P(fail|fix)={fx['k']}/{fx['n']} vs P(fail|placebo)={pl['k']}/{pl['n']}; "
                                 f"effect {d:+.2f} [{lo:+.2f}, {hi:+.2f}].")
    elif fx["n"] and pl["n"] and pl["p"] > 0 and fx["p"] >= pl["p"]:
        tier, why = "refuted", f"The fix failed as often as the placebo ({fx['k']}/{fx['n']} vs {pl['k']}/{pl['n']})."
    elif pl["n"] and pl["p"] == 0:
        tier, why = "inconclusive", "The placebo arm never failed, so there was no failure to prevent."
    else:
        tier, why = "inconclusive", (f"Effect {d:+.2f} [{lo:+.2f}, {hi:+.2f}] does not clear the bar."
                                     if d is not None else "Not enough decided clips.")
    eff.update(tier=tier, reason=why)
    run.d["effects"][f"{hid}:{fix_role}"] = eff
    if emit:
        run.emit("effect", eff)
    return eff


HIER = {"elimination": 0, "substitution": 1, "engineering": 2, "administrative": 3, "ppe": 4}
KIND_CLASS = {"position": "elimination", "attachment": "engineering", "barrier": "engineering"}


async def _get_fix(run, att, failed, memo, user_fix=None):
    fixer = _agent("fixer", "fix")
    rep = next((a.get("critic") for a in run.d["arms"].values()
                if a["hazard_id"] == att["id"] and a["role"] == "baseline" and a.get("verdict") == "broke"), None)
    fx = await _call(fixer, run.photo, att, rep, failed, user_fix,
                     memo=[pan.image_hash(run.photo_src), att["cause_prompt"], att["fragile_fact"],
                           [f.get("changed_fact") for f in failed], user_fix] if memo else None)
    fx["fix"].setdefault("control_class", KIND_CLASS.get(fx["fix"].get("kind"), "engineering"))
    return fx


async def _trial(run, att, fx, n, role, seeds, critics, memo, with_placebo=True):
    """Fix (+ placebo) arms on the baseline's seeds. role: 'fix' | 'fix2' | 'userfix'."""
    cp = att["cause_prompt"]
    fprompt, ok1 = swap_fact(cp, att["fragile_fact"], fx["fix"]["changed_fact"])
    t = {"n": n, "hazard_id": att["id"], "role": role, "fix": fx["fix"], "placebo": fx.get("placebo"),
         "control_class": fx["fix"].get("control_class"), "prompts": {"baseline": cp, role: fprompt},
         "diff": {"from": att["fragile_fact"], "to": fx["fix"]["changed_fact"]}, "swap_ok": ok1,
         "arms": {"baseline": [a["arm"] for a in run.d["arms"].values() if a["hazard_id"] == att["id"] and a["role"] == "baseline"]},
         "tier": None, "reason": None}
    arms = [_new_arm(run, f"{role}_{att['id']}_s{k}", role, att, fprompt, s, len(run.d["waves"]) + 1, k)
            for k, s in enumerate(seeds)]
    if with_placebo and fx.get("placebo"):
        pprompt, ok2 = swap_fact(cp, att["fragile_fact"], fx["placebo"]["changed_fact"])
        t["prompts"]["placebo"] = pprompt
        t["placebo_diff"] = {"from": att["fragile_fact"], "to": fx["placebo"]["changed_fact"]}
        t["swap_ok"] = ok1 and ok2
        parms = [_new_arm(run, f"placebo_{att['id']}_s{k}", "placebo", att, pprompt, s, len(run.d["waves"]) + 1, k)
                 for k, s in enumerate(seeds)]
        arms = [x for pair in zip(parms, arms) for x in pair]
    t["arms"][role] = [a["arm"] for a in arms if a["role"] == role]
    t["arms"]["placebo"] = [a["arm"] for a in run.d["arms"].values() if a["hazard_id"] == att["id"] and a["role"] == "placebo"]
    run.d["trials"].append(t)
    run.d["fix"] = t
    run.emit("fix", {x: t.get(x) for x in ("n", "hazard_id", "role", "fix", "placebo", "control_class", "prompts",
                                           "diff", "placebo_diff", "swap_ok", "arms")})
    _wave_ev(run, "trial", arms)
    await _group(run, arms, critics, memo)
    eff = _effect(run, att["id"], role)
    t["effect"] = eff
    t["tier"], t["reason"] = (eff["tier"], eff["reason"]) if eff else ("inconclusive", "no estimate")
    run.emit("tier", {"n": n, "hazard_id": att["id"], "role": role, "tier": t["tier"], "reason": t["reason"],
                      "effect": eff, "arms": t["arms"]})
    return t


async def _dose_prompts(run, att, memo):
    fn = getattr(importlib.import_module("agents.murphy"), "dose_variants", None)
    if not fn:
        return None
    return await _call(fn, att, memo=[att["cause_prompt"], att["fragile_fact"], "dose"] if memo else None)


def _dose_summary(run, att, levels, fix_role):
    order = ["light", "moderate", "severe"]
    est = run.d["estimates"].get(att["id"], {})
    rows = []
    for lv in order:
        if lv == "moderate":  # the original cause: use the K-seed trial estimates
            b, f = est.get("baseline") or {}, est.get(fix_role) or {}
            rows.append({"level": lv, "source": "original cause, K seeds",
                         "baseline": {"p": b.get("p"), "k": b.get("k"), "n": b.get("n")},
                         "fix": {"p": f.get("p"), "k": f.get("k"), "n": f.get("n")}})
            continue
        L = levels.get(lv) or {}
        row = {"level": lv, "source": "sweep, 1 seed", "prompt": L.get("prompt")}
        for side in ("baseline", "fix"):
            a = run.d["arms"].get(L.get(side, ""))
            v = a and a.get("verdict")
            row[side] = {"arm": a and a["arm"], "verdict": v,
                         "p": 1.0 if v == "broke" else 0.0 if v == "held" else None}
        rows.append(row)

    def thresh(side):
        held = [r["level"] for r in rows if r[side]["p"] is not None and r[side]["p"] < 0.5]
        fail = [r["level"] for r in rows if r[side]["p"] is not None and r[side]["p"] >= 0.5]
        if not fail:
            return "held at every level tested" if held else "undetermined"
        first = fail[0]
        below = [lv for lv in order[:order.index(first)] if lv in held]
        txt = f"holds up to {below[-1]}, fails at {first}" if below else f"fails from {first}"
        later_held = [lv for lv in order[order.index(first) + 1:] if lv in held]
        if later_held:
            txt += f" (non-monotonic: held again at {', '.join(later_held)})"
        return txt
    return {"hazard_id": att["id"], "levels": rows, "baseline_threshold": thresh("baseline"),
            "fix_threshold": thresh("fix"),
            "text": f"Without the fix: {thresh('baseline')}. With the fix: {thresh('fix')}."}


async def _dose(run, att, fx_getter, seed, critics, memo):
    """Sweep light/severe (moderate = original). Baseline arms start at once; fix arms wait for the final fix."""
    variants = await _dose_prompts(run, att, memo)
    if not variants:
        return None
    levels = {}
    base_arms = []
    for v in variants:
        lv = v["level"]
        if lv == "moderate" or not v.get("cause_prompt") or v.get("cause_prompt") == att["cause_prompt"]:
            continue
        a = _new_arm(run, f"dose_{lv}_base_{att['id']}", f"dose_{lv}_base", att, v["cause_prompt"], seed,
                     len(run.d["waves"]) + 1, 0, level=lv)
        levels[lv] = {"prompt": v["cause_prompt"], "baseline": a["arm"]}
        base_arms.append(a)
    if not base_arms:
        return None
    _wave_ev(run, "dose_baseline", base_arms)
    on = lambda a: run.emit("dose", {"hazard_id": att["id"], "level": a["level"], "side": "baseline",
                                     "arm": a["arm"], "verdict": a.get("verdict")})
    await _group(run, base_arms, critics, memo, on)
    t = await fx_getter()
    if t is None:
        return None
    fix_arms = []
    for lv, L in levels.items():
        fp, _ = swap_fact(L["prompt"], att["fragile_fact"], t["fix"]["changed_fact"])
        a = _new_arm(run, f"dose_{lv}_fix_{att['id']}", f"dose_{lv}_fix", att, fp, seed, len(run.d["waves"]) + 1, 0,
                     level=lv)
        L["fix"] = a["arm"]; L["fix_prompt"] = fp
        fix_arms.append(a)
    _wave_ev(run, "dose_fix", fix_arms)
    on = lambda a: run.emit("dose", {"hazard_id": att["id"], "level": a["level"], "side": "fix",
                                     "arm": a["arm"], "verdict": a.get("verdict")})
    await _group(run, fix_arms, critics, memo, on)
    summ = _dose_summary(run, att, levels, t["role"])
    run.d["dose"] = summ
    run.emit("dose", dict(summ, summary=True))
    return summ


async def _adversarial(run, att, t, seeds, critics, memo):
    re_fn = _agent("murphy", "reattack")
    ih = pan.image_hash(run.photo_src)
    kinds = ("escalate", "flank")
    res = await asyncio.gather(*(_call(re_fn, run.photo, att, t["fix"], kd,
                                       memo=[ih, att["cause_prompt"], t["fix"]["changed_fact"], kd] if memo else None)
                                 for kd in kinds), return_exceptions=True)
    causes, arms = [], []
    for kd, r in zip(kinds, res):
        if isinstance(r, Exception) or not isinstance(r, dict) or not r.get("cause_prompt"):
            run.emit("error", {"where": f"adversarial:{kd}", "message": str(r)[:300]})
            continue
        role = f"adv_{kd}"
        causes.append({"kind": kd, "role": role, "prompt": r["cause_prompt"], "trigger": r.get("trigger"),
                       "hazard": r.get("hazard") or r.get("law"), "arms": []})
        for k, s in enumerate(seeds):
            a = _new_arm(run, f"{role}_{att['id']}_s{k}", role, r, r["cause_prompt"], s, len(run.d["waves"]) + 1, k,
                         hazard_id=att["id"])
            causes[-1]["arms"].append(a["arm"])
            arms.append(a)
    if not arms:
        return None
    _wave_ev(run, "adversarial", arms)

    def summarise(emit=True):
        defeated = 0
        for c in causes:
            e = run.d["estimates"].get(att["id"], {}).get(c["role"]) or estimate(run, att["id"], c["role"], emit=False)
            c.update(k=e["k"], n=e["n"], p=e["p"], lo=e["lo"], hi=e["hi"])
            c["defeated"] = bool(e["n"]) and e["k"] == 0
            defeated += c["defeated"]
        rb = {"hazard_id": att["id"], "fix": t["fix"].get("label"), "causes": causes, "defeated": defeated,
              "n": len(causes), "text": f"The fix withstood {defeated} of {len(causes)} adversarial causes."}
        run.d["robustness"] = rb
        if emit:
            run.emit("robustness", rb)
        return rb
    await _group(run, arms, critics, memo, lambda a: summarise())
    return summarise()


def _evaluation(run):
    arms = [a for a in run.d["arms"].values() if a.get("status") == "judged"]
    ev = {"clips": len(arms)}
    pairs = [(a["critics"]["A"], a["critics"]["B"]) for a in arms if a.get("critics") and "B" in a["critics"]]
    if pairs:
        try:
            from agents.critic import cohen_kappa
            ev["critics"] = cohen_kappa(pairs)
            ev["critics_decided"] = cohen_kappa(pairs, drop_unclear=True)
        except Exception as e:
            ev["critics"] = {"error": str(e)}
    cap = [(a.get("pan2_label"), a.get("verdict")) for a in arms
           if a.get("pan2_label") in ("broke", "held") and a.get("verdict") in ("broke", "held")]
    ev["caption_vs_video"] = {"n": len(cap), "disagree": sum(x != y for x, y in cap),
                              "rate": _r(sum(x != y for x, y in cap) / len(cap)) if cap else None}
    ev["artifacts"] = sum(bool((a.get("critic") or {}).get("artifact")) for a in arms)
    ev["unclear"] = sum(a.get("verdict") == "unclear" for a in arms)
    run.d["evaluation"] = ev
    return ev


def _jha(run, attacks):
    d = run.d
    by = {a["id"]: a for a in attacks}
    clips = lambda hid, role: [{"arm": a["arm"], "seed": a["seed"], "video": a.get("video"), "verdict": a.get("verdict"),
                                "frames": a.get("frames"), "evidence_frames": (a.get("critic") or {}).get("evidence_frames")}
                               for a in d["arms"].values() if a["hazard_id"] == hid and a["role"] == role]
    hazards = []
    for r in d["hazards"]:
        att = by.get(r["hazard_id"], {})
        hazards.append(dict(r, hazard=att.get("hazard") or att.get("law"), cause=att.get("cause_prompt"), fragile_fact=att.get("fragile_fact"),
                            trigger=att.get("trigger"), pin=att.get("pin"), evidence=clips(r["hazard_id"], "baseline")))
    controls = []
    for t in d["trials"]:
        eff = t.get("effect") or {}
        c = {"hazard_id": t["hazard_id"], "role": t["role"], "control": t["fix"].get("label"), "kind": t["fix"].get("kind"),
             "control_class": t.get("control_class"), "changed_fact": t["fix"].get("changed_fact"), "diff": t["diff"],
             "user_supplied": t["role"] == "userfix", "placebo": (t.get("placebo") or {}).get("label"),
             "p_fail_fix": eff.get("p_fix"), "fix_ci": eff.get("fix_ci"), "p_fail_placebo": eff.get("p_placebo"),
             "placebo_ci": eff.get("placebo_ci"), "effect": eff.get("effect"), "effect_ci": [eff.get("lo"), eff.get("hi")],
             "tier": t.get("tier"), "reason": t.get("reason"),
             "evidence": {"baseline": clips(t["hazard_id"], "baseline"), "placebo": clips(t["hazard_id"], "placebo"),
                          "fix": clips(t["hazard_id"], t["role"])}}
        if d.get("dose") and d["dose"]["hazard_id"] == t["hazard_id"] and t is d["fix"]:
            c["dose_response"] = d["dose"]
        if d.get("robustness") and d["robustness"]["hazard_id"] == t["hazard_id"] and t is d["fix"]:
            c["robustness"] = d["robustness"]
        controls.append(c)
    tier_rank = {"verified": 0, "inconclusive": 1, "refuted": 2, None: 3}
    controls.sort(key=lambda c: (tier_rank.get(c["tier"], 3), HIER.get(c["control_class"], 9), -(c["effect"] or -9)))
    K = d.get("K")
    jha = {"title": "Job Hazard Analysis", "run_id": d["id"], "generated": time.strftime("%Y-%m-%d %H:%M"),
           "task": d.get("plan") or d.get("scene"), "scene": d.get("scene"), "domain": d.get("domain"),
           "photo": d.get("photo"), "headline_hazard": d.get("headline"),
           "method": (f"Each hazard is a cause-only prompt rendered by FastPAN2 from this photo on K={K} seeds; a blind critic "
                      f"labels each clip broke/held/unclear from eight frames plus a zoomed before/after crop. P(failure) uses Wilson 95% intervals over "
                      f"decided clips. Controls are tested against a placebo (an irrelevant attribute change) on the same "
                      f"seeds; effect = P(fail | placebo) - P(fail | fix), Newcombe 95% interval. VERIFIED: fix upper bound "
                      f"below placebo lower bound, or effect >= 2/3 with every baseline seed failing. REFUTED: the fix failed "
                      f"at least as often as the placebo."),
           "hazards": hazards, "controls": controls, "dose_response": d.get("dose"), "robustness": d.get("robustness"),
           "evaluation": d.get("evaluation"), "clips": d["clips_used"],
           "limits": ["Simulated outcomes from a video world model (FastPAN2), not observations.",
                      "Verdicts are labelled by a vision-language critic from eight frames plus a zoom crop; it can be wrong; 'unclear' clips are excluded from n.",
                      f"Small samples (K={K} seeds per arm): intervals are wide by design and reported as such.",
                      "The world model ignores some attribute-only controls (lids, coatings); only position, attachment and barrier controls are tested.",
                      "Not a safety certification or a substitute for a competent person's assessment."]}
    p = run.dir / "jha.json"
    p.write_text(json.dumps(jha, indent=1, default=str))
    d["jha"] = run.url(p)
    return jha


# ---------------------------------------------------------------- the run
async def execute(run: Run, playbook=None, critics=("A",), all_hazards=False, K=3, dose=True, adversarial=True,
                  memo=True):
    d = run.d
    d["status"] = "running"
    d["K"] = K
    photo = run.photo
    ih = pan.image_hash(run.photo_src)
    run.emit("scene", {"photo": d["photo"], "photo_orig": d["photo_orig"], "plan": d["plan"], "quick": d["quick"],
                       "hero": d["hero"], "priority": d["priority"], "K": K})

    out = await _call(_agent("murphy", "attack"), photo, d["plan"], playbook,
                      memo=[ih, d["plan"], playbook] if memo else None)
    attacks = list(out.get("attacks") or [])[:3]
    if not attacks:
        raise RuntimeError("hazard identification returned no hazards")
    for i, a in enumerate(attacks):
        a["id"] = a.get("id") or f"a{i + 1}"
        a["seeds"] = [1000 + 97 * i + 500 * k for k in range(K)]
        a["lint"] = lint(a["cause_prompt"])
    d.update(scene=out.get("scene"), domain=out.get("domain"), attacks=attacks, agents_stubbed=bool(out.get("_stub")))
    run.emit("attacks", {"scene": d["scene"], "domain": d["domain"], "attacks": attacks, "K": K})

    # ---- baseline: every hazard x K seeds
    def base_arms(atts, tag=""):
        return [_new_arm(run, f"baseline_{a['id']}_s{k}", "baseline", a, a["cause_prompt"], s, len(d["waves"]) + 1, k)
                for k in range(K) for a in atts for s in [a["seeds"][k]]]
    arms = base_arms(attacks)
    _wave_ev(run, "baseline", arms)
    await _group(run, arms, critics, memo)
    rank = _rank(run, attacks)

    if not any(r["k"] for r in rank):
        # nothing failed: escalate every hazard once and re-run the baseline
        re_fn = _agent("murphy", "reattack")
        new = await asyncio.gather(*(_call(re_fn, photo, a, {"changed_fact": a["fragile_fact"], "label": "none"}, "escalate",
                                           memo=[ih, a["cause_prompt"], "noFail"] if memo else None) for a in attacks),
                                   return_exceptions=True)
        for a, n in zip(attacks, new):
            if isinstance(n, dict) and n.get("cause_prompt"):
                a.update(cause_prompt=n["cause_prompt"], fragile_fact=n.get("fragile_fact", a["fragile_fact"]),
                         trigger=n.get("trigger", a.get("trigger")), watch=n.get("watch", a.get("watch")), escalated=True)
                a["lint"] = lint(a["cause_prompt"])
        for name in [x for x, v in d["arms"].items() if v["role"] == "baseline"]:
            d["arms"][f"pre_{name}"] = dict(d["arms"].pop(name), role="baseline_pre_escalation")
        run.emit("attacks", {"scene": d["scene"], "domain": d["domain"], "attacks": attacks, "K": K, "escalated": True})
        arms = base_arms(attacks)
        _wave_ev(run, "baseline_escalated", arms)
        await _group(run, arms, critics, memo)
        rank = _rank(run, attacks)
        if not any(r["k"] for r in rank):
            d["tier"] = "no_failure"
            _evaluation(run)
            _jha(run, attacks)
            run.emit("report_ready", {"jha": d["jha"], "tier": d["tier"], "note": "No hazard produced a failure on any seed."})
            return

    by = {a["id"]: a for a in attacks}
    head = by[rank[0]["hazard_id"]]
    d["headline"] = head["id"]
    run.emit("headline", {"hazard_id": head["id"], "hazard": head.get("hazard") or head.get("law"), "risk": rank[0]["risk"], "p": rank[0]["p"]})

    # ---- controlled counterfactual on the headline (+ dose baseline in parallel)
    final_t = asyncio.get_running_loop().create_future()

    async def counterfactual():
        try:
            return await _counterfactual()
        finally:
            if not final_t.done():
                final_t.set_result(None)

    async def _counterfactual():
        failed = []
        fx = await _get_fix(run, head, failed, memo)
        t = await _trial(run, head, fx, 1, "fix", head["seeds"], critics, memo)
        if t["tier"] == "refuted" and not d["quick"]:
            failed.append(fx["fix"])
            fx2 = await _get_fix(run, head, failed, memo)
            fx2["placebo"] = fx.get("placebo")
            t = await _trial(run, head, fx2, 2, "fix2", head["seeds"], critics, memo, with_placebo=False)
        d["tier"] = t["tier"]
        if not final_t.done():
            final_t.set_result(t)
        return t

    async def fx_getter():
        return await final_t

    jobs = [counterfactual()]
    if dose:
        jobs.append(_dose(run, head, fx_getter, head["seeds"][0], critics, memo))
    if all_hazards:
        async def other(a):
            fx = await _get_fix(run, a, [], memo)
            return await _trial(run, a, fx, len(d["trials"]) + 1, "fix", a["seeds"], critics, memo)
        jobs += [other(by[r["hazard_id"]]) for r in rank[1:] if r["k"]]
    res = await asyncio.gather(*jobs, return_exceptions=True)
    for r in res:
        if isinstance(r, Exception):
            run.emit("error", {"where": "phase2", "message": f"{type(r).__name__}: {r}"[:400]})
    t = final_t.result()
    if t is None:
        raise RuntimeError("counterfactual trial failed")
    d["fix"] = t

    # ---- adversarial robustness + user-supplied control
    jobs = []
    if adversarial and t["tier"] != "refuted":
        jobs.append(_adversarial(run, head, t, head["seeds"][:2], critics, memo))
    if d.get("user_fix") and not d["quick"]:
        async def user():
            ufx = await _get_fix(run, head, [], memo, d["user_fix"])
            ufx["placebo"] = None
            tt = await _trial(run, head, ufx, len(d["trials"]) + 1, "userfix", head["seeds"], critics, memo,
                              with_placebo=False)
            tt["user_text"] = d["user_fix"]
            return tt
        jobs.append(user())
    for r in await asyncio.gather(*jobs, return_exceptions=True):
        if isinstance(r, Exception):
            run.emit("error", {"where": "phase3", "message": f"{type(r).__name__}: {r}"[:400]})
    d["fix"] = t
    d["tier"] = t["tier"]

    _evaluation(run)
    _jha(run, attacks)
    run.emit("report_ready", {"jha": d["jha"], "tier": d["tier"], "effect": t.get("effect"),
                              "dose": d.get("dose") and d["dose"].get("text"),
                              "robustness": d.get("robustness") and d["robustness"].get("text"),
                              "evaluation": d.get("evaluation")})


async def start(run: Run, **kw):
    live = run.d["priority"] == "live"
    if live:
        pan.GATE.live_runs += 1
    try:
        await execute(run, **kw)
        run.d["status"] = "done"
    except Exception as e:
        run.d["status"] = "error"
        run.d["error"] = f"{type(e).__name__}: {e}"
        run.emit("error", {"where": "run", "message": run.d["error"], "trace": traceback.format_exc()[-1500:]})
    finally:
        if live:
            pan.GATE.live_runs -= 1
    run.d["elapsed_s"] = round(time.time() - run.t0, 1)
    run.emit("done", {"status": run.d["status"], "elapsed_s": run.d["elapsed_s"], "tier": run.d["tier"],
                      "clips": run.d["clips_used"], "jha": run.d.get("jha")})
    return run.d


def new_id(prefix=""):
    return (prefix + "-" if prefix else "") + time.strftime("%H%M%S") + "-" + uuid.uuid4().hex[:4]


def create(photo, plan=None, priority="live", quick=False, user_fix=None, hero=None, run_id=None, opts=None) -> Run:
    return Run(run_id or new_id(priority), photo, plan, priority, quick, user_fix, hero, opts)


def defaults(priority="live", quick=False, K=None, dose=None, adversarial=None, all_hazards=None):
    bench = priority == "bench"
    K = K or (2 if quick else 5 if bench else 3)
    return dict(K=K, dose=(not quick and not bench) if dose is None else dose,
                adversarial=(not quick and not bench) if adversarial is None else adversarial,
                all_hazards=bench if all_hazards is None else all_hazards)


async def run_scene(photo, plan=None, priority="bench", playbook=None, critics=("A",), quick=False, K=None,
                    dose=None, adversarial=None, all_hazards=None, user_fix=None, run_id=None, memo=True,
                    hero=None, k=None, trial_scope=None) -> dict:
    """Full loop headless. k = seeds per arm; trial_scope 'headline'|'all'; dose / adversarial bools.
    Bench defaults: K=5, trial for every failing hazard, no dose sweep, no adversarial."""
    if trial_scope is not None:
        all_hazards = trial_scope == "all"
    opts = defaults(priority, quick, k or K, dose, adversarial, all_hazards)
    run = create(photo, plan, priority, quick, user_fix, hero, run_id,
                 opts=dict(opts, critics=list(critics), playbook=bool(playbook)))
    return await start(run, playbook=playbook, critics=tuple(critics), memo=memo, **opts)


def load(rid) -> dict | None:
    if rid in Run.REG:
        return Run.REG[rid].d
    f = RUNS / rid / "run.json"
    return json.loads(f.read_text()) if f.exists() else None
