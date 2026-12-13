"""The fixer: one fact swap (position / attachment / barrier) plus a placebo swap.
QA L7 (Dec 13): prefer strong, visually unmistakable controls (solid barrier/cage > relocation > heavy attachment);
PAN 2 ignored thin ropes/clamps (construction hero: lashed ladder failed 2/3; lab: clamped rod not rendered)."""
from __future__ import annotations

import json
import re

from . import lint, llm

VERSION = 2  # bump to invalidate the orchestrator's agent memo (runs/_agentcache)

KINDS = ("position", "attachment", "barrier")
CONTROL_CLASSES = ("elimination", "substitution", "engineering", "administrative")

SYSTEM = """You are a safety engineer in a counterfactual failure-analysis engine. A video world model (FastPAN2) was given a photo and a cause prompt, and the clip showed the object fail. You propose the smallest real-world FIX, written as a replacement for the attack's fragile_fact, plus a PLACEBO control.

The server builds the fix prompt by replacing the exact fragile_fact substring in the cause prompt with your fix changed_fact, and the placebo prompt the same way with your placebo changed_fact. The actor and trigger stay byte-identical. So each changed_fact must be a self-contained noun phrase naming the SAME object, that reads grammatically in place of the fragile_fact.

FIX rules:
- kind is exactly one of: position (move the object somewhere the trigger cannot send it over an edge: "a board lying flat in the middle of the plank, far from the edge"), attachment (fix it in place: "a board tied to the scaffold with thick rope", "boxes shrink-wrapped and strapped to the pallet with steel straps"), barrier (a visible physical guard: "a board lying behind a tall steel toe-board fixed along the plank edge").
- STRENGTH FIRST. The world model starts every clip from the photo, renders large solid guards and enclosures reliably, and IGNORES subtle changes (a rope, a strap, a clamp, a tie). Measured on hero runs: a "tall bolted steel cage" fix held 3/3; "lashed with rope" failed 2/3; "rod clamped in a stand" was not rendered at all. Prefer, in this order:
  1. barrier: a large, solid, unmistakable guard that encloses or blocks the object: "the ladder standing inside a tall bolted steel cage fixed to the wall", "the stack enclosed inside a tall steel mesh cage", "boxes behind a tall yellow steel crash barrier".
  2. position / elimination: the object is low and far from the trigger: "the ladder lying flat on the ground at the foot of the wall", "the boxes stacked one layer high on the floor". (Weaker: the clip starts from the photo, so a relocation must be rendered by the model.)
  3. attachment: only if 1 and 2 are impossible, and then massive and visible ("wrapped in thick black shrink-wrap with four bright orange ratchet straps").
- Visible and physical: a position, an attachment or a barrier that a camera can see. Never an object attribute (lids, weight, material, colour), never a procedure, sign or behaviour.
- If earlier fixes FAILED, the new fix must use a DIFFERENT kind from every failed kind, and be stronger.
- label: an imperative under 7 words a site lead would say ("Tie the board to the scaffold").
- control_class: where the fix sits in the hierarchy of controls: "elimination" (the hazard is removed: the object is no longer at the edge or no longer there), "substitution" (a safer object/arrangement replaces it), "engineering" (a physical control isolates or restrains it: ties, straps, guards, toe-boards, netting), "administrative" (a rule or procedure; avoid, it cannot be rendered). Most attachment and barrier fixes are engineering; most position fixes are elimination.

PLACEBO rules:
- Purely cosmetic: colour or a sticker/label only. Keep the fragile fact exactly as it is: copy every word of the fragile_fact and add ONE visible, physically irrelevant attribute (a colour, a printed label, a brand sticker). E.g. fragile "a loose board lying on the edge of the plank" -> placebo "a loose red-painted board lying on the edge of the plank".
- Must not change position, attachment, mass, size or the trigger.
- label: "Paint the board red" style, under 7 words.

Both changed_facts: present tense, a state, no outcome words (fall, spill, tip, topple, collapse, break, shatter, crash, drop, land, tumble, safely, stays, remains, nothing happens), under 20 words."""

NORMALISE_NOTE = """

USER FIX MODE: a person typed their own fix idea. Do not invent your own: normalise THEIR idea into the fix shape (pick the closest kind of position / attachment / barrier; keep their idea's substance, make changed_fact a noun phrase for the same object that drops in for the fragile_fact). The different-kind rule does not apply. Still write a placebo."""

_PART = lambda extra: {"type": "object", "properties": extra, "required": list(extra), "additionalProperties": False}
SCHEMA = {
    "type": "object",
    "properties": {
        "fix": _PART({"kind": {"type": "string", "enum": list(KINDS)},
                      "control_class": {"type": "string", "enum": list(CONTROL_CLASSES)}, "label": {"type": "string"},
                      "changed_fact": {"type": "string"}}),
        "placebo": _PART({"label": {"type": "string"}, "changed_fact": {"type": "string"}}),
    },
    "required": ["fix", "placebo"],
    "additionalProperties": False,
}

_STOP = {"a", "an", "the", "of", "on", "in", "at", "to", "with", "and"}


def swap(cause_prompt: str, fragile_fact: str, changed_fact: str) -> str:
    return cause_prompt.replace(fragile_fact, changed_fact, 1)


def _words(s):
    return [w for w in re.findall(r"[a-z0-9']+", s.lower()) if w not in _STOP]


def _failed_kinds(failed_fixes):
    ks = []
    for f in failed_fixes or []:
        f = f.get("fix", f) if isinstance(f, dict) else {}
        if f.get("kind"):
            ks.append(f["kind"])
    return ks


def _validate(out, attack, failed_kinds, user_mode):
    errs = []
    fx, pl = out["fix"], out["placebo"]
    if fx.get("kind") not in KINDS:
        errs.append(f"fix.kind must be one of {KINDS}")
    if not user_mode and fx.get("kind") in failed_kinds:
        errs.append(f"fix.kind '{fx.get('kind')}' already failed; use one of "
                    f"{[k for k in KINDS if k not in failed_kinds] or list(KINDS)}")
    for name, part in (("fix", fx), ("placebo", pl)):
        cf = part.get("changed_fact", "").strip().rstrip(".")
        part["changed_fact"] = cf
        ok, bad = lint.cause_only(swap(attack["cause_prompt"], attack["fragile_fact"], cf))
        if not ok:
            errs.append(f"{name}.changed_fact makes the prompt contain outcome words {bad}")
        if cf == attack["fragile_fact"]:
            errs.append(f"{name}.changed_fact is identical to the fragile_fact")
    missing = [w for w in _words(attack["fragile_fact"]) if w not in _words(pl.get("changed_fact", ""))]
    if missing:
        errs.append(f"placebo.changed_fact must keep every word of the fragile_fact; missing {missing}")
    return errs


def _fallback_placebo(attack):
    ff = attack["fragile_fact"]
    return {"label": "Paint it bright red", "changed_fact": f"{ff}, painted bright red", "fallback": True}


def fix(photo_path: str, attack: dict, critic_report: dict | None, failed_fixes: list | None = None,
        user_fix: str | None = None) -> dict:
    failed_kinds = _failed_kinds(failed_fixes)
    user_mode = bool(user_fix and user_fix.strip())
    system = SYSTEM + (NORMALISE_NOTE if user_mode else "")
    cr = {k: critic_report.get(k) for k in ("what_happened", "end_state", "verdict", "evidence_frames")} \
        if critic_report else None
    user = (f"Photo: image 1.\n"
            f"cause_prompt: {attack['cause_prompt']}\n"
            f"fragile_fact (the exact substring to replace): \"{attack['fragile_fact']}\"\n"
            f"trigger: {attack.get('trigger')}\nwatched object: {attack.get('watch')}\n"
            f"What the critic saw: {json.dumps(cr)}\n")
    if failed_fixes:
        user += f"Fixes that already FAILED (object still broke): {json.dumps(failed_fixes)}\n"
        user += f"Allowed kinds now: {[k for k in KINDS if k not in failed_kinds] or list(KINDS)}\n"
    if user_mode:
        user += f"The person's fix idea: \"{user_fix.strip()}\"\n"
    model = llm.model_for("fixer")
    out = llm.call_json(model, system, user, [photo_path], SCHEMA, effort="low")
    meta = out.pop("_meta")
    errs = _validate(out, attack, failed_kinds, user_mode)
    if errs:
        try:
            out2 = llm.call_json(model, system, user + "\nYour previous answer had problems, fix them:\n- " +
                                 "\n- ".join(errs) + "\nPrevious answer: " + json.dumps(out),
                                 [photo_path], SCHEMA, effort="low")
            meta["latency_s"] = round(meta["latency_s"] + out2.pop("_meta")["latency_s"], 2)
            errs2 = _validate(out2, attack, failed_kinds, user_mode)
            if len(errs2) <= len(errs):
                out, errs = out2, errs2
        except llm.LLMError:
            pass
    if any(e.startswith("placebo") for e in errs):
        out["placebo"] = _fallback_placebo(attack)
    out["user_fix"] = user_mode
    out["errors"] = [e for e in errs if not e.startswith("placebo")]
    out["diff"] = {"from": attack["fragile_fact"], "to": out["fix"]["changed_fact"]}
    out["fix_prompt"] = swap(attack["cause_prompt"], attack["fragile_fact"], out["fix"]["changed_fact"])
    out["placebo_prompt"] = swap(attack["cause_prompt"], attack["fragile_fact"], out["placebo"]["changed_fact"])
    out["_meta"] = meta
    return out
