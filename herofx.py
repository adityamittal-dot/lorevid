"""AI hero shots: a few key stills per video become 3-5 s animated clips (image-to-video), cut in as one beat.

TEST FEATURE, OFF by default. On only for scripts with "hero": true, ids listed in channel.json "hero_test",
or HERO_FORCE=1 (preview runs).

Monetization-safety rules (enforced here, see WRITER.md "Footage rules"):
  1. Source = only the wiki still this video already shows on that line (the same picture, animated). No anime
     episode footage, no other creators' clips or animations, no text-to-video scenes invented from nothing.
  2. Colour anime stills only. Manga pages are never animated (that would be an unofficial chapter adaptation).
  3. Always under narration: a hero beat sits inside a narrated line, never in a silent or music-only stretch.
  4. Small share: at most HERO_MAX_SHARE of the runtime, at most HERO_MAX_SECS per clip, MIN_GAP lines apart,
     so the video stays our commentary with our edit, never a montage of generated scenes.
  5. Disclosure: any video with a hero clip is uploaded with containsSyntheticMedia = true.
  6. Spend cap per video (channel.json hero_max_usd, default 1.0 USD); no balance or any error = normal beat.
"""
import json
import os
import subprocess
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

import requests

API = "https://gen.pollinations.ai"
MODEL = "bytedance/seedance-1-pro-fast"        # start-frame image-to-video, 720p, ~0.021 USD per second
PRICE_PER_SEC = 0.0211
CLIP_SECS = 5
HERO_MAX_SHARE = 0.15
HERO_MAX_SECS = 5.0
MIN_GAP = 3
MAX_CLIPS = {"short": 3, "long": 6}
PROMPT = ("Animate this exact anime frame with subtle, natural motion only: hair and clothes moving in the wind, "
          "slight breathing, drifting dust and light particles, a slow cinematic camera push-in. Keep the original "
          "art style, line art, colours, characters and composition exactly the same. No new characters, no new "
          "objects, no text, no scene change, no cuts.")


def enabled(script, channel_cfg):
    return (os.environ.get("HERO_FORCE") == "1" or script.get("hero") is True
            or script.get("id") in (channel_cfg.get("hero_test") or []))


def choose_lines(lines, segs, fmt):
    """Line indexes that may get a hero clip, by the rules above (the image check comes later)."""
    total = sum(segs)
    budget = total * HERO_MAX_SHARE

    def prio(i):
        ln = lines[i]
        p = 0
        if i == 0:
            p += 3                                      # the hook: first seconds decide the swipe
        if ln.get("fx", "none") in ("zoom", "shake", "flash"):
            p += 2
        if ln.get("card"):
            p += 1
        return (-p, -segs[i])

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


def _aspect(path):
    from PIL import Image
    with Image.open(path) as im:
        r = im.width / im.height
    opts = {"16:9": 16 / 9, "4:3": 4 / 3, "1:1": 1.0, "3:4": 3 / 4, "9:16": 9 / 16}
    return min(opts, key=lambda k: abs(opts[k] - r))


def _headers():
    tok = os.environ.get("POLLINATIONS_TOKEN", "")
    return {"Authorization": f"Bearer {tok}"} if tok else {}


def balance():
    try:
        r = requests.get(f"{API}/account/balance", headers=_headers(), timeout=30)
        if r.ok:
            return float(r.json().get("balance", 0))
        print(f"  hero: balance check failed ({r.status_code} {r.text[:120]})", flush=True)
    except Exception as e:
        print(f"  hero: balance check failed ({e})", flush=True)
    return 0.0


def _valid(mp4):
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                              "default=nw=1:nk=1", mp4], capture_output=True, text=True, timeout=30).stdout
        return float(out.strip() or 0) >= 2.0
    except Exception:
        return False


def generate(img_path, url, out_mp4, timeout=420):
    """One clip from the still at `url` (img_path only sets the aspect). Returns out_mp4 or None."""
    if os.path.exists(out_mp4) and _valid(out_mp4):
        return out_mp4
    params = {"model": MODEL, "image": url, "duration": CLIP_SECS, "resolution": "720p",
              "aspectRatio": _aspect(img_path), "seed": zlib.crc32(url.encode()) % 100000}
    h = dict(_headers(), Prefer="respond-async")
    try:
        r = requests.get(f"{API}/video/{quote(PROMPT, safe='')}", params=params, headers=h, timeout=320)
        if r.status_code == 200 and r.headers.get("content-type", "").startswith("video"):
            data = r.content
        elif r.status_code == 202:
            job = r.json()["id"]
            t0 = time.time()
            while time.time() - t0 < timeout:
                time.sleep(6)
                st = requests.get(f"{API}/v1/jobs/{job}", headers=_headers(), timeout=30).json()
                if st.get("status") == "succeeded":
                    break
                if st.get("status") == "failed":
                    print(f"  hero: job failed ({json.dumps(st)[:200]})", flush=True)
                    return None
            else:
                print("  hero: job timed out", flush=True)
                return None
            res = requests.get(f"{API}/v1/jobs/{job}/result", headers=_headers(), timeout=120)
            if not res.ok:
                return None
            data = res.content
        else:
            print(f"  hero: request failed ({r.status_code} {r.text[:200]})", flush=True)
            return None
        with open(out_mp4, "wb") as f:
            f.write(data)
        return out_mp4 if _valid(out_mp4) else None
    except Exception as e:
        print(f"  hero: {e}", flush=True)
        return None


def generate_many(reqs, max_usd):
    """reqs = [(key, img_path, url, out_mp4)] -> {key: mp4} for the clips that worked, within the spend cap."""
    if not reqs or not os.environ.get("POLLINATIONS_TOKEN"):
        if reqs:
            print("  hero: no POLLINATIONS_TOKEN, skipping", flush=True)
        return {}
    cost = PRICE_PER_SEC * CLIP_SECS
    n = min(len(reqs), int(max_usd // cost))
    bal = balance()
    n = min(n, int(bal // cost))
    if n <= 0:
        print(f"  hero: skipped (balance {bal:.2f} USD, cap {max_usd:.2f} USD, {cost:.2f} USD per clip)", flush=True)
        return {}
    reqs = reqs[:n]
    print(f"  hero: generating {n} clip(s), about {n * cost:.2f} USD (balance {bal:.2f})", flush=True)
    with ThreadPoolExecutor(max_workers=min(4, n)) as ex:
        outs = list(ex.map(lambda q: generate(q[1], q[2], q[3]), reqs))
    got = {q[0]: o for q, o in zip(reqs, outs) if o}
    print(f"  hero: {len(got)} of {n} clip(s) ready", flush=True)
    return got
