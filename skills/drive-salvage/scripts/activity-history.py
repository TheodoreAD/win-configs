"""What was played and browsed over the years, merged from every drive. Dates and counts only.

Games come from the save archive's games.json files, plus Linux homes read with `linux-games`. Browsing is
stored as visits per month and subject: never an address, a title or a search.

Usage (the archive is $GAME_SAVES_HOME, or --archive):
  python <skill>/scripts/activity-history.py linux-games old-laptop --home /mnt/old/home/me
  python <skill>/scripts/activity-history.py games --out notes/gaming-history.md     # and gaming-history.csv
  python <skill>/scripts/activity-history.py visits old-laptop-chrome --db <profile>/History
  python <skill>/scripts/activity-history.py browsing --out notes/browsing-history.md

`linux-games` and `visits` read one source and store what they found, so the source can go afterwards. `games`
and `browsing` write the merged result between two marker lines of a Markdown file, and leave the rest of that
file alone. See references/activity-history.md.

Kept in the archive's `activity/` folder, never in this repo:
  settings.json          names and rules, edited by hand (all optional):
    {"places": {"c": "main PC"},                      how to call a target or a Linux home
     "aliases": {"DoNotStarve": "Don't Starve"},      save folder to game name
     "steamNames": {"480": "Spacewar"},               Steam ids nothing else names
     "ignore": ["^Steam emulator saves"],             entries that aren't games, as patterns
     "subjects": {"shopping": "myshop\\\\.example"}}    more site patterns, tried before the built-in ones
  games/<name>.json      a Linux home's play records
  visits/<name>.json     a browser profile's counts

Runs on Windows and Linux. Standard library only.
"""

import argparse
import collections
import csv
import json
import os
import re
import sqlite3
import sys
import time
from pathlib import Path
from typing import NoReturn
from urllib.parse import quote, urlsplit

START, END = "<!-- activity-history: generated, edits here are lost -->", "<!-- /activity-history -->"

# Folders under a Windows profile (Proton and Wine have one per game) where games keep saves.
SAVE_PARENTS = ["Documents", "Documents/My Games", "Saved Games", "AppData/Local", "AppData/Roaming", "AppData/LocalLow/*"]
NATIVE_SAVES = [".config/unity3d/*/*", ".t-engine", ".klei/*", ".renpy/*", ".local/share/godot/app_userdata/*",
                ".local/share/Paradox Interactive/*"]
NOT_SAVES = re.compile(
    r"^(My Games|Microsoft|Temp|CEF|cache.*|crash.*|NVIDIA.*|D3DSCache|CryptnetUrlCache|Steam|openvr|UnrealEngine|Unity"
    r"|Package Cache|Packages|Programs|Battle\.net|Blizzard.*|GOG\.com|Galaxy.*|ConnectedDevicesPlatform|INet.*|History"
    r"|Valve Corporation)$", re.I)
NOT_SAVE_FILES = re.compile(r"(shadercache|/cache/|gpucache|webcache|crash|/logs?/|\.(log|dmp|tmp|cache)$)", re.I)
NOT_STEAM_GAMES = re.compile(r"^(Steam Linux Runtime|Steamworks|Proton )", re.I)

# Chromium's visit_source for visits taken over from another browser: Firefox, Internet Explorer and Safari, and
# 8, which Edge gives the ones it keeps copying from Chrome. Counted, they would double that browser's own.
IMPORTED = "3, 4, 5, 8"

SUBJECTS = {
    "games": r"steam|gog\.com|nexusmods|fandom\.com|wiki\.gg|fextralife|pathofexile|blizzard|battle\.net|ign\.com|pcgam"
             r"|rockpapershotgun|gamefaqs|howlongtobeat|itch\.io|igdb|protondb|lutris|epicgames|game|metacritic",
    "AI assistants": r"claude|anthropic|openai|chatgpt|gemini\.google|perplexity|copilot|huggingface",
    "programming and tech": r"github|gitlab|stackoverflow|stackexchange|superuser|serverfault|askubuntu|python|pypi|npmjs"
                            r"|readthedocs|docker|kubernetes|developer\.|dev\.to|medium\.com|jetbrains|ubuntu|aws|cloud\.google"
                            r"|arxiv|ycombinator|^localhost$|^(127|192\.168|10)\.",
    "video, films and music": r"youtube|netflix|imdb|twitch|spotify|hbo|disneyplus|primevideo|trakt|crunchyroll|vimeo"
                              r"|soundcloud|bandcamp|rottentomatoes|subtitle",
    "forums and social": r"reddit|facebook|instagram|twitter|^x\.com$|linkedin|discord|whatsapp|telegram|messenger|quora"
                         r"|bsky|mastodon|pinterest|imgur",
    "shopping": r"amazon|ebay|aliexpress|ikea|decathlon|temu|shop|store\.",
    "maps and travel": r"^maps\.|booking\.|airbnb|tripadvisor|waze|skyscanner",
    "mail, files and search": r"\.google\.|^google\.|^bing\.|duckduckgo|outlook|office\.com|dropbox|yahoo",
    "reading and reference": r"wikipedia|wiktionary|britannica|goodreads|archive\.org|substack|bbc\.|theguardian|nytimes"
                             r"|reuters|economist|translate|merriam|news",
}


def die(msg: str) -> NoReturn:
    sys.exit(f"activity-history: {msg}")


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def write_json(path: Path, data) -> None:
    write_text(path, json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def day(ts: float) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(ts))


def write_between_markers(path: Path, title: str, body: str) -> None:
    block = f"{START}\n\n{body.strip()}\n\n{END}"
    old = path.read_text(encoding="utf-8") if path.exists() else f"# {title}\n\n{START}\n{END}\n"
    if old.count(START) != 1 or old.count(END) != 1 or old.index(START) > old.index(END):
        die(f"{path} exists without the two marker lines, so nothing was written. Add them where the result goes:\n{START}\n{END}")
    write_text(path, old[:old.index(START)] + block + old[old.index(END) + len(END):])


# --- games

def save_months(folder: Path) -> list[str]:
    """The months in which files under `folder` last changed."""
    months = set()
    for top, _, files in os.walk(folder):
        for name in files:
            path = os.path.join(top, name)
            if not NOT_SAVE_FILES.search(path.replace("\\", "/")):
                months.add(day(os.lstat(path).st_mtime)[:7])
    return sorted(months)


def windows_saves(drive_c: Path) -> list[tuple[str, list[str]]]:
    """Save folders in a Proton or Wine drive, as (name, months)."""
    found = []
    for parent in SAVE_PARENTS:
        for folder in drive_c.glob(f"users/*/{parent}/*"):
            if folder.is_dir() and not folder.is_symlink() and not NOT_SAVES.match(folder.name) and "/Microsoft/" not in folder.as_posix():
                if months := save_months(folder):
                    found.append((folder.name, months))
    return found


def vdf_value(text: str, name: str) -> str:
    m = re.search(rf'"{name}"\s+"([^"]*)"', text)
    return m.group(1) if m else ""


def steam_records(root: Path, out: dict) -> None:
    for manifest in root.glob("steamapps/appmanifest_*.acf"):
        text = manifest.read_text(encoding="utf-8", errors="replace")
        out["names"][vdf_value(text, "appid")] = vdf_value(text, "name")
    for config in root.glob("userdata/*/config/localconfig.vdf"):
        text = config.read_text(encoding="utf-8", errors="replace")
        for app, body in re.findall(r'"(\d+)"\s*\{([^{}]*"(?:LastPlayed|Playtime)"[^{}]*)', text):
            minutes, last = int(vdf_value(body, "Playtime") or 0), int(vdf_value(body, "LastPlayed") or 0)
            old = out["steam"].get(app, {"hours": 0, "lastPlayed": ""})
            out["steam"][app] = {"hours": max(old["hours"], round(minutes / 60, 1)),
                                 "lastPlayed": max(old["lastPlayed"], day(last) if last > 86400 else "")}
    for remote in root.glob("userdata/*/*/remote"):
        if months := save_months(remote):
            out["saves"].append({"app": remote.parent.name, "months": months})
    for drive_c in root.glob("steamapps/compatdata/*/pfx/drive_c"):
        out["saves"] += [{"app": drive_c.parent.parent.name, "folder": n, "months": m} for n, m in windows_saves(drive_c)]


def cmd_linux_games(a, activity: Path) -> None:
    home = Path(a.home)
    if not home.is_dir():
        die(f"no folder {home}")
    out = {"names": {}, "steam": {}, "saves": []}
    wine = {d for pattern in ("*/drive_c", "*/*/drive_c") for d in (home / "Games").glob(pattern)}
    for root in [home / ".local/share/Steam", *(d / "Program Files (x86)/Steam" for d in sorted(wine))]:
        steam_records(root, out)
    for drive_c in sorted(wine):
        out["saves"] += [{"folder": n, "months": m} for n, m in windows_saves(drive_c)]
    for pattern in NATIVE_SAVES:
        out["saves"] += [{"folder": f.name, "months": m} for f in home.glob(pattern) if f.is_dir() and (m := save_months(f))]
    write_json(activity / "games" / f"{a.name}.json", out)
    print(f"{a.name}: {len(out['steam'])} games in Steam's records, {len(out['saves'])} save folders")


def merge_games(archive: Path, activity: Path) -> tuple[list[dict], list[str]]:
    """Every game across the archive's targets and the stored Linux homes, and the Steam ids without a name."""
    settings = read_json(activity / "settings.json", {})
    places, aliases = settings.get("places", {}), settings.get("aliases", {})
    ignore = [re.compile(p, re.I) for p in settings.get("ignore", [])]
    names, games = {}, {}

    def game(name: str, place: str) -> dict:
        key = re.sub(r"[^a-z0-9]", "", name.lower().replace("&", "and")) or name
        g = games.setdefault(key, {"name": name, "months": set(), "hours": 0, "lastPlayed": "", "places": set()})
        g["places"].add(places.get(place, place))
        return g

    def steam(g: dict, hours: float, last: str) -> None:
        g["hours"], g["lastPlayed"] = max(g["hours"], hours or 0), max(g["lastPlayed"], last or "")
        if last:
            g["months"].add(last[:7])

    for index in sorted(archive.glob("*/games.json")):
        for name, e in read_json(index, {}).get("games", {}).items():
            g = game(name, index.parent.name)
            g["months"] |= set(e.get("savesByMonth") or {})
            if e.get("steamId"):
                names[str(e["steamId"])] = name
            for k in ("steam", "steamAccount"):
                if e.get(k):
                    steam(g, e[k].get("playtimeHours"), e[k].get("lastPlayed"))
    homes = {p.stem: read_json(p, {}) for p in sorted((activity / "games").glob("*.json"))}
    for home in homes.values():
        for app, name in home["names"].items():
            names.setdefault(app, name)
    names |= settings.get("steamNames", {})
    unnamed = set()
    for place, home in homes.items():
        for app, record in home["steam"].items():
            if app in names:
                steam(game(names[app], place), record["hours"], record["lastPlayed"])
            else:
                unnamed.add(app)
        for save in home["saves"]:
            folder = save.get("folder", "")
            if name := names.get(save.get("app", "")) or aliases.get(folder, folder):
                game(name, place)["months"] |= set(save["months"])
    kept = [g for g in games.values() if not NOT_STEAM_GAMES.match(g["name"]) and not any(p.search(g["name"]) for p in ignore)]
    kept.sort(key=lambda g: g["name"].lower())
    kept.sort(key=lambda g: max(g["months"], default=""), reverse=True)
    return kept, sorted(unnamed, key=int)


def cmd_games(a, activity: Path) -> None:
    games, unnamed = merge_games(Path(a.archive), activity)
    if not games:
        die("no games.json in the archive: run game-saves.py index first")
    years = collections.defaultdict(collections.Counter)
    for g in games:
        for month in g["months"]:
            years[month[:4]][g["name"]] += 1
    body = [f"{len(games)} games, {sum(bool(g['months']) for g in games)} of them with dates. Every game is in "
            f"`{Path(a.out).with_suffix('.csv').name}`.", "", "## Year by year", "",
            "The games seen in the most months come first.", "", "| **Year** | **Games** | **Among them** |", "| --- | --- | --- |"]
    for year, seen in sorted(years.items(), reverse=True):
        first = [n for n, _ in sorted(seen.items(), key=lambda x: (-x[1], x[0].lower()))[:8]]
        body.append(f"| **{year}** | {len(seen)} | {', '.join(first)} |")
    body += ["", "## Most hours, by Steam", ""]
    body += [f"- **{g['name']}** — {g['hours']:g} h, last {g['lastPlayed'][:7] or 'unknown'}"
             for g in sorted(games, key=lambda g: -g["hours"])[:20] if g["hours"]]
    out = Path(a.out)
    write_between_markers(out, "Gaming history", "\n".join(body))
    with out.with_suffix(".csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["game", "first_seen", "last_seen", "months_seen", "steam_hours", "found_on"])
        for g in games:
            w.writerow([g["name"], min(g["months"], default=""), max(g["months"], default=""), " ".join(sorted(g["months"])),
                        g["hours"] or "", "; ".join(sorted(g["places"]))])
    print(f"{out}: {len(games)} games")
    if unnamed:
        print(f"Steam ids without a name, add them to steamNames in settings.json: {', '.join(unnamed)}")


# --- browsing

def subject_of(url: str, rules: list[tuple[str, re.Pattern]]) -> str | None:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        return None
    host = re.sub(r"^www\.", "", parts.hostname or "")
    if host.startswith("google.") and parts.path.startswith("/maps"):
        return "maps and travel"
    return next((name for name, rule in rules if rule.search(host)), "other")


def read_visits(db: Path) -> list[tuple[str, float]]:
    """(address, time) of every visit made in this browser: a Chromium `History` or a Firefox `places.sqlite`."""
    if not db.is_file():
        die(f"no file {db}")
    path = quote(db.resolve().as_posix())
    connection = sqlite3.connect(f"file:{'' if path.startswith('/') else '/'}{path}?immutable=1", uri=True)
    try:
        if db.name == "places.sqlite":
            return connection.execute("SELECT p.url, v.visit_date / 1000000 FROM moz_historyvisits v "
                                      "JOIN moz_places p ON p.id = v.place_id").fetchall()
        return connection.execute("SELECT u.url, v.visit_time / 1000000 - 11644473600 FROM visits v "
                                  "JOIN urls u ON u.id = v.url WHERE v.id NOT IN "
                                  f"(SELECT id FROM visit_source WHERE source IN ({IMPORTED}))").fetchall()
    except sqlite3.Error as error:
        die(f"cannot read {db}: {error}. If the browser is open, close it or pass a copy")
    finally:
        connection.close()


def cmd_visits(a, activity: Path) -> None:
    extra = read_json(activity / "settings.json", {}).get("subjects", {})
    rules = [(name, re.compile(p, re.I)) for source in (extra, SUBJECTS) for name, p in source.items()]
    days = collections.defaultdict(collections.Counter)
    for url, ts in read_visits(Path(a.db)):
        if ts > 0 and (subject := subject_of(url, rules)):
            days[day(ts)][subject] += 1
    # Per day, because browsers drop old visits day by day: a later run knows less about a day, never more.
    store = activity / "visits" / f"{a.name}.json"
    kept = read_json(store, {})
    for d, counts in days.items():
        if sum(counts.values()) >= sum(kept.get(d, {}).values()):
            kept[d] = dict(counts)
    write_json(store, dict(sorted(kept.items())))
    print(f"{a.name}: {sum(sum(c.values()) for c in days.values())} visits on {len(days)} days read, {len(kept)} days stored")


def cmd_browsing(a, activity: Path) -> None:
    sources = {p.stem: read_json(p, {}) for p in sorted((activity / "visits").glob("*.json"))}
    if not any(sources.values()):
        die("nothing stored yet: run `visits` first")
    places = read_json(activity / "settings.json", {}).get("places", {})
    months = collections.defaultdict(collections.Counter)
    for days in sources.values():
        for d, counts in days.items():
            months[d[:7]].update(counts)
    seen = {s for counts in months.values() for s in counts}
    columns = [*(s for s in SUBJECTS if s in seen), *sorted(seen - {*SUBJECTS, "other"}), "other"]
    body = ["## What each source covers", "", "| **Source** | **Dates** | **Days** | **Visits** |", "| --- | --- | --- | --- |"]
    for name, days in sorted(sources.items(), key=lambda x: min(x[1], default="")):
        if days:
            total = sum(sum(c.values()) for c in days.values())
            body.append(f"| **{places.get(name, name)}** | {min(days)} to {max(days)} | {len(days)} | {total} |")
    body += ["", "## Visits by month and subject", "",
             "| **Month** | **All** | " + " | ".join(f"**{c[0].upper()}{c[1:]}**" for c in columns) + " |",
             "| --- | --- | " + " | ".join("---" for _ in columns) + " |"]
    for month, counts in sorted(months.items()):
        body.append(f"| **{month}** | {sum(counts.values())} | " + " | ".join(str(counts[c]) for c in columns) + " |")
    write_between_markers(Path(a.out), "Browsing history", "\n".join(body))
    print(f"{a.out}: {len(months)} months from {len(sources)} sources")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--archive", default=os.environ.get("GAME_SAVES_HOME"), help="the save archive folder (default: $GAME_SAVES_HOME)")
    p.add_argument("--activity", help="where records are kept (default: `activity` beside the save archive)")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("linux-games", help="store the play records and save dates found in a Linux home")
    s.add_argument("name", help="a name for this home, lowercase kebab-case")
    s.add_argument("--home", required=True, help="the home folder, read only")
    s = sub.add_parser("visits", help="store one browser profile's visits per day and subject")
    s.add_argument("name", help="a name for this profile, lowercase kebab-case")
    s.add_argument("--db", required=True, help="Chromium's `History` or Firefox's `places.sqlite`")
    for name, what in (("games", "the merged gaming history, and a .csv beside it"), ("browsing", "the browsing summary")):
        s = sub.add_parser(name, help=f"write {what}")
        s.add_argument("--out", required=True, help="the Markdown file to write into")
    a = p.parse_args()
    if not a.archive:
        die("set GAME_SAVES_HOME or pass --archive: the folder that holds the save archive")
    activity = Path(a.activity) if a.activity else Path(a.archive).parent / "activity"
    {"linux-games": cmd_linux_games, "visits": cmd_visits, "games": cmd_games, "browsing": cmd_browsing}[a.cmd](a, activity)


if __name__ == "__main__":
    main()
