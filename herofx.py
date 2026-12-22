"""AI hero shots: a few key stills per video become ~5 s animated clips, cut in as one beat. 100% free.

Clips are made AHEAD of the render by herokaggle.py on Kaggle's free GPU (Wan 2.2 image-to-video 14B, open
weights) and stored as assets of the GitHub release "hero-clips" (public, free). The render only downloads them;
it never calls a paid API, and when a clip is missing the line simply gets the normal animation.

TEST FEATURE, OFF by default: on only for scripts with "hero": true (or HERO_FORCE=1 in preview runs).

Monetization-safety rules (enforced here and in herokaggle.py, see WRITER.md "Footage rules"):
  1. Source = only a wiki still this video shows on that very line (the same picture, animated). No anime
     episode footage, no other creators' clips or animations, no text-to-video scenes invented from nothing.
  2. Colour anime stills only. Manga pages are never animated (that would be an unofficial chapter adaptation).
  3. Always under narration: a hero beat sits inside a narrated line, never in a silent or music-only stretch.
  4. Small share: at most HERO_MAX_SHARE of the runtime, at most HERO_MAX_SECS per clip, MIN_GAP lines apart,
     so the video stays our commentary with our edit, never a montage of generated scenes.
  5. Disclosure: any video with a hero clip is uploaded with containsSyntheticMedia = true.
"""
import hashlib
import json
import os
import subprocess

import requests

REPO = os.environ.get("GITHUB_REPOSITORY", "adityamittal-dot/lorevid")
RELEASE = "hero-clips"
HERO_MAX_SHARE = 0.15
HERO_MAX_SECS = 5.0
MIN_GAP = 3
MAX_CLIPS = {"short": 3, "long": 6}
WPS = {"short": 2.9, "long": 2.9}          # narration speed for estimating line length before TTS


def enabled(script):
    return os.environ.get("HERO_FORCE") == "1" or script.get("hero") is True


def title_key(script):
    return hashlib.sha1(f"{script.get('format')}|{script.get('title', '')}".encode()).hexdigest()[:12]


def clip_key(url):
    return hashlib.sha1(url.encode()).hexdigest()[:16]


def est_segs(script):
    fmt = script.get("format", "short")
    return [len(ln.get("text", "").split()) / WPS[fmt] + 0.35 for ln in script.get("lines", [])]


def choose_lines(lines, segs, fmt):
    """Line indexes that may get a hero clip, by the rules above."""
    budget = sum(segs) * HERO_MAX_SHARE

    def prio(i):
        ln = lines[i]
        p = (3 if i == 0 else 0) + (2 if ln.get("fx", "none") in ("zoom", "shake", "flash") else 0)
        return (-(p + (1 if ln.get("card") else 0)), -segs[i])

    cands = [i for i, ln in enumerate(lines) if ln.get("text", "").strip() and segs[i] >= 2.0]
    picked, used = [], 0.0
    for i in sorted(cands, key=prio):
        if len(picked) >= MAX_CLIPS[fmt]:
            break
        secs = min(segs[i], HERO_MAX_SECS)
        if used + secs > budget or any(abs(i - j) < MIN_GAP for j in picked):
            continue
        picked.append(i)
        used += secs
    return sorted(picked)


def enforce(cands, segs, fmt):
    """Rule 4 with the real narration timing: keep planned lines in order while they fit the share, gap and count
    caps (the plan was made from estimated timings)."""
    budget, used, keep = sum(segs) * HERO_MAX_SHARE, 0.0, []
    for i in cands:
        if i >= len(segs) or len(keep) >= MAX_CLIPS[fmt] or segs[i] < 2.0:
            continue
        secs = min(segs[i], HERO_MAX_SECS)
        if used + secs > budget or any(abs(i - j) < MIN_GAP for j in keep):
            continue
        keep.append(i)
        used += secs
    return set(keep)


def asset_url(name):
    return f"https://github.com/{REPO}/releases/download/{RELEASE}/{name}"


def _valid(mp4):
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                              "default=nw=1:nk=1", mp4], capture_output=True, text=True, timeout=30).stdout
        return float(out.strip() or 0) >= 2.0
    except Exception:
        return False


def _fetch(url, out):
    try:
        r = requests.get(url, timeout=120)
        if r.ok and r.content:
            with open(out, "wb") as f:
                f.write(r.content)
            return True
    except Exception as e:
        print(f"  hero: download failed ({e})", flush=True)
    return False


def load(script, work, segs):
    """{line: (wiki file title, local mp4)} for the clips made for this script, re-checked against the real
    narration timing (share cap, gap). Empty when the feature is off or nothing was generated yet."""
    if not enabled(script):
        return {}
    os.makedirs(os.path.join(work, "hero"), exist_ok=True)
    plan_path = os.path.join(work, "hero", "plan.json")
    if not os.path.exists(plan_path) and not _fetch(asset_url(f"plan-{title_key(script)}.json"), plan_path):
        print("  hero: no clip plan for this script yet (herokaggle.py has not run), normal beats", flush=True)
        return {}
    with open(plan_path) as f:
        plan = json.load(f)
    allowed = enforce([e["line"] for e in plan.get("lines", [])], segs, script.get("format", "short"))
    got = {}
    for e in plan.get("lines", []):
        i = e["line"]
        if i not in allowed:
            continue                                   # real timing moved the budget: rule 4 wins over the plan
        mp4 = os.path.join(work, "hero", f"{e['key']}.mp4")
        if (os.path.exists(mp4) and _valid(mp4)) or (_fetch(asset_url(f"{e['key']}.mp4"), mp4) and _valid(mp4)):
            got[i] = (e["title"], mp4)
    print(f"  hero: {len(got)} clip(s) ready for lines {sorted(got)}", flush=True)
    return got
