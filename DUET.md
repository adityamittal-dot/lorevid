# Duet batch (One Piece reserve, done entirely by Claude Duet)

Claude Duet does every step itself, on its own cloud computer, paid from the Duet credit. **Never start a Claude Code
session or a claude.ai chat for this work**: those bill the owner's Pro plan, which must not be used.

Job: write One Piece reserve sets into `scripts/reserve/`. A set is `R##-L` (standard long) + `R##-Ls1` + `R##-Ls2`
(Shorts), with notes in `notes/reserve/<id>.md`. `reserve.py fill` (render.yml) moves the oldest set into each empty
Mon/Wed/Fri/Sun slot, and the pipeline renders, uploads and publishes it. Duet only writes scripts.

## Setup (once)
Clone https://github.com/adityamittal-dot/lorevid on your computer (the GitHub connection on the owner's Claude
account has push access). Python 3 standard library is enough: `python3 plan.py reserve`,
`python3 validate_script.py <file>`. Read WRITER.md fully once (sections 4-8 are the writing rules) and
CLOUD_BATCH.md steps 2-3 (the writer and editor briefs you will follow yourself).

## Budget
- Total for this project: **$450 of Duet credit.** Check the credit meter before each round and stop when the
  project has used $450.
- **Never let work fall to the Pro plan.** If the weekly credit (resets Tuesdays) would run out mid-round, stop
  before starting the round and wait for the reset. The credit runs through 2027-01-08; stop then.

## Rules
- **One Piece only**, `"series": "onepiece"`.
- **Latest talk, released chapters only.** Topics come from your research: the newest chapters on MANGA Plus and what
  fans argue about now. No leaks or spoilers.
- **It publishes up to 5 weeks after you write it.** Anchor claims to chapters ("as of Chapter 1202"). No "this week",
  "next Sunday", unnumbered "the new chapter", or dates in titles. Don't build a video on a question the next chapter
  is likely to answer.
- Standard long rules from WRITER.md (9-12 min, 1800-2400 words), no `"deep"`. Every long has a `"style"`; rotate
  styles within a round, at most 1 What If per 6 longs, at least 1 broad "Every/All/Ranked" title per 6.
- Not in the last 60 titles: `python3 -c "import json,glob;print('\n'.join(json.load(open(f))['title'] for f in sorted(glob.glob('scripts/*/*.json'))[-60:]))"`.
- **Footage rules (WRITER.md §7, "Footage rules")**: pictures only via the wiki pipeline; no anime episode clips, no
  other creators' animations or edits, no narration-free stretches. Never add `"hero": true` yourself.
- Every fact is backed by a chapter number and a URL you actually opened (wiki chapter/character pages, MANGA Plus).
  Drop anything you can't back.

## Quality bar (the point of all this)
Every long must be something a One Piece fan watches to the end. Use Opus 5.5 for every step. Quality beats
quantity: write fewer sets rather than ship one below this bar.

What our data says (data/performance.md, "Long video retention"): the best longs kept 32-33% of viewers at the
halfway mark ("Blackbeard Is Quietly Rebuilding His Father's Crew", "Why Imu Never Leaves That Throne"), and they
were sharp single claims with fresh evidence. Recaps and broad explainers fell to 11-13%. **Target: 50%+ still
watching at 60 s and 35%+ at the halfway mark.**

1. **Style study, before round 1** (`data/duet/style-study.md`): read the transcripts, or watch the first 2 minutes
   and the chapter list, of 5 top One Piece long videos from the last 30 days (GrandLineReview, Plot Armor,
   Strawhatists and the like). Add our best 3 and worst 3 retention rows. Write down the patterns: how the first
   15 s deliver the title, how often new evidence lands, how they re-hook, how they end. Learn the patterns; never
   copy their lines or their exact theories.
2. **Topic test.** Fans already know the plot, so every long needs one original, arguable claim plus evidence they
   haven't connected. Examples: a callback across 500+ chapters, a panel detail, a translation nuance, a pattern Oda
   repeats. If the honest one-line pitch is "recap of X", drop the topic.
3. **Evidence density.** 4-6 evidence beats, each with a chapter number, and at least 3 "most fans missed this"
   details found by re-reading the wiki chapter pages. Steelman the strongest counter-argument. End on a verdict
   plus what it predicts.
4. **Three titles.** Write 3 options per long (WRITER.md section 7), pick the strongest, keep the others in the notes.
   The first 10 seconds of the script must pay off the chosen title exactly.
5. **Fan test** (a separate task after the editor): read the long twice, once as a hardcore fan who has read every
   chapter and once as an anime-only viewer. Mark every line where either would click away (already known, vague,
   slow, recap, wrong, written-not-spoken) and every fact error. Rewrite the marked lines. Repeat until there are no
   marks in the first 2 minutes and at most 3 in the whole video. Record the marks and fixes under
   `## Fan test` in the notes.
6. **Read-aloud pass.** It is narrated by TTS at ~180 wpm, so every line has to sound natural spoken: 8-20 words, no
   parentheses, no lists, names said in full the first time.
7. **Editor scores of 9+**, not 8+, for hook, evidence, originality, retention and accuracy.
8. **Shorts** get the same care: the first line is the hook, there is one surprising fact, and the loop ending lands.

## Round (6 sets)
1. **Research** (brief saved to `data/duet/brief-<date>-round<N>.md`): newest chapter + date, factual summary of the last
   6 chapters with wiki URLs; 25 hot topics ranked by evidence (r/OnePiece top week/month, top One Piece theory
   YouTube videos of the last 14 days with views); a fact sheet "claim, Ch. N, URL". Also read data/trends.md and
   data/performance.md (copy what our best-retaining longs did). Later rounds can reuse the earlier brief plus a
   short update for chapters released since.
2. **Pick 6 topics** and IDs (next free numbers after the highest R## anywhere in scripts/ or notes/).
3. **Write** each set following CLOUD_BATCH.md step 2's brief (paths `scripts/reserve/`, `notes/reserve/`): notes with
   Sources, Angle, Self-review, Fact check, `New names:`. Each Short argues one side point, never the long's headline
   answer, and has `end_text` and a bridge line.
4. **Edit as a different reviewer** (then the Quality bar's fan test and read-aloud pass): review each long in a separate Duet task that did not write it, following
   CLOUD_BATCH.md step 3's brief (false-premise check first; `## Editor review` starting `Reviewer: independent editor`,
   honest scores, every score 8+ or rewrite).
5. **Audit the round** (again a separate task): every Short's claims against its parent long and the brief; padding and
   repeated lines; wording that will go stale.
6. **Validate:** `python3 validate_script.py` on every file. The only allowed error is "notes/<id>.md not found"
   (reserve notes are found after the fill moves them). Drop sets that still fail, and drop a long marked
   FALSE PREMISE with its Shorts.
7. **Push:** append each `New names:` to `data/pronounce_missing.md` as `- Name (<id>)`, then one commit
   `reserve: <ids> (Duet round <N>)` on a new branch `claude/duet-round<N>` and push it. render.yml merges `claude/*`
   branches into main within 3 hours. Never push to main directly and never edit other files.
8. **Report to the owner:** titles pushed, sets dropped and why, `python3 plan.py reserve`, credit used so far.

## Weekly check (Sundays, after the new chapter is on MANGA Plus)
For every reserve script not yet published, check whether the new chapter contradicts it. Fix those lines (or
`git rm` the whole set if its premise no longer holds), validate, push as `claude/duet-fix-<chapter>`, report.
If the reserve drops under 6 sets and budget remains, run another round.
