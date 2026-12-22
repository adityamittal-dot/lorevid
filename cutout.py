"""Character mattes for parallax beats: the open anime-segmentation model (skytnt/anime-seg, ISNet, Apache-2.0)
run on CPU with onnxruntime. One mask PNG per still, next to it (<img>.mask.png); None when the picture has no
clear character (landscapes, crowds, text) so the renderer falls back to a plain camera move.

The model (176 MB) is downloaded once into ~/.cache/lorevid and cached by the workflow."""
import os
import sys

import cv2
import numpy as np

MODEL_URL = "https://huggingface.co/skytnt/anime-seg/resolve/main/isnetis.onnx"
MODEL = os.path.join(os.path.expanduser("~/.cache/lorevid"), "isnetis.onnx")
SIZE = 1024
_sess = None


def _session():
    global _sess
    if _sess is None:
        import onnxruntime as ort
        if not os.path.exists(MODEL):
            import requests
            os.makedirs(os.path.dirname(MODEL), exist_ok=True)
            tmp = MODEL + ".part"
            with requests.get(MODEL_URL, stream=True, timeout=120) as r:
                r.raise_for_status()
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
            os.replace(tmp, MODEL)
        so = ort.SessionOptions()
        so.intra_op_num_threads = os.cpu_count() or 2
        _sess = ort.InferenceSession(MODEL, so, providers=["CPUExecutionProvider"])
    return _sess


def matte(bgr):
    """Float mask 0..1 at the image's size."""
    sess = _session()
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255
    h0, w0 = rgb.shape[:2]
    h, w = (SIZE, int(SIZE * w0 / h0)) if h0 > w0 else (int(SIZE * h0 / w0), SIZE)
    ph, pw = SIZE - h, SIZE - w
    x = np.zeros((SIZE, SIZE, 3), np.float32)
    x[ph // 2:ph // 2 + h, pw // 2:pw // 2 + w] = cv2.resize(rgb, (w, h), interpolation=cv2.INTER_AREA)
    x = np.transpose(x, (2, 0, 1))[None]
    name = sess.get_inputs()[0].name
    m = sess.run(None, {name: x})[0][0]
    m = np.transpose(m, (1, 2, 0))[ph // 2:ph // 2 + h, pw // 2:pw // 2 + w, 0]
    return np.clip(cv2.resize(m, (w0, h0), interpolation=cv2.INTER_LINEAR), 0, 1)


def usable(m):
    """A cut-out only helps when one clear subject sits in front of a background."""
    cover = float((m > 0.5).mean())
    if not 0.05 <= cover <= 0.6:
        return False
    b = max(2, int(min(m.shape) * 0.03))
    # a character may run off the bottom, or off one other side in a close-up; a "subject" that touches two of
    # top/left/right is a wall or a crowd the model swallowed
    touching = sum(float((e > 0.5).mean()) > 0.25 for e in (m[:b], m[:, :b], m[:, -b:]))
    if touching >= 2:
        return False
    soft = float(((m > 0.15) & (m < 0.85)).mean())
    return soft < 0.12                                    # mushy, undecided mattes look like smudges


def mask_for(img_path):
    """Path of a usable mask for img_path (computed and cached), or None."""
    out = img_path + ".mask.png"
    bad = img_path + ".nomask"
    if os.path.exists(out):
        return out
    if os.path.exists(bad):
        return None
    try:
        bgr = cv2.imread(img_path, cv2.IMREAD_COLOR)
        if bgr is None:
            return None
        m = matte(bgr)
    except Exception as e:                               # model download or runtime failure: no parallax, no crash
        print(f"  cutout unavailable ({e})", flush=True)
        open(bad, "w").close()
        return None
    if not usable(m):
        open(bad, "w").close()
        return None
    cv2.imwrite(out, (m * 255).astype(np.uint8))
    return out


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(p, mask_for(p))
