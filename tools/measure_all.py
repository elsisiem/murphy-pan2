"""Run agents.measure over every judged clip in runs/*/ -> runs/_qa/measure.json (jury + yield)."""
import json, glob, os, sys, collections
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from agents import measure as M
from concurrent.futures import ProcessPoolExecutor
V = ('broke', 'held')

def one(job):
    key, vp, pin = job
    try: r = M.measure(vp, pin)
    except Exception as e: r = {"verdict_cv": "unclear", "motion_score": None, "camera_drift": None, "error": str(e)[:80]}
    return key, r

def main():
    labels = {k: v[0] for k, v in json.load(open(f'{ROOT}/bench/qa/labels.json')).items()}
    meta, jobs = {}, []
    for f in sorted(glob.glob(f'{ROOT}/runs/*/run.json')):
        rid = os.path.basename(os.path.dirname(f)); r = json.load(open(f))
        for an, a in (r.get('arms') or {}).items():
            vp = f'{ROOT}/runs/{rid}/{an}.mp4'
            if not a.get('verdict') or not os.path.exists(vp): continue
            at = next((x for x in r.get('attacks', []) if x['id'] in (a.get('attack_id'), a.get('hazard_id'))), None)
            if not at or not at.get('pin'): continue
            c = a.get('critics') or {}
            A = (c.get('A') or {}).get('verdict') or (a.get('critic') or {}).get('verdict')
            B = (c.get('B') or {}).get('verdict')
            key = f'{rid}/{an}'
            meta[key] = {"run": rid, "arm": an, "domain": r.get('domain') or 'unknown', "role": a.get('role'),
                         "critic_A": A, "critic_B": B, "verdict": a.get('verdict'), "human": labels.get(key)}
            jobs.append((key, vp, at['pin']))
    with ProcessPoolExecutor(3) as ex:
        for key, r in ex.map(one, jobs):
            meta[key].update(cv=r['verdict_cv'], motion_score=r.get('motion_score'), camera_drift=r.get('camera_drift'))
    clips = []
    for key, m in meta.items():
        votes = [x for x in (m['critic_A'], m['critic_B'], m['cv']) if x in V]
        n = collections.Counter(votes); top = n.most_common(1)[0] if n else (None, 0)
        # admit only if >=2 of the available jurors agree (and no majority-against); else human review
        m['jury'] = 'admit' if top[1] >= 2 and (len(n) == 1 or top[1] > len(votes) - top[1]) else 'review'
        m['jury_verdict'] = top[0] if m['jury'] == 'admit' else None
        clips.append({'key': key, **m})
    def acc(pairs):
        pairs = [(a, b) for a, b in pairs if a in V and b in V]
        return {"n": len(pairs), "agree": sum(a == b for a, b in pairs), "pct": round(100 * sum(a == b for a, b in pairs) / len(pairs), 1) if pairs else None}
    allc = lambda: clips
    hum = [c for c in clips if c['human'] in V]
    S = {"clips": len(clips),
         "cv_decided": sum(c['cv'] in V for c in clips),
         "cv_vs_human": acc([(c['cv'], c['human']) for c in hum]),
         "cv_vs_human_all_incl_unclear": {"n": len(hum), "correct": sum(c['cv'] == c['human'] for c in hum)},
         "criticA_vs_human": acc([(c['critic_A'], c['human']) for c in hum]),
         "criticB_vs_human": acc([(c['critic_B'], c['human']) for c in hum]),
         "cv_vs_A": acc([(c['cv'], c['critic_A']) for c in clips]),
         "cv_vs_B": acc([(c['cv'], c['critic_B']) for c in clips]),
         "A_vs_B": acc([(c['critic_A'], c['critic_B']) for c in clips])}
    both = [c for c in clips if c['critic_A'] and c['critic_B']]
    S["A_vs_B_all"] = {"n": len(both), "agree": sum(c['critic_A'] == c['critic_B'] for c in both), "pct": round(100 * sum(c['critic_A'] == c['critic_B'] for c in both) / max(1, len(both)), 1)}
    three = [c for c in clips if all(c[k] in V for k in ('critic_A', 'critic_B', 'cv'))]
    S["three_way"] = {"n": len(three), "all_agree": sum(c['critic_A'] == c['critic_B'] == c['cv'] for c in three),
                      "pct": round(100 * sum(c['critic_A'] == c['critic_B'] == c['cv'] for c in three) / max(1, len(three)), 1)}
    adm = [c for c in clips if c['jury'] == 'admit']
    S["jury"] = {"admitted": len(adm), "review": len(clips) - len(adm), "yield_pct": round(100 * len(adm) / max(1, len(clips)), 1)}
    ha = [c for c in adm if c['human'] in V]
    S["jury"]["admitted_vs_human"] = acc([(c['jury_verdict'], c['human']) for c in ha])
    S["jury"]["rest_vs_human_note"] = "human-labelled subset only"
    dom = collections.defaultdict(lambda: [0, 0])
    for c in clips: dom[c['domain']][1] += 1; dom[c['domain']][0] += c['jury'] == 'admit'
    S["by_domain"] = {d: {"admitted": a, "total": t, "yield_pct": round(100 * a / t, 1)} for d, (a, t) in sorted(dom.items())}
    S["thresholds"] = {"held_below": M.T_HELD, "broke_at_or_above": M.T_BROKE, "drift_max": M.DRIFT_MAX}
    json.dump({"summary": S, "clips": clips}, open(f'{ROOT}/runs/_qa/measure.json', 'w'), indent=1)
    print(json.dumps(S, indent=1))
if __name__ == "__main__":
    main()
