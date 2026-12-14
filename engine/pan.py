#!/usr/bin/env python3
"""FastPAN2 engine (Reactor Generations API). Usage: python -I engine/pan.py gen --image x.jpg --prompt "..." --seconds 5"""
import argparse, asyncio, hashlib, io, json, mimetypes, os, shutil, sys, time
from pathlib import Path

import httpx
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent  # repo root
CACHE = Path(os.environ.get("PAN2_CACHE") or Path(__file__).resolve().parent / "cache")
BASE = "https://api.reactor.inc"
MODEL = "reactor/fast-pan2"
W, H = 1248, 704


def _key():
    k = os.environ.get("REACTOR_API_KEY")
    if not k:
        envf = next((f for f in (ROOT / ".env", ROOT.parent / ".env") if f.exists()), ROOT / ".env")
        if envf.exists():
            for line in envf.read_text().splitlines():
                line = line.strip()
                if line.startswith("REACTOR_API_KEY"):
                    k = line.split("=", 1)[1].strip().strip("\"'")
    if not k:
        raise RuntimeError("REACTOR_API_KEY missing (env or .env)")
    return k


def _headers():
    return {"Authorization": f"Bearer {_key()}"}


def prep_image(path) -> tuple[bytes, str]:
    """Scale-to-cover + center-crop to 1248x704, return PNG-free JPEG bytes."""
    im = Image.open(path).convert("RGB")
    s = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    l, t = (im.width - W) // 2, (im.height - H) // 2
    im = im.crop((l, t, l + W, t + H))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=95)
    return buf.getvalue(), "image/jpeg"


def _img_hash(path):
    return hashlib.sha256(prep_image(path)[0]).hexdigest()[:16] if path else "none"


def cache_key(prompt, seed, image_path, seconds, mode):
    raw = json.dumps([prompt, seed, _img_hash(image_path), seconds, mode])
    return hashlib.sha256(raw.encode()).hexdigest()[:20]


async def _req(c, method, url, retries=6, **kw):
    """Request honoring 429/503 Retry-After."""
    for i in range(retries):
        r = await c.request(method, url, **kw)
        if r.status_code in (429, 503):
            await asyncio.sleep(min(float(r.headers.get("Retry-After", 10)), 30))
            continue
        return r
    return r


async def upload_image(path, client=None) -> str:
    data, mime = prep_image(path)
    async with _ctx(client) as c:
        r = await _req(c, "POST", f"{BASE}/files", headers=_headers(),
                       json={"name": Path(path).stem + ".jpg", "size": len(data), "mime_type": mime})
        r.raise_for_status()
        f = r.json()
        p = await c.put(f["presigned_url"], headers={"Content-Type": mime}, content=data, timeout=120)
        p.raise_for_status()
        return f["file_id"]


class _ctx:
    def __init__(self, c):
        self.c, self.own = c, c is None
    async def __aenter__(self):
        if self.own:
            self.c = httpx.AsyncClient(timeout=60)
        return self.c
    async def __aexit__(self, *a):
        if self.own:
            await self.c.aclose()


def build_body(prompt, seconds=5, seed=None, starting_frame_file_id=None, prompt_mode="rewrite"):
    inp = {"prompt": prompt, "seconds": int(seconds), "prompt_mode": prompt_mode}
    if seed is not None:
        inp["seed"] = int(seed)
    if starting_frame_file_id:
        inp["starting_frame"] = starting_frame_file_id
    return {"model": MODEL, "input": inp}


async def generate(prompt, seconds=5, seed=None, starting_frame_file_id=None, prompt_mode="rewrite", client=None) -> str:
    async with _ctx(client) as c:
        r = await _req(c, "POST", f"{BASE}/generations", headers=_headers(),
                       json=build_body(prompt, seconds, seed, starting_frame_file_id, prompt_mode))
        if r.status_code not in (200, 201, 202):
            raise RuntimeError(f"Create {r.status_code}: {r.text}")
        return r.json()["id"]


async def poll(job_id, dest=None, client=None, timeout=600) -> dict:
    dest = Path(dest or CACHE / job_id)
    dest.mkdir(parents=True, exist_ok=True)
    t0, wait = time.time(), 3.0
    async with _ctx(client) as c:
        while True:
            await asyncio.sleep(wait)
            r = await _req(c, "GET", f"{BASE}/generations/{job_id}", headers=_headers())
            wait = min(5.0, max(3.0, float(r.headers.get("Retry-After", 3))))
            r.raise_for_status()
            g = r.json()
            if g["status"] == "succeeded":
                break
            if g["status"] == "failed":
                raise RuntimeError(f"Generation {job_id} failed: {g.get('error')}")
            if time.time() - t0 > timeout:
                raise TimeoutError(job_id)
        for f in g["files"]:  # download immediately (signed URLs expire)
            d = await c.get(f["url"], timeout=120)
            d.raise_for_status()
            (dest / f["name"]).write_bytes(d.content)
    return _read(dest, job_id)


def _read(dest, job_id=None):
    dest = Path(dest)
    caption, status = None, None
    try:
        res = json.loads((dest / "result.json").read_text())
        m = next(m for m in res["messages"] if m["type"] == "clip_generated")
        clip = m["data"]["clip"]
        caption, status = clip.get("caption"), clip.get("rewrite_status")
    except Exception:
        pass
    return {"job_id": job_id, "video": str(dest / "output.mp4"), "last_frame": str(dest / "last_frame.png"),
            "result_json": str(dest / "result.json"), "caption": caption, "rewrite_status": status, "dir": str(dest)}


async def run_one(prompt, seconds=5, seed=None, image=None, prompt_mode="rewrite", client=None, use_cache=True) -> dict:
    key = cache_key(prompt, seed, image, seconds, prompt_mode)
    cdir = CACHE / "by_key" / key
    if use_cache and (cdir / "output.mp4").exists():
        out = _read(cdir)
        out["cached"] = True
        return out
    async with _ctx(client) as c:
        t0 = time.time()
        fid = await upload_image(image, c) if image else None
        t_up = time.time() - t0
        jid = await generate(prompt, seconds, seed, fid, prompt_mode, c)
        out = await poll(jid, client=c)
    cdir.parent.mkdir(parents=True, exist_ok=True)
    if cdir.exists():
        shutil.rmtree(cdir)
    shutil.copytree(out["dir"], cdir)
    out.update(cached=False, upload_s=round(t_up, 2), total_s=round(time.time() - t0, 2))
    return out


async def run_many(specs, max_concurrency=3) -> list:
    """specs: dicts with prompt, seconds, seed, image, prompt_mode. Returns results in order (exceptions returned as dicts)."""
    sem = asyncio.Semaphore(max_concurrency)
    async with httpx.AsyncClient(timeout=60) as c:
        async def one(s):
            async with sem:
                try:
                    return await run_one(client=c, **s)
                except Exception as e:
                    return {"error": str(e), "spec": s}
        return await asyncio.gather(*(one(s) for s in specs))


async def chain(start_image, prompts, seconds=5, seed=None, prompt_mode="rewrite") -> list:
    """Each step starts from previous last_frame.png. prompts: str or dict(prompt, seconds, seed)."""
    results, img = [], start_image
    async with httpx.AsyncClient(timeout=60) as c:
        for i, p in enumerate(prompts):
            s = p if isinstance(p, dict) else {"prompt": p}
            r = await run_one(s["prompt"], s.get("seconds", seconds),
                              s.get("seed", None if seed is None else seed + i), img, prompt_mode, client=c)
            results.append(r)
            img = r["last_frame"]
    return results


def _cli():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gen")
    g.add_argument("--image"); g.add_argument("--prompt", required=True)
    g.add_argument("--seconds", type=int, default=5); g.add_argument("--seed", type=int)
    g.add_argument("--mode", default="rewrite", choices=["rewrite", "raw"])
    g.add_argument("--no-cache", action="store_true")
    a = ap.parse_args()
    t0 = time.time()
    out = asyncio.run(run_one(a.prompt, a.seconds, a.seed, a.image, a.mode, use_cache=not a.no_cache))
    print(json.dumps({k: v for k, v in out.items() if k != "caption"}, indent=1))
    print("caption:", (out.get("caption") or "")[:300])
    print(f"wall-clock {time.time()-t0:.1f}s")


if __name__ == "__main__":
    _cli()
