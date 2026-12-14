"""Murphy server: python -I -m server.app  (FastAPI on 127.0.0.1:9790). Contract: server/CONTRACT.md"""
import asyncio, json, os, shutil, tempfile, time
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sse_starlette.sse import EventSourceResponse

from gateway import pan
from server import orchestrator as orc

REPO = orc.REPO
RUNS = orc.RUNS
WEB = REPO / "web"
STAGE_F = RUNS / "_stage.json"
HEROES_F = RUNS / "_heroes.json"
PHOTOS = Path(__file__).resolve().parents[1] / "scenes" / "hero"
DEFAULT_HEROES = {
    "construction": {"label": "Construction site", "photo": str(PHOTOS / "site_169.jpg")},
    "warehouse": {"label": "Loading dock", "photo": str(PHOTOS / "warehouse_169.jpg")},
    "office": {"label": "Office desk", "photo": str(PHOTOS / "desk_169.jpg")},
}

app = FastAPI(title="Murphy")
pan.IS_SERVER = True
LIVE_LOCK = asyncio.Lock()   # one live/hero run executes at a time (one stage, a queue)
TASKS: set = set()


def _j(p, default):
    try:
        return json.loads(Path(p).read_text())
    except Exception:
        return default


def _save(p, obj):
    tmp = Path(p).with_suffix(".tmp"); tmp.write_text(json.dumps(obj, indent=1)); os.replace(tmp, p)


def stage_state():
    s = _j(STAGE_F, {})
    s.setdefault("current", None); s.setdefault("queue", [])
    return s


def set_current(rid):
    s = stage_state()
    s["current"] = rid
    if rid not in s["queue"]:
        s["queue"].append(rid)
    s["queue"] = s["queue"][-50:]
    s["t"] = time.time()
    _save(STAGE_F, s)


def heroes():
    h = {k: dict(v) for k, v in DEFAULT_HEROES.items()}
    man = _j(REPO / "scenes" / "manifest.json", None)
    if isinstance(man, dict):
        man = man.get("scenes") or man.get("heroes") or []
    for sc in man or []:
        if isinstance(sc, dict) and sc.get("hero") and sc.get("id"):
            img = sc.get("image") or sc.get("path")
            if img:
                p = Path(img) if Path(img).is_absolute() else REPO / img
                h[sc["id"]] = {"label": sc.get("label") or sc.get("title") or sc["id"], "photo": str(p),
                               "domain": sc.get("domain")}
    for k, v in _j(HEROES_F, {}).items():
        h.setdefault(k, {}).update(v)
    return h


def _hero_photo(hid):
    h = heroes().get(hid)
    if h and h.get("photo") and Path(h["photo"]).exists():
        return h["photo"]
    for d in (REPO / "scenes" / "img", REPO / "scenes", PHOTOS):
        for p in sorted(d.glob(f"{hid}*")) if d.exists() else []:
            if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
                return str(p)
    return None


def _row(d):
    return {"id": d["id"], "run_id": d["id"], "created": d.get("created"), "status": d.get("status"),
            "priority": d.get("priority"), "hero": d.get("hero"), "quick": d.get("quick"),
            "tier": d.get("tier"), "domain": d.get("domain"), "scene": d.get("scene"),
            "photo": d.get("photo"), "headline": d.get("headline"), "clips_used": d.get("clips_used"),
            "K": d.get("K"), "jha": d.get("jha"), "elapsed_s": d.get("elapsed_s"),
            "effect": ((d.get("fix") or {}).get("effect") or {}).get("effect"),
            "share": f"/runs/{d['id']}/share.mp4" if (RUNS / d["id"] / "share.mp4").exists() else None}


def all_runs():
    out = []
    for f in RUNS.glob("*/run.json"):
        if f.parent.name.startswith("_"):
            continue
        rid = f.parent.name
        d = orc.Run.REG[rid].d if rid in orc.Run.REG else _j(f, None)
        if d:
            out.append(d)
    out.sort(key=lambda d: d.get("created") or "", reverse=True)
    return out


# ---------------------------------------------------------------- share hook (L6)
def _share_hook(run, ev):
    if ev["type"] != "tier":
        return
    async def go():
        try:
            from share.make_share import make_share
            await asyncio.to_thread(make_share, run.id)
            run.d["share"] = f"/runs/{run.id}/share.mp4"
        except Exception as e:
            print(f"[share] {run.id}: {e!r}")
    t = asyncio.get_running_loop().create_task(go()); TASKS.add(t); t.add_done_callback(TASKS.discard)


orc.HOOKS.append(_share_hook)


# ---------------------------------------------------------------- runs
async def _launch(run, kw):
    if run.d["priority"] in ("live", "hero"):
        async with LIVE_LOCK:
            await orc.start(run, **kw)
    else:
        await orc.start(run, **kw)


def _start_run(photo, plan=None, priority="live", quick=False, user_fix=None, hero=None):
    run = orc.create(photo, plan or None, priority, quick, user_fix or None, hero)
    kw = dict(critics=("A",), **orc.defaults(priority, quick))
    run.d["opts"].update(kw, critics=["A"])
    t = asyncio.get_running_loop().create_task(_launch(run, kw)); TASKS.add(t); t.add_done_callback(TASKS.discard)
    if priority in ("live", "hero"):
        set_current(run.id)
    return run


def _truthy(v):
    return str(v).lower() in ("1", "true", "yes", "on")


def _is_quick(quick=None, full=None, mode=None):
    """Live default is quick (K=2, no sweep/adversarial, ~70 s). full=1, mode=full or quick=0 runs the full analysis."""
    if _truthy(full) or str(mode).lower() == "full" or str(quick).lower() in ("0", "false", "no", "off"):
        return False
    return True


@app.post("/api/runs")
async def create_run(photo: UploadFile | None = File(None), hero: str | None = Form(None), plan: str | None = Form(None),
                     quick: str | None = Form(None), user_fix: str | None = Form(None), priority: str = Form("live"),
                     full: str | None = Form(None), mode: str | None = Form(None)):
    if photo is not None and photo.filename is not None:
        suffix = Path(photo.filename or "photo.jpg").suffix or ".jpg"
        tmp = Path(tempfile.mkdtemp(prefix="murphy_up_")) / f"upload{suffix}"
        with open(tmp, "wb") as f:
            shutil.copyfileobj(photo.file, f)
        src = tmp
    elif hero:
        src = _hero_photo(hero)
        if not src:
            raise HTTPException(404, f"unknown hero {hero}")
    else:
        raise HTTPException(400, "need photo or hero")
    try:
        run = _start_run(src, plan, priority if priority in pan.PRIO else "live", _is_quick(quick, full, mode), user_fix, hero)
    except Exception as e:
        raise HTTPException(400, f"bad photo: {e}")
    return {"id": run.id, "run_id": run.id, "url": f"/api/runs/{run.id}", "events": f"/api/runs/{run.id}/events"}


@app.get("/api/runs")
async def list_runs(limit: int = 200):
    return [_row(d) for d in all_runs()[:limit]]


@app.get("/api/runs/{rid}")
async def get_run(rid: str):
    d = orc.load(rid)
    if not d:
        raise HTTPException(404, "no such run")
    rv = _j(RUNS / rid / "review.json", None)
    return {**d, "review": rv} if rv else d


@app.post("/api/runs/{rid}/review")
async def post_review(rid: str, request: Request):
    if not (RUNS / rid).is_dir():
        raise HTTPException(404, "no such run")
    b = await request.json()
    if b.get("decision") not in ("accepted", "sent_back"):
        raise HTTPException(400, "decision must be accepted|sent_back")
    rv = {"decision": b["decision"], "reviewer": str(b.get("reviewer") or "Site safety lead")[:200],
          "note": str(b.get("note") or "")[:2000], "ts": b.get("ts") or time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    _save(RUNS / rid / "review.json", rv)
    return rv


async def _userfix(rid, request: Request):
    try:
        body = await request.json()
    except Exception:
        body = dict(await request.form())
    text = (body.get("text") or body.get("user_fix") or body.get("fix") or "").strip()
    if not text:
        raise HTTPException(400, "empty fix")
    run = orc.Run.REG.get(rid)
    if not run:
        raise HTTPException(404, "run not live")
    if run.d["status"] not in ("queued", "running") or any(w["kind"] == "last_stand" for w in run.d["waves"]):
        raise HTTPException(409, "too late for this run")
    run.d["user_fix"] = text[:300]
    run.emit("userfix", {"text": run.d["user_fix"]})
    return {"ok": True}


@app.post("/api/runs/{rid}/userfix")
async def userfix(rid: str, request: Request):
    return await _userfix(rid, request)


@app.post("/api/runs/{rid}/user_fix")
async def userfix2(rid: str, request: Request):
    return await _userfix(rid, request)


def _sse(ev, replay=False):
    e = dict(ev)
    if replay:
        e["replay"] = True
    return {"event": e["type"], "id": str(e.get("seq", "")), "data": json.dumps(e, default=str)}


@app.get("/api/runs/{rid}/events")
async def events(rid: str, request: Request, replay: int = 0, speed: float = 1.0):
    if replay:
        return await replay_run(rid, speed)
    run = orc.Run.REG.get(rid)
    d = orc.load(rid)
    if not d:
        raise HTTPException(404, "no such run")

    async def gen():
        q = asyncio.Queue()
        if run:
            run.subs.add(q)
        try:
            last = -1
            for ev in list((run.d if run else d)["events"]):
                yield _sse(ev); last = ev["seq"]
                if ev["type"] == "done":
                    return
            if not run:
                return
            while True:
                if await request.is_disconnected():
                    return
                try:
                    ev = await asyncio.wait_for(q.get(), timeout=15)
                except asyncio.TimeoutError:
                    continue
                if ev["seq"] <= last:
                    continue
                last = ev["seq"]
                yield _sse(ev)
                if ev["type"] == "done":
                    return
        finally:
            if run:
                run.subs.discard(q)
    return EventSourceResponse(gen(), ping=10)


@app.get("/api/replay/{rid}")
async def replay_run(rid: str, speed: float = 1.0, maxgap: float = 8.0):
    d = orc.load(rid)
    if not d:
        raise HTTPException(404, "no such run")

    async def gen():
        prev = 0.0
        for ev in d["events"]:
            gap = max(0.0, min(maxgap, ev.get("t", 0) - prev)) / max(speed, 0.05)
            prev = ev.get("t", 0)
            if gap:
                await asyncio.sleep(gap)
            yield _sse(ev, replay=True)
    return EventSourceResponse(gen(), ping=10)


# ---------------------------------------------------------------- stage
def _counter(runs):
    futures = sum(1 for d in runs for a in d.get("arms", {}).values() if a.get("verdict") and not a.get("superseded"))
    verified = sum(1 for d in runs for t in d.get("trials", []) if t.get("tier") == "verified")
    m = _j(WEB / "report" / "metrics.json", {})
    return {"futures": futures, "verified": verified, "report": m,
            "text": f"{futures} futures simulated. {verified} fixes verified."}


@app.get("/api/stage/current")
async def stage_current():
    s = stage_state()
    runs = all_runs()
    cur = orc.load(s["current"]) if s["current"] else None
    last_done = next((d["id"] for d in runs if d.get("status") == "done" and d.get("priority") in ("live", "hero")), None)
    hs = heroes()
    hero_list = []
    for k, v in hs.items():
        rid = v.get("run_id") or next((d["id"] for d in runs if d.get("hero") == k and d.get("status") == "done"), None)
        hero_list.append({"id": k, "label": v.get("label", k), "run_id": rid, "photo": v.get("photo") and None})
    pub = (REPO / "PUBLIC_URL").read_text().strip() if (REPO / "PUBLIC_URL").exists() else None
    queued = [r for r in s["queue"] if (orc.load(r) or {}).get("status") in ("queued", "running")]
    return {"id": s["current"], "run_id": s["current"], "current": s["current"],
            "status": cur.get("status") if cur else None, "queue": queued, "last_done": last_done,
            "fallback_run": _j(RUNS / "_fallback.json", {}).get("run_id") or last_done,
            "heroes": hero_list, "public_url": pub, "counter": _counter(runs)}


@app.post("/api/stage/queue")
async def stage_queue(request: Request):
    try:
        body = await request.json()
    except Exception:
        body = dict(await request.form())
    rid = body.get("id") or body.get("run_id")
    if not rid or not orc.load(rid):
        raise HTTPException(404, "no such run")
    set_current(rid)
    return {"ok": True, "current": rid}


@app.post("/api/stage/hero")
async def stage_hero(request: Request):
    body = await request.json()
    hid = body.get("hero") or body.get("id")
    fresh = _truthy(body.get("fresh", False)) or _truthy(body.get("full", False))
    if not fresh:
        hs = heroes().get(hid, {})
        rid = hs.get("run_id") or next((d["id"] for d in all_runs() if d.get("hero") == hid and d.get("status") == "done"), None)
        if rid:
            set_current(rid)
            return {"run_id": rid, "id": rid, "replay": True, "cached": True}
    src = _hero_photo(hid)
    if not src:
        raise HTTPException(404, f"unknown hero {hid}")
    run = _start_run(src, body.get("plan"), "live", _is_quick(body.get("quick"), body.get("full"), body.get("mode")), None, hid)
    return {"run_id": run.id, "id": run.id, "replay": False, "cached": False}


@app.get("/api/heroes")
async def list_heroes():
    return heroes()


@app.get("/api/qr")
async def qr():
    p = WEB / "m" / "qr.png"
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p, headers={"Cache-Control": "no-store"})


@app.post("/api/gateway/generate")
async def gateway_generate(request: Request):
    """Out-of-process callers (headless runner, bench) render through this process's single gate."""
    b = await request.json()
    try:
        return await pan.generate(b.get("image"), b["prompt"], seed=b.get("seed", 1000), seconds=b.get("seconds", 5),
                                  priority=b.get("priority", "bench"), dest=b.get("dest"), mode=b.get("mode", "rewrite"),
                                  use_cache=b.get("use_cache", True), _local=True)
    except Exception as e:
        raise HTTPException(502, f"{type(e).__name__}: {e}")


@app.get("/api/spend")
async def spend():
    return pan.status()


@app.get("/api/health")
async def health():
    return {"ok": True, "runs_live": len(orc.Run.REG), "gate": pan.GATE.status()}


@app.get("/")
async def root():
    return RedirectResponse("/stage/")


RUNS.mkdir(exist_ok=True)
for path, d in (("/stage", "stage"), ("/m", "m"), ("/wall", "wall"), ("/report", "report"),
                ("/dataset", "dataset"), ("/shared", "shared")):
    (WEB / d).mkdir(parents=True, exist_ok=True)
    app.mount(path, StaticFiles(directory=WEB / d, html=True, check_dir=False, follow_symlink=True), name=d)
app.mount("/runs", StaticFiles(directory=RUNS, follow_symlink=True), name="runs")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=os.environ.get("MURPHY_HOST", "127.0.0.1"), port=int(os.environ.get("MURPHY_PORT", 9790)),
                log_level="warning")
