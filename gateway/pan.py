"""Murphy Pan gateway: the single in-process path to FastPAN2.

Global 3 concurrent + 10/min token bucket (burst 3), priority live > hero > bench,
disk cache by (image hash, prompt, seed, seconds, mode), spend counter in runs/_spend.json,
upload-once per image (file_id cache in runs/_files.json).

    from gateway import pan
    r = await pan.generate(image, prompt, seed=1000, priority="live", dest="runs/x/hazard_a1.mp4")
    r -> {video, last_frame, result_json, caption, rewrite_status, cached, key, latency_s, job_id}
"""
import asyncio, hashlib, heapq, itertools, json, os, shutil, sys, time
from pathlib import Path

import httpx

ENGINE_DIR = Path(__file__).resolve().parents[1] / "engine"
sys.path.insert(0, str(ENGINE_DIR))
import pan as _eng  # noqa: E402  (engine/pan.py)
sys.path.remove(str(ENGINE_DIR))

REPO = Path(__file__).resolve().parent.parent
RUNS = REPO / "runs"
CACHE = RUNS / "_cache"
ENGINE_CACHE = ENGINE_DIR / "cache" / "by_key"
SPEND_F = RUNS / "_spend.json"
FILES_F = RUNS / "_files.json"
PRIO = {"live": 0, "hero": 1, "bench": 2}
MAX_CONCURRENT = int(os.environ.get("PAN_CONCURRENT", 3))
RATE_PER_MIN = float(os.environ.get("PAN_RATE", 10))
BURST = float(os.environ.get("PAN_BURST", 3))
FILE_TTL = 40 * 3600  # reactor keeps files 48 h


class _Gate:
    """Priority-ordered admission: concurrency slots + token bucket."""

    def __init__(self):
        self.heap, self.seq = [], itertools.count()
        self.active = 0
        self.active_by: dict = {}
        self.live_runs = 0   # live runs in progress (set by the orchestrator); bench keeps 1 slot + 1 token free
        self.tokens, self.t_last = BURST, time.monotonic()
        self.cond = None

    def _refill(self):
        now = time.monotonic()
        self.tokens = min(BURST, self.tokens + (now - self.t_last) * RATE_PER_MIN / 60.0)
        self.t_last = now

    async def acquire(self, priority):
        if self.cond is None:
            self.cond = asyncio.Condition()
        me = (PRIO.get(priority, 2), next(self.seq))
        async with self.cond:
            heapq.heappush(self.heap, me)
            try:
                while True:
                    self._refill()
                    if self.live_runs > 0 and me[0] == PRIO["bench"]:
                        cap, need = MAX_CONCURRENT - 1, 2
                    else:
                        cap, need = MAX_CONCURRENT, 1
                    if self.heap[0] == me and self.active < cap and self.tokens >= need:
                        heapq.heappop(self.heap)
                        self.active += 1
                        self.active_by[me[0]] = self.active_by.get(me[0], 0) + 1
                        self.tokens -= 1
                        self.cond.notify_all()
                        return
                    try:
                        await asyncio.wait_for(self.cond.wait(), timeout=0.5)
                    except asyncio.TimeoutError:
                        pass
            except BaseException:
                if me in self.heap:
                    self.heap.remove(me); heapq.heapify(self.heap)
                    self.cond.notify_all()
                raise

    async def release(self, priority="bench"):
        async with self.cond:
            self.active -= 1
            pv = PRIO.get(priority, 2)
            self.active_by[pv] = max(0, self.active_by.get(pv, 0) - 1)
            self.cond.notify_all()

    def status(self):
        self._refill()
        return {"active": self.active, "live_runs": self.live_runs,
                "active_by_priority": {p: self.active_by.get(v, 0) for p, v in PRIO.items()}, "waiting": len(self.heap), "tokens": round(self.tokens, 2),
                "waiting_by_priority": {p: sum(1 for h in self.heap if h[0] == v) for p, v in PRIO.items()}}


GATE = _Gate()
_inflight: dict = {}
_hash_memo: dict = {}
_upload_locks: dict = {}
_client = None


def _jload(p, default):
    try:
        return json.loads(Path(p).read_text())
    except Exception:
        return default


def _jsave(p, obj):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=1))
    os.replace(tmp, p)


def image_hash(path) -> str:
    if not path:
        return "none"
    st = os.stat(path)
    k = (str(path), st.st_mtime, st.st_size)
    if k not in _hash_memo:
        _hash_memo[k] = hashlib.sha256(_eng.prep_image(path)[0]).hexdigest()[:16]
    return _hash_memo[k]


def cache_key(image, prompt, seed, seconds=5, mode="rewrite") -> str:
    # identical formula to engine/pan.py so the engine's earlier clips are reusable
    raw = json.dumps([prompt, seed, image_hash(image), seconds, mode])
    return hashlib.sha256(raw.encode()).hexdigest()[:20]


def spend() -> dict:
    s = _jload(SPEND_F, {})
    s.setdefault("clips", 0); s.setdefault("cache_hits", 0); s.setdefault("failed", 0)
    s.setdefault("seconds", 0); s.setdefault("uploads", 0); s.setdefault("by_priority", {})
    return s


def _bump(**kw):
    s = spend()
    pr = kw.pop("priority", None)
    for k, v in kw.items():
        s[k] = s.get(k, 0) + v
    if pr and kw.get("clips"):
        s["by_priority"][pr] = s["by_priority"].get(pr, 0) + kw["clips"]
    s["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
    _jsave(SPEND_F, s)


def status() -> dict:
    return {"gate": GATE.status(), "spend": spend(), "inflight": len(_inflight)}


async def _get_client():
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(timeout=60)
    return _client


async def upload_once(image) -> str:
    h = image_hash(image)
    lock = _upload_locks.setdefault(h, asyncio.Lock())
    async with lock:
        files = _jload(FILES_F, {})
        ent = files.get(h)
        if ent and time.time() - ent["t"] < FILE_TTL:
            return ent["file_id"]
        fid = await _eng.upload_image(image, await _get_client())
        files = _jload(FILES_F, {})
        files[h] = {"file_id": fid, "t": time.time(), "path": str(image)}
        _jsave(FILES_F, files)
        _bump(uploads=1)
        return fid


def _hit(key):
    for d in (CACHE / key, ENGINE_CACHE / key):
        if (d / "output.mp4").exists():
            return d
    return None


def _place(src_dir, dest):
    """Copy cached clip to dest (path to .mp4); also <stem>_last.png."""
    if not dest:
        return {}
    dest = Path(dest); dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src_dir / "output.mp4", dest)
    out = {"video": str(dest)}
    if (src_dir / "last_frame.png").exists():
        lf = dest.with_name(dest.stem + "_last.png")
        shutil.copyfile(src_dir / "last_frame.png", lf)
        out["last_frame"] = str(lf)
    return out


async def _produce(key, image, prompt, seed, seconds, mode, priority):
    await GATE.acquire(priority)
    t0 = time.time()
    try:
        c = await _get_client()
        fid = await upload_once(image) if image else None
        try:
            for att in range(3):  # transient transport errors before the job exists are safe to retry
                try:
                    jid = await _eng.generate(prompt, seconds, seed, fid, mode, client=c)
                    break
                except httpx.TransportError:
                    if att == 2:
                        raise
                    await asyncio.sleep(3)
        except RuntimeError as e:
            if "file" in str(e).lower() and image:  # stale file_id -> re-upload once
                files = _jload(FILES_F, {}); files.pop(image_hash(image), None); _jsave(FILES_F, files)
                fid = await upload_once(image)
                jid = await _eng.generate(prompt, seconds, seed, fid, mode, client=c)
            else:
                raise
    except BaseException:
        await GATE.release(priority)
        _bump(failed=1)
        raise
    # slot is held for the whole job (Reactor counts concurrent generations)
    try:
        tmp = CACHE / "_jobs" / jid
        for att in range(4):  # the job keeps running server-side; re-poll by id
            try:
                out = await _eng.poll(jid, dest=tmp, client=c)
                break
            except (httpx.TransportError, httpx.HTTPStatusError):
                if att == 3:
                    raise
                await asyncio.sleep(3)
    except BaseException:
        _bump(failed=1)
        raise
    finally:
        await GATE.release(priority)
    cdir = CACHE / key
    if cdir.exists():
        shutil.rmtree(cdir)
    shutil.move(str(tmp), str(cdir))
    meta = {"prompt": prompt, "seed": seed, "seconds": seconds, "mode": mode, "image": str(image),
            "job_id": jid, "latency_s": round(time.time() - t0, 2), "priority": priority, "t": time.time()}
    _jsave(cdir / "meta.json", meta)
    _bump(clips=1, seconds=seconds, priority=priority)
    return cdir, meta


IS_SERVER = False          # server.app sets True; other processes proxy through it so the limits are global
SERVER = os.environ.get("MURPHY_SERVER", "http://127.0.0.1:9790")


async def _proxy(body):
    async with httpx.AsyncClient(timeout=httpx.Timeout(1800, connect=3)) as c:
        r = await c.post(f"{SERVER}/api/gateway/generate", json=body)
        if r.status_code != 200:
            raise RuntimeError(f"gateway proxy {r.status_code}: {r.text[:300]}")
        return r.json()


async def generate(image, prompt, seed=1000, seconds=5, priority="bench", dest=None,
                   mode="rewrite", use_cache=True, _local=False) -> dict:
    if not IS_SERVER and not _local and not os.environ.get("MURPHY_GATEWAY_LOCAL"):
        key = cache_key(image, prompt, seed, seconds, mode)
        if not (use_cache and _hit(key)):
            body = {"image": str(image) if image else None, "prompt": prompt, "seed": seed, "seconds": seconds,
                    "priority": priority, "dest": str(dest) if dest else None, "mode": mode, "use_cache": use_cache}
            try:
                return await _proxy(body)
            except httpx.ConnectError:
                print("[gateway] server not reachable; generating in-process (limits are per-process now)")
    key = cache_key(image, prompt, seed, seconds, mode)
    t0 = time.time()
    d = _hit(key) if use_cache else None
    cached = d is not None
    meta = {}
    if d is None:
        fut = _inflight.get(key)
        if fut is None:
            fut = asyncio.ensure_future(_produce(key, image, prompt, seed, seconds, mode, priority))
            _inflight[key] = fut
            fut.add_done_callback(lambda f, k=key: _inflight.pop(k, None))
        d, meta = await asyncio.shield(fut)
    else:
        _bump(cache_hits=1)
        meta = _jload(d / "meta.json", {})
    out = _eng._read(d, meta.get("job_id"))
    out.update(cached=cached, key=key, seed=seed, prompt=prompt, seconds=seconds,
               latency_s=round(time.time() - t0, 2), gen_latency_s=meta.get("latency_s"))
    out.update(_place(d, dest))
    return out


def caption_last_event(caption) -> str | None:
    """PAN 2's own prediction: description of the last event in its rewritten caption."""
    if not caption:
        return None
    try:
        c = json.loads(caption) if isinstance(caption, str) else caption
        ev = c.get("events") or []
        return ev[-1].get("event_description") if ev else None
    except Exception:
        return str(caption)[-400:]


if __name__ == "__main__":  # smoke: python -I -m gateway.pan <image> "<prompt>" [seed]
    a = sys.argv[1:]
    r = asyncio.run(generate(a[0], a[1], int(a[2]) if len(a) > 2 else 1000, priority="hero"))
    print(json.dumps({k: v for k, v in r.items() if k != "caption"}, indent=1))
    print(status())
