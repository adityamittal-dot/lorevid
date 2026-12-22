"""Render one beat in its own process (no GIL contention, no fork-after-threads hazards):
python beat_job.py '<json kwargs for video.beat_clip>'"""
import json
import sys

import video

if __name__ == "__main__":
    kw = json.loads(sys.argv[1])
    video.beat_clip(kw.pop("img"), kw.pop("frames"), kw.pop("out"), kw.pop("k"), **kw)
