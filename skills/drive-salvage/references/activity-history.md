# Activity history

`scripts/activity-history.py` merges what every drive knows about games played and pages visited into two Markdown
notes. It needs the save archive (`GAME_SAVES_HOME`, see [game-saves.md](game-saves.md)) and keeps its records in the
`activity` folder beside it. They are personal, so they never go in a repo.

## Games

```shell
python <skill>/scripts/activity-history.py linux-games old-laptop --home /mnt/old/home/me
python <skill>/scripts/activity-history.py games --out notes/gaming-history.md
```

- **Windows drives** come from each target's `games.json`, so run `game-saves.py index` first.
- **`linux-games`** reads a Linux home: Steam's own play records, Proton and Wine save folders, and the usual native
  ones. It stores names and months, not the saves, so back those up separately. Mount an old drive read-only, and run
  this inside WSL for one Windows can't read.
- **`games`** writes a table by year, the most played games by Steam's hours, and a `.csv` with every game.

A month counts once per game, even if the same save is on several drives. The dates are when a save last changed, or when
Steam last saw the game played. An overwritten save leaves no trace of the earlier month, and copying a file can move its
date.

## Browsing

```shell
python <skill>/scripts/activity-history.py visits old-laptop-chrome --db "<profile>/History"
python <skill>/scripts/activity-history.py browsing --out notes/browsing-history.md
```

- **Counts only.** `visits` stores how many pages per day and subject. No address, title or search is kept.
- **One profile per call, so nothing is taken by accident.** Leave out work profiles and other people's.
- **Chromium browsers forget after about 90 days.** Run `visits` at least every two months to keep a complete record. A
  day already stored is only replaced by a fuller one.
- **Imported visits are skipped.** Edge can keep copying Chrome's history, which would count everything twice.
- Works on Chrome, Edge, Brave and other Chromium browsers' `History`, and on Firefox's `places.sqlite`.

## The notes

Results go between two marker lines, and the rest of the file is yours to write. A new file gets them by itself. An
existing file without them is refused, not overwritten:

```markdown
<!-- activity-history: generated, edits here are lost -->
<!-- /activity-history -->
```

## settings.json

In the `activity` folder, all optional. The script's own header shows the format:

- **`places`** — what to call a target, a Linux home or a browser profile in the notes
- **`aliases`** — save folder name to game name, where they differ
- **`steamNames`** — names for Steam ids that no drive names. The script lists the ones it misses
- **`ignore`** — patterns for entries that aren't games
- **`subjects`** — more site patterns per subject, tried before the built-in ones, such as local shops
