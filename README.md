# lorevid

An automated YouTube channel producing high-retention anime theory, breakdown, and "What If" videos covering **One Piece**, **Naruto / Boruto**, and **Jujutsu Kaisen**.

The channel publishes **1 vertical Short per day** alongside **4 long videos a week**: Monday (chapter reaction, written after the Sunday One Piece chapter), Wednesday (deep dive on 11-25, then a chapter-tied hot question from 11-30), Friday (standard long) and Sunday (deep dive) from 2026-11-18; Shorts are cut from the longs and spill onto the days between. Empty long slots are auto-filled from `scripts/reserve` by `reserve.py`. See `channel.json`'s `long_schedule`.

---

## How It Works

1. **Scripting**: Automated writer routines run three times daily, follow `WRITER.md` for research and quality rules, and push validated script JSON files to `scripts/queue/<id>.json` alongside research notes in `notes/<id>.md`.
2. **Merging & Queuing**: The `render.yml` workflow runs on GitHub Actions, merging incoming script branches into `main` and processing queued scripts in chronological order.
3. **Audio & Visual Pipeline**:
   - `tts.py` generates speech with word-level timestamps using Kokoro TTS.
   - `visuals.py` builds a picture pool from the wiki articles the script is about and ranks files against each line; `framing.py` crops them to fill the vertical frame.
   - `motion.py` draws every beat frame by frame (NumPy/OpenCV, piped to FFmpeg): eased sub-pixel camera moves, 2.5D parallax cut-outs (`cutout.py`), manga panel tours, impact effects and animated cards. `video.py` wraps it (the old FFmpeg zoompan renderer stays as the fallback) and does subtitles, audio ducking and sound effects.
   - `herofx.py` cuts in free AI hero clips (test feature, see below) made ahead of time on Kaggle by `hero.yml`.
4. **Scheduled Upload**: `upload.py` uploads the finished video to YouTube, assigns it to the series playlist, and schedules it for the next free publish slot in `channel.json`. The script's discussion question is posted as the first comment once the video goes public (the 3-hourly run does this).
5. **Alerts & Archive**: After each upload, ntfy sends your phone the title, the scheduled time (IST) and the YouTube Studio link, and the script moves to `scripts/done/<id>.json`.
6. **Daily Insights**: `insights.yml` runs daily, querying the YouTube Data API to update `data/performance.md` (video stats and YPP progress) and `data/trends.md` (high-velocity niche search trends).

---

## Visuals, Voice & Editing

- **Visual Sourcing**: `visuals.py` pulls every image on the wiki articles in the script's `pages` (and its wiki `sources`) from the public Fandom MediaWiki APIs, adds a file search on each line's `shot.search` and on the characters the line names, and ranks files by how many words their descriptive names share with the search words and the spoken line ("Zoro Stabs Sommers Chest.png"). Manga panels and anime screenshots only: icons, logos, merchandise, figurines, game renders and live-action stills are filtered out by file name AND by the wiki's own file categories ("Figurine Images", "Merchandise Images", "In-Game Images"...), and story stills (episode / plot categories) get a small preference. When a line still has fewer matching pictures than beats, it recuts distinct detail regions of the pictures it has (`framing.alt_box`: face, then hands, then weapon), so no shot holds much past ~2.6 s. Line 1 opens on the most colourful close-up match. AI images (`images.py`) are a last resort when the wiki has nothing. Stills only, shown under commentary; never episode footage.
- **Voice Narration**: Kokoro TTS with a weighted blend (`voice_blend` in `channel.json`, 65% `am_michael` + 35% `am_fenrir`) on CPU. Anime names are read from `pronounce.json` (fan pronunciation as phonemes), because Kokoro's own guesses were wrong ("Sasuke" came out as "SASS-ook") and viewers said so in the comments. Names the voice still had to guess are logged to `data/pronounce_missing.md` for the writer to add. Each line's built-in silence is trimmed and pauses are short, so Shorts run ~190-205 wpm with almost no dead air, like the niche's top Shorts. Chatterbox (Turbo/Nano) was tested on 2026-10-05 and not adopted: worse on anime names even with respellings, 3-5x slower than Kokoro on the 4-core CI runner, and no word timestamps for captions.
- **Music**: real cinematic tracks from Scott Buckley's CC BY 4.0 library (`music.py`, mapped to the five `music_mood`s), downloaded and cached in CI, cut at the track's most energetic stretch and leveled 6 dB (Shorts) / 9 dB (long) under the voice with light ducking. Every video that uses a track gets the required credit line in its description. Any licensed MP3 dropped into `music/<mood>/` joins the pool.
- **Dynamic Editing**:
  - **Shorts**: Full-screen pictures (content-aware 9:16 crop, no blurred bars) that change about every second: each line is split into 1-4 beats on word boundaries, each beat a different matching picture (or a punch-in recut when only one matches), with push-in / pull-out / drift motion. Plus punch zooms, camera shakes, flashes, procedural sound effects (whoosh, hit, riser), top-screen hook text (~2.5s), and two-word ASS captions with the active word highlighted in yellow (`#FFD21E`). Endings loop naturally into the hook. This matches what the top theory Shorts in the niche do (a cut every 0.8-1.2 s, full-bleed art).
  - **Motion (both formats, since 2026-12-22)**: every beat is drawn by `motion.py`. Camera moves are eased and sub-pixel (no zoompan stepping), five move families rotate so neighbours never repeat; about half the colour stills become 2.5D parallax shots (the character, matted by the open anime-segmentation model, floats over its own inpainted background); manga pages sit on a halftone backdrop and the camera reads them panel to panel; `fx` lines get a punch-in with speed lines and RGB split (`zoom`), a decaying shake with roll (`shake`) or an inverted impact frame plus white flash (`flash`); chapter starts and every 6th line whip in with motion blur; keyword cards pop in with an accent bar.
  - **Long Videos**: Built on what the niche's top long videos do (Facadify, Strawhatists, GrandLineReview): hard cuts to a new matching picture about every 1.7 s, anime stills full-frame and manga pages shown whole on a blurred backdrop, big keyword cards (`card`: "CHAPTER 1194"), chapter title cards and YouTube chapters, ~180 wpm narration (`speed.long` 1.18, tighter pauses), captions burned into the picture (drawn per beat clip, since the joined video is stream-copied) plus an uploaded caption track, and a 1280x720 thumbnail: one huge saturated character or a two-character split (`thumbnail.search2`), with 0-3 words along the bottom.

- **AI hero clips (free test, 2026-12-22)**: a few key colour stills per video become ~5 s animated clips. `hero.yml` (every 6 h) runs `herokaggle.py`: it plans the stills for every script with `"hero": true`, animates them on Kaggle's free GPU with Wan 2.2 image-to-video 14B (open weights; GGUF Q4 + lightx2v 4-step LoRA in headless ComfyUI, `kaggle/hero_kernel.py`) and stores them in the `hero-clips` GitHub release. At render time `herofx.py` downloads them; a missing clip just means the normal animation. No paid API anywhere. Rules: only the colour wiki still already on that line, never manga pages, at most 15% of runtime, 5 s per clip, 3+ lines apart, and the upload is flagged as altered/synthetic. Test scope: the Dec 25 long + its two Shorts (R17) and the Dec 27 Short (R18-Ls1).
- **Footage rules (monetization safety)**: no anime episode footage, no other creators' animations or edits (including AI "chapter adaptation" channels), no narration-free stretches. Full rules: `WRITER.md` §7 "Footage rules". Research behind all of this: `data/competitors-2026-12-visuals.md`.

---

## Channel Controls

Key settings are configured in `channel.json` or through GitHub repository variables:

| Control | Where to Set | Options / Default | Description |
| :--- | :--- | :--- | :--- |
| **Publish Mode** | Repo Variable `PUBLISH_MODE` | `schedule` (default), `private`, `public` | Controls visibility of new YouTube uploads. |
| **Publish Slots** | `channel.json` (`publish`) | UTC times (e.g. `12:00`, `14:30`...) | Daily upload time slots and minimum lead hours. |
| **Long Video Days** | `channel.json` (`long_schedule`) | 4/week (Mon/Wed/Fri/Sun) from 2026-11-18; Mon is a chapter reaction, Sun is a deep dive (plus Wed 11-25); from 11-30 Wed is a chapter-tied long | Days when long-form breakdown videos publish; each entry's `days` applies from its `from` date. |
| **Shorts Per Day** | `channel.json` (`shorts_per_day`) | `1` | One Short a day (one slot in `publish.short_slots_utc`): cut from the longs (`-Ls1`/`-Ls2`; Monday's reaction has just `-Ls1`) and spilling onto the following days. |
| **Voice Blend** | `channel.json` (`voice_blend`) | `{"am_michael": 0.65, "am_fenrir": 0.35}` | Weighted combination of Kokoro voice tensors. |
| **Voice Override** | Repo Variable `KOKORO_VOICE` | Voice ID (e.g. `am_michael`) | Overrides the voice blend with a single voice. |
| **Series & Weights** | `channel.json` (`series_weights`) | Franchise weight map | Topic distribution across One Piece, Naruto, and JJK. |
| **AI Disclosure** | Repo Variable `SYNTHETIC_DISCLOSURE` | `0` (default) or `1` | Sets YouTube's altered/synthetic content disclosure flag. Videos with an AI hero clip set it automatically. |
| **AI Hero Clips** | `"hero": true` in a script JSON | off by default | Free Kaggle-made hero clips for that script (needs secrets `KAGGLE_USERNAME` + `KAGGLE_KEY`). |
| **Background Music** | `music.py` `TRACKS`, or folder `music/<mood>/` | `hype`, `suspense`, `emotional`, `epic`, `chill` | Scott Buckley CC BY 4.0 tracks (credited automatically) plus any licensed MP3s you add. |

*Note: if no track can be downloaded, the pipeline falls back to a synthesized ambient pad.*

---

## Owner Routines

### Daily Routine (5 Minutes)
1. **Glance at Notifications**: When a video renders and uploads, ntfy pings your phone with the video title and Studio link.
2. **Review Scheduled Uploads**: Open YouTube Studio. Check the scheduled video and thumbnail; delete or reschedule if you want any adjustments before the publish time.
3. **Pin the First Comment**: A few hours after a video goes public, the pipeline posts its discussion question as the first comment. Pin it in YouTube Studio (the API cannot pin).
4. **Link Related Video on Shorts**: In YouTube Studio, edit the newly uploaded Short and set its **Related video** selector to the latest long-form video.

### Weekly Routine (10 Minutes)
- Review `data/performance.md` to see which topics, hooks, and formats generated the highest views per day and like rates.
- Review `data/trends.md` to inspect emerging high-velocity search queries across your series.

---

## Troubleshooting

- **Workflow Failures**: Check **GitHub Actions** > **render-and-publish**. Inspect logs on any failed step.
- **Failed Scripts**: If a script fails 3 consecutive render attempts, it is parked in `scripts/failed/` to avoid holding up the queue. Once resolved, move the JSON back to `scripts/queue/` to retry.
- **Trying renderer changes**: **Actions** > **preview-render** > Run workflow on any branch with script paths (e.g. `scripts/reserve/R17-Ls1.json`). It renders without uploading or moving anything and attaches the videos as an artifact.
- **AI hero clips**: **Actions** > **hero-clips** shows the Kaggle run (planned lines, per-clip timings, errors; `manifest.json` and `comfy.log` are attached as the `hero-out` artifact). Clips and plans live in the `hero-clips` release.
- **Quota Fallback**: If the main Google project hits a YouTube quota limit, uploads switch to the reserve project automatically (when its secrets are set).

---

## Monetization & Fair Use

- **YouTube Partner Program (YPP)**: Requires 1,000 subscribers and either 10M Shorts views in 90 days or 4,000 public watch hours. (Note: Starting 1 Feb 2027, new YPP thresholds adjust to 20M Shorts views or 8,000 watch hours). Long-form videos provide the most reliable path to meeting watch-hour criteria.
- **Copyright & Fair Use**: Every description credits the series' rights holders and the wiki the stills came from (`credit` per series in `channel.json`), the music (CC BY), and states that the video is fan commentary. Content consists of original commentary illustrated by brief still images and manga panels. Raw anime footage or full scenes are never used, nor other creators' animations; AI hero clips only animate a still already shown under narration and are disclosed as altered content. Content ID rarely matches still images; if a claim arrives, it usually only redirects that video's ad money. Dispute only when the video is clearly commentary.
- **Archive**: Former history-channel assets and scripts remain archived in `archive/history/`.
