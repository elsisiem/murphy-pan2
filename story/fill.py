"""Render story/deck/template.html -> story/deck/index.html (+ murphy_deck.pdf).

Usage (from repo root):
  /home/hatem/pan2hack/venv/bin/python -I story/fill.py [--metrics PATH] [--run RUN_ID]
        [--hazard-arm A --placebo-arm A --fix-arm A] [--no-pdf]

Sources, in increasing priority:
  1. built-in defaults (test frames, e2e-site-1 hazards)
  2. metrics.json  (web/report/metrics.json, else bench/metrics.json)  -- only with --metrics or if FROZEN
  3. --run <id>    (runs/<id>/run.json: frames, labels, prompts, critic)
  4. story/numbers.json  (manual overrides: any {{KEY}}; or BASE_K/BASE_N, PLA_K/PLA_N, FIXP_K/FIXP_N
                          to compute P + Wilson CI + seed dots)
Anything still unfilled renders as an amber TODO chip, so gaps are visible in the PDF.
"""
import argparse, html, json, math, re, shutil, subprocess, sys
from pathlib import Path

STORY = Path(__file__).resolve().parent
REPO = STORY.parent
DECK = STORY / "deck"
IMG = DECK / "img"
FRAME_IDX = (0, 2, 3, 5)


def esc(s):
    return html.escape(str(s))


def clip(s, n=230):
    s = str(s)
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + " …"


def wilson(k, n, z=1.96):
    if not n:
        return 0.0, 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0.0, c - h), min(1.0, c + h)


def dots(verdicts):
    m = {"broke": "b", "failed": "b", "failure": "b", "held": "h", "success": "h"}
    return "".join(f'<i class="{m.get(str(v).lower(), "")}"></i>' for v in verdicts)


def frames_row(prefix):
    out = []
    for i in FRAME_IDX:
        p = IMG / f"{prefix}_{i}.jpg"
        out.append(f'<img src="img/{p.name}" alt="">' if p.exists() else '<div class="ph">frame pending</div>')
    return "".join(out)


def placebo_placeholder():
    return "".join('<div class="ph">placebo clip<br>from hero run</div>' for _ in FRAME_IDX)


def crop_last(sheet, out):
    """Bottom-right quadrant of a 2x2 test sheet = last frame."""
    if out.exists() or not sheet.exists():
        return
    try:
        from PIL import Image
        im = Image.open(sheet)
        w, h = im.size
        im.crop((w // 2, h // 2, w, h)).convert("RGB").save(out, quality=88)
    except Exception as e:  # noqa
        print("crop failed", sheet, e, file=sys.stderr)


def attacks_block(run):
    atk = run.get("attacks") or []
    pins = "".join(
        f'<div class="pin" style="left:{a["pin"]["x"]*100:.1f}%;top:{a["pin"]["y"]*100:.1f}%"><span>{i+1}</span></div>'
        for i, a in enumerate(atk) if a.get("pin"))
    laws = " ".join(f'<b style="color:var(--amber)">{i+1}</b> {esc(a.get("target", ""))}.' for i, a in enumerate(atk))
    return pins, laws


def defaults():
    v = {}
    IMG.mkdir(parents=True, exist_ok=True)
    crop_last(IMG / "warehouse_hazard2_sheet.png", IMG / "dom1.jpg")
    crop_last(IMG / "warehouse_fix_sheet.png", IMG / "dom2.jpg")
    v["ROW_HAZARD"] = frames_row("trial_hazard")
    v["ROW_FIX"] = frames_row("trial_fix")
    v["ROW_PLACEBO"] = frames_row("trial_placebo") if (IMG / "trial_placebo_0.jpg").exists() else placebo_placeholder()
    v["BASE_LABEL"] = "a loose board on the edge of the plank"
    v["FIX_LABEL"] = "the board tied to the scaffold with thick rope"
    v["PLACEBO_LABEL"] = "the same loose board, painted red"
    v["DIFF_FROM"] = "a loose board lying on the edge of the plank"
    v["DIFF_TO"] = "a board that is tied to the scaffold with thick rope"
    v["TOLD"] = esc("The worker sitting on the upper scaffold plank stands up and steps sideways, and his foot kicks "
                    "a loose board lying on the edge of the plank. The camera stays where it is.")
    rj = REPO / "runs" / "e2e-site-1" / "run.json"
    if rj.exists():
        v["PINS"], v["LAWS"] = attacks_block(json.loads(rj.read_text()))
    pu = REPO / "PUBLIC_URL"
    if pu.exists() and pu.read_text().strip():
        v["PUBLIC_URL"] = esc(pu.read_text().strip())
    v["TEAM"] = "Hatem · built with a fleet of Claude agents"
    v["LIVE_CLIPS"] = "23"
    return v


def from_metrics(path):
    m = json.loads(Path(path).read_text())
    v = {}

    def kn(key, pre):
        x = m.get(key)
        if isinstance(x, dict) and "n" in x:
            v[pre + "_K"], v[pre + "_N"] = x["k"], x["n"]
            pct = x.get("pct", 100 * x["rate"] if "rate" in x else None)
            if pct is not None:
                v[pre + "_PCT"] = f'{pct:.0f}'
    for key, pre in (("break", "BREAK"), ("break_rate", "BREAK"), ("fix_averted", "FIX"), ("placebo_averted", "PLA"),
                     ("verified", "VERIFIED"), ("verified_rate", "VERIFIED"), ("robust", "ROBUST"), ("robust_rate", "ROBUST"),
                     ("caption_video_disagreement", "CAPDIS"), ("critic_ab_agreement", "AGREE")):
        kn(key, pre)
    if isinstance(m.get("critic_ab_agreement"), dict):
        m.setdefault("critic_agree", m["critic_ab_agreement"])
        if "cohen_kappa" in m["critic_ab_agreement"]:
            m.setdefault("kappa", m["critic_ab_agreement"]["cohen_kappa"])
    for k, dst in (("scenes", "SCENES"), ("clips", "CLIPS"), ("hazards", "HAZARDS"), ("generated", "GENERATED")):
        if k in m:
            v[dst] = m[k]
    if "effect_pp" in m:
        v["EFFECT_PP"] = f'{m["effect_pp"]:.0f}'
    cd = m.get("caption_disagree")
    if isinstance(cd, dict):
        v["CAPDIS_PCT"] = f'{cd["pct"]:.0f}'
    kap = m.get("kappa", m.get("critic_kappa"))
    ca = m.get("critic_agree")
    if kap is not None:
        v["KAPPA"] = f"κ {float(kap):.2f}"
        if isinstance(ca, dict):
            v["AGREE_NOTE"] = f'Cohen\'s κ · raw agreement {ca["k"]}/{ca["n"]} ({100*ca["k"]/ca["n"]:.0f}%)'
        else:
            v["AGREE_NOTE"] = "Cohen's κ, two blind critics"
    elif isinstance(ca, dict):
        v["KAPPA"] = f'{ca["pct"]:.0f}%'
        v["AGREE_NOTE"] = f'raw agreement, {ca["k"]}/{ca["n"]} clips'
    v["REPORT_NOTE"] = esc(m.get("note", "Placebo = an irrelevant attribute change on the same seeds; it measures how often "
                                      "seed noise alone looks like a fix. Reported as measured, including failures."))
    return v


def from_run(rid, arms_cli):
    """v3 run.json: estimates / effects / jha.json; falls back to v2 trials."""
    d = REPO / "runs" / rid
    run = json.loads((d / "run.json").read_text())
    v = {}
    hid = run.get("headline") or "a1"
    est = (run.get("estimates") or {}).get(hid, {})
    pick = {"baseline": "broke", "placebo": "broke", "fix": "held"}
    names = {}
    for role, want in pick.items():
        seeds = (est.get(role) or {}).get("seeds") or []
        hit = next((x["arm"] for x in seeds if x.get("verdict") == want), seeds[0]["arm"] if seeds else None)
        if hit:
            names[role] = hit
    for role, key in (("hazard", "baseline"), ("placebo", "placebo"), ("fix", "fix")):
        if arms_cli.get(role):
            names[key] = arms_cli[role]
    pref = {"baseline": "trial_hazard", "placebo": "trial_placebo", "fix": "trial_fix"}
    row = {"baseline": "ROW_HAZARD", "placebo": "ROW_PLACEBO", "fix": "ROW_FIX"}
    for role, arm in names.items():
        ok = 0
        for i in range(6):
            src = d / "frames" / f"{arm}_{i}.jpg"
            if src.exists():
                shutil.copy(src, IMG / f"{pref[role]}_{i}.jpg"); ok += 1
        print(f"frames {role} <- {arm}: {ok}")
        if ok:
            v[row[role]] = frames_row(pref[role])
    for role, key in (("baseline", "BASE"), ("placebo", "PLA"), ("fix", "FIX")):
        e = est.get(role)
        if e and e.get("n"):
            v[f"P_{key}"] = f'{e["k"]}/{e["n"]}'
            v[f"CI_{key}"] = f'[{e["lo"]:.2f}, {e["hi"]:.2f}]'
            v[f"DOTS_{key}"] = dots([x.get("verdict") for x in e.get("seeds", [])])
    eff = (run.get("effects") or {}).get(f"{hid}:fix") or {}
    if "effect" in eff:
        v["EFFECT"] = f'{eff["effect"]:+.2f} [{eff["lo"]:+.2f}, {eff["hi"]:+.2f}]'
    if run.get("tier"):
        v["TIER"] = esc(str(run["tier"]).upper())
    if (d / "photo.jpg").exists():
        shutil.copy(d / "photo.jpg", IMG / "murphy_photo.jpg")
    v["PINS"], v["LAWS"] = attacks_block(run)
    t = next((x for x in (run.get("trials") or []) if x.get("hazard_id", x.get("attack_id")) == hid), {})
    if t.get("fix"):
        v["FIX_LABEL"] = esc(t["fix"].get("label", "")); v["DIFF_TO"] = esc(t["fix"].get("changed_fact", ""))
    if t.get("placebo"):
        v["PLACEBO_LABEL"] = esc(t["placebo"].get("label", ""))
    atk = next((a for a in run.get("attacks", []) if a.get("id") == hid), {})
    if atk:
        v["DIFF_FROM"] = esc(atk.get("fragile_fact", "")); v["BASE_LABEL"] = v["DIFF_FROM"]
        v["TOLD"] = esc(atk.get("cause_prompt", ""))
    ba = (run.get("arms") or {}).get(names.get("baseline", ""), {})
    if ba.get("pan2_predicted"):
        v["PREDICTED"] = esc(clip(ba["pan2_predicted"]))
    crit = ba.get("critic") or {}
    if isinstance(crit, dict) and crit.get("what_happened"):
        v["CRITIC_SAW"] = esc(clip(crit["what_happened"], 200) + (f' (frames {crit.get("evidence_frames")})' if crit.get("evidence_frames") else ""))
    jp = d / "jha.json"
    if jp.exists():
        j = json.loads(jp.read_text())
        ctl = {c["hazard_id"]: c for c in j.get("controls", [])}
        rows = []
        for hz in sorted(j.get("hazards", []), key=lambda x: x.get("rank", 9)):
            c = ctl.get(hz["hazard_id"], {})
            eff_s = f'{c["effect"]:+.2f} [{c["effect_ci"][0]:+.2f}, {c["effect_ci"][1]:+.2f}] {str(c.get("tier","")).upper()}' if c.get("effect") is not None else "not tested"
            rows.append(f'<tr><td class="num">{hz.get("rank","")}</td><td><b>{esc(hz.get("target",""))}</b><br>{esc(hz.get("trigger",""))}</td>'
                        f'<td class="num">{hz["k"]}/{hz["n"]} [{hz["lo"]:.2f}, {hz["hi"]:.2f}]</td><td class="num">{hz.get("severity","")}</td>'
                        f'<td>{esc(c.get("control","—"))}<br><span class="small">{esc(c.get("control_class",""))}</span></td>'
                        f'<td class="num">{esc(eff_s)}</td><td class="num">{len(hz.get("evidence",[]))} clips</td></tr>')
        if rows:
            v["JHA_ROWS"] = "".join(rows)
    ev = run.get("evaluation") or {}
    cv = ev.get("caption_vs_video") or {}
    return v


def from_numbers(path):
    n = json.loads(Path(path).read_text())
    v = {k: (str(x) if not isinstance(x, (list, dict)) else x) for k, x in n.items()}
    for pre, key in (("BASE", "BASE"), ("PLA", "PLA"), ("FIXP", "FIX")):
        if f"{pre}_K" in n and f"{pre}_N" in n:
            k, N = int(n[f"{pre}_K"]), int(n[f"{pre}_N"])
            p, lo, hi = wilson(k, N)
            v[f"P_{key}"] = f"{k}/{N}"
            v[f"CI_{key}"] = f"[{lo:.2f}, {hi:.2f}]"
            v.setdefault(f"DOTS_{key}", dots(["broke"] * k + ["held"] * (N - k)))
    if isinstance(n.get("JHA"), list):  # [{hazard, p, sev, control, hier, effect, evidence}]
        rows = []
        for i, r in enumerate(n["JHA"], 1):
            rows.append(f'<tr><td class="num">{i}</td><td><b>{esc(r.get("hazard",""))}</b></td><td class="num">{esc(r.get("p",""))}</td>'
                        f'<td class="num">{esc(r.get("sev",""))}</td><td>{esc(r.get("control",""))}<br><span class="small">{esc(r.get("hier",""))}</span></td>'
                        f'<td class="num">{esc(r.get("effect",""))}</td><td class="num">{esc(r.get("evidence",""))}</td></tr>')
        v["JHA_ROWS"] = "".join(rows)
    for lvl in ("B1", "B2", "B3", "F1", "F2", "F3"):  # sweep cells: "2/2 failed" -> class f; "0/2" held -> ok
        val = v.get(f"SW_{lvl}")
        if val and f"SW_{lvl}C" not in v:
            v[f"SW_{lvl}C"] = "f" if re.search(r"fail", val, re.I) else "ok"
    v.pop("JHA", None)
    return {k: x for k, x in v.items() if isinstance(x, str)}


def render(vals):
    s = (DECK / "template.html").read_text()
    todo = set()

    def rep(m):
        k = m.group(1)
        if k in vals:
            return str(vals[k])
        todo.add(k)
        if k.endswith("C") and k.startswith("SW_"):
            return ""
        if k == "JHA_ROWS":
            return '<tr><td colspan="7"><span class="todo">JHA rows from hero run</span></td></tr>'
        if k.startswith("DOTS_"):
            return ""
        return f'<span class="todo">{k}</span>'
    out = re.sub(r"\{\{([A-Z0-9_]+)\}\}", rep, s)
    out = out.replace("</style>", ".todo{font:500 .5em/1.2 Plex,monospace;color:var(--amber);border:2px dashed var(--amber);"
                                  "padding:0 .3em;letter-spacing:0;text-transform:none;vertical-align:middle}</style>", 1)
    (DECK / "index.html").write_text(out)
    return sorted(todo)


def pdf():
    exe = shutil.which("chromium") or shutil.which("google-chrome")
    out = DECK / "murphy_deck.pdf"
    cmd = [exe, "--headless", "--disable-gpu", "--no-sandbox", "--no-pdf-header-footer", "--virtual-time-budget=4000",
           "--run-all-compositor-stages-before-draw", f"--print-to-pdf={out}", (DECK / "index.html").as_uri()]
    try:  # headless chromium here writes the file then lingers; a timeout after writing is fine
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
    except subprocess.TimeoutExpired:
        pass
    print("pdf", out, out.stat().st_size)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--metrics", nargs="?", const="auto")
    ap.add_argument("--run")
    ap.add_argument("--hazard-arm"); ap.add_argument("--placebo-arm"); ap.add_argument("--fix-arm")
    ap.add_argument("--no-pdf", action="store_true")
    a = ap.parse_args()
    vals = defaults()
    if a.metrics:
        mp = a.metrics
        if mp == "auto":
            mp = next((str(p) for p in (REPO / "web/report/metrics.json", REPO / "bench/metrics.json") if p.exists()), None)
        if mp:
            vals.update(from_metrics(mp)); print("metrics <-", mp)
    if a.run:
        vals.update(from_run(a.run, {"hazard": a.hazard_arm, "placebo": a.placebo_arm, "fix": a.fix_arm}))
    rm = REPO / "web/report/metrics.json"  # the pooled headline exactly as /report shows it
    if rm.exists():
        h = json.loads(rm.read_text()).get("headline") or {}
        if h.get("effect_pp") is not None:
            vals.update(POOL_PP=str(h["effect_pp"]), POOL_LO=str(h["lo_pp"]), POOL_HI=str(h["hi_pp"]), POOL_RUNS=str(h["runs"]),
                        POOL_FIX=f'{h["fix_fail"]["k"]}/{h["fix_fail"]["n"]}', POOL_PLA=f'{h["placebo_fail"]["k"]}/{h["placebo_fail"]["n"]}')
    nj = STORY / "numbers.json"
    if nj.exists():
        vals.update(from_numbers(nj)); print("numbers <-", nj)
    todo = render(vals)
    print("unfilled:", " ".join(todo) or "none")
    if not a.no_pdf:
        pdf()
