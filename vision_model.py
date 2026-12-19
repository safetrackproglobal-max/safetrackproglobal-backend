"""SafeTrack safety detector v7.1 (RF-DETR Medium, 59 classes; v5 before 2026-12-19) run with onnxruntime, so the server needs no torch for it.

Model file: $SAFETRACK_VISION_MODEL, or <volume>/vision/safetrack_v71.onnx (drop a newer model there), or the copy shipped in
detector/ (kept as safetrack_v71.onnx.part1, .part2 ... because GitHub refuses files over 100 MB; joined once on first use).
detector/classes_v71.json holds the class names in model order; detector/thresholds_v71.json the per-class score floors
measured on the test set ("enabled": false = not reliable yet, only ever reported as "possible").
"""
import json
import os
import threading

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
VER = 'v71'                      # file names: detector/safetrack_<VER>.onnx.part*, classes_<VER>.json, thresholds_<VER>.json
VERSION = '7.1'
SIZE = 576
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32).reshape(3, 1, 1)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32).reshape(3, 1, 1)
_lock = threading.Lock()
_state = {'sess': None, 'path': None, 'names': None, 'thr': {}}


def _parts():
    import glob
    return sorted(glob.glob(os.path.join(HERE, 'detector', f'safetrack_{VER}.onnx.part*')), key=lambda p: int(p.rsplit('part', 1)[1] or 0))


def _joined():
    """The shipped model joined from its parts (into the volume if writable, else the temp folder); None if there are no parts."""
    parts = _parts()
    if not parts:
        return None
    import tempfile
    size = sum(os.path.getsize(p) for p in parts)
    vol = os.environ.get('RAILWAY_VOLUME_MOUNT_PATH', '/app/data')
    for d in (os.path.join(vol, 'vision', 'cache'), os.path.join(tempfile.gettempdir(), 'safetrack_vision')):
        try:
            os.makedirs(d, exist_ok=True)
            out = os.path.join(d, f'safetrack_{VER}_{size}.onnx')
            if not (os.path.exists(out) and os.path.getsize(out) == size):
                tmp = out + '.tmp'
                with open(tmp, 'wb') as w:
                    for p in parts:
                        with open(p, 'rb') as r:
                            while True:
                                b = r.read(1 << 22)
                                if not b:
                                    break
                                w.write(b)
                os.replace(tmp, out)
            return out
        except OSError:
            continue
    return None


def model_paths():
    vol = os.environ.get('RAILWAY_VOLUME_MOUNT_PATH', '/app/data')
    return [p for p in (os.environ.get('SAFETRACK_VISION_MODEL'), os.path.join(vol, 'vision', f'safetrack_{VER}.onnx'),
                        os.path.join(HERE, 'detector', f'safetrack_{VER}.onnx')) if p]


def available():
    """True when a model file or the shipped parts exist (does not load anything)."""
    return any(os.path.exists(p) for p in model_paths()) or bool(_parts())


def load():
    """Load once; returns the state dict (sess, path, names, thr). Raises RuntimeError when no model file exists."""
    with _lock:
        if _state['sess'] is not None:
            return _state
        import onnxruntime as ort
        cands = [p for p in model_paths() if os.path.exists(p)]
        if not cands:
            j = _joined()
            cands = [j] if j else []
        for p in cands:
            if os.path.exists(p):
                d = os.path.dirname(p) if not os.path.basename(p).startswith(f'safetrack_{VER}_') else os.path.join(HERE, 'detector')
                names_f = os.path.join(d, f'classes_{VER}.json')
                if not os.path.exists(names_f):
                    names_f = os.path.join(HERE, 'detector', f'classes_{VER}.json')
                thr_f = os.path.join(d, f'thresholds_{VER}.json')
                if not os.path.exists(thr_f):
                    thr_f = os.path.join(HERE, 'detector', f'thresholds_{VER}.json')
                so = ort.SessionOptions()
                so.intra_op_num_threads = int(os.environ.get('VISION_THREADS', '4'))
                so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
                sess = ort.InferenceSession(p, sess_options=so, providers=['CPUExecutionProvider'])
                _state.update(sess=sess, path=p, names=json.load(open(names_f, encoding='utf-8')),
                              thr=json.load(open(thr_f, encoding='utf-8')) if os.path.exists(thr_f) else {})
                return _state
        raise RuntimeError('The safety detection model is not installed on the server.')


def _prep(img_bgr):
    import cv2
    rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
    x = cv2.resize(rgb, (SIZE, SIZE), interpolation=cv2.INTER_LINEAR).astype(np.float32) / 255.0
    x = (x.transpose(2, 0, 1) - MEAN) / STD
    return x[None].astype(np.float32)


def detect(img_bgr, conf=0.1, max_det=300):
    """One BGR picture -> [{'cls', 'conf', 'box': [x1, y1, x2, y2] in pixels}], best first."""
    st = load()
    h, w = img_bgr.shape[:2]
    inp = st['sess'].get_inputs()[0].name
    boxes, logits = st['sess'].run(None, {inp: _prep(img_bgr)})
    boxes, logits = boxes[0], logits[0]
    prob = 1.0 / (1.0 + np.exp(-logits.astype(np.float32)))                # [queries, classes + 1]
    nc = prob.shape[1]
    flat = prob.reshape(-1)
    k = min(max_det, flat.size)
    idx = np.argpartition(-flat, k - 1)[:k]
    idx = idx[np.argsort(-flat[idx])]
    names = st['names']
    out = []
    for i in idx:
        s = float(flat[i])
        if s < conf:
            break
        q, c = divmod(int(i), nc)
        if c >= len(names):
            continue
        cx, cy, bw, bh = boxes[q]
        out.append({'cls': names[c], 'conf': s,
                    'box': [float(max(0, (cx - bw / 2) * w)), float(max(0, (cy - bh / 2) * h)),
                            float(min(w, (cx + bw / 2) * w)), float(min(h, (cy + bh / 2) * h))]})
    return out


def info():
    st = load()
    return {'version': VERSION, 'file': os.path.basename(st['path']), 'classes': len(st['names']), 'names': st['names'], 'thr': st['thr']}
