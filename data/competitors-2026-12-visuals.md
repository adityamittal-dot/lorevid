# Visual study: how One Piece channels use clips, as of 2026-12-22

Method: YouTube search (yt-dlp, metadata only) across about 160 One Piece theory, chapter, What If and Shorts results. 26 videos were picked and their full metadata pulled. For 16 of them I read the storyboard frames, which YouTube samples at 1 frame per second on Shorts and 1 frame per 10 s on longs. Videos were not downloaded. Cut rates on longs cannot be measured from 10-second storyboards. Subscriber and view counts are snapshots from 2026-12-22.

## Breakouts (views far above channel size)
| Video | Channel (subs) | Views | Len | Age | What is on screen |
|---|---|---|---|---|---|
| SANJI AND ZORO FIND LUFFY NEW TRANSFORMATION, CH 1200 | FOTACHU (4.2K) | 662K | 0:45 | 4 wk | AI anime-style animation of a chapter not yet animated. Chinese subs and a Douyin-style watermark, so likely re-sourced from a Chinese creator. No narration. |
| NAMI & SANJI EAT A DEVIL FRUIT..., CH 1202 | FOTACHU (4.2K) | 247K | 0:57 | 12 d | Same format |
| One Piece Chapter 1199 Breakdown | GoBeyond Today (779) | 227K | 1:20 | 1 mo | FOTACHU's footage, credited in the description, with a news voice-over |
| LOKI REMEMBERS ROCKS D XEBEC, 1175 | Mr Normie YT (4.5K) | 128K | 1:39 | 4 mo | Anime episode clip with subs, then a black-and-white animated manga flashback |
| Luffy vs Imu, Animation | Artistic Ape (6.6K) | 1.33M | 0:59 | 7 wk | Original fan animation |
| How One Piece Would End If Modern Straw Hats Invaded Marineford | Hey Pirate (7.6K) | 968K | 15:09 | 7 wk | Anime clips (most frames), manga pages, picture-in-picture |
| What If Luffy, Ace and Sabo Were Reborn With Their Memories? | Shankists (12.8K) | 457K | 22:01 | 1 mo | Anime clips, AI chibi/pixel-art scenes, a masked "narrator" character at a mic, red-X overlays |
| What If Luffy Was Born With Joy Boy's Full Potential? | Aniriarty221 (6.5K) | 153K | 19:05 | 4 mo | Anime clips, a Luffy cutout on a sunburst with label cards, manga on a wood texture, big word cards |
| The Greatest Imu Theory Ever | Its Always Sunny In Enies Lobby (7.7K) | 188K | 32:19 | 11 mo | Not inspected |
| YOUNG SHANKS VS MIHAWK!! ..., 1202 SPOILERS | KaiyoBreeze (48K) | 192K | 24:00 | 5 d | Raw scan pages on a blurred backdrop, then translated text slides |

Bigger reference channels:
- Black Leg VinSmoke (161K, 263K views): anime clips plus manga panels, and custom composites such as Nika with fruit icons.
- Mr Morj (242K, 254K views): manga panels framed on paper and colour textures, a facecam inset, real-world props, anime at climaxes.
- Anime Balls Deep (2.4M, 620K views): manga on paper texture with speech bubbles highlighted yellow or blue, a cartoon avatar, anime clips, meme cutaways, REW and zoom-blur transitions.
- GrandLineReview (1.3M): facecam plus commissioned flat-style fan art.
- Facadify (123K, 637K views): anime clips, word-by-word kinetic captions, VS cards, thought bubbles.

## What lorevid does now
Wiki stills (anime screenshots and manga) with Ken Burns push, pull and drift, a punch-in, shake, flash, keyword cards, and manga pages on a blurred backdrop. No moving footage at all. Every breakout above has some real motion.

## The five ways channels get motion
1. **Real anime clips** (Hey Pirate, Shankists, Facadify, Aniriarty, VinSmoke). The most common approach and the best retention, but:
   - Toei runs Content ID on One Piece and has a history of mass takedowns: 150+ videos of one creator removed in Dec 2021 (Japan Times, CBR).
   - A Content ID claim usually sends ad revenue to Toei. YouTube community experts say claimed channels are pushed to the back of the YPP review queue, and YPP reviewers read claims as "not your content" (reused content).
   - The Kadokawa subpoena case (2026, see competitors-2026-11.md §5) found clip-plus-TTS review videos "not sufficiently transformative".
   - There is no clean source: clips have to be ripped from streams or YouTube uploads, against ToS. The 2026-09-28 rule is no piracy sites.
2. **AI-animated manga or anime stills** (FOTACHU, GoBeyond, Mr Normie). Image-to-video models turn a still into a 3-5 s anime-style shot.
   - Not matched by Content ID (there's no reference file), and it's the only way to "animate" chapters that aren't animated yet. That's exactly what FOTACHU's 662K is.
   - Still a derivative of Oda's art, so the same legal footing as panels or stronger, and it must be disclosed as altered/synthetic (the Data API `status.containsSyntheticMedia`).
   - Pure adaptation with no commentary (FOTACHU) is reused/inauthentic risk. Over our narration, it's commentary.
   - Cost on fal.ai: cheapest 720p models about $0.045/s ($0.23 per 5 s clip), mid-tier $0.08-0.17/s.
3. **Motion manga done in the editor** (Mr Morj, ABD, KaiyoBreeze): the camera travels panel to panel across a full page, bubbles are highlighted, panels sit on paper or blurred textures with shadows, plus impact zooms, speed lines and REW/glitch transitions. Free, and the same legal footing as today.
4. **A recurring character or custom art** (Shankists' masked narrator, ABD's avatar, GLR's commissioned art, Shankists' AI chibi scenes): an original asset that makes the channel recognisable, which counts as "your spin" for reused-content review.
5. **Meme and real-world cutaways** (ABD's reaction clips, Morj's calendar prop): 1-2 s pattern interrupts.

## Format signals (beyond visuals)
- **What If stories are the strongest small-channel format:** Hey Pirate 968K at 7.6K subs, Shankists 457K at 12.8K, Aniriarty 153K at 6.5K, Yeagerists 11.5M. All 15-22 min. This matches competitors-2026-11.md item 6.
- **Chapter visuals within days of release win Shorts:** FOTACHU 662K and 247K. A reposter crediting FOTACHU got 227K at 779 subs.

## Recommendations (ranked)
1. **Motion-manga upgrade in video.py (free, no new legal risk).**
   - Panel-to-panel camera path across full pages, using panel boxes from simple gutter detection.
   - Highlight the quoted bubble.
   - Paper or texture backdrops with a drop shadow.
   - Speed-line and impact-frame overlays on `fx` beats.
   - REW/glitch and whip transitions.
   - 2.5D parallax (split the subject from the background with a depth or matte model) for a sense of camera movement.
2. **AI motion for "hero" beats.** Mark 3-6 beats per long and 2-3 per Short as `motion: true`. At render time, send that beat's wiki still to an image-to-video API and use the 3-5 s result in place of Ken Burns.
   - Estimated cost: 1-2.5 USD per long and 0.5-1 USD per Short at about $0.045-0.08/s. That's roughly 40-90 USD a month at 4 longs a week plus a daily Short.
   - Set `containsSyntheticMedia` on upload.
   - A/B on retention (AV%) for 2 weeks before it becomes the default.
3. **Do not add ripped anime clips while pre-YPP.** Claims would hand revenue to Toei and endanger the YPP review that is the whole goal. Revisit only after monetization, and only as short (<5 s) clips under commentary.
4. **Add a recurring narrator character** (a small original mascot bust in a corner on long videos, reacting on cards) as the channel's spin.
5. **Test a What If story long** (15-20 min) in one weekly slot.

## What was built (2026-12-22)
1. **Motion upgrade, done and live on main:**
   - `motion.py` draws every beat in NumPy/OpenCV with eased sub-pixel camera moves.
   - `cutout.py` gives about half the colour stills a parallax cut-out.
   - Manga pages sit on a halftone backdrop with panel-to-panel camera tours.
   - Speed lines, impact frames, white flashes and whip entries; animated cards that keep apostrophes.
   - Preview renders: a long takes about 30 min on CI, a Short about 4-5 min.
2. **AI hero beats, free test:**
   - Pollinations/Seedance was rejected because the user wants zero spend.
   - Clips come from Wan 2.2 I2V 14B on Kaggle's free T4 (`hero.yml`, `herokaggle.py`, `kaggle/hero_kernel.py`) and are cached in the `hero-clips` release.
   - On for R17-L, R17-Ls1, R17-Ls2 and R18-Ls1. Compare their AV% with neighbouring videos before widening.
3. **Ripped anime clips:** not used, by rule (WRITER.md §7 "Footage rules").
4. **Picture quality:**
   - Merch, figurines, games and live-action are blocked by wiki category.
   - The search now includes the characters the line names.
   - Lines short of pictures recut distinct detail regions.
   - Simulated on R17-L: merch picks 2 -> 0, lines holding one shot over 2.6 s 46 -> 0.
5. **Still open:** a recurring narrator mascot (item 4) and a What If story long test (item 5).
