"""One door to Claude for every Murphy role.

call_json(model, system, user_text, images, schema, effort="low") -> dict

Backend 1 (ANTHROPIC_API_KEY in env or .env): anthropic SDK,
structured outputs via output_config.format json_schema, effort in output_config.
No temperature, no prefill, no thinking config.

Backend 2 (no key): headless `claude -p` with --json-schema, --tools Read; images are
passed as absolute file paths the model Reads. Many images are tiled into one
labelled sheet first (one Read instead of six).

Every returned dict carries "_meta": {backend, model, latency_s, attempts}.
"""
from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
ENV_FILE = next((f for f in (_REPO / ".env", _REPO.parent / ".env") if f.exists()), _REPO / ".env")

# role -> model. Override any with env MURPHY_MODEL_<ROLE>=...
MODELS = {
    "murphy": "claude-opus-5-5",
    "fixer": "claude-opus-5-5",
    "critic_a": "claude-sonnet-5-5",
    "critic_b": "claude-opus-5-5",
    "labeler": "claude-sonnet-5-5",
    "jha": "claude-opus-5-5",
}


def model_for(role: str) -> str:
    return os.environ.get(f"MURPHY_MODEL_{role.upper()}", MODELS[role])


def _cli_alias(model: str) -> str:
    m = model.lower()
    for a in ("opus", "sonnet", "haiku", "fable"):
        if a in m:
            return a
    return model


_key_cache: list = []


def api_key() -> str | None:
    if _key_cache:
        return _key_cache[0]
    k = os.environ.get("ANTHROPIC_API_KEY")
    if not k and ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            if line.strip().startswith("ANTHROPIC_API_KEY="):
                k = line.split("=", 1)[1].strip().strip('"').strip("'")
    _key_cache.append(k or None)
    return _key_cache[0]


def backend() -> str:
    return "sdk" if api_key() else "cli"


# latency log (role-agnostic): list of (model, backend, seconds)
LATENCIES: list = []
_lock = threading.Lock()


class LLMError(RuntimeError):
    pass


def _parse_json_text(text: str) -> dict:
    text = (text or "").strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if m:
        return json.loads(m.group(1))
    i, j = text.find("{"), text.rfind("}")
    if i >= 0 and j > i:
        return json.loads(text[i : j + 1])
    raise ValueError("no JSON object in reply")


# ---------------------------------------------------------------- SDK backend
_client = None
FAST = os.environ.get("MURPHY_FAST", "1") != "0"


def _img_b64(p: str, mt: str):
    """Downscale big photos to <=1280 px long edge before upload (saves time, same tokens)."""
    raw = Path(p).read_bytes()
    try:
        import cv2
        import numpy as np

        im = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        h, w = im.shape[:2]
        if max(h, w) > 1280:
            s = 1280 / max(h, w)
            im = cv2.resize(im, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
            raw = cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()
            mt = "image/jpeg"
    except Exception:
        pass
    return base64.b64encode(raw).decode(), mt


def _sdk_call(model, system, user_text, images, schema, effort):
    global _client
    import anthropic

    if _client is None:
        _client = anthropic.Anthropic(api_key=api_key(), max_retries=1, timeout=30)
    content = []
    for i, p in enumerate(images or []):
        p = str(p)
        mt = "image/png" if p.lower().endswith(".png") else "image/jpeg"
        content.append({"type": "text", "text": f"Image {i + 1}:"})
        data, mt = _img_b64(p, mt)
        content.append({"type": "image", "source": {"type": "base64", "media_type": mt, "data": data}})
    content.append({"type": "text", "text": user_text})
    oc = {"effort": effort, "format": {"type": "json_schema", "schema": schema}}
    kw = dict(model=model, max_tokens=8000, system=system,
              messages=[{"role": "user", "content": content}])
    if FAST and "opus" in model:
        try:  # fast mode: ~2x quicker on Opus 5.5 (2x price); fall back to standard on 429/400
            resp = _client.messages.create(output_config=oc, speed="fast", **kw)
        except (anthropic.RateLimitError, anthropic.BadRequestError, TypeError):
            resp = _client.messages.create(output_config=oc, **kw)
    else:
        resp = _client.messages.create(output_config=oc, **kw)
    if resp.stop_reason == "refusal":
        raise LLMError("refusal")
    text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
    return _parse_json_text(text)


# ---------------------------------------------------------------- CLI backend
def _tile(images: list, out_path: str) -> str:
    """Tile frames into a 3-col labelled sheet (F1..Fn)."""
    import cv2
    import numpy as np

    ims = []
    for p in images:
        im = cv2.imread(str(p))
        if im is None:
            raise LLMError(f"cannot read image {p}")
        ims.append(cv2.resize(im, (624, 352)))
    cols = 3
    rows = (len(ims) + cols - 1) // cols
    sheet = np.zeros((rows * 352, cols * 624, 3), np.uint8)
    for i, im in enumerate(ims):
        r, c = divmod(i, cols)
        cv2.rectangle(im, (0, 0), (92, 50), (0, 0, 0), -1)
        cv2.putText(im, f"F{i + 1}", (8, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (0, 255, 255), 3)
        sheet[r * 352:(r + 1) * 352, c * 624:(c + 1) * 624] = im
    cv2.imwrite(out_path, sheet, [cv2.IMWRITE_JPEG_QUALITY, 88])
    return out_path


def _cli_call(model, system, user_text, images, schema, effort, sheet_path=None):
    paths = [str(Path(p).resolve()) for p in (images or [])]
    note = ""
    if len(paths) >= 3:
        sp = sheet_path or tempfile.mktemp(suffix="_sheet.jpg", dir="/tmp")
        _tile(paths, sp)
        note = (f"\n\nThe {len(paths)} images are tiled into ONE sheet, left to right then top to bottom, "
                f"each labelled F1..F{len(paths)} in its top-left corner (F1 = image 1). "
                f"Read it with the Read tool before answering: {sp}")
    elif paths:
        note = "\n\nRead these image files with the Read tool before answering (image 1 first):\n" + \
               "\n".join(f"image {i + 1}: {p}" for i, p in enumerate(paths))
    prompt = user_text + note + "\n\nReply only with the JSON object."
    env = dict(os.environ)
    env.pop("CLAUDECODE", None)
    env.pop("CLAUDE_CODE_SSE_PORT", None)
    env["CLAUDE_CODE_ENTRYPOINT"] = "claude-vscode"
    cmd = ["claude", "-p", "--model", _cli_alias(model), "--effort", effort,
           "--output-format", "json", "--tools", "Read", "--allowedTools", "Read",
           "--strict-mcp-config", "--no-session-persistence",
           "--system-prompt", system, "--json-schema", json.dumps(schema)]
    try:
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=180,
                           env=env, cwd="/tmp")
    except subprocess.TimeoutExpired:
        raise LLMError("claude -p timed out")
    try:
        d = json.loads(r.stdout)
    except Exception:
        raise LLMError(f"claude -p bad stdout rc={r.returncode}: {r.stdout[-300:]} {r.stderr[-300:]}")
    if d.get("is_error"):
        raise LLMError(f"claude -p error: {str(d.get('result'))[:300]}")
    so = d.get("structured_output")
    if isinstance(so, dict):
        return so
    return _parse_json_text(d.get("result", ""))


def call_json(model: str, system: str, user_text: str, images: list | None = None,
              schema: dict | None = None, effort: str = "low", sheet_path: str | None = None) -> dict:
    schema = schema or {"type": "object"}
    be = backend()
    last = None
    t0 = time.time()
    for attempt in (1, 2):
        try:
            if be == "sdk":
                out = _sdk_call(model, system, user_text, images, schema, effort)
            else:
                out = _cli_call(model, system, user_text, images, schema, effort, sheet_path)
            if not isinstance(out, dict):
                raise ValueError("reply is not an object")
            dt = round(time.time() - t0, 2)
            with _lock:
                LATENCIES.append((model, be, dt))
            out["_meta"] = {"backend": be, "model": model, "latency_s": dt, "attempts": attempt}
            return out
        except Exception as e:  # parse failure or transport error: retry once
            last = e
    raise LLMError(f"call_json failed after retry: {last}")
