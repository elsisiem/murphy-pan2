"""Job Hazard Analysis narrative (OSHA 3071 style) from a finished run. write_jha(run) -> dict."""
from __future__ import annotations

import json

from . import llm

SYSTEM = """You write the narrative fields of a Job Hazard Analysis (OSHA 3071 format) from the results of a counterfactual failure-analysis run. The run used a video world model (FastPAN2) that continued one real photo for 5 s under controlled cause prompts, over several seeds; blind vision critics labelled each clip broke / held / unclear. Arms: baseline hazard, fix (one clause changed), placebo (an irrelevant attribute changed), reseed, dose sweep, adversarial re-attacks.

Rules:
- Formal, plain engineering language. No jokes, no personality, no marketing.
- Use ONLY numbers present in the input (counts, probabilities, intervals, effects, tiers). Never invent or round them differently. If a number is missing, say "not measured".
- Rank hazards by estimated P(failure) x severity (highest first). Rank controls by the hierarchy of controls (elimination > substitution > engineering > administrative), then by measured effect.
- Every hazard and control row names its evidence (arm names / clip ids from the input).
- residual_risk: what remains after the best verified control, including adversarial causes that defeated it and the dose level where it failed, if measured.
- limits: state plainly that results are simulated by a world model and labelled by AI critics, are not a site inspection or certification, depend on one photo and a few seeds, and anything else the data shows (critic disagreement, caption/video disagreement, artifacts, unclear clips)."""

_S = {"type": "string"}
_ROW = lambda props: {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}
SCHEMA = _ROW({
    "title": _S,
    "job_task": _S,
    "work_area": _S,
    "task_steps": {"type": "array", "items": _ROW({"step": _S, "hazard_ids": {"type": "array", "items": _S}})},
    "hazards": {"type": "array", "items": _ROW({
        "attack_id": _S, "hazard": _S, "initiating_event": _S, "failure_mode": _S, "p_failure": _S,
        "severity": _S, "risk_rank": {"type": "integer"}, "evidence": _S})},
    "controls": {"type": "array", "items": _ROW({
        "attack_id": _S, "control": _S, "control_class": _S, "kind": _S, "measured_effect": _S,
        "verdict": _S, "evidence": _S})},
    "residual_risk": _S,
    "limits": {"type": "array", "items": _S},
    "summary": _S,
})

_DROP = {"events", "photo_orig", "concession", "score", "murphy_meta", "waves"}
_ARM_KEEP = ("arm", "role", "attack_id", "prompt", "seed", "seeds", "verdict", "verdicts", "critic", "critics",
             "pan2_predicted", "caption_label", "status", "level", "kind", "p_failure", "ci")


def _slim(run: dict) -> dict:
    r = {k: v for k, v in run.items() if k not in _DROP}
    arms = run.get("arms")
    if isinstance(arms, dict):
        slim = {}
        for name, a in arms.items():
            if not isinstance(a, dict):
                continue
            b = {k: a[k] for k in _ARM_KEEP if k in a}
            for ck in ("critic", "critics"):
                if isinstance(b.get(ck), dict):  # drop frame paths, keep the judgement
                    b[ck] = {k: v for k, v in b[ck].items() if k not in ("frames", "_meta")}
            slim[name] = b
        r["arms"] = slim
    return r


def write_jha(run: dict) -> dict:
    payload = json.dumps(_slim(run), ensure_ascii=False, default=str)
    if len(payload) > 60000:
        payload = payload[:60000] + " ...(truncated)"
    user = "Run results (JSON):\n" + payload + "\n\nWrite the JHA narrative fields."
    out = llm.call_json(llm.model_for("jha"), SYSTEM, user, [], SCHEMA, effort="low")
    out["hazards"] = sorted(out.get("hazards", []), key=lambda h: h.get("risk_rank", 99))
    return out
