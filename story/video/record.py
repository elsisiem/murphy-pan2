"""Unattended demo-video recorder: one headless Chromium, one tab, CDP screenshots -> mp4.

  /home/hatem/pan2hack/venv/bin/python -I story/video/record.py --run <hero_run_id> [--base http://127.0.0.1:9790]
        [--shots story/video/shots.json] [--out story/video/murphy_demo.mp4] [--fps 24]

Each shot = {"url": "/stage/?run={RUN}&speed=2", "seconds": 10, "caption": "...", "card": optional title text,
             "scroll": optional px/s for long pages}. Frames are grabbed as fast as CDP allows (~5-10 fps),
timestamped, then resampled to a constant fps and captions are burned in with PIL. Needs websocket-client
(pip) and imageio-ffmpeg (bundled ffmpeg). RAM-light: one browser, one tab, closed at the end.
"""
import argparse, base64, io, json, os, shutil, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg
import websocket

HERE = Path(__file__).resolve().parent
FONTS = HERE.parent / "deck" / "fonts"   # woff2 not loadable by PIL; fall back to DejaVu
W, H = 1920, 1080
INK, PAPER, AMBER = (13, 13, 15), (242, 238, 230), (255, 176, 0)


def font(size, bold=False):
    for p in ("/usr/share/fonts/truetype/ibm-plex/IBMPlexMono-Medium.ttf",
              "/usr/share/fonts/opentype/ibm-plex/IBMPlexMono-Medium.otf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf" if bold else
              "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


class Tab:
    def __init__(self, port=9799):
        exe = shutil.which("chromium") or shutil.which("google-chrome")
        self.tmp = tempfile.mkdtemp(prefix="murphy-rec-")
        self.p = subprocess.Popen([exe, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
                                   f"--remote-debugging-port={port}", f"--user-data-dir={self.tmp}",
                                   f"--window-size={W},{H}", "--autoplay-policy=no-user-gesture-required",
                                   "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(50):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json"))
                ws = next(t["webSocketDebuggerUrl"] for t in tabs if t.get("type") == "page")
                break
            except Exception:
                time.sleep(0.2)
        else:
            raise SystemExit("chromium did not start")
        self.ws = websocket.create_connection(ws, timeout=30, suppress_origin=True)
        self.i = 0
        self.cmd("Emulation.setDeviceMetricsOverride", width=W, height=H, deviceScaleFactor=1, mobile=False)

    def cmd(self, method, **params):
        self.i += 1
        self.ws.send(json.dumps({"id": self.i, "method": method, "params": params}))
        while True:
            m = json.loads(self.ws.recv())
            if m.get("id") == self.i:
                return m.get("result", {})

    def goto(self, url):
        self.cmd("Page.navigate", url=url)
        time.sleep(1.5)

    def shot(self):
        r = self.cmd("Page.captureScreenshot", format="jpeg", quality=82)
        return Image.open(io.BytesIO(base64.b64decode(r["data"]))).convert("RGB")

    def scroll(self, y):
        self.cmd("Runtime.evaluate", expression=f"window.scrollTo(0,{int(y)})")

    def close(self):
        try:
            self.ws.close()
        finally:
            self.p.terminate()
            try:
                self.p.wait(5)
            except Exception:
                self.p.kill()
            shutil.rmtree(self.tmp, ignore_errors=True)


def card(text, sub=""):
    im = Image.new("RGB", (W, H), INK)
    d = ImageDraw.Draw(im)
    f1, f2 = font(88, True), font(38)
    y = max(120, H // 2 - 80 - 30 * (sub.count("\n") + 1 if sub else 0))
    for line in text.split("\n"):
        d.text((140, y), line, font=f1, fill=PAPER)
        y += 104
    for i, line in enumerate(sub.split("\n") if sub else []):
        d.text((140, y + 30), line, font=f2, fill=AMBER if i == 0 else PAPER)
        y += 54
    d.rectangle((140, y + 110, 180, y + 160), fill=AMBER)  # the cursor block
    return im


def caption(im, text):
    if not text:
        return im
    im = im.copy()
    d = ImageDraw.Draw(im, "RGBA")
    size = 40
    f = font(size)
    while d.textlength(text, font=f) > W - 160 and size > 26:  # shrink long captions to fit one line
        size -= 2; f = font(size)
    tw = d.textlength(text, font=f)
    x, y = (W - tw) / 2, H - 230
    d.rectangle((x - 28, y - 18, x + tw + 28, y + 58), fill=(13, 13, 15, 220))
    d.rectangle((x - 28, y - 18, x - 20, y + 58), fill=AMBER)
    d.text((x, y), text, font=f, fill=PAPER)
    return im


def record(shots, base, run, out, fps):
    tab = None
    frames_total = 0
    w = imageio_ffmpeg.write_frames(str(out), (W, H), fps=fps, codec="libx264", quality=8,
                                    macro_block_size=8)
    w.send(None)
    try:
        for s in shots:
            secs, cap = float(s["seconds"]), s.get("caption", "")
            if s.get("card"):
                im = caption(card(s["card"], s.get("sub", "")), cap).tobytes()
                for _ in range(int(secs * fps)):
                    w.send(im)
                frames_total += int(secs * fps)
                continue
            if tab is None:
                tab = Tab()
            url = base + s["url"].replace("{RUN}", run)
            tab.goto(url)
            grabbed, t0 = [], time.time()
            while (t := time.time() - t0) < secs:
                if s.get("scroll"):
                    tab.scroll(t * s["scroll"])
                grabbed.append((t, tab.shot()))
            print(f"{s['url'][:50]:50s} {len(grabbed)} grabs / {secs:.0f}s", flush=True)
            n, j = int(secs * fps), 0
            for k in range(n):  # resample to constant fps: latest grab at or before k/fps
                tk = k / fps
                while j + 1 < len(grabbed) and grabbed[j + 1][0] <= tk:
                    j += 1
                if k == 0 or grabbed[j][0] != getattr(record, "_last", None):
                    frame = caption(grabbed[j][1].resize((W, H)), cap).tobytes()
                    record._last = grabbed[j][0]
                w.send(frame)
            frames_total += n
    finally:
        w.close()
        if tab:
            tab.close()
    print("wrote", out, f"{frames_total / fps:.1f}s")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--base", default="http://127.0.0.1:9790")
    ap.add_argument("--shots", default=str(HERE / "shots.json"))
    ap.add_argument("--out", default=str(HERE / "murphy_demo.mp4"))
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--only", type=int, help="record only shot #i (0-based) for a quick check")
    a = ap.parse_args()
    shots = json.loads(Path(a.shots).read_text())
    if a.only is not None:
        shots = [shots[a.only]]
    record(shots, a.base.rstrip("/"), a.run, Path(a.out), a.fps)
