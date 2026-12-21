"""Backlog planner: what scripts still need to be written, and how many days of content are covered.

  python plan.py next [N]     print the next N missing script IDs (format, series, publish date)
  python plan.py status       print how many days of content are already covered
  python plan.py reserve      list the reserve sets in scripts/reserve (standard longs that auto-fill empty slots)

Reads the schedule from channel.json ("long_schedule", "shorts_per_day") and treats any id already present
in scripts/backlog/, scripts/queue/, scripts/done/ or scripts/failed/ as already written. Pure stdlib: this
runs in the writer's cloud session and on a laptop with no extra installs.
"""
import datetime
import json
import os
import re
import sys

REPO_DIR = os.path.dirname(os.path.abspath(__file__))
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
SCRIPT_DIRS = ["scripts/backlog", "scripts/queue", "scripts/done", "scripts/failed"]

# Non-long-day Shorts rotate series by weekday: One Piece every day except Tue (Naruto/Boruto) and Sat (JJK).
SHORT_SERIES_BY_WEEKDAY = {"Tue": "naruto", "Sat": "jjk"}
# Every 4th long video (counting all longs ever written, in date order) may break from One Piece.
LONG_OFF_SERIES = ["naruto", "jjk"]
# From this date every long and Short is One Piece (user decision 2026-12-21); earlier dates keep their old series.
ONE_PIECE_ONLY_FROM = "2026-12-21"


def load_channel(repo_dir=REPO_DIR):
    path = os.path.join(repo_dir, "channel.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def ist_today():
    """Today's date in IST (UTC+5:30), matching WRITER.md's "Date is today in IST"."""
    ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    return datetime.datetime.now(ist).date()


def existing_ids(repo_dir=REPO_DIR):
    """{id: path} for every script already written anywhere in the pipeline (backlog/queue/done/failed)."""
    out = {}
    for sub in SCRIPT_DIRS:
        d = os.path.join(repo_dir, sub)
        if not os.path.isdir(d):
            continue
        for name in os.listdir(d):
            if name.endswith(".json"):
                out[name[:-5]] = os.path.join(sub, name)
    return out


def _is_date(s):
    try:
        datetime.date.fromisoformat(s)
        return True
    except ValueError:
        return False


def longs_per_day(schedule, day):
    """How many long videos `day` gets: the matching schedule entry's "per_day" (default 1) on its days, else 0."""
    best, best_from = None, None
    for entry in schedule or []:
        try:
            efrom = datetime.date.fromisoformat(entry["from"])
        except (KeyError, ValueError):
            continue
        if efrom <= day and (best_from is None or efrom > best_from):
            best, best_from = entry, efrom
    if not best or WEEKDAYS[day.weekday()] not in best.get("days", []):
        return 0
    return int(best.get("per_day", 1))


def shorts_for(schedule, default, day):
    """Shorts cut from each long on `day`: the matching schedule entry's "shorts_per_day", else the global one."""
    best, best_from = None, None
    for entry in schedule or []:
        try:
            efrom = datetime.date.fromisoformat(entry["from"])
        except (KeyError, ValueError):
            continue
        if efrom <= day and (best_from is None or efrom > best_from):
            best, best_from = entry, efrom
    return int((best or {}).get("shorts_per_day", default))


def _entry_for(schedule, day):
    best, best_from = None, None
    for entry in schedule or []:
        try:
            efrom = datetime.date.fromisoformat(entry["from"])
        except (KeyError, ValueError):
            continue
        if efrom <= day and (best_from is None or efrom > best_from):
            best, best_from = entry, efrom
    return best or {}


def is_deep_day(schedule, day):
    """True when `day`'s first long is a deep dive (the matching schedule entry's "deep_days")."""
    return WEEKDAYS[day.weekday()] in _entry_for(schedule, day).get("deep_days", [])


def is_react_day(schedule, day):
    """True when `day`'s long is a chapter reaction (the matching schedule entry's "react_days"): it gets
    only 1 Short, so the week totals exactly 7 Shorts (react 1 + three long days x 2)."""
    return WEEKDAYS[day.weekday()] in _entry_for(schedule, day).get("react_days", [])


def long_id(date_str, k):
    """The k-th long of a day (1-based): "<date>-L", "<date>-L2", ... Its Shorts are "<id>s1", "<id>s2"."""
    return f"{date_str}-L" if k == 1 else f"{date_str}-L{k}"


def day_items(schedule, shorts_per_day, day, long_index):
    """Every script a day needs, as (items, new long_index). Every 4th long breaks from One Piece; each
    long's Shorts are cut from it. A day with no long gets plain Shorts by weekday series."""
    date_str, items = day.isoformat(), []
    n_long = longs_per_day(schedule, day)
    shorts_per_day = shorts_for(schedule, shorts_per_day, day)
    for k in range(1, n_long + 1):
        long_index += 1
        series = LONG_OFF_SERIES[(long_index // 4 - 1) % 2] if long_index % 4 == 0 else "onepiece"
        if date_str >= ONE_PIECE_ONLY_FROM:
            series = "onepiece"
        lid = long_id(date_str, k)
        item = {"id": lid, "format": "long", "series": series, "publish_date": date_str}
        n_shorts = shorts_per_day
        if k == 1 and is_react_day(schedule, day):
            item["react"] = True    # chapter reaction written after the Sunday chapter; 1 Short only
            n_shorts = 1
        elif k == 1 and is_deep_day(schedule, day):
            item["deep"] = True     # 26-36 min deep dive on an evergreen search topic; script sets "deep": true
        items.append(item)
        items += [{"id": f"{lid}s{s}", "format": "short", "series": series, "publish_date": date_str}
                  for s in range(1, n_shorts + 1)]
    # Schedules with "react_days" publish exactly one Short a day (short_slots_utc has one slot): the Shorts of a
    # long spill into the following no-long days, so those days need no standalone Shorts of their own.
    if not n_long and "react_days" not in _entry_for(schedule, day):
        series = SHORT_SERIES_BY_WEEKDAY.get(WEEKDAYS[day.weekday()], "onepiece")
        if date_str >= ONE_PIECE_ONLY_FROM:
            series = "onepiece"
        items += [{"id": f"{date_str}-m{s}", "format": "short", "series": series, "publish_date": date_str}
                  for s in range(1, shorts_per_day + 1)]
    return items, long_index


def _walk(repo_dir, days):
    """(day, items) for `days` days from tomorrow (IST), with long rotation counted from the schedule start
    so a date's series never shifts between sessions."""
    cfg = load_channel(repo_dir)
    schedule = cfg.get("long_schedule", [])
    shorts_per_day = int(cfg.get("shorts_per_day", 1))
    start = ist_today()   # today too: a slot still empty today can still be released and scheduled 3 h ahead
    first = datetime.date.fromisoformat(schedule[0]["from"]) if schedule else start
    long_index = 0
    day = min(first, start)
    while day < start:
        long_index += longs_per_day(schedule, day)
        day += datetime.timedelta(days=1)
    for _ in range(days):
        items, long_index = day_items(schedule, shorts_per_day, day, long_index)
        yield day, items
        day += datetime.timedelta(days=1)


def slot_series(repo_dir, day, lid):
    """The series the schedule plans for long `lid` on `day`, counting long rotation from the schedule start
    (the same count _walk() uses, so it never shifts). None if `lid` isn't one of that day's slots."""
    cfg = load_channel(repo_dir)
    schedule = cfg.get("long_schedule", [])
    shorts_per_day = int(cfg.get("shorts_per_day", 1))
    if not schedule:
        return None
    long_index, d = 0, datetime.date.fromisoformat(schedule[0]["from"])
    while d <= day:
        items, long_index = day_items(schedule, shorts_per_day, d, long_index)
        if d == day:
            return next((it["series"] for it in items if it["id"] == lid), None)
        d += datetime.timedelta(days=1)
    return None


def plan_items(n, repo_dir=REPO_DIR):
    """The next n missing script items (dicts: id, format, series, publish_date), earliest first,
    skipping anything already written."""
    existing = existing_ids(repo_dir)
    out = []
    for _, items in _walk(repo_dir, 730):
        out += [it for it in items if it["id"] not in existing]
        if len(out) >= n:
            break
    return out[:n]


def cmd_next(n):
    for item in plan_items(n):
        deep = "  DEEP-DIVE (\"deep\": true, formats.deep)" if item.get("deep") else ""
        if item.get("react"):
            deep = "  CHAPTER-REACTION (write after the Sunday chapter; push before 06:15 UTC on the day)"
        print(f"{item['id']}  format={item['format']}  series={item['series']}  publish={item['publish_date']}{deep}")


def cmd_status(repo_dir=REPO_DIR):
    """How many consecutive days from tomorrow already have every id they need (a "covered" streak),
    plus the total count still missing in the next 60 days."""
    existing = existing_ids(repo_dir)
    start = ist_today()   # today too: a slot still empty today can still be released and scheduled 3 h ahead
    covered_days, missing_60d, streak_broken = 0, 0, False
    for _, items in _walk(repo_dir, 60):
        day_missing = [it for it in items if it["id"] not in existing]
        missing_60d += len(day_missing)
        if not day_missing and not streak_broken:
            covered_days += 1
        else:
            streak_broken = True

    print(f"Fully covered from today ({start.isoformat()}): {covered_days} day(s) in a row.")
    print(f"Missing scripts in the next 60 days: {missing_60d}.")


def reserve_sets(repo_dir=REPO_DIR):
    """[(R## id, series, title, deep)] for every R##-L.json in scripts/reserve, oldest (lowest number) first."""
    d = os.path.join(repo_dir, "scripts", "reserve")
    out = []
    if os.path.isdir(d):
        for name in sorted(os.listdir(d)):
            m = re.fullmatch(r"(R\d+)-L\.json", name)
            if not m:
                continue
            try:
                with open(os.path.join(d, name), encoding="utf-8") as f:
                    data = json.load(f)
            except (OSError, ValueError):
                continue
            out.append((m.group(1), data.get("series", "?"), data.get("title", ""), bool(data.get("deep"))))
    return out


def cmd_reserve(repo_dir=REPO_DIR):
    sets = reserve_sets(repo_dir)
    for rid, series, title, deep in sets:
        print(f"{rid}  series={series}  deep={'yes' if deep else 'no'}  {title}")
    print(f"{len(sets)} reserve set(s) in scripts/reserve.")


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        sys.exit(1)
    cmd = args[0]
    if cmd == "next":
        n = int(args[1]) if len(args) > 1 else 6
        cmd_next(n)
    elif cmd == "status":
        cmd_status()
    elif cmd == "reserve":
        cmd_reserve()
    else:
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
