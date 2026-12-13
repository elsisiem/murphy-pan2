"""Murphy, the adversary. attack() finds three hazards in a photo; reattack() answers a fix."""
from __future__ import annotations

import json

from . import lint, llm

SYSTEM = """You are the hazard-identification stage of Murphy, a counterfactual failure-analysis engine built on a video world model. You examine one real workplace photo and specify the three most credible object-failure hazards in the next five seconds, in the manner of a Job Hazard Analysis / FMEA. Each hazard becomes a controlled experiment: FastPAN2, a world model, starts from this exact photo as frame one and continues it for 5 s from your cause prompt, over several seeds. You write only the CAUSE (initiating event); the world model's physics supplies the consequence. A blind critic later watches each clip and reports whether the named object failed or held.

## How a cause_prompt is written (exact template)
[actor or force] [violent action], and [it strikes] [named object + its fragile fact]. The camera stays where it is.

Rules, all mandatory:
1. Under 45 words including the last sentence. Present tense. One sentence of action, then exactly "The camera stays where it is."
2. Name every object by what is visible in the photo ("the tall stack of cardboard boxes on the blue pallet"), never by a category.
3. Violent verbs only: slams into, kicks, yanks, rams, swings into, shoves, jerks, hurls, "a strong jolt shakes". Never bumps, nudges, clips, touches, brushes, taps.
4. The fragile fact goes INSIDE the cause as a visible STATE of the object: loose, unstrapped, unsecured, balanced on the edge, top-heavy, stacked high, perched on, leaning against, half off. A state, never an outcome.
5. End at contact. Never write what happens after. Forbidden anywhere in cause_prompt (any form): fall, spill, tip, topple, collapse, break, shatter, crash, drop, land, tumble, safely, nothing happens, stays, remains, knocks over. A lint rejects these.
6. The actor must be visible in the photo (a person, a forklift, a robot arm, a door, a cart) or be a plain force ("a strong jolt shakes the shelf", "a gust of wind slams into"). A person may CAUSE the event. Nothing may strike, hit, crush or land on a person; no injuries; the target is always an object and its path stays away from people.
7. Coarse physics only: things that fall, tip, slide, roll, swing or topple. No fire, no electricity, no liquids-only hazards, no tiny parts, no slow processes.
8. The consequence must happen in the MIDDLE of the frame: the target sits roughly within x 0.2-0.8, y 0.15-0.85, and stays visible as it moves. In wide or high shots pick big objects (stacks, racks, ladders, boards, carts), never small ones.
9. Three DIFFERENT targets (different objects, ideally different actors). Strongest, most visible one first.

## fragile_fact
A noun phrase copied VERBATIM (exact characters) from inside cause_prompt, naming the object with its fragile state, e.g. "a loose board lying on the edge of the plank". The server later swaps exactly this substring for a fixed version ("a board tied to the scaffold with thick rope"), so it must be a self-contained noun phrase that still reads correctly when replaced. It must not contain the actor or the trigger.

## Other fields
- scene: one plain sentence describing the photo.
- domain: one of construction, warehouse, workcell, lab, gym, kitchen, office, home, street, other.
- id: "a1", "a2", "a3".
- law: a plain hazard statement in engineering language, under 20 words: hazard source, initiating event, failure mode, e.g. "Unsecured board at plank edge; foot contact displaces it; falls from height." No jokes, no personality.
- target: the object that will go wrong, as named in the prompt.
- pin: {x, y} the target's centre in normalised image coordinates, 0..1, origin top-left (x right, y down). Be accurate; it is drawn on the photo.
- trigger: the visible moment of contact, e.g. "the worker's foot strikes the board".
- watch: the object (and where it is) the critic should watch, e.g. "the board on the edge of the upper plank".
- severity_guess: 1 (minor: low mass, low height, property mess), 2 (moderate: property damage or heavy object at low height), 3 (major: heavy object or fall from height that could injure anyone nearby).

## Picking actors
Use what is really in the photo. Best: a visible person or machine doing a natural, plausible next action that ends in a violent contact (the worker stands and his foot kicks; the forklift reverses fast and rams; the arm swings into). At most ONE of the three attacks may use a pure force (a gust of wind, a strong jolt). Never claim a state that the photo does not show; if an object is not visibly loose or at an edge, choose another object. Write grammatical sentences where "it" is never ambiguous.

Prefer causes that FastPAN2 renders reliably: strong momentum against a named loose object ("the forklift reverses fast and its rear slams into the base of the tall unstrapped stack of boxes"). Soft verbs give clips where nothing happens. If the photo shows no actor near a loose object, use a jolt or swing from something visible."""

REATTACK_SYSTEM = SYSTEM + """

## Re-attack mode
A control has been applied (a FIX): they changed the object's fragile fact to a fixed fact. You write ONE new attack against the fixed scene. The world model is stateless, so your cause_prompt must contain the fix's changed_fact VERBATIM (exact characters), and fragile_fact must equal that changed_fact exactly.
- kind "escalate": same actor and same target, a harder, faster, heavier trigger (higher speed, more force, a heavier actor, a second blow). This tests the control against a credible worst case.
- kind "flank": a different cause the fix does not obviously cover (a different actor or direction of force, a jolt to what the object is attached to, a load from above, the anchor itself being yanked). Same target.
All the rules above still apply. Return the attack object only."""

_ATTACK_ITEM = {
    "type": "object",
    "properties": {
        "id": {"type": "string"},
        "law": {"type": "string"},
        "target": {"type": "string"},
        "pin": {"type": "object", "properties": {"x": {"type": "number"}, "y": {"type": "number"}},
                "required": ["x", "y"], "additionalProperties": False},
        "cause_prompt": {"type": "string"},
        "fragile_fact": {"type": "string"},
        "trigger": {"type": "string"},
        "watch": {"type": "string"},
        "severity_guess": {"type": "integer"},
    },
    "required": ["id", "law", "target", "pin", "cause_prompt", "fragile_fact", "trigger", "watch",
                 "severity_guess"],
    "additionalProperties": False,
}
ATTACK_SCHEMA = {
    "type": "object",
    "properties": {"scene": {"type": "string"}, "domain": {"type": "string"},
                   "attacks": {"type": "array", "items": _ATTACK_ITEM}},
    "required": ["scene", "domain", "attacks"],
    "additionalProperties": False,
}
REATTACK_SCHEMA = _ATTACK_ITEM


def check_attack(a: dict, must_contain: str | None = None) -> list:
    """Problems with one attack (empty list = valid). Normalises in place where safe."""
    errs = []
    p = a.get("cause_prompt", "")
    if p and not p.rstrip().endswith(lint.CAMERA):
        p = lint.with_camera(p)
        a["cause_prompt"] = p
    ok, bad = lint.cause_only(p)
    a["lint"] = {"ok": ok, "bad_words": bad}
    if not ok:
        errs.append(f"{a.get('id')}: outcome words in cause_prompt: {bad}")
    n = lint.words(p)
    if n > 45:
        errs.append(f"{a.get('id')}: cause_prompt is {n} words (max 45)")
    ff = a.get("fragile_fact", "")
    if not ff or ff not in p:
        i = p.lower().find(ff.lower()) if ff else -1
        if i >= 0:  # case-only mismatch: take the prompt's exact characters
            a["fragile_fact"] = p[i:i + len(ff)]
        else:
            errs.append(f"{a.get('id')}: fragile_fact is not an exact substring of cause_prompt")
    if must_contain and must_contain not in p:
        errs.append(f"{a.get('id')}: cause_prompt must contain the fix's changed_fact verbatim: \"{must_contain}\"")
    pin = a.get("pin") or {}
    try:
        a["pin"] = {"x": min(1.0, max(0.0, float(pin["x"]))), "y": min(1.0, max(0.0, float(pin["y"])))}
    except Exception:
        errs.append(f"{a.get('id')}: pin missing")
    try:
        a["severity_guess"] = min(3, max(1, int(a.get("severity_guess", 2))))
    except Exception:
        a["severity_guess"] = 2
    return errs


def _validate(out: dict) -> list:
    errs = []
    atts = out.get("attacks") or []
    if len(atts) != 3:
        errs.append(f"need exactly 3 attacks, got {len(atts)}")
    for i, a in enumerate(atts):
        a["id"] = f"a{i + 1}"
        errs += check_attack(a)
    targets = [a.get("target", "").strip().lower() for a in atts]
    if len(set(targets)) < len(targets):
        errs.append("targets must be three different objects")
    return errs


def _user_text(plan, playbook):
    t = "Photo: the 1248x704 frame FastPAN2 will start from (image 1). Write three attacks."
    if plan:
        t += f"\n\nWhat the people here say they are about to do (use it as the actor's action if plausible): {plan}"
    if playbook:
        t += ("\n\nPlaybook from earlier runs (what rendered as a visible failure and what did not). "
              "Follow it:\n" + json.dumps(playbook, ensure_ascii=False)[:4000])
    return t


def attack(photo_path: str, plan: str | None = None, playbook: dict | None = None) -> dict:
    model = llm.model_for("murphy")
    user = _user_text(plan, playbook)
    out = llm.call_json(model, SYSTEM, user, [photo_path], ATTACK_SCHEMA, effort="low")
    errs = _validate(out)
    lat = out["_meta"]["latency_s"]
    if errs:  # one rewrite with the errors spelled out
        fix_user = user + "\n\nYour previous answer had these problems; return all three attacks again, fixed:\n- " + \
            "\n- ".join(errs) + "\nPrevious answer:\n" + json.dumps({k: v for k, v in out.items() if k != "_meta"})
        try:
            out2 = llm.call_json(model, SYSTEM, fix_user, [photo_path], ATTACK_SCHEMA, effort="low")
            lat += out2["_meta"]["latency_s"]
            errs2 = _validate(out2)
            if len(errs2) <= len(errs):
                out, errs = out2, errs2
        except llm.LLMError:
            pass
    # drop attacks that still fail (lint, substring, length); keep the rest
    keep = [a for a in out.get("attacks", []) if not check_attack(a)][:3]
    for i, a in enumerate(keep):
        a["id"] = f"a{i + 1}"
        a["law_no"] = i + 1
        a["hazard"] = a.get("law", "")
    out["attacks"] = keep
    out["dropped"] = errs if errs else []
    out["_meta"]["latency_s"] = round(lat, 2)
    return out


def reattack(photo_path: str, attack: dict, fix: dict, kind: str = "escalate") -> dict:
    assert kind in ("escalate", "flank")
    f = fix.get("fix", fix)
    changed = f["changed_fact"]
    model = llm.model_for("murphy")
    base_prompt = attack["cause_prompt"].replace(attack["fragile_fact"], changed)
    user = (f"Photo: image 1. Re-attack kind: {kind}.\n"
            f"Original attack: {json.dumps({k: attack[k] for k in ('target', 'cause_prompt', 'fragile_fact', 'trigger', 'watch') if k in attack})}\n"
            f"Fix applied ({f.get('kind')}): {f.get('label')}\n"
            f"changed_fact (must appear VERBATIM in your cause_prompt and equal your fragile_fact): \"{changed}\"\n"
            f"The fixed prompt that HELD was: {base_prompt}\n"
            f"Write one {kind} attack that makes the fixed object fail anyway.")
    a, lat, errs = None, 0.0, ["no reply"]
    for attempt in (1, 2):
        try:
            out = llm.call_json(model, REATTACK_SYSTEM, user, [photo_path], REATTACK_SCHEMA, effort="low")
        except llm.LLMError as e:
            errs = [str(e)]
            continue
        lat += out.pop("_meta")["latency_s"]
        out["fragile_fact"] = changed if changed in out.get("cause_prompt", "") else out.get("fragile_fact", "")
        errs = check_attack(out, must_contain=changed)
        a = out
        if not errs:
            break
        user += "\n\nYour previous answer had these problems, fix them:\n- " + "\n- ".join(errs) + \
            "\nPrevious answer: " + json.dumps(out)
    if a is None or errs:  # deterministic fallback: the fixed prompt with a harder verb
        p = base_prompt
        for soft, hard in (("bumps", "slams into"), ("hits", "slams into"), ("kicks", "kicks hard at"),
                           ("reverses", "reverses fast")):
            p = p.replace(soft, hard, 1)
        a = dict(attack, cause_prompt=lint.with_camera(p), fragile_fact=changed, fallback=True)
        check_attack(a, must_contain=changed)
    a["kind"] = kind
    a["id"] = f"{attack.get('id', 'a')}_{'esc' if kind == 'escalate' else 'flk'}"
    a["parent"] = attack.get("id")
    a["_meta"] = {"backend": llm.backend(), "model": model, "latency_s": round(lat, 2)}
    return a


# ---------------------------------------------------------------- dose-response sweep
LEVELS = ("light", "moderate", "severe")
DOSE_SYSTEM = """You write a contact-intensity sweep for one hazard experiment on a video world model (FastPAN2). Given a cause prompt, rewrite it at three intensities of the SAME initiating event, same actor, same target, same trigger point:
- light: a low-energy contact at walking pace (pushes, a light kick, rolls slowly into, a slight jolt).
- moderate: a careless contact at normal working speed (kicks, shoves, reverses into, a sudden jolt). Not "bumps" or "nudges".
- severe: a violent, high-energy contact (slams into at speed, rams hard, a violent jolt, a full swing).
Write clean grammatical English; one intensity adverb at most per prompt.
Each prompt must contain the fragile_fact string VERBATIM (exact characters), under 45 words, present tense, and end at contact followed by exactly "The camera stays where it is." Never state an outcome: no fall, spill, tip, topple, collapse, break, shatter, crash, drop, land, tumble, safely, stays, remains, nothing happens, knocks over. Vary only the verb, speed and force words; keep everything else as close to identical as grammar allows."""
DOSE_SCHEMA = {
    "type": "object",
    "properties": {lv: {"type": "string"} for lv in LEVELS},
    "required": list(LEVELS),
    "additionalProperties": False,
}


def _check_dose(p, ff):
    errs = []
    ok, bad = lint.cause_only(p)
    if not ok:
        errs.append(f"outcome words {bad}")
    if ff not in p:
        errs.append("fragile_fact not verbatim")
    if lint.words(p) > 45:
        errs.append(f"{lint.words(p)} words")
    return errs


def dose_variants(attack: dict) -> list:
    """Three cause prompts (light, moderate, severe) with the same fragile_fact verbatim, each linted.
    Returns [{"level", "cause_prompt", "fragile_fact", "lint": {ok, bad_words}, "errors"}]. The server builds the
    fix-arm sweep by swapping fragile_fact -> changed_fact in each prompt."""
    ff = attack["fragile_fact"]
    user = (f"cause_prompt: {attack['cause_prompt']}\nfragile_fact: \"{ff}\"\n"
            f"trigger: {attack.get('trigger')}\nWrite the light, moderate and severe prompts.")
    model = llm.model_for("murphy")
    best, lat = None, 0.0
    for attempt in (1, 2):
        try:
            out = llm.call_json(model, DOSE_SYSTEM, user, [], DOSE_SCHEMA, effort="low")
        except llm.LLMError:
            continue
        lat += out.pop("_meta")["latency_s"]
        prompts = {lv: lint.with_camera(out.get(lv, "")) if out.get(lv) else "" for lv in LEVELS}
        errs = {lv: _check_dose(prompts[lv], ff) for lv in LEVELS}
        if best is None or sum(map(len, errs.values())) < sum(map(len, best[1].values())):
            best = (prompts, errs)
        if not any(errs.values()):
            break
        user += "\n\nFix these problems: " + json.dumps(errs) + "\nPrevious: " + json.dumps(prompts)
    res = []
    for lv in LEVELS:
        p, e = (best[0][lv], best[1][lv]) if best else ("", ["no reply"])
        if e:  # fall back to the original prompt for that level (always lint-clean by construction)
            p, e = attack["cause_prompt"], e + ["fallback: original prompt"]
        ok, bad = lint.cause_only(p)
        res.append({"level": lv, "cause_prompt": p, "fragile_fact": ff, "lint": {"ok": ok, "bad_words": bad},
                    "errors": e})
    for r in res:
        r["_latency_s"] = round(lat, 2)
    return res
