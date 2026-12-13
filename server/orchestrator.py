"""Murphy run state machine (SCOPE §4/§5). See server/CONTRACT.md for run.json + events.

    from server.orchestrator import run_scene
    run = await run_scene("photo.jpg", plan=None, priority="bench", playbook=None, critics=("A",))
"""
import asyncio, hashlib, importlib, inspect, json, os, re, shutil, time, traceback, uuid
from pathlib import Path

from PIL import Image

from gateway import pan
from server import stubs

REPO = Path(__file__).resolve().parent.parent
RUNS = REPO / "runs"
AGENT_CACHE = RUNS / "_agentcache"
LIVE_CAP = 12
FRAME_TIMES = (0.2, 1.2, 2.2, 3.2, 4.2, 4.9)
HOOKS: list = []  # fn(run, event) called after every emit (server adds share hook)
FIX_ROLES = ("fix", "reseed", "escalate", "flank", "userfix", "seed3")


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
        key = hashlib.sha256(json.dumps([fn.__module__, fn.__name__, memo], sort_keys=True, default=str).encode()).hexdigest()[:24]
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
                  "score": {"murphy": 0, "you": 0}, "concession": None, "clips_used": 0, "events": [],
                  "error": None, "simulation_note": "Simulation, not a safety assessment."}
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

    def rescore(self):
        m = y = 0
        for a in self.d["arms"].values():
            v = (a.get("critic") or {}).get("verdict")
            if a["role"] == "placebo" or v not in ("broke", "held") or a.get("superseded"):
                continue
            if v == "broke":
                m += 1
            else:
                y += 1
        self.d["score"] = {"murphy": m, "you": y}
        return self.d["score"]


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


async def _clip(run: Run, arm: dict, critics=("A",), memo=True):
    """Render one arm through the gateway, emit clip_ready, judge, emit verdict. Mutates arm."""
    name = arm["arm"]
    arm["status"] = "rendering"
    run.d["clips_used"] += 1
    try:
        r = await pan.generate(run.photo_src, arm["prompt"], seed=arm["seed"], seconds=5,
                               priority=run.d["priority"], dest=run.dir / f"{name}.mp4")
    except Exception as e:
        arm["status"] = "error"; arm["error"] = str(e)[:500]
        run.emit("error", {"arm": name, "where": "render", "message": str(e)[:500]})
        return arm
    frames = await asyncio.to_thread(_extract_frames, r["video"], str(run.dir / "frames" / name))
    arm.update(status="ready", video=run.url(r["video"]), url=run.url(r["video"]),
               last_frame=run.url(r["last_frame"]) if r.get("last_frame") else None,
               frames=[run.url(f) for f in frames], caption=r.get("caption"),
               pan2_predicted=pan.caption_last_event(r.get("caption")), rewrite_status=r.get("rewrite_status"),
               cached=r.get("cached"), latency_s=r.get("latency_s"), gen_latency_s=r.get("gen_latency_s"),
               clip_key=r.get("key"))
    run.emit("clip_ready", {k: arm.get(k) for k in ("arm", "role", "attack_id", "seed", "prompt", "video", "last_frame",
                                                    "frames", "pan2_predicted", "cached", "latency_s", "lint", "wave")})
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
    res = dict(await asyncio.gather(*(one(c) for c in critics)))
    rep = res[critics[0]]
    if rep.get("verdict") not in ("broke", "held", "unclear"):
        rep["verdict"] = "unclear"
    arm["critic"] = rep
    if len(critics) > 1:
        arm["critics"] = res
    arm["verdict"] = rep["verdict"]
    arm["status"] = "judged"
    # optional caption label (pan2 predicted broke/held) if L2 provides it
    try:
        lab = getattr(importlib.import_module("agents.critic"), "label_caption", None)
        if lab and arm.get("pan2_predicted"):
            arm["pan2_label"] = await _call(lab, arm["pan2_predicted"], att.get("watch"))
    except Exception:
        pass
    score = run.rescore()
    run.emit("verdict", {"arm": name, "role": arm["role"], "attack_id": arm.get("attack_id"), "critic": rep,
                         "critics": arm.get("critics"), "verdict": rep["verdict"], "score": score,
                         "pan2_label": arm.get("pan2_label")})
    return arm


def _new_arm(run, name, role, attack, prompt, seed, wave, critic_attack=None):
    a = {"arm": name, "role": role, "attack_id": attack.get("id"), "prompt": prompt, "seed": seed, "wave": wave,
         "lint": lint(prompt), "status": "pending",
         "attack_for_critic": {k: (critic_attack or attack).get(k) for k in ("watch", "trigger", "target", "id")}}
    old = run.d["arms"].get(name)
    if old:
        old_copy = dict(old); old_copy["superseded"] = True
        run.d["arms"][f"{name}_try{old.get('seed')}"] = old_copy
    run.d["arms"][name] = a
    return a


async def _wave(run, n, kind, arms, critics, memo):
    run.d["waves"].append({"n": n, "kind": kind, "arms": [a["arm"] for a in arms]})
    run.emit("wave", {"n": n, "kind": kind, "arms": [{k: a[k] for k in ("arm", "role", "attack_id", "prompt", "seed", "lint")}
                                                      for a in arms]})
    await asyncio.gather(*(_clip(run, a, critics, memo) for a in arms))
    return arms


def _verdict(run, name):
    a = run.d["arms"].get(name)
    return a.get("verdict") if a else None


def _tier(run, t):
    h, f, p, r = (_verdict(run, t["arms"].get(k)) for k in ("hazard", "fix", "placebo", "reseed"))
    if f == "broke":
        return "broken", "The fix arm broke."
    if "unclear" in (h, f, p, r) or None in (h, f, p, r):
        return "inconclusive", "An arm was unclear."
    if f == "held" and p == "held":
        return "inconclusive", "The placebo held too, so the fix may not be the cause."
    if h == "broke" and p == "broke" and f == "held" and r == "held":
        return "verified", "Nothing changed: broke. Placebo: broke. Fix: held, and held on a new seed."
    if r == "broke":
        return "inconclusive", "The fix held on the same seed but broke on a new seed."
    return "inconclusive", f"hazard {h}, placebo {p}, fix {f}, reseed {r}."


# ---------------------------------------------------------------- the run
async def _trial(run, attack, hazard_arm, fx, k, suffix, critics, memo, wave_n):
    seed = run.d["arms"][hazard_arm]["seed"]
    cp = attack["cause_prompt"]
    fprompt, ok1 = swap_fact(cp, attack["fragile_fact"], fx["fix"]["changed_fact"])
    pprompt, ok2 = swap_fact(cp, attack["fragile_fact"], fx["placebo"]["changed_fact"])
    names = {"hazard": hazard_arm, "fix": f"fix{suffix}", "placebo": f"placebo{suffix}", "reseed": f"reseed{suffix}"}
    t = {"n": k, "attack_id": attack["id"], "arms": names, "fix": fx["fix"], "placebo": fx["placebo"],
         "prompts": {"hazard": cp, "fix": fprompt, "placebo": pprompt},
         "diff": {"from": attack["fragile_fact"], "to": fx["fix"]["changed_fact"]},
         "placebo_diff": {"from": attack["fragile_fact"], "to": fx["placebo"]["changed_fact"]},
         "swap_ok": ok1 and ok2, "tier": None, "reason": None}
    run.d["trials"].append(t)
    run.d["fix"] = t
    run.emit("fix", {k2: t[k2] for k2 in ("n", "attack_id", "fix", "placebo", "prompts", "diff", "placebo_diff", "swap_ok", "arms")})
    arms = [_new_arm(run, names["fix"], "fix", attack, fprompt, seed, wave_n),
            _new_arm(run, names["placebo"], "placebo", attack, pprompt, seed, wave_n),
            _new_arm(run, names["reseed"], "reseed", attack, fprompt, seed + 500, wave_n)]
    await _wave(run, wave_n, "trial", arms, critics, memo)
    t["tier"], t["reason"] = _tier(run, t)
    run.d["tier"] = t["tier"]
    run.emit("tier", {"n": k, "attack_id": attack["id"], "tier": t["tier"], "reason": t["reason"], "arms": names,
                      "verdicts": {r: _verdict(run, a) for r, a in names.items()}})
    return t


def _pick_headline(run, attacks, hazard_arm_of):
    best, key = None, None
    for a in attacks:
        arm = run.d["arms"][hazard_arm_of[a["id"]]]
        c = arm.get("critic") or {}
        if c.get("verdict") != "broke":
            continue
        k = (c.get("severity") or 0, c.get("confidence") or 0, a.get("severity_guess") or 0)
        if key is None or k > key:
            best, key = a, k
    return best


async def execute(run: Run, playbook=None, critics=("A",), all_hazards=False, last_stand=True, memo=True):
    d = run.d
    d["status"] = "running"
    budget = LIVE_CAP if d["priority"] != "bench" else 99
    photo = run.photo
    ih = pan.image_hash(run.photo_src)
    run.emit("scene", {"photo": d["photo"], "photo_orig": d["photo_orig"], "plan": d["plan"], "quick": d["quick"],
                       "hero": d["hero"], "priority": d["priority"]})

    # ---- Murphy attacks
    atk = _agent("murphy", "attack")
    out = await _call(atk, photo, d["plan"], playbook, memo=[ih, d["plan"], playbook] if memo else None)
    attacks = list(out.get("attacks") or [])[:3]
    if not attacks:
        raise RuntimeError("Murphy returned no attacks")
    for i, a in enumerate(attacks):
        a.setdefault("id", f"a{i + 1}")
        a["seed"] = 1000 + 97 * i
        a["lint"] = lint(a["cause_prompt"])
    d.update(scene=out.get("scene"), domain=out.get("domain"), attacks=attacks,
             murphy_meta=out.get("_meta"), agents_stubbed=bool(out.get("_stub")))
    run.emit("attacks", {"scene": d["scene"], "domain": d["domain"], "attacks": attacks})

    # ---- wave 1: three futures
    hazard_arm_of = {}
    arms = []
    for a in attacks:
        name = f"hazard_{a['id']}"
        hazard_arm_of[a["id"]] = name
        arms.append(_new_arm(run, name, "hazard", a, a["cause_prompt"], a["seed"], 1))
    await _wave(run, 1, "attack", arms, critics, memo)
    wave_n = 1

    # trigger not seen -> one retry at seed+1 (budget permitting)
    retry = [a for a in attacks if (d["arms"][hazard_arm_of[a["id"]]].get("critic") or {}).get("trigger_seen") is False]
    if retry and d["clips_used"] + len(retry) <= budget - 3:
        wave_n += 1
        rarms = [_new_arm(run, hazard_arm_of[a["id"]], "hazard", a, a["cause_prompt"], a["seed"] + 1, wave_n) for a in retry]
        for a in retry:
            a["seed"] += 1
        await _wave(run, wave_n, "retry", rarms, critics, memo)

    head = _pick_headline(run, attacks, hazard_arm_of)
    if head is None:
        # nothing broke: one harder retry (escalate every attack)
        re_fn = _agent("murphy", "reattack")
        run.emit("line", {"text": "Hm. Sturdier than it looks."})
        new = await asyncio.gather(*(_call(re_fn, photo, a, {"changed_fact": a["fragile_fact"], "label": "no fix yet", "kind": None}, "escalate",
                                           memo=[ih, a["cause_prompt"], "noBreak"] if memo else None) for a in attacks),
                                   return_exceptions=True)
        wave_n += 1
        rarms = []
        for a, n in zip(attacks, new):
            if isinstance(n, Exception) or not n.get("cause_prompt"):
                continue
            a.update(cause_prompt=n["cause_prompt"], fragile_fact=n.get("fragile_fact", a["fragile_fact"]),
                     trigger=n.get("trigger", a.get("trigger")), watch=n.get("watch", a.get("watch")), escalated=True)
            a["lint"] = lint(a["cause_prompt"])
            rarms.append(_new_arm(run, hazard_arm_of[a["id"]], "hazard", a, a["cause_prompt"], a["seed"], wave_n))
        if rarms:
            run.emit("attacks", {"scene": d["scene"], "domain": d["domain"], "attacks": attacks, "harder": True})
            await _wave(run, wave_n, "harder", rarms, critics, memo)
        head = _pick_headline(run, attacks, hazard_arm_of)
        if head is None:
            d["concession"] = {"text": "Sturdier than it looks. I'll be back.", "murphy_wins": False,
                               "attempts": len([x for x in d["arms"].values() if not x.get("superseded")]), "through": 0,
                               "nothing_broke": True}
            run.emit("score", d["score"])
            run.emit("concession", d["concession"])
            return

    d["headline"] = head["id"]
    run.emit("headline", {"attack_id": head["id"], "arm": hazard_arm_of[head["id"]], "law": head.get("law")})

    # ---- fixer + trial(s)
    fixer = _agent("fixer", "fix")

    async def get_fix(a, failed, user_fix=None):
        rep = d["arms"][hazard_arm_of[a["id"]]].get("critic")
        return await _call(fixer, photo, a, rep, failed, user_fix,
                           memo=[ih, a["cause_prompt"], a["fragile_fact"], rep.get("what_happened") if rep else None,
                                 [f.get("changed_fact") for f in failed], user_fix] if memo else None)

    failed = []
    fx = await get_fix(head, failed)
    wave_n += 1
    t = await _trial(run, head, hazard_arm_of[head["id"]], fx, 1, "", critics, memo, wave_n)
    if all_hazards:  # benchmark: a trial for every broken hazard
        others = [a for a in attacks if a is not head and _verdict(run, hazard_arm_of[a["id"]]) == "broke"]

        async def other(a):
            f2 = await get_fix(a, [])
            return await _trial(run, a, hazard_arm_of[a["id"]], f2, len(d["trials"]) + 1, f"_{a['id']}",
                                critics, memo, wave_n)
        await asyncio.gather(*(other(a) for a in others), return_exceptions=True)
        run.d["fix"] = t
        run.d["tier"] = t["tier"]
    if t["tier"] == "broken" and d["clips_used"] + 3 <= budget:
        failed.append(fx["fix"])
        run.emit("line", {"text": "You'll want a better idea than that."})
        fx = await get_fix(head, failed)
        wave_n += 1
        t = await _trial(run, head, hazard_arm_of[head["id"]], fx, len(d["trials"]) + 1, "2", critics, memo, wave_n)
        d["tier"] = t["tier"]

    # ---- wave 3: last stand
    ls_arms = []
    if not d["quick"] and last_stand and t["tier"] != "broken" and d["clips_used"] < budget:
        re_fn = _agent("murphy", "reattack")
        seed = d["arms"][hazard_arm_of[head["id"]]]["seed"]
        fixed_attack = dict(head, cause_prompt=t["prompts"]["fix"], fragile_fact=t["fix"]["changed_fact"])
        jobs = {kind: _call(re_fn, photo, head, t["fix"], kind,
                            memo=[ih, head["cause_prompt"], t["fix"]["changed_fact"], kind] if memo else None)
                for kind in ("escalate", "flank")}
        res = await asyncio.gather(*jobs.values(), return_exceptions=True)
        wave_n += 1
        for kind, r in zip(jobs, res):
            if isinstance(r, Exception) or not isinstance(r, dict) or not r.get("cause_prompt"):
                run.emit("error", {"where": f"reattack:{kind}", "message": str(r)[:300]})
                continue
            r.setdefault("id", f"{head['id']}_{kind}")
            ls_arms.append(_new_arm(run, kind, kind, r, r["cause_prompt"], seed, wave_n))
            ls_arms[-1]["attack"] = r
        uf = d.get("user_fix")
        if uf:
            try:
                ufx = await get_fix(head, failed, uf)
                up, _ = swap_fact(head["cause_prompt"], head["fragile_fact"], ufx["fix"]["changed_fact"])
                ua = _new_arm(run, "userfix", "userfix", head, up, seed, wave_n)
                ua["user_fix"] = {"text": uf, **ufx["fix"]}
                ls_arms.append(ua)
            except Exception as e:
                run.emit("error", {"where": "userfix", "message": str(e)[:300]})
                uf = None
        if not uf:
            ls_arms.append(_new_arm(run, "seed3", "seed3", fixed_attack, t["prompts"]["fix"], seed + 1000, wave_n,
                                    critic_attack=head))
        ls_arms = ls_arms[:max(0, budget - d["clips_used"])]
        if ls_arms:
            await _wave(run, wave_n, "last_stand", ls_arms, critics, memo)

    # ---- score + concession
    run.rescore()
    roles = [t["arms"]["fix"], t["arms"]["reseed"]] + [a["arm"] for a in ls_arms]
    vs = [_verdict(run, n) for n in roles]
    attempts = len([v for v in vs if v in ("broke", "held", "unclear")])
    through = vs.count("broke")
    if through == 0 and t["tier"] != "broken":
        text = f"Fine. I couldn't break it. {attempts} attempts, 0 through. Don't get comfortable."
        mw = False
    else:
        text = f"Murphy wins this one. {through} of {attempts} got through."
        mw = True
    d["concession"] = {"text": text, "murphy_wins": mw, "attempts": attempts, "through": through,
                       "tier": t["tier"], "signed": "Murphy"}
    run.emit("score", d["score"])
    run.emit("concession", d["concession"])


async def start(run: Run, **kw):
    try:
        await execute(run, **kw)
        run.d["status"] = "done"
    except Exception as e:
        run.d["status"] = "error"
        run.d["error"] = f"{type(e).__name__}: {e}"
        run.emit("error", {"where": "run", "message": run.d["error"], "trace": traceback.format_exc()[-1500:]})
    run.d["elapsed_s"] = round(time.time() - run.t0, 1)
    run.emit("done", {"status": run.d["status"], "elapsed_s": run.d["elapsed_s"], "tier": run.d["tier"],
                      "score": run.d["score"]})
    return run.d


def new_id(prefix=""):
    return (prefix + "-" if prefix else "") + time.strftime("%H%M%S") + "-" + uuid.uuid4().hex[:4]


def create(photo, plan=None, priority="live", quick=False, user_fix=None, hero=None, run_id=None, opts=None) -> Run:
    return Run(run_id or new_id(priority), photo, plan, priority, quick, user_fix, hero, opts)


async def run_scene(photo, plan=None, priority="bench", playbook=None, critics=("A",), quick=False,
                    all_hazards=None, last_stand=None, user_fix=None, run_id=None, memo=True, hero=None) -> dict:
    """Full loop headless. Bench defaults: a trial for every broken hazard, no last stand."""
    if all_hazards is None:
        all_hazards = priority == "bench"
    if last_stand is None:
        last_stand = priority != "bench"
    run = create(photo, plan, priority, quick, user_fix, hero, run_id,
                 opts={"critics": list(critics), "all_hazards": all_hazards, "last_stand": last_stand,
                       "playbook": bool(playbook)})
    return await start(run, playbook=playbook, critics=tuple(critics), all_hazards=all_hazards,
                       last_stand=last_stand, memo=memo)


def load(rid) -> dict | None:
    if rid in Run.REG:
        return Run.REG[rid].d
    f = RUNS / rid / "run.json"
    return json.loads(f.read_text()) if f.exists() else None
