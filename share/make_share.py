"""Share clip in the Murphy "engineering report" style: paper ground, ink type, hairline rules, square corners,
orange only for failure, black for held. Three stacked rows (BASELINE / PLACEBO / FIX), same photo, same seed,
each with a mono P(fail) k/n [CI] line and a flat verdict label, then an end card on paper.
Usage: python share/make_share.py <run_id> [--hazard a1] [--root DIR]
       python share/make_share.py --clips hazard.mp4 placebo.mp4 fix.mp4 [--labels broke broke held] [--out DIR] [--name x]
Writes runs/<id>/share.mp4 (1080x1350) and share_wide.mp4 (1920x1080), silent.  Importable: make_share(run_id, root)."""
import sys, json, argparse
from pathlib import Path
import cv2, numpy as np, imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PAPER, RAISED, HAIR, HAIR2 = (243, 240, 232), (251, 250, 246), (217, 213, 202), (142, 138, 128)
INK, INK2, GREY, ORANGE = (21, 20, 15), (85, 82, 74), (119, 115, 106), (217, 72, 15)
FD = ROOT / "web" / "shared" / "fonts"
_FONTS = {"cond": "barlow-condensed-800.woff2", "mono": "plex-mono-500.woff2", "mono6": "plex-mono-600.woff2",
          "ui": "inter-400.woff2", "ui5": "inter-500.woff2"}
_cache = {}


def F(kind, size):
    k = (kind, size)
    if k not in _cache:
        try: _cache[k] = ImageFont.truetype(str(FD / _FONTS[kind]), size)
        except OSError: _cache[k] = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", size)
    return _cache[k]


FPS = 24
VERDICT = {"broke": ("FAILED", ORANGE), "held": ("HELD", INK), "unclear": ("UNCLEAR", GREY)}
ENDLINE = ("The fix averts 73% of failures; a placebo 27%.", "12 real scenes.")
URL = "github.com/elsisiem/murphy-pan2"


def read_frames(path):
    cap = cv2.VideoCapture(str(path)); fr = []
    while True:
        ok, f = cap.read()
        if not ok: break
        fr.append(cv2.cvtColor(f, cv2.COLOR_BGR2RGB))
    cap.release(); return fr


def cover(frame, w, h):
    fh, fw = frame.shape[:2]; s = max(w / fw, h / fh)
    r = cv2.resize(frame, (int(round(fw * s)), int(round(fh * s))), interpolation=cv2.INTER_AREA)
    y0 = (r.shape[0] - h) // 2; x0 = (r.shape[1] - w) // 2
    return r[y0:y0 + h, x0:x0 + w]


def wrap(d, text, font, width):
    out, line = [], ""
    for wd in text.split():
        t = (line + " " + wd).strip()
        if d.textlength(t, font=font) <= width or not line: line = t
        else: out.append(line); line = wd
    return out + [line] if line else out


def tracked(d, xy, text, font, fill, track=0.08):
    """Uppercase mono label with letter spacing (the site's small caps labels)."""
    x, y = xy; sp = font.size * track
    for ch in text:
        d.text((x, y), ch, font=font, fill=fill); x += d.textlength(ch, font=font) + sp
    return x


def chip(d, x, y, text, color, size=22, right=False):
    """Flat verdict label: solid colour block, paper text, square corners."""
    f = F("mono6", size); pw, ph = int(size * .55), int(size * .32)
    tw = sum(d.textlength(c, font=f) + size * .1 for c in text) - size * .1
    w, h = int(tw + 2 * pw), int(size + 2 * ph)
    if right: x -= w
    d.rectangle([x, y, x + w, y + h], fill=color)
    tracked(d, (x + pw, y + ph - size * .12), text, f, PAPER, .1)
    return w, h


def pe(x):
    if not x or not x.get("n"): return "P(fail) n/a"
    return f"P(fail) {x['k']}/{x['n']}  [{x['lo']:.2f}, {x['hi']:.2f}]"


def render(clips, labels, out, size, titles=None, est=None, seed=None, endline=ENDLINE):
    frs = [read_frames(c) for c in clips]
    n = max(len(f) for f in frs)
    intro, hold, xfade, endn = int(.8 * FPS), int(2.6 * FPS), 8, int(3.2 * FPS)
    names = ["BASELINE", "PLACEBO", "FIX"]
    titles = titles or ["Nothing changed", "Irrelevant change", "One clause changed"]
    est = est or {}
    ests = [est.get("baseline"), est.get("placebo"), est.get("fix")]
    W, H = size; vert = H > W; M = 48 if vert else 64

    # ---------- static report sheet ----------
    base = Image.new("RGB", (W, H), PAPER); d = ImageDraw.Draw(base)
    tracked(d, (M, 44), "MURPHY", F("cond", 30), INK, .02)
    mw = tracked(d, (M, 44), "MURPHY", F("cond", 30), INK, .02)
    d.rectangle([mw + 8, 48, mw + 18, 76], fill=ORANGE)
    tracked(d, (mw + 40, 54), "FIG. 1 · CONTROLLED COUNTERFACTUAL", F("mono", 15), INK2, .1)
    d.text((M, 96), "Murphy — counterfactual risk analysis on PAN 2", font=F("cond", 54 if vert else 64), fill=INK)
    d.text((M, 166 if vert else 176), "Same photo, same seeds, one clause changed.", font=F("ui", 30 if vert else 32), fill=INK2)
    top = 226 if vert else 246
    d.line([M, top, W - M, top], fill=INK, width=2)
    boxes, cols = [], []
    if vert:
        foot = 56; rowh = (H - top - foot) // 3; colw = 372; vx = M + colw; vw = W - M - vx
        vh = min(int(vw * 9 / 16), rowh - 40)
        for i in range(3):
            y = top + i * rowh
            if i: d.line([M, y, W - M, y], fill=HAIR, width=1)
            boxes.append((vx, y + (rowh - vh) // 2, vw, vh)); cols.append((M, y + (rowh - vh) // 2, colw - 28))
        fy = H - foot + 18
    else:
        gap = 32; cw = (W - 2 * M - 2 * gap) // 3; vh = int(cw * 9 / 16)
        for i in range(3):
            x = M + i * (cw + gap); y = top + 40
            boxes.append((x, y + 150, cw, vh)); cols.append((x, y, cw))
        fy = H - 56
        d.line([M, fy - 18, W - M, fy - 18], fill=HAIR, width=1)
    verdict_pos = []
    for i, (cx, cy, cwid) in enumerate(cols):
        # lettered square + small mono name
        sq = 30; fill = INK if i != 1 else GREY
        d.rectangle([cx, cy, cx + sq, cy + sq], fill=fill)
        d.text((cx + sq / 2, cy + sq / 2 + 1), "ABC"[i], font=F("mono6", 17), fill=PAPER, anchor="mm")
        tracked(d, (cx + sq + 14, cy + 5), names[i], F("mono", 17), INK2, .12)
        ty = cy + sq + 18; tf = F("cond", 40 if vert else 44)
        for ln in wrap(d, titles[i], tf, cwid)[:2]:
            d.text((cx, ty), ln, font=tf, fill=INK); ty += int(tf.size * 1.08)
        ty += 10
        d.text((cx, ty), pe(ests[i]), font=F("mono", 19), fill=INK)
        sd = f"seed {seed} shown" if seed is not None else "same seed"
        nn = (ests[i] or {}).get("n")
        d.text((cx, ty + 30), sd + (f" · {nn} seeds judged" if nn else ""), font=F("mono", 15), fill=GREY)
        verdict_pos.append((cx, ty + 66) if vert else (cx + cwid, cy))
    for (x, y, bw, bh) in boxes:
        d.rectangle([x - 1, y - 1, x + bw, y + bh], outline=HAIR2, width=1)
    foot_txt = "SIMULATED ON PAN 2 · NOT A SAFETY ASSESSMENT"
    tracked(d, (M, fy), foot_txt, F("mono", 14), GREY, .1)
    uf = F("mono", 15); d.text((W - M - d.textlength(URL, font=uf), fy - 1), URL, font=uf, fill=INK2)

    # ---------- end card ----------
    end = Image.new("RGB", (W, H), PAPER); e = ImageDraw.Draw(end)
    mw = tracked(e, (M, 44), "MURPHY", F("cond", 30), INK, .02); e.rectangle([mw + 8, 48, mw + 18, 76], fill=ORANGE)
    big = F("cond", 92 if vert else 104); lines = wrap(e, endline[0], big, W - 2 * M)
    lh = int(big.size * 1.04); y = H // 2 - (len(lines) * lh) // 2 - 70
    e.line([M, y - 36, W - M, y - 36], fill=INK, width=2)
    for ln in lines: e.text((M, y), ln, font=big, fill=INK); y += lh
    e.text((M, y + 34), endline[1], font=F("ui5", 40), fill=INK2)
    e.line([M, y + 112, W - M, y + 112], fill=HAIR, width=1)
    tracked(e, (M, y + 138), "PLACEBO-CONTROLLED · SAME PHOTO, SAME SEEDS · PAN 2", F("mono", 17), GREY, .1)
    e.text((M, H - 110), URL, font=F("mono6", 34), fill=INK)
    e.text((M, H - 62), "murphy-pan2.fly.dev/stage", font=F("mono", 20), fill=INK2)

    # ---------- frames ----------
    w = imageio_ffmpeg.write_frames(str(out), (W, H), fps=FPS, codec="libx264", pix_fmt_in="rgb24",
                                    macro_block_size=2, quality=8, output_params=["-an", "-movflags", "+faststart"])
    w.send(None)
    total = intro + n + hold + xfade + endn
    for t in range(total):
        k = min(max(0, t - intro), n - 1)
        img = base.copy(); dd = ImageDraw.Draw(img)
        show = t >= intro + n - int(.4 * FPS)
        for i, (x, y, bw, bh) in enumerate(boxes):
            f = frs[i][min(k, len(frs[i]) - 1)]
            img.paste(Image.fromarray(cover(f, bw, bh)), (x, y))
            if show and labels[i]:
                txt, col = VERDICT.get(labels[i], VERDICT["unclear"])
                bwid = 4 if labels[i] == "broke" else 3
                dd.rectangle([x - bwid, y - bwid, x + bw + bwid - 1, y + bh + bwid - 1], outline=col, width=bwid)
                vx, vy = verdict_pos[i]
                chip(dd, vx, vy, txt, col, 22, right=not vert)
        if t >= intro + n + hold:
            a = min(1.0, (t - intro - n - hold + 1) / xfade)
            img = Image.blend(img, end, a)
        w.send(np.asarray(img))
    w.close()
    return out


def _record(run_id, root, hazard):
    rd = root / "runs" / run_id
    run = json.load(open(rd / "run.json"))
    from dataset.export import normalize
    recs = normalize(run, rd / "run.json", root)
    if hazard: recs = [r for r in recs if r["hazard_id"] == hazard] or recs
    recs.sort(key=lambda r: (r.get("tier") != "verified", not (r["arms"].get("fix") and r["arms"].get("placebo"))))
    recs = [x for x in recs if all(x["arms"].get(a, {}).get("_vid") for a in ("hazard", "placebo", "fix"))] or recs
    return run, rd, recs[0]


def make_share(run_id, root=None, hazard=None):
    root = Path(root or ROOT)
    run, rd, r = _record(run_id, root, hazard)
    hid = r["hazard_id"]; aid = hid.split("_")[0]
    clips = [r["arms"][a]["_vid"] for a in ("hazard", "placebo", "fix")]
    labels = [{"failure": "broke", "success": "held"}.get(r["arms"][a]["label"], "unclear") for a in ("hazard", "placebo", "fix")]
    # prefer the run's own per-hazard estimates (k/n over judged seeds, Wilson CI)
    ests = (run.get("estimates") or {}).get(hid) or (run.get("estimates") or {}).get(aid) or {}
    rest = r.get("estimates") or {}
    est = {"baseline": ests.get("baseline") or rest.get("baseline"), "placebo": ests.get("placebo") or rest.get("placebo"),
           "fix": ests.get("fix") or ests.get("userfix") or rest.get("fix") or rest.get("userfix")}
    fx = run.get("fix") if isinstance(run.get("fix"), dict) else {}
    mine = fx.get("hazard_id") in (hid, aid)
    fixl = (fx.get("fix") or {}).get("label") if mine else None
    placl = (fx.get("placebo") or {}).get("label") if mine else None
    titles = ["Nothing changed", placl or "Irrelevant change", fixl or "One clause changed"]
    seed = None
    m = run.get("arms") or {}
    vid = Path(str(clips[0])).stem
    if vid in m: seed = m[vid].get("seed")
    render(clips, labels, rd / "share.mp4", (1080, 1350), titles, est, seed)
    render(clips, labels, rd / "share_wide.mp4", (1920, 1080), titles, est, seed)
    return rd / "share.mp4"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("run_id", nargs="?"); ap.add_argument("--root"); ap.add_argument("--hazard")
    ap.add_argument("--clips", nargs=3); ap.add_argument("--labels", nargs=3, default=["broke", "broke", "held"])
    ap.add_argument("--out", default="."); ap.add_argument("--name", default="share")
    a = ap.parse_args()
    if a.clips:
        o = Path(a.out); o.mkdir(parents=True, exist_ok=True)
        render(a.clips, a.labels, o / f"{a.name}.mp4", (1080, 1350)); render(a.clips, a.labels, o / f"{a.name}_wide.mp4", (1920, 1080))
    else:
        print(make_share(a.run_id, a.root, a.hazard))
