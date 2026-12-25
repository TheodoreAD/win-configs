# Skills

Agent skills are authored here and installed with [`npx skills`](https://github.com/vercel-labs/skills)
wherever they're needed. Installed copies (`.claude/skills/`, `.agents/skills/`, ...) and
`skills-lock.json` are gitignored, because each machine and person may install a different set:
never edit or commit them, edit the source here and reinstall.

- **[drive-salvage](drive-salvage/SKILL.md)** — save everything personal from a Windows install
  or drive before it goes. That covers personal files, the personal data apps keep in AppData,
  game saves with metadata (Ludusavi), and a software list. Then check that nothing personal
  is left (`scripts/game-saves.py`, `scripts/personal-data.py`). It can also merge what was played and
  browsed over the years into notes (`scripts/activity-history.py`)

`herdr-remote` (a Linux machine's Herdr reaching this Windows machine and its WSL over SSH) moved
to [agent-skills](https://github.com/TheodoreAD/agent-skills) on 2026-11-28, where every skill is
meant to be authored; it is installed with the rest of that repo's skills.

## Install

From the repo root, in this project:

```powershell
npx skills add ./skills --skill drive-salvage -a universal claude-code -y
```

`-a universal claude-code` puts the real copy in `.agents/skills/`, which every agent but Claude
Code reads, and one link per skill in `.claude/skills/` for Claude Code (a junction on Windows, no
Developer Mode needed). Without `-a`, `npx skills` installs for every agent it detects, some into
non-hidden folders. The lock file doesn't record agents, so always pass `-a`. Add `-g` to install
for all your projects instead (`~/.agents/skills/` plus links in `~/.claude/skills/`).

The installed copy doesn't follow the source. After editing a skill here, run the same command again.
`npx skills update` doesn't help here: it skips skills installed from a local path.

## Install on another machine

No clone needed: `npx skills` installs straight from GitHub. Replace `<github-user>` with
this repo's owner:

```bash
npx skills add <github-user>/win-configs --skill drive-salvage -a universal claude-code -g -y
```

`-g` makes it available in every project on that machine (`~/.agents/skills/`, linked into
`~/.claude/skills/`). Only pushed changes reach other machines. To pull later pushes into every
skill installed from GitHub this way, run `npx skills update -g -y`. It reads
`~/.agents/.skill-lock.json`, which records each global install and its source.
