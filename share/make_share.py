"""Share clip: three trial rows (BASELINE / PLACEBO / CONTROL) synced, with P(failure) estimates, per-clip verdicts, tier label, end card.
Usage: python share/make_share.py <run_id> [--hazard a1] [--root DIR]
       python share/make_share.py --clips hazard.mp4 placebo.mp4 fix.mp4 [--tier verified] [--labels broke broke held] [--out DIR] [--name x]
Writes runs/<id>/share.mp4 (1080x1350) and share_wide.mp4 (1920x1080).  Importable: make_share(run_id, root)."""
import sys, json, argparse, math
from pathlib import Path
import cv2, numpy as np, imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
INK, PAPER, AMBER, RED, GREEN, GREY = (13, 13, 15), (242, 238, 230), (255, 176, 0), (255, 59, 48), (43, 213, 118), (138, 138, 143)
FB = "/usr/share/fonts/truetype/liberation/LiberationSansNarrow-Bold.ttf"
FM = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
F = lambda p, s: ImageFont.truetype(p, s)
FPS = 24
TIERC = {"verified": GREEN, "inconclusive": AMBER, "broken": RED}
LABC = {"broke": RED, "held": GREEN, "unclear": GREY}


def read_frames(path):
    cap = cv2.VideoCapture(str(path)); fr = []
    while True:
        ok, f = cap.read()
        if not ok: break
        fr.append(cv2.cvtColor(f, cv2.COLOR_BGR2RGB))
    cap.release(); return fr


def stamp(img, text, color, cx, cy, size, angle=0):
    font = F(FB, size); d = ImageDraw.Draw(img)
    w = d.textlength(text, font=font); h = size
    pad = size // 5
    layer = Image.new("RGBA", (int(w + 4 * pad), int(h + 3 * pad)), (0, 0, 0, 0)); ld = ImageDraw.Draw(layer)
    ld.rectangle([pad // 2, pad // 2, layer.width - pad // 2, layer.height - pad // 2], outline=color + (255,), width=max(3, size // 12), fill=INK + (200,))
    ld.text((2 * pad, pad // 2), text, font=font, fill=color + (255,))
    layer = layer.rotate(angle, expand=True, resample=Image.BICUBIC)
    img.paste(layer, (int(cx - layer.width / 2), int(cy - layer.height / 2)), layer)


def fit(frame, w, h):
    return cv2.resize(frame, (w, h), interpolation=cv2.INTER_AREA)


def render(clips, labels, tier, out, size, scene_name="", est=None):
    frs = [read_frames(c) for c in clips]
    n = max(len(f) for f in frs); hold = int(1.6 * FPS); endn = int(2.6 * FPS)
    names = ["BASELINE", "PLACEBO", "CONTROL"]
    def pe(x):
        return "" if not x or not x.get("n") else f"P(fail) {x['k']}/{x['n']} = {x['p']:.2f}  [{x['lo']:.2f}, {x['hi']:.2f}]"
    est = est or {}
    subs = [pe(est.get("baseline")) or "original photo", (pe(est.get("placebo")) + " · " if est.get("placebo") else "") + "irrelevant change",
            (pe(est.get("fix")) + " · " if est.get("fix") else "") + "one changed clause"]
    W, H = size
    vert = H > W
    if vert:
        hh = 150; rowh = (H - hh) // 3; vh = rowh - 20; vw = int(vh * 16 / 9); vx = W - vw - 12
        boxes = [(vx, hh + i * rowh + 10, vw, vh) for i in range(3)]
    else:
        hh = 150; cw = (W - 4 * 20) // 3; vh = int(cw * 9 / 16)
        boxes = [(20 + i * (cw + 20), hh + (H - hh - vh) // 2, cw, vh) for i in range(3)]
    w = imageio_ffmpeg.write_frames(str(out), (W, H), fps=FPS, codec="libx264", pix_fmt_in="rgb24", macro_block_size=2, quality=7)
    w.send(None)
    base = Image.new("RGB", (W, H), INK); bd = ImageDraw.Draw(base)
    for x in range(-H, W, 28):  # hazard tape divider
        bd.polygon([(x, hh - 8), (x + 14, hh - 8), (x + 14 + 6, hh - 2), (x + 6, hh - 2)], fill=AMBER)
    bd.text((24, 22), "MURPHY", font=F(FB, 78), fill=AMBER)
    bd.text((24 + bd.textlength("MURPHY ", font=F(FB, 78)) + 6, 44), "counterfactual risk analysis", font=F(FM, 20 if vert else 24), fill=GREY)
    bd.text((24, 108), "SAME PHOTO · SAME SEED · ONE CHANGED CLAUSE  ·  SIMULATED, PAN 2", font=F(FM, 18), fill=GREY)
    for i, (x, y, bw, bh) in enumerate(boxes):
        if vert:
            tx = 24; ty = y + 8
            bd.text((tx, ty), names[i], font=F(FB, 40), fill=PAPER if i != 1 else GREY)
            for j, part in enumerate(subs[i].split(" · ")):
                bd.text((tx, ty + 50 + 22 * j), part, font=F(FM, 15), fill=GREY)
        else:
            bd.text((x, y - 84), names[i], font=F(FB, 46), fill=PAPER if i != 1 else GREY)
            bd.text((x, y - 30), subs[i], font=F(FM, 16), fill=GREY)
    total = n + hold + endn
    for t in range(total):
        img = base.copy()
        if t < n + hold:
            k = min(t, n - 1); prog = t / max(1, n - 1)
            for i, (x, y, bw, bh) in enumerate(boxes):
                f = frs[i][min(k, len(frs[i]) - 1)]
                img.paste(Image.fromarray(fit(f, bw, bh)), (x, y))
                if t >= n - int(1.2 * FPS) and labels[i]:
                    sz = 60 if vert else 56
                    cx = (24 + 330 // 2 + 20) if vert else x + bw // 2
                    cy = (y + bh // 2 + 60) if vert else y + bh // 2
                    if vert: cx = 24 + 150; cy = y + bh - 62
                    stamp(img, labels[i].upper(), LABC[labels[i]], cx if vert else x + bw // 2, cy, sz)
            if tier and t >= n + 6:
                stamp(img, tier.upper(), TIERC.get(tier, AMBER), W - 190 if vert else W // 2, 70 if vert else H - 90, 62 if vert else 90)
        else:
            d = ImageDraw.Draw(img); d.rectangle([0, 0, W, H], fill=INK)
            e = t - n - hold; a = min(1, e / 10)
            c = lambda col: tuple(int(v * a) for v in col)
            d.text((W // 2, H // 2 - 80), "MURPHY", font=F(FB, 160), fill=c(AMBER), anchor="mm")
            d.text((W // 2, H // 2 + 40), "built on PAN 2 · Reactor", font=F(FM, 34), fill=c(PAPER), anchor="mm")
            d.text((W // 2, H // 2 + 110), "Counterfactual risk analysis on a world model.", font=F(FM, 24), fill=c(GREY), anchor="mm")
            if (e // 12) % 2 == 0: d.rectangle([W // 2 + 190, H // 2 - 40, W // 2 + 215, H // 2 - 8], fill=c(AMBER)) if False else None
        w.send(np.asarray(img))
    w.close()


def pick_hazard(run, want=None):
    from dataset.export import normalize
    recs = normalize(run, "/nonexistent/run.json", None)
    if want: recs = [r for r in recs if r["hazard_id"] == want] or recs
    recs.sort(key=lambda r: (r.get("tier") != "verified", not (r["arms"].get("fix") and r["arms"].get("placebo"))))
    return recs[0] if recs else None


def make_share(run_id, root=None, hazard=None):
    root = Path(root or Path(__file__).resolve().parent.parent); rd = root / "runs" / run_id
    run = json.load(open(rd / "run.json"))
    from dataset.export import normalize
    recs = normalize(run, rd / "run.json", root)
    if hazard: recs = [r for r in recs if r["hazard_id"] == hazard] or recs
    recs.sort(key=lambda r: (r.get("tier") != "verified", not (r["arms"].get("fix") and r["arms"].get("placebo"))))
    recs = [x for x in recs if all(x["arms"].get(a, {}).get("_vid") for a in ("hazard", "placebo", "fix"))] or recs
    r = recs[0]
    clips = [r["arms"][a]["_vid"] for a in ("hazard", "placebo", "fix")]
    labels = [{"failure": "broke", "success": "held"}.get(r["arms"][a]["label"], "unclear") for a in ("hazard", "placebo", "fix")]
    est = r.get("estimates") or {}
    est = {"baseline": est.get("baseline"), "placebo": est.get("placebo"), "fix": est.get("fix") or est.get("userfix")}
    render(clips, labels, r.get("tier"), rd / "share.mp4", (1080, 1350), est=est)
    render(clips, labels, r.get("tier"), rd / "share_wide.mp4", (1920, 1080), est=est)
    return rd / "share.mp4"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("run_id", nargs="?"); ap.add_argument("--root"); ap.add_argument("--hazard")
    ap.add_argument("--clips", nargs=3); ap.add_argument("--tier"); ap.add_argument("--labels", nargs=3, default=["broke", "broke", "held"])
    ap.add_argument("--out", default="."); ap.add_argument("--name", default="share")
    a = ap.parse_args()
    if a.clips:
        o = Path(a.out); o.mkdir(parents=True, exist_ok=True)
        render(a.clips, a.labels, a.tier, o / f"{a.name}.mp4", (1080, 1350)); render(a.clips, a.labels, a.tier, o / f"{a.name}_wide.mp4", (1920, 1080))
    else:
        print(make_share(a.run_id, a.root, a.hazard))
