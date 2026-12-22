"""Beat renderer: every frame drawn in numpy/OpenCV and piped to ffmpeg.

Why not ffmpeg zoompan: zoompan rounds the crop to whole pixels, so slow pushes "step" and wobble. Here the
camera is a float rectangle sampled with sub-pixel affine warps from a mip pyramid (no shimmer when zoomed out,
no blur when zoomed in), moved on eased curves, so motion reads smooth and deliberate.

Beat kinds (chosen per picture):
  cover    a still that fills the frame; the camera pushes, pulls, drifts or arcs (eased, never linear)
  parallax a character cut out (cutout.py anime matte) floats over its own inpainted background: the two layers
           move at different speeds, so a flat screenshot gets depth, like the faceless channels' 2.5D shots
  page     a manga page or portrait on a halftone backdrop; when panels are found the camera reads the page:
           whole page -> first panel -> next panel, right-to-left like the manga
  hero     an AI-animated clip (herofx.py) of the same still, graded and cropped like every other beat

Effects (fx from the script line, or entry from the pipeline):
  zoom   punch-in from 1.25x with an expo ease, speed lines, a 3-frame RGB split
  shake  decaying 2D shake with a little roll, speed lines
  flash  one inverted "impact frame", then a white flash that fades
  whip   (entry) the shot slides in with motion blur, for chapter starts and every few lines
Cards pop in with an overshoot and an accent bar; chapter titles and captions stay ffmpeg drawtext/ASS.
"""
import math
import os
import random
import subprocess

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

cv2.setNumThreads(2)               # several beats render side by side; avoid oversubscription
FPS = 30
W = {"short": 1080, "long": 1920}
H = {"short": 1920, "long": 1080}
REPO_DIR = os.path.abspath(os.path.dirname(__file__))
FONT = os.path.join(REPO_DIR, "fonts", "Anton-Regular.ttf")
ACCENT = (40, 200, 255)          # BGR: warm yellow-orange, the channel's highlight colour


# ---------- easing ----------
def _cl(t):
    return 0.0 if t < 0 else 1.0 if t > 1 else t


def ease_io(t):
    t = _cl(t)
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def ease_out(t):
    return 1 - (1 - _cl(t)) ** 3


def ease_expo(t):
    t = _cl(t)
    return 1.0 if t >= 1 else 1 - 2 ** (-10 * t)


def ease_back(t, s=1.9):
    t = _cl(t) - 1
    return 1 + (s + 1) * t ** 3 + s * t ** 2


def ease_sine(t):
    return 0.5 - 0.5 * math.cos(math.pi * _cl(t))


# ---------- sampling ----------
class Layer:
    """A canvas plus its mip pyramid; `alpha` optional (float 0..1, same size)."""

    def __init__(self, img, alpha=None):
        self.levels = [img]
        self.alphas = [alpha] if alpha is not None else None
        while min(self.levels[-1].shape[:2]) > 300:
            nxt = cv2.resize(self.levels[-1], None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
            self.levels.append(nxt)
            if self.alphas is not None:
                self.alphas.append(cv2.resize(self.alphas[-1], (nxt.shape[1], nxt.shape[0]),
                                              interpolation=cv2.INTER_AREA))
        self.h, self.w = img.shape[:2]

    def sample(self, cam, vw, vh, rot=0.0):
        """cam = (cx, cy, view width) in level-0 pixels. Returns (bgr uint8, alpha float or None)."""
        cx, cy, cw = cam
        s = vw / cw                                     # output px per canvas px
        lvl = 0
        while lvl + 1 < len(self.levels) and s * (2 ** (lvl + 1)) <= 1.0:
            lvl += 1                                    # coarsest level that is still >= the output resolution
        f = s * (2 ** lvl)
        c, sn = math.cos(rot), math.sin(rot)
        lx, ly = cx / 2 ** lvl, cy / 2 ** lvl
        m = np.array([[f * c, -f * sn, vw / 2 - f * (c * lx - sn * ly)],
                      [f * sn, f * c, vh / 2 - f * (sn * lx + c * ly)]], dtype=np.float64)
        interp = cv2.INTER_CUBIC if f > 1.05 else cv2.INTER_LINEAR
        img = cv2.warpAffine(self.levels[lvl], m, (vw, vh), flags=interp, borderMode=cv2.BORDER_REFLECT101)
        a = None
        if self.alphas is not None:
            a = cv2.warpAffine(self.alphas[lvl], m, (vw, vh), flags=cv2.INTER_LINEAR,
                               borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        return img, a


def _fit_cam(rect, vw, vh, cw_max=None, ch_max=None):
    """Smallest camera (cx, cy, w) with the output aspect that contains rect=(x0,y0,x1,y1), clamped to the canvas."""
    x0, y0, x1, y1 = rect
    asp = vw / vh
    w = max(x1 - x0, (y1 - y0) * asp)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return _clamp((cx, cy, w), vw, vh, cw_max, ch_max)


def _clamp(cam, vw, vh, cw_max, ch_max):
    cx, cy, w = cam
    if cw_max is None:
        return cam
    h = w * vh / vw
    w = min(w, cw_max, ch_max * vw / vh)
    h = w * vh / vw
    cx = min(max(cx, w / 2), cw_max - w / 2)
    cy = min(max(cy, h / 2), ch_max - h / 2)
    return (cx, cy, w)


def _lerp_cam(a, b, t):
    # zoom interpolates in log space so a push feels constant-speed to the eye
    lw = math.log(a[2]) + (math.log(b[2]) - math.log(a[2])) * t
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, math.exp(lw))


def _zoomed(cam, z, ax=0.5, ay=0.5, base=None):
    """cam zoomed by z (>1 = closer) around anchor (ax, ay) of the view."""
    cx, cy, w = cam
    nw = w / z
    return (cx + (ax - 0.5) * (w - nw), cy + (ay - 0.5) * (w - nw) * (base or 1), nw)


# ---------- canvases ----------
def _load(path):
    im = cv2.imread(path, cv2.IMREAD_COLOR)
    if im is None:
        im = cv2.cvtColor(np.array(Image.open(path).convert("RGB")), cv2.COLOR_RGB2BGR)
    return im


def is_mono(im):
    """True for black-and-white manga art (low saturation almost everywhere)."""
    small = cv2.resize(im, (128, int(128 * im.shape[0] / im.shape[1])))
    sat = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)[..., 1]
    return float(np.percentile(sat, 90)) < 40


def _upscale_for(im, need_w):
    """Upscale small wiki stills once with Lanczos + a light unsharp, so the camera never upsamples blurry pixels."""
    if im.shape[1] >= need_w:
        return im
    f = min(3.0, need_w / im.shape[1])
    im = cv2.resize(im, None, fx=f, fy=f, interpolation=cv2.INTER_LANCZOS4)
    blur = cv2.GaussianBlur(im, (0, 0), 1.2)
    return cv2.addWeighted(im, 1.45, blur, -0.45, 0)


def _halftone(w, h, seed, tint=(70, 32, 22)):
    """Dark backdrop for manga pages: deep tinted gradient + a soft halftone dot field, like printed screentone."""
    rnd = random.Random(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = w * rnd.uniform(0.3, 0.7), h * rnd.uniform(0.2, 0.5)
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / math.hypot(w, h)
    base = np.clip(1.15 - 1.6 * d, 0.15, 1.0)
    img = np.stack([base * tint[0], base * tint[1], base * tint[2]], -1)
    step = max(10, w // 90)
    gx, gy = (xx % step) - step / 2, (yy % step) - step / 2
    r = (0.18 + 0.32 * (1 - base)) * step
    dots = (np.sqrt(gx ** 2 + gy ** 2) < r).astype(np.float32)
    img = img * (1 - 0.35 * dots[..., None])
    return np.clip(img, 0, 255).astype(np.uint8)


def detect_panels(im):
    """Manga panels as (x0, y0, x1, y1) in image pixels, in reading order (rows top-down, right-to-left).
    Empty list when the page has no clean white gutters (covers, full-bleed spreads, portraits)."""
    h, w = im.shape[:2]
    sc = 700 / max(h, w)
    g = cv2.cvtColor(cv2.resize(im, (int(w * sc), int(h * sc)), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
    sh, sw = g.shape
    ink = (g < 215).astype(np.uint8) * 255
    ink = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    cnts, _ = cv2.findContours(ink, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    rects = []
    for c in cnts:
        x, y, rw, rh = cv2.boundingRect(c)
        if rw * rh < 0.035 * sw * sh or rw < sw * 0.18 or rh < sh * 0.08:
            continue
        rects.append((x, y, x + rw, y + rh))
    rects = [r for r in rects if not any(o != r and o[0] <= r[0] and o[1] <= r[1] and o[2] >= r[2] and o[3] >= r[3]
                                         for o in rects)]
    if len(rects) < 2 or any((r[2] - r[0]) * (r[3] - r[1]) > 0.8 * sw * sh for r in rects):
        return []
    rects.sort(key=lambda r: (r[1] + r[3]) / 2)
    rows = []
    for r in rects:
        for row in rows:
            ry0, ry1 = min(o[1] for o in row), max(o[3] for o in row)
            ov = min(ry1, r[3]) - max(ry0, r[1])
            if ov > 0.5 * min(ry1 - ry0, r[3] - r[1]):
                row.append(r)
                break
        else:
            rows.append([r])
    ordered = [r for row in rows for r in sorted(row, key=lambda o: -o[2])]
    return [tuple(int(v / sc) for v in r) for r in ordered]


def page_canvas(im, vw, vh, seed):
    """Page on a backdrop, sized 2x the output so panel close-ups stay sharp. Returns (Layer, page rect, panels)."""
    S = 2.0
    cw, ch = int(vw * S), int(vh * S)
    if is_mono(im):
        bg = _halftone(cw, ch, seed)
    else:
        bg = cv2.resize(im, (cw, ch), interpolation=cv2.INTER_AREA) if im.shape[1] / im.shape[0] > cw / ch else \
            cv2.resize(im, (cw, int(im.shape[0] * cw / im.shape[1])), interpolation=cv2.INTER_AREA)
        y0 = max(0, (bg.shape[0] - ch) // 2)
        bg = cv2.resize(bg[y0:y0 + ch], (cw, ch))
        bg = (cv2.GaussianBlur(bg, (0, 0), 28) * 0.42).astype(np.uint8)
    ph = int(ch * 0.90)
    pw = int(im.shape[1] * ph / im.shape[0])
    if pw > cw * 0.94:
        pw = int(cw * 0.94)
        ph = int(im.shape[0] * pw / im.shape[1])
    page = cv2.resize(im, (pw, ph), interpolation=cv2.INTER_LANCZOS4 if pw > im.shape[1] else cv2.INTER_AREA)
    x, y = (cw - pw) // 2, (ch - ph) // 2
    sh = np.zeros((ch, cw), np.float32)
    off = int(18 * S)
    sh[y + off:y + ph + off, x + off // 2:x + pw + off // 2] = 1
    sh = cv2.GaussianBlur(sh, (0, 0), 22 * S) * 0.75
    bg = (bg.astype(np.float32) * (1 - sh[..., None])).astype(np.uint8)
    bg[y:y + ph, x:x + pw] = page
    cv2.rectangle(bg, (x - 2, y - 2), (x + pw + 1, y + ph + 1), (245, 245, 245), 3)
    k = pw / im.shape[1]
    panels = [(x + a * k, y + b * k, x + c * k, y + d * k) for a, b, c, d in detect_panels(im)]
    return Layer(bg), (x, y, x + pw, y + ph), panels


# ---------- overlays ----------
_LINES = {}


def speed_lines(vw, vh, variant, mono):
    """Anime speed lines converging on the centre (RGBA float); 3 variants flicker every 2 frames."""
    key = (vw, vh, variant, mono)
    if key in _LINES:
        return _LINES[key]
    rnd = random.Random(variant * 7919 + vw)
    s = 0.5
    w, h = int(vw * s), int(vh * s)
    img = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(img)
    cx, cy = w / 2, h / 2
    R = math.hypot(w, h)
    for _ in range(120):
        a = rnd.uniform(0, 2 * math.pi)
        inner = R * rnd.uniform(0.26, 0.42)
        width = rnd.uniform(0.004, 0.016)
        p0 = (cx + math.cos(a - width) * R, cy + math.sin(a - width) * R)
        p1 = (cx + math.cos(a + width) * R, cy + math.sin(a + width) * R)
        tip = (cx + math.cos(a) * inner, cy + math.sin(a) * inner)
        d.polygon([p0, p1, tip], fill=int(rnd.uniform(150, 255)))
    img = img.filter(ImageFilter.GaussianBlur(0.8)).resize((vw, vh), Image.BILINEAR)
    a = np.asarray(img, np.float32) / 255.0
    _LINES[key] = a
    return a


def _rgb_split(img, px):
    if px < 1:
        return img
    out = img.copy()
    out[..., 2] = np.roll(img[..., 2], int(px), axis=1)
    out[..., 0] = np.roll(img[..., 0], -int(px), axis=1)
    return out


def _render_card(text, vw):
    """Keyword card as RGBA (numpy, premultiplied later): Anton, heavy black stroke, accent bar under it."""
    text = "".join(c for c in str(text).upper() if c not in "\\\"").strip()[:28]
    if not text or not os.path.exists(FONT):
        return None
    size = int(min(vw * 0.095, vw * 0.88 / (0.47 * max(1, len(text)))))
    font = ImageFont.truetype(FONT, size)
    l, t, r, b = font.getbbox(text, stroke_width=int(size * 0.07))
    tw, th = r - l, b - t
    pad = int(size * 0.35)
    W_, H_ = tw + 2 * pad, th + 2 * pad + int(size * 0.28)
    im = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
    sh = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((pad - l + size * 0.04, pad - t + size * 0.06), text, font=font, fill=(0, 0, 0, 190),
                            stroke_width=int(size * 0.07), stroke_fill=(0, 0, 0, 190))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(size * 0.05)))
    d = ImageDraw.Draw(im)
    d.text((pad - l, pad - t), text, font=font, fill=(255, 255, 255, 255), stroke_width=int(size * 0.07),
           stroke_fill=(0, 0, 0, 255))
    bar_y = pad + th + int(size * 0.12)
    bar = (pad, bar_y, pad + tw, bar_y + max(6, int(size * 0.09)))
    a = np.asarray(im, np.float32) / 255.0
    rgba = np.dstack([a[..., 2], a[..., 1], a[..., 0], a[..., 3]])    # to BGRA
    return rgba, bar


def _blend(dst, src_bgr, alpha):
    """dst float32 BGR in place-free blend; alpha HxW float."""
    a = alpha[..., None]
    return dst * (1 - a) + src_bgr * a


def _paste_card(frame, card, t, cd):
    rgba, bar = card
    if t > cd:
        return frame
    pop = ease_back(t / 0.24) if t < 0.24 else 1.0
    fade = min(1.0, t / 0.07) if t < cd - 0.15 else max(0.0, (cd - t) / 0.15)
    scale = 0.55 + 0.45 * pop
    h, w = rgba.shape[:2]
    ch, cw = max(2, int(h * scale)), max(2, int(w * scale))
    c = cv2.resize(rgba, (cw, ch), interpolation=cv2.INTER_LINEAR)
    # accent bar wipes in from the left after the pop
    wipe = ease_out((t - 0.12) / 0.3)
    bx0, by0, bx1, by1 = [int(v * scale) for v in bar]
    bar_img = np.zeros((ch, cw, 4), np.float32)
    bar_img[by0:by1, bx0:bx0 + int((bx1 - bx0) * wipe)] = (ACCENT[0] / 255, ACCENT[1] / 255, ACCENT[2] / 255, 1)
    FH, FW = frame.shape[:2]
    x0, y0 = (FW - cw) // 2, (FH - ch) // 2
    x1, y1 = x0 + cw, y0 + ch
    sx0, sy0 = max(0, -x0), max(0, -y0)
    x0c, y0c, x1c, y1c = max(0, x0), max(0, y0), min(FW, x1), min(FH, y1)
    reg = frame[y0c:y1c, x0c:x1c]
    for layer in (bar_img, c):
        L = layer[sy0:sy0 + (y1c - y0c), sx0:sx0 + (x1c - x0c)]
        a = L[..., 3] * fade
        reg = reg * (1 - a[..., None]) + L[..., :3] * 255 * a[..., None]
    frame[y0c:y1c, x0c:x1c] = reg
    return frame


# ---------- motion plans ----------
def _cover_moves(k, base, cwm, chm, vw, vh):
    """Start and end cameras for a still: 5 move families, picked by k so neighbours never repeat."""
    kind = k % 5
    if kind == 0:     # push in toward the upper middle (faces live there)
        return base, _zoomed(base, 1.12, 0.5, 0.42)
    if kind == 1:     # pull out
        return _zoomed(base, 1.14, 0.5, 0.45), base
    if kind == 2:     # lateral drift at a light zoom
        a = _zoomed(base, 1.10, 0.38, 0.5)
        return a, (a[0] + base[2] * 0.09, a[1], a[2])
    if kind == 3:     # diagonal rise with a slow push
        a = _zoomed(base, 1.06, 0.5, 0.6)
        b = _zoomed(base, 1.14, 0.55, 0.38)
        return a, b
    a = _zoomed(base, 1.10, 0.62, 0.5)                   # drift the other way
    return a, (a[0] - base[2] * 0.08, a[1], a[2] * 0.985)


def _page_path(n, page_rect, panels, k, vw, vh, cwm, chm):
    """Camera keyframes [(frame, cam, ease)] for a page beat."""
    full = _fit_cam(page_rect, vw, vh, cwm, chm)
    dur = n / FPS
    if not panels or dur < 1.0:
        return [(0, full, None), (n - 1, _zoomed(full, 1.06, 0.5, 0.45), ease_sine)]

    def view(p):
        x0, y0, x1, y1 = p
        pw, ph = x1 - x0, y1 - y0
        cam = _fit_cam((x0 - pw * 0.08, y0 - ph * 0.08, x1 + pw * 0.08, y1 + ph * 0.08), vw, vh, cwm, chm)
        return (cam[0], cam[1], max(cam[2], full[2] / 2.6))

    start = k % len(panels)
    seq = [panels[start]] + ([panels[(start + 1) % len(panels)]] if dur >= 2.8 and len(panels) > 1 else [])
    kf = [(0, full, None)]
    if len(seq) == 1:
        a = int(n * 0.22)
        b = int(n * 0.62)
        v = view(seq[0])
        kf += [(a, full, None), (b, v, ease_io), (n - 1, _zoomed(v, 1.04), ease_sine)]
    else:
        a, b, c, d = int(n * 0.12), int(n * 0.36), int(n * 0.60), int(n * 0.82)
        v1, v2 = view(seq[0]), view(seq[1])
        kf += [(a, full, None), (b, v1, ease_io), (c, _zoomed(v1, 1.03), ease_sine), (d, v2, ease_io),
               (n - 1, _zoomed(v2, 1.03), ease_sine)]
    return kf


def _cam_at(kf, i):
    for (f0, c0, _), (f1, c1, e) in zip(kf, kf[1:]):
        if i <= f1:
            if f1 == f0:
                return c1
            t = (i - f0) / (f1 - f0)
            return _lerp_cam(c0, c1, (e or ease_io)(t))
    return kf[-1][1]


# ---------- the beat ----------
def _cover_base(im, vw, vh, box):
    x0, y0, x1, y1 = box
    return _fit_cam(box, vw, vh, im.shape[1], im.shape[0])


def render_beat(img, frames, out, k, fx="none", tight=False, fmt="short", card=None, post="", entry=None,
                hero=None, mask=None, seed=0, mono=None):
    """Draw one beat (exactly `frames` frames) and encode it. post = extra ffmpeg filters (grade, vignette, title,
    captions) applied after the frames."""
    import framing
    vw, vh = W[fmt], H[fmt]
    n = max(2, int(frames))
    rnd = random.Random(seed * 131 + k)
    src = _load(img)
    mono = is_mono(src) if mono is None else mono
    kind = "cover"
    hero_cap = None
    if hero and os.path.exists(hero):
        hero_cap = cv2.VideoCapture(hero)
        if not hero_cap.isOpened():
            hero_cap = None
    if hero_cap is not None:
        kind = "hero"
    elif not tight and src.shape[1] / src.shape[0] < (1.25 if fmt == "long" else 0.5):
        kind = "page"                                    # portrait pages on a wide frame; Shorts crop instead
    elif mask is not None and os.path.exists(mask) and not tight:
        kind = "parallax"

    layers, kf, fg = None, None, None
    if kind == "page":
        layer, prect, panels = page_canvas(src, vw, vh, seed + k)
        kf = _page_path(n, prect, panels, k, vw, vh, layer.w, layer.h)
        layers = [layer]
    elif kind in ("cover", "parallax"):
        pil = Image.fromarray(cv2.cvtColor(src, cv2.COLOR_BGR2RGB))
        box = framing.crop_box(pil, aspect=vw / vh)
        if tight:
            x0, y0, x1, y1 = box
            bw, bh = (x1 - x0) * 0.7, (y1 - y0) * 0.7
            cx, cy = (x0 + x1) / 2, y0 + (y1 - y0) * 0.42
            box = (cx - bw / 2, max(y0, cy - bh / 2), cx + bw / 2, max(y0, cy - bh / 2) + bh)
        up = max(1.0, min(3.0, vw * 1.25 / max(1, box[2] - box[0])))
        big = _upscale_for(src, int(src.shape[1] * up)) if up > 1.01 else src
        sc = big.shape[1] / src.shape[1]
        box = tuple(v * sc for v in box)
        base = _cover_base(big, vw, vh, box)
        a, b = _cover_moves(k, base, big.shape[1], big.shape[0], vw, vh)
        a, b = (_clamp(a, vw, vh, big.shape[1], big.shape[0]), _clamp(b, vw, vh, big.shape[1], big.shape[0]))
        kf = [(0, a, None), (n - 1, b, ease_io if n / FPS < 2.2 else ease_sine)]
        if kind == "parallax":
            m = cv2.imread(mask, cv2.IMREAD_GRAYSCALE)
            m = cv2.resize(m, (big.shape[1], big.shape[0]), interpolation=cv2.INTER_LINEAR).astype(np.float32) / 255
            hole = (cv2.dilate((m > 0.35).astype(np.uint8), np.ones((9, 9), np.uint8), iterations=2))
            s = 640 / max(big.shape[:2])
            small = cv2.resize(big, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
            hs = cv2.resize(hole, (small.shape[1], small.shape[0]), interpolation=cv2.INTER_NEAREST)
            filled = cv2.inpaint(small, hs, 7, cv2.INPAINT_TELEA)
            filled = cv2.resize(filled, (big.shape[1], big.shape[0]), interpolation=cv2.INTER_CUBIC)
            hf = cv2.GaussianBlur(hole.astype(np.float32), (0, 0), 6)[..., None]
            bgimg = (big * (1 - hf) + filled * hf)
            bgimg = cv2.GaussianBlur(bgimg, (0, 0), 1.6).astype(np.uint8)          # shallow depth of field
            alpha = cv2.GaussianBlur(m, (0, 0), 1.2)
            layers = [Layer(bgimg), Layer(big, alpha)]
            # the subject moves more than the world: bg drifts one way, fg pushes in and slides the other way
            sx = 1 if k % 2 else -1
            bga, bgb = base, (base[0] + sx * base[2] * 0.035, base[1], base[2] / 1.035)
            fga, fgb = base, _zoomed(base, 1.09, 0.5, 0.45)
            fgb = (fgb[0] - sx * base[2] * 0.02, fgb[1], fgb[2])
            kf = [(0, bga, None), (n - 1, bgb, ease_sine)]
            fg = [(0, fga, None), (n - 1, fgb, ease_sine)]
        else:
            layers = [Layer(big)]

    card_img = _render_card(card, vw) if card else None
    cd = min(1.6, n / FPS)
    shake_amp = vw * 0.012
    pipe = subprocess.Popen(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
         "-s", f"{vw}x{vh}", "-r", str(FPS), "-i", "-", "-vf", f"eq=contrast=1.05:saturation=1.10{post},format=yuv420p",
         "-frames:v", str(n), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18" if fmt == "short" else "20",
         "-pix_fmt", "yuv420p", "-r", str(FPS), "-an", out],
        stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    hero_box, hero_fps, hero_cur, hero_idx = None, 24.0, None, -1
    if kind == "hero":                                   # frames are streamed, never all held in memory
        hero_fps = hero_cap.get(cv2.CAP_PROP_FPS) or 24.0
        ok, hero_cur = hero_cap.read()
        hero_idx = 0
        pil = Image.fromarray(cv2.cvtColor(hero_cur, cv2.COLOR_BGR2RGB))
        hero_box = framing.crop_box(pil, aspect=vw / vh)

    try:
        for i in range(n):
            t = i / FPS
            if kind == "hero":
                j = int(t * hero_fps * 0.9)                # 0.9x: AI motion reads calmer and lasts longer
                while hero_idx < j:
                    ok, nxt = hero_cap.read()
                    if not ok:
                        break                                # clip ended: hold its last frame, the push continues
                    hero_cur, hero_idx = nxt, hero_idx + 1
                fr = hero_cur
                x0, y0, x1, y1 = hero_box
                base = _fit_cam(hero_box, vw, vh, fr.shape[1], fr.shape[0])
                cam = _lerp_cam(base, _zoomed(base, 1.05), ease_sine(i / max(1, n - 1)))
                frame, _ = Layer(fr).sample(cam, vw, vh)
                frame = frame.astype(np.float32)
            else:
                cam = _cam_at(kf, i)
                rot = 0.0
                if fx == "zoom" and t < 0.32:            # punch-in: start close, snap back with an expo ease
                    cam = _zoomed(cam, 1.0 + 0.25 * (1 - ease_expo(t / 0.32)))
                if fx == "shake" and t < 0.45:
                    decay = (1 - t / 0.45) ** 2
                    cam = (cam[0] + decay * shake_amp * math.sin(2 * math.pi * 13 * t) * cam[2] / vw,
                           cam[1] + decay * shake_amp * 0.8 * math.cos(2 * math.pi * 17 * t + 1) * cam[2] / vw,
                           cam[2])
                    rot = decay * 0.012 * math.sin(2 * math.pi * 7 * t)
                off, blur_px = 0.0, 0
                if entry == "whip" and t < 0.24:            # slide in from the side, smeared by its own speed
                    p = t / 0.24
                    off = (1 - ease_out(p)) * 0.45
                    blur_px = int(3 * (1 - p) ** 2 * vw * 0.06)
                c = (cam[0] + off * cam[2], cam[1], cam[2])
                frame, _ = layers[0].sample(c, vw, vh, rot)
                frame = frame.astype(np.float32)
                if fg is not None:
                    k0 = _cam_at(kf, i)
                    fc = _cam_at(fg, i)
                    fc = (fc[0] + off * fc[2] + (cam[0] - k0[0]), fc[1] + (cam[1] - k0[1]), fc[2] * cam[2] / k0[2])
                    fimg, fa = layers[1].sample(fc, vw, vh, rot)
                    # soft contact shadow under the cut-out sells the depth (blurred at 1/4 size: same look, 16x cheaper)
                    q = cv2.resize(fa, (vw // 4, vh // 4), interpolation=cv2.INTER_AREA)
                    q = cv2.GaussianBlur(q, (0, 0), vw * 0.003)
                    q = np.roll(np.roll(q, max(1, vw // 640), 1), max(1, vw // 400), 0)
                    sh = cv2.resize(q, (vw, vh), interpolation=cv2.INTER_LINEAR) * 0.35
                    frame *= (1 - sh)[..., None]
                    frame = _blend(frame, fimg.astype(np.float32), fa)
                if blur_px > 2:
                    kern = np.zeros((1, blur_px), np.float32)
                    kern[:] = 1.0 / blur_px
                    frame = cv2.filter2D(frame, -1, kern)

            if fx in ("zoom", "shake") and t < 0.55 and kind != "hero":
                lines = speed_lines(vw, vh, (i // 2) % 3, mono)
                a = lines * (0.75 if mono else 0.55) * (1 - ease_out(t / 0.55))
                frame = _blend(frame, np.full_like(frame, 255.0), a)
            if fx == "zoom" and i < 4:
                frame = _rgb_split(frame, (4 - i) * vw * 0.002)
            if fx == "flash":
                if i == 0:
                    g = cv2.cvtColor(np.clip(frame, 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY)
                    g = 255 - cv2.equalizeHist(g)
                    frame = cv2.cvtColor(g, cv2.COLOR_GRAY2BGR).astype(np.float32)
                elif t < 0.22:
                    w_ = 1 - ease_out((t - 1 / FPS) / 0.2)
                    frame = frame * (1 - w_) + 255 * w_
            if card_img is not None and t <= cd:
                dim = 0.42 * (min(1, t / 0.12) if t < cd - 0.15 else max(0, (cd - t) / 0.15))
                frame = frame * (1 - dim)
                frame = _paste_card(frame, card_img, t, cd)
            pipe.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
        pipe.stdin.close()
    except BrokenPipeError:
        pass
    if hero_cap is not None:
        hero_cap.release()
    err = pipe.stderr.read().decode(errors="replace")
    if pipe.wait():
        raise RuntimeError("ffmpeg failed:\n" + err[-2000:])
