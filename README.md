# Windows Configs

Configurations for all manner of Windows system and software.

Also in this repo:

- **[claude/](claude/README.md)** — Claude Code global config and status line
- **[ssh/](ssh/config)** — `~/.ssh/config` template (see "Git over SSH" below)
- **[skills/](skills/README.md)** — agent skills authored here, installed with `npx skills`
  (drive-salvage, which saves everything personal and the game saves from a Windows install or
  drive before it goes)
- **[git/gitattributes](git/gitattributes)** — line-ending template for repos
- **[git/ignore](git/ignore)** — the global gitignore (see "Git defaults" below)
- **[git/no-login.gitconfig](git/no-login.gitconfig)** — stops git asking for a login (see "Git
  never opens a login window" below)
- **[docs/claude-windows-tools.md](docs/claude-windows-tools.md)** — Claude Code's shell, the
  PowerShell profile, aliases and PATH order
- **[docs/setup-log-2026-11.md](docs/setup-log-2026-11.md)** — what was changed and why, in
  order
- **[docs/plan-apps-and-settings.md](docs/plan-apps-and-settings.md)** — plan for apps outside
  scoop, Windows settings and removing superseded installs
- **[scripts/](scripts/)** — `profile.ps1` (the PowerShell profile block),
  `claude-session-extract.py` (recover what past Claude Code sessions did),
  `check-readme-blocks.py` (check that the README's PowerShell blocks parse),
  `stage-hunks.py` (stage only some of a file's changes, for one commit per change),
  `set-refresh.py` (list or switch the display's refresh rate, e.g. 30 Hz on the desktop and
  165 Hz for games)

## Development tools installation

IMPORTANT: It's best to download the repo as a zip file and run the commands
from the root of the repo. Some commands depend on the files in the repo.

You can skip some scripts and simply copy and paste the contents of the various files
if you don't want to download the repo.

Run this before any other section below:
```shell
# ============================================================================
#                                Prerequisites
# ============================================================================
# NOTE: the long-lived execution policy was required for some items
#Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
Invoke-RestMethod -Uri https://get.scoop.sh | Invoke-Expression
scoop install main/git
# Add git's GNU tools and .local\bin to the user PATH.
# NOTE: Windows builds PATH as system PATH + user PATH, so System32 always comes
# first. Programs present in both (find.exe, sort.exe, ssh.exe) resolve to the
# System32 versions; call git's GNU ones by full path if needed. See
# docs/claude-windows-tools.md.
$pathsToAdd = @(
    "$env:USERPROFILE\scoop\apps\git\current\usr\bin",
    "$env:USERPROFILE\scoop\apps\git\current\bin",
    "$env:USERPROFILE\.local\bin"
)
$currentPath = [Environment]::GetEnvironmentVariable("PATH", "User")
$newEntries  = $pathsToAdd | Where-Object { $currentPath -notlike "*$_*" }
if ($newEntries.Count -gt 0) {
    $combined = ($newEntries -join ";") + ";$currentPath"
    [Environment]::SetEnvironmentVariable("PATH", $combined, "User")
    Write-Host "Added to user PATH (restart your shell):"
    $newEntries | ForEach-Object { Write-Host "  + $_" }
} else {
    Write-Host "All paths already in PATH."
}
# PowerShell 7: the shell for everything from here on (terminals, Herdr, Claude Code).
# Its profile is separate from Windows PowerShell 5.1's:
#   5.1: Documents\WindowsPowerShell\Microsoft.PowerShell_profile.ps1
#   7:   Documents\PowerShell\Microsoft.PowerShell_profile.ps1
# NOTE: update pwsh itself from powershell.exe (`scoop update pwsh`), not from inside pwsh.
scoop install main/pwsh
```

Open a new **PowerShell 7** terminal (`pwsh`, from the Start menu or by typing `pwsh`) and run
everything below from there, from the root of this repo. This block installs what the profile
needs, then the profile itself:

```shell
# ============================================================================
#                                   Fonts
# ============================================================================
scoop bucket add nerd-fonts
# Proportional Nerd Font (for editors)
scoop install nerd-fonts/CascadiaCode-NF
# Monospaced Nerd Font (for terminals; font name "CaskaydiaCove Nerd Font Mono")
scoop install nerd-fonts/CascadiaCode-NF-Mono
# Hold the fonts: scoop can install them but never update them. Windows loads every
# registered font at sign-in and the System process keeps the files locked for the
# whole session, so the package's pre-uninstall "is it in use" check always fails.
# Without the hold, a new font version makes `scoop update *` stop entirely.
# To update anyway: scoop unhold both, delete their "CaskaydiaCove ... (TrueType)"
# entries under HKCU\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts, restart
# Windows, then `scoop update CascadiaCode-NF CascadiaCode-NF-Mono` before opening
# anything (it re-registers the new version).
scoop hold CascadiaCode-NF CascadiaCode-NF-Mono
# TODO: configure VS Code with CascadiaCode Nerd Font
#   editor: "CaskaydiaCove Nerd Font"
#   terminal: "CaskaydiaCove NFM"
# ============================================================================
#                                 Oh My Posh
# ============================================================================
scoop install main/oh-my-posh
# TODO: test more prompts from https://ohmyposh.dev/docs/themes
# current theme: if_tea
# other tested themes: atomic powerlevel10k_modern
# ============================================================================
#                                    fnm
# ============================================================================
# fnm (Fast Node Manager) installs Node versions side by side; Node itself is
# installed further down. The profile runs `fnm env --use-on-cd`.
scoop install main/fnm
# ============================================================================
#                              PowerShell profile
# ============================================================================
# Install scripts/profile.ps1 as the "Power User Profile" block of the PowerShell 7
# profile (Documents\PowerShell\Microsoft.PowerShell_profile.ps1).
if (!(Test-Path $PROFILE)) { New-Item -ItemType File -Force -Path $PROFILE | Out-Null }
$blockContent = Get-Content .\scripts\profile.ps1 -Raw
$profileText = Get-Content $PROFILE -Raw -ErrorAction SilentlyContinue
if ($profileText -match [regex]::Escape("# Power User Profile")) {
    $pattern = '(?m)^# ={10,}\r?\n# Power User Profile\r?\n# ={10,}[\s\S]*?^# ={10,}[ \t]*(\r?\n|$)'
    $newText = [regex]::Replace($profileText, $pattern, { $blockContent })
    Set-Content $PROFILE -Value $newText -NoNewline
    Write-Host "✅ Power User Profile block replaced in: $PROFILE"
} else {
    Add-Content $PROFILE -Value "$([Environment]::NewLine)$blockContent"
    Write-Host "✅ Power User Profile block added to: $PROFILE"
}
# Windows PowerShell 5.1 has its own profile; make it load this one, so there's a
# single file to maintain (the old 5.1 profile is kept as .bak).
$Docs = [Environment]::GetFolderPath('MyDocuments')
$Ps51Profile = "$Docs\WindowsPowerShell\Microsoft.PowerShell_profile.ps1"
New-Item -ItemType Directory -Force (Split-Path $Ps51Profile) | Out-Null
if (Test-Path $Ps51Profile) { Copy-Item $Ps51Profile "$Ps51Profile.bak" -Force }
Set-Content $Ps51Profile -Value @'
# Windows PowerShell 5.1 loads the PowerShell 7 profile, so there's one file to maintain.
. (Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'PowerShell\Microsoft.PowerShell_profile.ps1')
'@
```

Open a new `pwsh` tab: the Oh My Posh prompt should show icons, and `l` (GNU long listing) and
`d` (listing with icons) should work. The profile keeps PowerShell's built-in aliases (`ls`,
`cat`, `where`, `sort` are cmdlets); GNU tools are `ls.exe`, `cat.exe` and so on. See
[docs/claude-windows-tools.md](docs/claude-windows-tools.md) for why. Then continue:

```shell
# ============================================================================
#                                   Wezterm
# ============================================================================
# Fallback terminal. Herdr (see "Herdr" below) is the main terminal; WezTerm is
# for when Herdr has to be closed: `scoop update pwsh` (run from powershell.exe),
# Herdr updates or problems, restarting herdr-core. Starts pwsh in two side-by-side
# panes, maximized. (Windows Terminal, built into Windows 11, would also do.)
scoop bucket add extras
scoop install extras/wezterm
reg import "$HOME\scoop\apps\wezterm\current\install-context.reg"
$weztermConfigDir = "$env:USERPROFILE\.config\wezterm"
$weztermConfigFile = "$weztermConfigDir\wezterm.lua"
New-Item -ItemType Directory -Force -Path $weztermConfigDir | Out-Null
$weztermConfig = @"
local wezterm = require "wezterm"
local mux = wezterm.mux
local config = wezterm.config_builder()
config.default_prog = { "pwsh.exe", "-NoLogo" }
config.font = wezterm.font "CaskaydiaCove NFM"
config.font_size = 12.0
wezterm.on("gui-startup", function(cmd)
  local tab, pane, window = mux.spawn_window(cmd or {})
  local right_pane = pane:split { direction = "Right", size = 0.5 }
  window:gui_window():maximize()
  right_pane:activate()
end)
return config
"@
Set-Content -Path $weztermConfigFile -Value $weztermConfig -Encoding UTF8
Write-Host "Config written to $weztermConfigFile"
```

### Git over SSH

Git uses the Windows OpenSSH client and the Windows `ssh-agent` service. The agent
stores added keys in the registry (encrypted per user with DPAPI), so they survive
reboots: you type the passphrase once at `ssh-add` and never again on this machine.

Git for Windows bundles its own (MSYS) `ssh.exe`, which only knows how to reach an
agent through a Unix socket (`SSH_AUTH_SOCK`). The Windows agent listens on the named
pipe `\\.\pipe\openssh-ssh-agent`, which only Windows OpenSSH can talk to, so git must
be pointed at it with `core.sshCommand`. Changing PATH doesn't help: git prepends its
own `usr\bin` internally, so it always finds the bundled `ssh.exe` first.

In an **admin** PowerShell, enable and start the agent service:

```shell
Set-Service ssh-agent -StartupType Automatic
Start-Service ssh-agent
```

In a normal PowerShell:

```shell
# ============================================================================
#                                Git over SSH
# ============================================================================
$OpenSsh = "C:\Windows\System32\OpenSSH"
# One key per machine, named after the computer: a PC called MY-PC gets
# id_ed25519_my_pc, and the GitHub key title is the computer name
$KeyName = "id_ed25519_" + $env:COMPUTERNAME.ToLower().Replace("-", "_")
$KeyPath = "$HOME\.ssh\$KeyName"
# Generate the key (set a passphrase when prompted)
if (!(Test-Path $KeyPath)) {
    & "$OpenSsh\ssh-keygen.exe" -t ed25519 -C "$env:USERNAME@$env:COMPUTERNAME" -f $KeyPath
}
# Add it to the agent (asks for the passphrase once, persists across reboots)
& "$OpenSsh\ssh-add.exe" $KeyPath
& "$OpenSsh\ssh-add.exe" -l
# Make git use Windows OpenSSH, which can reach the agent
git config --global core.sshCommand C:/Windows/System32/OpenSSH/ssh.exe
# Install ssh/config from this repo (github.com -> this machine's key, plus
# global defaults), backing up any existing config to config.bak
$SshConfig = "$HOME\.ssh\config"
if (Test-Path $SshConfig) { Copy-Item $SshConfig "$SshConfig.bak" -Force }
(Get-Content .\ssh\config -Raw).Replace("__KEY_NAME__", $KeyName) |
    Set-Content $SshConfig -NoNewline
# Check: core.sshCommand set, agent running with the key loaded
git config --global --get core.sshCommand
Get-Service ssh-agent
```

The public key is uploaded to GitHub in the GitHub CLI step below.

Continue installing tools:

```shell
# ============================================================================
#                                  GitHub CLI
# ============================================================================
scoop install main/gh
# Do this after the "Git over SSH" step; choose SSH as the git protocol
gh auth login
# Git identity, derived from the GitHub account (only if not set yet): the profile name (or the
# login), and GitHub's noreply address, never the public email, which would be stamped into every
# commit and found by spammers
$GhUser = gh api user | ConvertFrom-Json
if (-not (git config --global user.name)) {
    git config --global user.name ($GhUser.name ? $GhUser.name : $GhUser.login)
}
if (-not (git config --global user.email)) {
    git config --global user.email "$($GhUser.id)+$($GhUser.login)@users.noreply.github.com"
}
# Upload this machine's key (skip if gh auth login already uploaded it)
$KeyName = "id_ed25519_" + $env:COMPUTERNAME.ToLower().Replace("-", "_")
gh ssh-key add "$HOME\.ssh\$KeyName.pub" --title $env:COMPUTERNAME
# Verify: should print "Hi <username>! You've successfully authenticated..."
# (exit code 1 is normal, GitHub has no shell access)
ssh -T git@github.com
# Make gh clone over SSH (gh auth login sets this if you picked SSH); the other
# git defaults are in "Git defaults" below
gh config set git_protocol ssh
# ============================================================================
#                                 Python & UV
# ============================================================================
# we don't install python separately, we let uv handle it
#scoop install main/python
scoop install main/uv
# scoop's uv (since its 0.11.16 package) sets UV_PYTHON_INSTALL_DIR, UV_TOOL_DIR and
# the other UV_* folders to ~\scoop\persist\uv\. Anything uv put in its old defaults
# (%APPDATA%\uv, %LOCALAPPDATA%\uv, ~\.local\bin) is invisible to it after that; see
# "uv data moved under scoop" in docs/setup-log-2026-11.md for moving it.
uv python install 3.11 3.12 3.13
uv python install 3.14 --default
# UTF-8 mode for every Python on the machine. Windows hands Python the ANSI code page
# (cp1252) as its default encoding, whatever the shell, so a script that reads a file
# or a subprocess's output without naming an encoding misreads UTF-8, and printing
# to a pipe fails on any non-cp1252 character. UTF-8 mode is the default from Python
# 3.15 (PEP 686); this brings 3.11-3.14 forward. It's a backstop, not a fix: errors
# stay strict, and scripts meant for other machines must still name their encodings.
[Environment]::SetEnvironmentVariable("PYTHONUTF8", "1", "User")
# Global invoke comes with repo-tasks (the task collection the personal repos share);
# don't also `uv tool install invoke`, or two inv.exe end up on PATH.
uv tool install --with-executables-from invoke 'repo-tasks @ git+https://github.com/TheodoreAD/repo-tasks'
# ============================================================================
#                              Node.js & npm (via fnm)
# ============================================================================
# fnm (installed with the profile above) switches to a project's Node version on cd
# when it has a .nvmrc or .node-version file. No nvm needed: the original doesn't
# run on Windows, and fnm reads the same .nvmrc files (`fnm use` where docs say
# `nvm use`).
fnm install --lts
fnm use lts-latest
fnm default lts-latest
# To update later: fnm install --lts; fnm default lts-latest
# ============================================================================
#                                CLI Utilities
# ============================================================================
scoop install main/fd
scoop install main/jq
scoop install main/ripgrep
scoop install main/curl
# Go: needed to build Herdr's Branch PR helper (see "Herdr" below)
scoop install main/go
# Claude Code, native installer (installs to ~\.local\bin\claude.exe, which the
# Prerequisites put on PATH; updates itself in the background)
Invoke-RestMethod https://claude.ai/install.ps1 | Invoke-Expression
claude --version
# Then install the Claude Code config: see claude/README.md
# ============================================================================
#                           Containerization Tools
# ============================================================================
# Windows-side Docker CLIs; see "Docker" below for how they reach the engine in WSL
scoop install main/docker
scoop install main/docker-compose
scoop install main/kubectl
scoop install main/helm
scoop install main/kind
scoop bucket add tilt-dev https://github.com/tilt-dev/scoop-bucket
scoop install tilt-dev/tilt
```

## Optional apps

- **Obsidian and Syncthing** — notes and device-to-device sync. Install commands, update
  caveats, `.stignore`, backups and vault layout: [docs/obsidian-syncthing.md](docs/obsidian-syncthing.md).
- **Ludusavi** (`scoop install extras/ludusavi`) — game saves and settings, from this PC and
  from old drive copies, in one archive outside the repo. Used by the
  [drive-salvage](skills/drive-salvage/SKILL.md) skill, which also saves the rest of a drive's
  personal data before it's deleted.
- **smartmontools** (`scoop install main/smartmontools`) — drive health: `smartctl -x /dev/sdN`
  from an admin shell (`sda` is physical disk 0). Wear, data written and media errors for SSDs;
  reallocated, pending and uncorrectable sectors for hard drives.

## WSL and Docker

Docker runs as Docker Engine inside WSL (Ubuntu-24.04), with nothing like Docker Desktop on the
Windows side. The distro itself is installed and checked by
[power-user-linux-setup](https://github.com/TheodoreAD/power-user-linux-setup)'s `wsl-distro`
tasks, cloned next to this repo; they moved there from this repo's `scripts/setup-wsl.py` on
2026-11-25. From PowerShell (not admin):

```shell
# ============================================================================
#                                     WSL
# ============================================================================
# WSL itself, once per machine: in an admin PowerShell run
#   wsl --install --no-distribution
# then reboot.
# Ubuntu 24.04 as the default distro, user dev with passwordless sudo as the default login,
# virtual disk capped at 500GB. Safe to run again: it skips what's done and repairs what isn't.
uv run --directory ..\power-user-linux-setup invoke wsl-distro.install
# Verify only, change nothing:
#   uv run --directory ..\power-user-linux-setup invoke wsl-distro.check
# A throwaway copy beside it, without touching the default, and removing it again:
#   uv run --directory ..\power-user-linux-setup invoke wsl-distro.install --name test --no-set-default
#   uv run --directory ..\power-user-linux-setup invoke wsl-distro.remove --name test
```

What each step does and why is in that repo's `docs/wsl.md` ("Creating the distro") and
`tasks/wsl_distro.py`.

Everything inside WSL (systemd, Docker Engine and its configuration) is installed and configured
by the separate `power-user-linux-setup` repo (same GitHub account), not by this one. What the
Windows side expects from it:

- **systemd enabled** in WSL (`/etc/wsl.conf`: `[boot]` `systemd=true`). Merge settings into
  that file rather than overwriting it.
- **Docker Engine** running as a systemd service, the `dev` user in the `docker` group
- **dockerd listening on both** `unix:///var/run/docker.sock` and `tcp://127.0.0.1:2375`
  (`"hosts"` in `/etc/docker/daemon.json`, plus a systemd override that clears the unit's
  default `-H` flag, which otherwise conflicts with `"hosts"`)

WSL 2 forwards `127.0.0.1:2375` to Windows, which is how Windows tools reach the engine. The
port has no authentication, so only processes on this machine can use it, but any of them can
(the same trust level as membership in the `docker` group).

### Current state (2026-11-23)

- **Windows:** scoop's `docker` and `docker-compose` CLIs are installed, but their default
  context points at Docker Desktop's named pipe (`npipe:////./pipe/docker_engine`), which
  doesn't exist, and `DOCKER_HOST` isn't set. So `docker.exe` reaches nothing.
- **Profile:** `scripts/profile.ps1` defines `docker` and `docker-compose` functions that run
  `wsl -d Ubuntu-24.04 docker ...`. They only exist in interactive shells, not for `kind`,
  `tilt`, `helm` or Claude Code's shell, which call `docker.exe` directly.
- **WSL:** Ubuntu-24.04 was reinstalled fresh on 2026-11-24 with `scripts/setup-wsl.py`, now
  `inv wsl-distro.install` in power-user-linux-setup (the old distro only had `root`), but Docker
  Engine isn't installed yet (no `docker`, no
  `/etc/docker/daemon.json`).

### Target

1. Run `power-user-linux-setup` inside WSL so Docker Engine listens as described above.
2. Point the Windows CLIs at it, for every process (not just the profile):

   ```shell
   [Environment]::SetEnvironmentVariable("DOCKER_HOST", "tcp://127.0.0.1:2375", "User")
   ```

3. Remove the `docker` / `docker-compose` functions from `scripts/profile.ps1`, so `docker`
   is the real CLI everywhere.
4. Verify from a new `pwsh` (WSL starts on demand, but the engine must be running):

   ```shell
   docker version --format "Client: {{.Client.Version}}  Server: {{.Server.Version}}"
   docker compose version
   kind create cluster --name smoke; kind delete cluster --name smoke
   ```

## Claude Code

`settings.json` (PowerShell 7 as Claude's shell, status line), the status line script, and how the
global instructions get deployed from power-user-linux-setup: see
[claude/README.md](claude/README.md). How Claude's shell relates to your
profile and the Unix tools: [docs/claude-windows-tools.md](docs/claude-windows-tools.md).

## Herdr

The Herdr desktop app (terminals and agents) is set up from power-user-linux-setup, on Linux and
Windows alike: its settings, the Estro layout with munza's mods and a GitHub issues panel
(pinned to security-reviewed commits), and the herdr-sessions mod, which brings spaces and
Claude sessions back after a reboot. See its
[docs/herdr.md](https://github.com/TheodoreAD/power-user-linux-setup/blob/master/docs/herdr.md).
Needs `pwsh`, the Nerd Fonts, `gh`, `go` and `uv` from above. On Windows, install the app with
herdr.dev's one-liner, start it once, then from a power-user-linux-setup checkout:

```shell
.venv\Scripts\inv.exe herdr.install-mods
herdr-app do layout.switch '{"name":"estro"}'
```

Connecting another machine to Herdr over SSH is the `herdr-remote` skill, now in
[agent-skills](https://github.com/TheodoreAD/agent-skills).

## Git defaults

Behavior is set once in the global git config, so repos don't need their own rules. Run after
"Git over SSH" and the GitHub CLI step:

```shell
# ============================================================================
#                                Git defaults
# ============================================================================
# Line endings: commit LF, never convert on checkout. Overrides Git for Windows'
# system-level core.autocrlf=true, which checks text out as CRLF and warns
# "LF will be replaced by CRLF" on every add and diff
git config --global core.autocrlf input
# Push to GitHub over SSH even when a repo was cloned over HTTPS. Fetches keep
# using the clone's URL, so tools that clone public repos (scoop buckets, uv/npm
# git dependencies) still work without the ssh-agent
git config --global url."git@github.com:".pushInsteadOf "https://github.com/"
# gh clones over SSH (gh auth login sets this only if you picked SSH)
gh config set git_protocol ssh
# Global gitignore, for files any repo can grow (Claude Code's settings.local.json
# and worktrees). ~/.config/git/ignore is git's default excludes file, so
# core.excludesFile stays unset. Run from the root of this repo; it replaces the file.
New-Item -ItemType Directory -Force "$HOME\.config\git" | Out-Null
Copy-Item .\git\ignore "$HOME\.config\git\ignore"
# Check: should print the rule from git/ignore
git check-ignore -v --no-index .claude/worktrees/x
```

Every repo also gets [git/gitattributes](git/gitattributes) as its `.gitattributes`, so line
endings are the same on every machine and OS, whatever that machine's git config says:

```shell
# from the root of the target repo; adjust the path to your win-configs clone
Copy-Item "$HOME\projects\personal\win-configs\git\gitattributes" .\.gitattributes
git add --renormalize .
```

It stores and checks out text as LF, keeps `.bat`/`.cmd` as CRLF, and marks images, PDFs, fonts,
archives and Office files binary. Add project-specific binaries at the end (e.g. `*.npy`).
Everything on Windows used here (VS Code, Notepad, Obsidian, PowerShell 5.1 and 7) handles LF.

### Git never opens a login window

Every repo here is used over SSH and public ones are fetched without a login, so git gets no
credential helper and may not prompt: a request that needs a login fails in under a second with
`fatal: unable to get password from user` (`terminal prompts disabled` where no setting below
reaches). Without this, Git for Windows' system file sets `credential.helper = helper-selector`,
which opens a window on **every** credential request: it reads no environment variable, and the
remembered `<no helper>` only preselects a button.

Run from the root of this repo, after "Git defaults":

```shell
# ============================================================================
#                             No git login windows
# ============================================================================
# The config files, which running programs see at once (--system is scoop's own
# etc\gitconfig; an exit code of 5 only means there was nothing to remove)
git config --system --unset-all credential.helper
git config --global --unset-all credential.helper
git config --global credential.interactive false
# The same from the environment, which outlives `scoop update git` and reaches a program
# whose home folder is empty. It includes a file because an empty variable, which
# clearing the helper list would need, is easily lost on Windows, and git then stops with
# "missing config value". These replace any GIT_CONFIG_* variables already set.
New-Item -ItemType Directory -Force "$HOME\.config\git" | Out-Null
Copy-Item .\git\no-login.gitconfig "$HOME\.config\git\no-login.gitconfig"
$NoLogin = "$HOME\.config\git\no-login.gitconfig".Replace("\", "/")
[Environment]::SetEnvironmentVariable("GIT_CONFIG_KEY_0", "include.path", "User")
[Environment]::SetEnvironmentVariable("GIT_CONFIG_VALUE_0", $NoLogin, "User")
[Environment]::SetEnvironmentVariable("GIT_CONFIG_COUNT", "1", "User")
# For git's and Git Credential Manager's own prompts, should a program replace GIT_CONFIG_*
[Environment]::SetEnvironmentVariable("GCM_INTERACTIVE", "never", "User")
[Environment]::SetEnvironmentVariable("GIT_TERMINAL_PROMPT", "0", "User")
# Check, in a new terminal: no helper is listed after the last empty value
git config --show-origin --get-all credential.helper
```

Programs already running keep their old environment until they are restarted. A `scoop update
git` brings the system file's `helper-selector` back; the variables still override it, and the
first command above removes it again for programs without them.

To log in by https once, on purpose, add the helper back for that command. The window of Git
Credential Manager then opens, and later commands find the stored login with the `-c
credential.helper=manager` part alone:

```shell
$env:GCM_INTERACTIVE = "auto"; $env:GIT_TERMINAL_PROMPT = "1"
git -c credential.helper=manager -c credential.interactive=true ls-remote https://<host>/<owner>/<private-repo>
```

### Checking a repo for local rules

A repo should have no settings of its own beyond its remote and branches. Leftovers from older
setups break the global defaults: a local `core.autocrlf`, or a local
`url.https://github.com/.insteadof git@github.com:` (found in one repo; it silently turned an
SSH remote back into HTTPS, so pushes failed asking for a username). List and remove them:

```shell
# from the repo root: anything printed besides core.*/remote.*/branch.* basics is a local rule
git config --local --list
# remove the usual leftovers (an error just means the setting wasn't there)
git config --local --unset core.autocrlf
git config --local --remove-section url.https://github.com/
# switch an HTTPS remote to SSH (optional, pushInsteadOf already pushes over SSH)
git remote set-url origin "git@github.com:<user>/<repo>.git"
```

Claude Code settings follow the same rule: see "Per-project settings" in
[claude/README.md](claude/README.md).

## Development tools update

```shell
# Run from powershell.exe if pwsh itself has an update (scoop can't replace the
# running pwsh). If Syncthing is installed, quit it from its tray first, or it's
# skipped as running.
scoop update
scoop update *
# CascadiaCode-NF and CascadiaCode-NF-Mono are held and skipped (see Fonts)
scoop status
# Claude Code updates itself; to force it:
claude update
# Node LTS
fnm install --lts; fnm default lts-latest
```

Herdr updates itself. Its shipped layouts and mods are restored on every start; the munza and
jankeesvw mods are updated from power-user-linux-setup (see "Herdr" above).
