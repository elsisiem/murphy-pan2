"""The witness. Sees eight frames plus a zoom panel, the watched object and the trigger. Never the prompt or the arm."""
from __future__ import annotations

from pathlib import Path

from . import llm

VERSION = 2  # bump to invalidate the orchestrator's agent memo (runs/_agentcache)

TIMES = [0.2, 0.9, 1.6, 2.3, 3.0, 3.7, 4.4, 4.9]
SIZE = (768, 432)
# QA L7 (Dec 13): 8 frames (was 6; late failures at 4.0-4.9 s were missed), larger frames, plus a ZOOM panel:
# before/after crops around the pin (if the attack carries one) and around the largest camera-compensated change.

SYSTEM = """You are a careful, impartial witness reviewing eight frames from a 5-second video, taken at 0.2, 0.9, 1.6, 2.3, 3.0, 3.7, 4.4 and 4.9 s (frames F1..F8), plus a final ZOOM image: magnified crops (rows) of one region at F1, F4, F6 and F8. A zoom row labelled PIN is centred on where the watched object was in the photo; a row labelled CHANGE is the region with the most motion after compensating camera drift (it may show a person or a vehicle moving rather than the watched object). You are told which object to WATCH and which TRIGGER (moment of contact) to look for. You know nothing else about the video and must judge only what is visible.

Decide:
- trigger_seen: does the trigger (that contact, or something clearly equivalent) visibly happen in any frame?
- what_happened: one plain sentence about the watched object across the frames.
- end_state: a few words on where/how the watched object is in F8.
- verdict:
  "broke" = in ANY frame the watched object is visibly failing or has failed: falling, hanging off an edge, tipping over, sliding off, toppling, collapsed, spilled across the floor, or clearly displaced from where it started in a way that is a failure. If you see it mid-failure (e.g. hanging off the edge in F6) and it is gone in F8, that is "broke". Check the ZOOM image: in wide scenes the failure can be small and late (F7-F8).
  "held" = the watched object is clearly visible in F8, still in place and intact (small shake is fine), whether or not it was struck. Being picked up, carried, lifted on forks or moved by a person's hand or a machine and set down intact is "held", not a failure: only falling, tipping, collapsing or sliding out of its support counts. A DIFFERENT object (a neighbouring stack, another item) failing does not count as the watched object failing.
  "unclear" = the object simply vanishes or leaves through the frame border with no failure ever visible, you cannot find it, or a generation artifact decides the outcome.
First locate the watched object in F1, then follow it frame by frame. Judge the outcome independently of trigger_seen: the contact often happens between frames, so a visible failure is still "broke" with good confidence even if the contact itself was not caught.
- severity: 0 if held; else 1 (mess), 2 (damage), 3 (serious: heavy object, height).
- evidence_frames: frame numbers (1-8) that show the decisive moment.
- artifact: true if the video is visibly broken (objects melting, morphing, duplicating, appearing from nothing, scene cut or jump) in a way that affects the watched object.
- confidence: 0..1, how sure you are of the verdict.

Calibrate confidence: 0.8 or more when the failure (or the intact object in F8) is plainly visible; 0.6-0.8 when it is visible but small or partly hidden; under 0.6 only when you are guessing.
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


def _read(cap, t, fps, n):
    idx = int(round(t * fps))
    if n:
        idx = min(idx, n - 1)
    k = idx
    cap.set(1, idx)
    ok, fr = cap.read()
    while not ok and k > 0:  # past the end: step back
        k -= 2
        cap.set(1, max(0, k))
        ok, fr = cap.read()
    return fr if ok else None


def _change_box(frames):
    """Box (x0,y0,x1,y1, normalised) of the largest change vs F1 after compensating camera drift (ECC affine)."""
    import cv2
    import numpy as np

    W = 320
    g = [cv2.GaussianBlur(cv2.cvtColor(cv2.resize(f, (W, int(W * f.shape[0] / f.shape[1]))), cv2.COLOR_BGR2GRAY),
                          (5, 5), 0) for f in frames]
    ref = g[0].astype(np.float32)
    acc = np.zeros_like(ref)
    for im in g[1:]:
        m = np.eye(2, 3, dtype=np.float32)
        try:
            _, m = cv2.findTransformECC(ref, im.astype(np.float32), m, cv2.MOTION_AFFINE,
                                        (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 40, 1e-4), None, 5)
            w = cv2.warpAffine(im, m, (ref.shape[1], ref.shape[0]), flags=cv2.INTER_LINEAR + cv2.WARP_INVERSE_MAP,
                               borderMode=cv2.BORDER_REPLICATE)
        except cv2.error:
            w = im
        acc = np.maximum(acc, cv2.absdiff(w, g[0]).astype(np.float32))
    h, wd = acc.shape
    acc[: h // 30], acc[-h // 30:], acc[:, : wd // 30], acc[:, -wd // 30:] = 0, 0, 0, 0  # warp borders
    mask = (acc > max(30.0, float(acc.mean() + 3 * acc.std()))).astype(np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(mask)
    if n <= 1:
        return None
    best = 1 + int(np.argmax([acc[lab == i].sum() for i in range(1, n)]))
    x, y, bw, bh = stats[best][:4]
    return (x / wd, y / h, (x + bw) / wd, (y + bh) / h)


def _box_around(cx, cy, bw, bh, min_w=0.36):
    """16:9 box at least min_w wide around a centre, clamped to the frame (normalised coords)."""
    w = max(min_w, bw * 1.4, bh * 1.4)
    w = min(w, 1.0)
    hgt = min(1.0, w)  # frame is 16:9, so equal normalised w/h keeps the crop 16:9
    x0 = min(max(0.0, cx - w / 2), 1 - w)
    y0 = min(max(0.0, cy - hgt / 2), 1 - hgt)
    return (x0, y0, x0 + w, y0 + hgt)


def _zoom_panel(frames, boxes, out_path):
    import cv2
    import numpy as np

    TW, TH = 448, 252
    rows = []
    for label, (x0, y0, x1, y1) in boxes:
        tiles = []
        for fi in (0, 3, 5, 7):
            f = frames[fi]
            H, W = f.shape[:2]
            c = f[int(y0 * H):max(int(y0 * H) + 2, int(y1 * H)), int(x0 * W):max(int(x0 * W) + 2, int(x1 * W))]
            c = cv2.resize(c, (TW, TH), interpolation=cv2.INTER_CUBIC)
            cv2.rectangle(c, (0, 0), (150, 30), (0, 0, 0), -1)
            cv2.putText(c, f"{label} F{fi + 1}", (5, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 255), 2)
            tiles.append(c)
        rows.append(np.hstack(tiles))
    cv2.imwrite(out_path, np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 90])
    return out_path


def extract_frames(video_path: str, pin: dict | None = None) -> list:
    """Eight frames at TIMES, 768x432, saved as <video>_f1.jpg .. _f8.jpg next to the video, plus <video>_zoom.jpg
    (PIN row if a pin {x,y} is known, CHANGE row from the camera-compensated diff). Returns the image paths."""
    import cv2

    vp = Path(video_path)
    cap = cv2.VideoCapture(str(vp))
    if not cap.isOpened():
        raise llm.LLMError(f"cannot open video {vp}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    raw, out = [], []
    for i, t in enumerate(TIMES, 1):
        fr = _read(cap, t, fps, n)
        if fr is None:
            raise llm.LLMError(f"cannot read frame at {t}s from {vp}")
        raw.append(fr)
        p = vp.with_name(f"{vp.stem}_f{i}.jpg")
        cv2.imwrite(str(p), cv2.resize(fr, SIZE, interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 90])
        out.append(str(p))
    cap.release()
    boxes = []
    try:
        if pin and pin.get("x") is not None:
            boxes.append(("PIN", _box_around(float(pin["x"]), float(pin["y"]), 0, 0)))
        cb = _change_box(raw)
        if cb:
            boxes.append(("CHANGE", _box_around((cb[0] + cb[2]) / 2, (cb[1] + cb[3]) / 2, cb[2] - cb[0], cb[3] - cb[1])))
        if boxes:
            out.append(_zoom_panel(raw, boxes, str(vp.with_name(f"{vp.stem}_zoom.jpg"))))
    except Exception:  # zoom is an aid; never block a verdict on it
        pass
    return out


def judge(video_path: str, attack: dict, critic: str = "A") -> dict:
    frames = extract_frames(video_path, attack.get("pin"))
    model = llm.model_for("critic_b" if critic.upper() == "B" else "critic_a")
    user = (f"WATCH: {attack['watch']}\nTRIGGER: {attack['trigger']}\n"
            "Frames F1..F8 are at 0.2, 0.9, 1.6, 2.3, 3.0, 3.7, 4.4, 4.9 s"
            + ("; the last image is the ZOOM panel." if len(frames) > len(TIMES) else ".")
            + " Give your verdict on the watched object.")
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
    out["evidence_frames"] = [f for f in out.get("evidence_frames", []) if 1 <= f <= len(TIMES)]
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
