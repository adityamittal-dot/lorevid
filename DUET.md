# Duet batch session (One Piece reserve, started by Claude Duet)

Claude Duet does the research in its own browser (this sandbox can't reach the fandom wiki, Reddit or YouTube) and
starts this Claude Code session with a message like:

```text
Follow DUET.md. Round 1. IDs: R15 R16 R17 R18 R19 R20.
Topics:
R15: <one line>
...
Research brief:
<the brief>
```

Your job: turn every ID into a full reserve set, `R##-L` (standard long) + `R##-Ls1` + `R##-Ls2` (Shorts), in
`scripts/reserve/` with notes in `notes/reserve/`. `reserve.py fill` (render.yml) moves the oldest set into each empty
Mon/Wed/Fri/Sun slot, and the pipeline renders, uploads and publishes it. You only write scripts.

## Rules for this batch
- **One Piece only.** `"series": "onepiece"` on every script.
- **Latest talk, released chapters only.** Topics come from the brief: the newest chapters and what fans argue about
  right now. Never use leaks or spoilers for chapters not yet out on MANGA Plus.
- **It publishes up to 5 weeks after you write it.** Anchor claims to chapters ("as of Chapter 1202"). No "this week",
  "next Sunday", "the new chapter" without its number, and no dates in titles. Don't build a video on a question the
  next chapter is likely to answer.
- Standard long rules from WRITER.md (9-12 min, 1800-2400 words), no `"deep"`. Every long has a `"style"`; rotate them
  across the round (reaction/explained/ranked/debate/whatif/analysis), at most 1 What If per round, at least 1
  broad-scope "Every/All/Ranked" title.
- Not in the last 60 titles: `python -c "import json,glob;print('\n'.join(json.load(open(f))['title'] for f in sorted(glob.glob('scripts/*/*.json'))[-60:]))"`.
- Facts: the wiki packs (`data/wiki/INDEX.md`, `grep -n` with [Ch. N] citations) for anything they cover; the brief
  for chapters newer than the packs. The brief's URLs count as Sources. Drop any claim neither supports.

## Steps
0. Save the brief verbatim to `data/duet/brief-<today>-round<N>.md`. If the topics are missing, pick them yourself
   from the brief. If the Agent tool is unavailable, stop and push nothing.
1. Start one `model: "sonnet"` writer per ID, in parallel, with CLOUD_BATCH.md step 2's brief, changed so that: files
   are `scripts/reserve/<id>.json` and `notes/reserve/<id>.md`; it also reads `data/duet/brief-*.md` (the newest
   one); and "notes/<id>.md not found" is the only validator error it may leave (reserve notes are found only after
   the fill moves them). Give it the long ID, both Short IDs, its topic, and the whole topic list.
2. When a writer finishes, start a separate `model: "sonnet"` editor with CLOUD_BATCH.md step 3's brief, using the
   reserve paths above. The notes need `## Editor review` beginning `Reviewer: independent editor`, every score 8+.
3. After all editors finish, one `model: "sonnet"` auditor for the whole round: for every Short, check each claim
   against its parent long and the brief (Short writers have invented facts before), and check each long for
   padding (repeated lines) and wording that will go stale. It fixes problems in place and lists what it changed.
4. Commit only sets whose long and Ls1 pass `python validate_script.py` apart from "notes ... not found". Drop a
   long whose editor said "FALSE PREMISE" with its Shorts. Append each committed script's `New names:` to
   `data/pronounce_missing.md` as `- Name (<id>)`. One commit:
   `git add scripts/reserve notes/reserve data/duet data/pronounce_missing.md && git commit -m "reserve: <ids> (Duet round <N>)"`,
   then push to this session's branch (render.yml merges `claude/*` branches into main).
5. Reply only with: the IDs pushed, the IDs dropped and why, and `python plan.py reserve`.

## Fix mode
If the message says `Follow DUET.md fix mode` with a chapter brief: for each reserve script it names, one Sonnet
editor rewrites the lines the new chapter contradicts (or, if the premise no longer holds, `git rm`s the whole set).
Validate, commit `reserve: fix <ids> after chapter <N>`, push, reply with what changed.
