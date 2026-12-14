"""Deterministic OpenCV juror: did the watched object move? (no LLM). See agents/MEASURE.md."""
import cv2, numpy as np

W = 640            # analysis width
DIFF_T = 28        # gray abs-diff threshold (0-255) after blur
# calibrated on bench/qa/critic_audit.md labels (see docs/MEASURE.md)
T_BROKE = 0.31     # motion_score >= -> broke
T_HELD = 0.12      # motion_score <  -> held ; between -> unclear
DRIFT_MAX = 0.08   # camera drift (fraction of frame width) above -> unclear
CFG = {}

def _frames(path, n_flow=12):
    cap = cv2.VideoCapture(str(path)); fr = []
    while True:
        ok, f = cap.read()
        if not ok: break
        h, w = f.shape[:2]
        fr.append(cv2.resize(f, (W, int(h * W / w)), interpolation=cv2.INTER_AREA))
    cap.release()
    return fr

def _roi(shape, pin, box_frac):
    h, w = shape[:2]; bw = int(box_frac * w); bh = int(box_frac * w)
    cx, cy = int(pin["x"] * w), int(pin["y"] * h)
    return max(0, cx - bw // 2), max(0, cy - bh // 2), min(w, cx + bw // 2), min(h, cy + bh // 2)

def _homography(a, b, roi):
    """camera motion a->b from ORB matches outside the (dilated) ROI."""
    h, w = a.shape; x0, y0, x1, y1 = roi; pad = int(0.1 * w)
    mask = np.full((h, w), 255, np.uint8)
    cv2.rectangle(mask, (max(0, x0 - pad), max(0, y0 - pad)), (min(w, x1 + pad), min(h, y1 + pad)), 0, -1)
    orb = cv2.ORB_create(1500)
    ka, da = orb.detectAndCompute(a, mask); kb, db = orb.detectAndCompute(b, mask)
    if da is None or db is None or len(ka) < 12 or len(kb) < 12: return np.eye(3), 0
    m = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(da, db)
    if len(m) < 12: return np.eye(3), 0
    pa = np.float32([ka[x.queryIdx].pt for x in m]); pb = np.float32([kb[x.trainIdx].pt for x in m])
    H, inl = cv2.findHomography(pa, pb, cv2.RANSAC, 3.0)
    if H is None or inl.sum() < 10: return np.eye(3), 0
    return H, int(inl.sum())

def features(video_path, pin, box_frac=0.25):
    fr = _frames(video_path)
    if len(fr) < 4: return None
    g = [cv2.GaussianBlur(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (5, 5), 0) for f in fr]
    roi = _roi(g[0].shape, pin, box_frac); x0, y0, x1, y1 = roi; h, w = g[0].shape
    first = g[0]; last = g[-1]
    # camera drift: homography last->first, magnitude = mean corner displacement / width
    H, ninl = _homography(last, first, roi)
    corners = np.float32([[0, 0], [w, 0], [w, h], [0, h], [w / 2, h / 2]]).reshape(-1, 1, 2)
    drift = float(np.linalg.norm(cv2.perspectiveTransform(corners, H).reshape(-1, 2) - corners.reshape(-1, 2), axis=1).mean() / w)
    warped = cv2.warpPerspective(last, H, (w, h), borderMode=cv2.BORDER_REPLICATE)
    d = cv2.absdiff(first, warped)[y0:y1, x0:x1]
    diff_frac = float((d > DIFF_T).mean())
    # residual optical flow in ROI over the clip (ROI flow minus median flow of the outside = global motion)
    idx = np.linspace(0, len(g) - 1, min(len(g), 25)).astype(int)
    out = np.ones((h, w), bool); out[max(0, y0 - 40):y1 + 40, max(0, x0 - 40):x1 + 40] = False
    tot = 0.0; peak = 0.0; mags = []
    for i, j in zip(idx[:-1], idx[1:]):
        fl = cv2.calcOpticalFlowFarneback(g[i], g[j], None, 0.5, 3, 15, 3, 5, 1.2, 0)
        gm = np.median(fl[out], axis=0)
        r = fl[y0:y1, x0:x1] - gm
        m = np.linalg.norm(r, axis=2)
        mags.append(float(m.mean()))
    flow = float(np.sum(mags)) / (x1 - x0) * 100   # accumulated residual px, as % of ROI width
    # temporal change of ROI vs first frame, max over clip (catches things that fall then leave / return)
    mx = 0.0
    for k in idx[1:]:
        wk = cv2.warpPerspective(g[k], _homography(g[k], first, roi)[0], (w, h), borderMode=cv2.BORDER_REPLICATE)
        mx = max(mx, float((cv2.absdiff(first, wk)[y0:y1, x0:x1] > DIFF_T).mean()))
    return {"diff_frac": diff_frac, "flow": flow, "peak_diff": mx, "camera_drift": drift, "inliers": ninl}

def score(f):
    # mean of two saturating terms: end-state ROI change fraction and accumulated residual flow
    return float(0.5 * min(f["diff_frac"] / 0.20, 1) + 0.5 * min(f["flow"] / 20, 1))

def measure(video_path, pin, box_frac=0.25):
    f = features(video_path, pin, box_frac)
    if f is None:
        return {"motion_score": None, "displaced": False, "verdict_cv": "unclear", "camera_drift": None}
    s = score(f)
    if f["camera_drift"] > DRIFT_MAX: v = "unclear"
    elif s >= T_BROKE: v = "broke"
    elif s < T_HELD: v = "held"
    else: v = "unclear"
    return {"motion_score": round(s, 3), "displaced": bool(s >= T_BROKE), "verdict_cv": v,
            "camera_drift": round(f["camera_drift"], 4), "features": {k: round(x, 4) for k, x in f.items() if k != "camera_drift"}}
