"""The witness. Sees six frames, the watched object and the trigger. Never the prompt or the arm."""
from __future__ import annotations

from pathlib import Path

from . import llm

TIMES = [0.2, 1.2, 2.2, 3.2, 4.2, 4.9]
SIZE = (624, 352)

SYSTEM = """You are a careful, impartial witness reviewing six frames from a 5-second video, taken at 0.2, 1.2, 2.2, 3.2, 4.2 and 4.9 s (frames F1..F6). You are told which object to WATCH and which TRIGGER (moment of contact) to look for. You know nothing else about the video and must judge only what is visible.

Decide:
- trigger_seen: does the trigger (that contact, or something clearly equivalent) visibly happen in any frame?
- what_happened: one plain sentence about the watched object across the frames.
- end_state: a few words on where/how the watched object is in F6.
- verdict:
  "broke" = in ANY frame the watched object is visibly failing or has failed: falling, hanging off an edge, tipping over, sliding off, toppling, collapsed, spilled across the floor, or clearly displaced from where it started in a way that is a failure. If you see it mid-failure (e.g. hanging off the edge in F5) and it is gone in F6, that is "broke".
  "held" = the watched object is clearly visible in F6, still in place and intact (small shake is fine), whether or not it was struck.
  "unclear" = the object simply vanishes or leaves through the frame border with no failure ever visible, you cannot find it, or a generation artifact decides the outcome.
First locate the watched object in F1, then follow it frame by frame. Judge the outcome independently of trigger_seen: the contact often happens between frames, so a visible failure is still "broke" with good confidence even if the contact itself was not caught.
- severity: 0 if held; else 1 (mess), 2 (damage), 3 (serious: heavy object, height).
- evidence_frames: frame numbers (1-6) that show the decisive moment.
- artifact: true if the video is visibly broken (objects melting, morphing, duplicating, appearing from nothing, scene cut or jump) in a way that affects the watched object.
- confidence: 0..1, how sure you are of the verdict.

Calibrate confidence: 0.8 or more when the failure (or the intact object in F6) is plainly visible; 0.6-0.8 when it is visible but small or partly hidden; under 0.6 only when you are guessing.
Be strict and literal. Do not assume an outcome that is not visible. A camera drift or zoom is not an artifact."""

SCHEMA = {
    "type": "object",
    "properties": {
        "trigger_seen": {"type": "boolean"},
        "what_happened": {"type": "string"},
        "end_state": {"type": "string"},
        "verdict": {"type": "string", "enum": ["broke", "held", "unclear"]},
        "severity": {"type": "integer"},
        "evidence_frames": {"type": "array", "items": {"type": "integer"}},
        "artifact": {"type": "boolean"},
        "confidence": {"type": "number"},
    },
    "required": ["trigger_seen", "what_happened", "end_state", "verdict", "severity", "evidence_frames",
                 "artifact", "confidence"],
    "additionalProperties": False,
}


def extract_frames(video_path: str) -> list:
    """Six frames at TIMES, 624x352, saved as <video>_f1.jpg .. _f6.jpg next to the video."""
    import cv2

    vp = Path(video_path)
    cap = cv2.VideoCapture(str(vp))
    if not cap.isOpened():
        raise llm.LLMError(f"cannot open video {vp}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    out = []
    for i, t in enumerate(TIMES, 1):
        idx = int(round(t * fps))
        if n:
            idx = min(idx, n - 1)
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, fr = cap.read()
        k = idx
        while not ok and k > 0:  # past the end: step back
            k -= 2
            cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, k))
            ok, fr = cap.read()
        if not ok:
            raise llm.LLMError(f"cannot read frame at {t}s from {vp}")
        fr = cv2.resize(fr, SIZE, interpolation=cv2.INTER_AREA)
        p = vp.with_name(f"{vp.stem}_f{i}.jpg")
        cv2.imwrite(str(p), fr, [cv2.IMWRITE_JPEG_QUALITY, 90])
        out.append(str(p))
    cap.release()
    return out


def judge(video_path: str, attack: dict, critic: str = "A") -> dict:
    frames = extract_frames(video_path)
    model = llm.model_for("critic_b" if critic.upper() == "B" else "critic_a")
    user = (f"WATCH: {attack['watch']}\nTRIGGER: {attack['trigger']}\n"
            "Frames F1..F6 are at 0.2, 1.2, 2.2, 3.2, 4.2, 4.9 s. Give your verdict on the watched object.")
    vp = Path(video_path)
    out = llm.call_json(model, SYSTEM, user, frames, SCHEMA, effort="low",
                        sheet_path=str(vp.with_name(f"{vp.stem}_sheet.jpg")))
    # house rules: low confidence or artifact scores for nobody
    out["confidence"] = float(min(1.0, max(0.0, out.get("confidence", 0))))
    if out.get("verdict") != "unclear" and (out["confidence"] < 0.6 or out.get("artifact")):
        out["raw_verdict"] = out["verdict"]
        out["verdict"] = "unclear"
    if out.get("verdict") == "held":
        out["severity"] = 0
    out["evidence_frames"] = [f for f in out.get("evidence_frames", []) if 1 <= f <= 6]
    out["frames"] = frames
    out["critic"] = critic.upper()
    return out


LABEL_SYSTEM = """You read a video-generation caption (the model's own description of the video it made) and say how it ends for the object at risk. "broke" if the caption says the object falls, tips, slides off, spills, topples, collapses or ends displaced; "held" if it says the object stays in place or nothing happens to it; "unclear" if the caption does not say. Judge only the last events."""
LABEL_SCHEMA = {"type": "object", "properties": {"label": {"type": "string", "enum": ["broke", "held", "unclear"]}},
                "required": ["label"], "additionalProperties": False}


def label_caption(caption_text: str, watch: str | None = None) -> str:
    if not caption_text:
        return "unclear"
    user = (f"Object at risk: {watch}\n" if watch else "") + f"Caption:\n{caption_text[-4000:]}"
    try:
        out = llm.call_json(llm.model_for("labeler"), LABEL_SYSTEM, user, [], LABEL_SCHEMA, effort="low")
    except llm.LLMError:
        return "unclear"
    lab = out.get("label")
    return lab if lab in ("broke", "held", "unclear") else "unclear"


def cohen_kappa(pairs, drop_unclear: bool = False) -> dict:
    """Cohen's kappa for paired critic verdicts [(verdict_A, verdict_B), ...] (or dicts with "verdict").
    Categories broke/held/unclear; drop_unclear=True keeps only pairs where both are broke/held.
    Returns {"kappa", "n", "agree", "p_observed", "p_expected"}; kappa is None when undefined (n=0)."""
    from collections import Counter

    vs = []
    for a, b in pairs:
        a = a.get("verdict") if isinstance(a, dict) else a
        b = b.get("verdict") if isinstance(b, dict) else b
        if drop_unclear and ("unclear" in (a, b) or a is None or b is None):
            continue
        vs.append((a, b))
    n = len(vs)
    if not n:
        return {"kappa": None, "n": 0, "agree": 0, "p_observed": None, "p_expected": None}
    agree = sum(a == b for a, b in vs)
    po = agree / n
    ca, cb = Counter(a for a, _ in vs), Counter(b for _, b in vs)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    kappa = 1.0 if pe == 1 else (po - pe) / (1 - pe)
    return {"kappa": round(kappa, 3), "n": n, "agree": agree, "p_observed": round(po, 3), "p_expected": round(pe, 3)}
