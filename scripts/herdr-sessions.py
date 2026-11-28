"""Save Herdr's spaces, tabs and Claude Code sessions, and rebuild them after a reboot.

On Windows a restart makes herdr-core treat every shell as a normal exit, so it closes the
panes and with them every space (see herdr/README.md). This keeps a copy elsewhere:

  save      record every space, tab and pane, and the Claude Code session running in each pane
  list      show the saved snapshots
  restore   rebuild what a snapshot had: by default the newest one taken before this boot.
            Spaces that still exist and sessions that are still running are skipped. Claude
            panes come back running `claude --resume <session id>` in the session's folder.
  schedule  register a Task Scheduler task that runs `save` every 2 minutes, without a window

Snapshots go to $XDG_STATE_HOME/herdr-sessions/snapshots/ (default ~/.local/state). A snapshot
identical to the newest one, or with no spaces, is not written. Splits come back in the same
order and direction but not at their saved sizes.

Where the data comes from: the layout is herdr-core's `herdr-app` document (`doc.get` over
`hc connect`), terminals come from `terminal.list`, and Claude Code records each running session
in ~/.claude/sessions/<pid>.json. A pane's session is the one whose pid descends from the pane's
terminal process. Standard library only (ctypes over kernel32 for the process tree).

Usage, from anywhere:
  python scripts/herdr-sessions.py save
  python scripts/herdr-sessions.py list
  python scripts/herdr-sessions.py restore --dry-run
  python scripts/herdr-sessions.py restore [snapshot file]
  python scripts/herdr-sessions.py schedule
"""

import sys

if sys.version_info < (3, 11):
    sys.exit("herdr-sessions.py needs Python 3.11 or newer")

import argparse
import ctypes
import json
import os
import shutil
import subprocess
import time
from ctypes import wintypes
from datetime import datetime
from pathlib import Path
from typing import Any

Json = dict[str, Any]
HOME = Path.home()
STATE = Path(os.environ.get("XDG_STATE_HOME") or HOME / ".local" / "state") / "herdr-sessions"
SNAPSHOTS = STATE / "snapshots"
CLAUDE_SESSIONS = HOME / ".claude" / "sessions"
CLAUDE_PROJECTS = HOME / ".claude" / "projects"
KEEP_SNAPSHOTS = 500
TASK_NAME = "herdr-sessions-save"
LAUNCH_GAP = 2.0  # seconds between starting terminals on restore; see app_do
# A child console program would otherwise flash a window when run from pythonw.exe.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# --- herdr-core and herdr-app -------------------------------------------------------------


def hc_call(*requests: tuple[str, Json]) -> list[Json]:
    """Send JSON-RPC requests to herdr-core over one `hc connect` and return their results."""
    lines = [
        json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params})
        for i, (method, params) in enumerate(requests)
    ]
    out = subprocess.run(
        ["hc", "connect", "--json"],
        input="\n".join(lines) + "\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        creationflags=NO_WINDOW,
    ).stdout
    replies = {r["id"]: r for r in map(json.loads, out.splitlines()) if r.get("id") is not None}
    results = []
    for i, (method, _) in enumerate(requests):
        reply = replies.get(i)
        if reply is None or "error" in reply:
            sys.exit(f"hc {method} failed: {reply and reply.get('error')}")
        results.append(reply["result"])
    return results


def app_do(command: str, args: Json) -> Json:
    """Run a herdr-app command and return its JSON reply.

    Waits LAUNCH_GAP afterwards: shells started in the same second race in the PowerShell
    profile (Terminal-Icons rewrites its theme files on every import, and a second shell then
    reads a half-written one: "Import-Clixml: Root element is missing").
    """
    proc = subprocess.run(
        ["herdr-app", "do", command, json.dumps(args)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        creationflags=NO_WINDOW,
    )
    try:
        reply = json.loads(proc.stdout)
    except json.JSONDecodeError:
        reply = {"error": (proc.stdout + proc.stderr).strip() or f"exit code {proc.returncode}"}
    if "error" in reply:
        raise RuntimeError(f"herdr-app do {command}: {reply['error']}")
    time.sleep(LAUNCH_GAP)
    return reply


# --- the process tree ---------------------------------------------------------------------


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [  # noqa: RUF012 -- ctypes reads this; its members are typed Any by design
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


def parent_pids() -> dict[int, int]:
    """Map every running process id to its parent's id."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if snap == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    parents: dict[int, int] = {}
    try:
        entry = PROCESSENTRY32W(dwSize=ctypes.sizeof(PROCESSENTRY32W))
        ok = k32.Process32FirstW(wintypes.HANDLE(snap), ctypes.byref(entry))
        while ok:
            parents[entry.th32ProcessID] = entry.th32ParentProcessID
            ok = k32.Process32NextW(wintypes.HANDLE(snap), ctypes.byref(entry))
    finally:
        k32.CloseHandle(wintypes.HANDLE(snap))
    return parents


def descends_from(pid: int, ancestor: int, parents: dict[int, int]) -> bool:
    seen = set()
    while pid and pid not in seen:
        if pid == ancestor:
            return True
        seen.add(pid)
        pid = parents.get(pid, 0)
    return False


# --- Claude Code sessions -------------------------------------------------------------------


def running_claude_sessions() -> list[Json]:
    """Claude Code's own records of its running sessions, one per live claude process."""
    sessions = []
    for f in CLAUDE_SESSIONS.glob("*.json"):
        try:
            s = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if s.get("sessionId") and s.get("pid"):
            sessions.append(s)
    return sessions


def transcript_exists(session_id: str) -> bool:
    return any(CLAUDE_PROJECTS.glob(f"*/{session_id}.jsonl"))


# --- save -----------------------------------------------------------------------------------


def pane_entries(node: Json) -> list[Json]:
    """Flatten a tab's split tree into panes in order, each with the split that made it."""
    panes: list[Json] = []

    def walk(n: Json, direction: str) -> None:
        if n.get("type") == "block":
            panes.append({"id": n.get("id"), "direction": direction, "content": n.get("content", {})})
            return
        child_dir = "down" if n.get("type") == "column" else "right"
        for i, child in enumerate(n.get("children", [])):
            walk(child, direction if i == 0 else child_dir)

    walk(node, "right")
    return panes


def take_snapshot() -> Json:
    doc, listing = hc_call(("doc.get", {"name": "herdr-app"}), ("terminal.list", {}))
    terminals = {t["address"]: t for t in listing["terminals"] if t.get("state") == "live"}
    parents = parent_pids()
    claude = running_claude_sessions()

    def describe(content: Json) -> Json:
        if "terminal" not in content:
            return {"mod": content}
        t = terminals.get(content["terminal"])
        if t is None:
            return {"terminal": content["terminal"], "live": False}
        fg = t.get("foreground") or {}
        pane = {
            "terminal": t["address"],
            "live": True,
            "argv": t.get("argv"),
            "cwd": fg.get("cwd") or t.get("cwd"),
            "title": t.get("title"),
        }
        mine = [s for s in claude if t.get("pid") and descends_from(s["pid"], t["pid"], parents)]
        if mine:
            s = max(mine, key=lambda s: s.get("updatedAt") or 0)
            pane["claude"] = {"session": s["sessionId"], "cwd": s.get("cwd"), "name": s.get("name")}
        return pane

    spaces = []
    for sp in (doc.get("value") or {}).get("spaces", []):
        tabs = []
        for tab in sp.get("tabs", []):
            panes = []
            for p in pane_entries(tab.get("root", {})):
                panes.append({"direction": p["direction"], **describe(p["content"])})
            tabs.append({"id": tab.get("id"), "name": tab.get("name", ""), "panes": panes})
        spaces.append({"id": sp.get("id"), "name": sp.get("name", ""), "folder": sp.get("folder"), "tabs": tabs})
    return {"taken": datetime.now().astimezone().isoformat(timespec="seconds"), "doc_version": doc.get("version"), "spaces": spaces}


def comparable(snapshot: Json) -> Json:
    """What has to differ for a snapshot to be worth writing: not the time, not the version."""
    return {"spaces": snapshot["spaces"]}


def snapshot_files() -> list[Path]:
    return sorted(SNAPSHOTS.glob("*.json"))


def cmd_save(_: argparse.Namespace) -> None:
    snap = take_snapshot()
    if not snap["spaces"]:
        print("no spaces, nothing saved")
        return
    files = snapshot_files()
    if files and comparable(json.loads(files[-1].read_text(encoding="utf-8"))) == comparable(snap):
        print(f"unchanged since {files[-1].name}")
        return
    SNAPSHOTS.mkdir(parents=True, exist_ok=True)
    target = SNAPSHOTS / f"{datetime.now().strftime('%Y%m%dT%H%M%S')}.json"
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(snap, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(target)
    for old in snapshot_files()[:-KEEP_SNAPSHOTS]:
        old.unlink()
    print(f"saved {target}: {summary(snap)}")


# --- list -----------------------------------------------------------------------------------


def summary(snap: Json) -> str:
    tabs = [t for s in snap["spaces"] for t in s["tabs"]]
    sessions = [p for t in tabs for p in t["panes"] if p.get("claude")]
    return f"{len(snap['spaces'])} spaces, {len(tabs)} tabs, {len(sessions)} Claude sessions"


def boot_time() -> float:
    k32 = ctypes.WinDLL("kernel32")
    k32.GetTickCount64.restype = ctypes.c_ulonglong
    return time.time() - k32.GetTickCount64() / 1000


def cmd_list(_: argparse.Namespace) -> None:
    files = snapshot_files()
    if not files:
        print(f"no snapshots in {SNAPSHOTS}")
        return
    boot = boot_time()
    for f in files:
        snap = json.loads(f.read_text(encoding="utf-8"))
        marker = "  (before this boot)" if datetime.fromisoformat(snap["taken"]).timestamp() < boot else ""
        print(f"{f.name}  {summary(snap)}{marker}")


# --- restore --------------------------------------------------------------------------------


def pick_snapshot(path: str | None) -> Path:
    if path:
        return Path(path)
    boot = boot_time()
    before = [
        f for f in snapshot_files()
        if datetime.fromisoformat(json.loads(f.read_text(encoding="utf-8"))["taken"]).timestamp() < boot
    ]
    if not before:
        sys.exit("no snapshot from before this boot; pass a file from `list`")
    return before[-1]


def pane_launch(pane: Json, running: set[str]) -> tuple[str | None, list[str] | None, str]:
    """Folder, argv and a description for recreating one pane."""
    session = pane.get("claude")
    if session and session["session"] not in running and transcript_exists(session["session"]):
        resume = f"claude --resume {session['session']}"
        argv = list(pane.get("argv") or [])
        # Keep Herdr's own shell and its prompt hook (which reports the folder to Herdr),
        # and run claude inside it so the pane stays a shell after claude exits.
        if len(argv) >= 2 and argv[-2].lower() == "-command":
            argv[-1] = f"{argv[-1]}; {resume}"
        else:
            argv = ["pwsh", "-NoExit", "-Command", resume]
        return session.get("cwd") or pane.get("cwd"), argv, resume
    if session:
        why = "still running" if session["session"] in running else "no transcript"
        return pane.get("cwd"), None, f"shell (Claude session {session['session']} {why})"
    return pane.get("cwd"), None, "shell"


def cmd_restore(args: argparse.Namespace) -> None:
    source = pick_snapshot(args.snapshot)
    snap = json.loads(source.read_text(encoding="utf-8"))
    print(f"restoring {source.name}: {summary(snap)}")
    (doc,) = hc_call(("doc.get", {"name": "herdr-app"}))
    existing = {s["id"] for s in (doc.get("value") or {}).get("spaces", [])}
    running = {s["sessionId"] for s in running_claude_sessions()}

    for space in snap["spaces"]:
        label = space["name"] or Path(space["folder"] or "~").name
        if space["id"] in existing:
            print(f"- {label}: still open, skipped")
            continue
        tabs = [t for t in space["tabs"] if any("terminal" in p for p in t["panes"])]
        if not tabs:
            continue
        print(f"- space {label}")
        space_id = None
        for tab in tabs:
            panes = [p for p in tab["panes"] if "terminal" in p]
            folder, argv, what = pane_launch(panes[0], running)
            print(f"    tab {tab['name'] or '(unnamed)'}: {what}")
            if args.dry_run:
                for p in panes[1:]:
                    print(f"      split {p['direction']}: {pane_launch(p, running)[2]}")
                continue
            params = {"folder": folder or space["folder"], "focus": False}
            if argv:
                params["argv"] = argv
            try:
                if space_id is None:
                    if space["name"]:
                        params["name"] = space["name"]
                    if tab["name"]:
                        params["tab"] = tab["name"]
                    made = app_do("space.new", params)
                    space_id = made["space"]
                else:
                    params["space"] = space_id
                    if tab["name"]:
                        params["name"] = tab["name"]
                    made = app_do("tab.new", params)
                last_terminal = made["terminal"]
                for p in panes[1:]:
                    _, split_argv, split_what = pane_launch(p, running)
                    print(f"      split {p['direction']}: {split_what}")
                    split = {"direction": p["direction"], "pane": pane_of(last_terminal)}
                    if split_argv:
                        split["argv"] = split_argv
                    last_terminal = app_do("pane.split", split).get("terminal", last_terminal)
            except RuntimeError as e:
                print(f"      failed: {e}")


def pane_of(terminal: str) -> str:
    """The layout's pane id for a terminal (pane.split takes pane ids, not terminal addresses)."""
    (doc,) = hc_call(("doc.get", {"name": "herdr-app"}))
    for space in (doc.get("value") or {}).get("spaces", []):
        for tab in space.get("tabs", []):
            for p in pane_entries(tab.get("root", {})):
                if p["content"].get("terminal") == terminal:
                    return p["id"]
    raise RuntimeError(f"no pane holds {terminal}")


# --- schedule -------------------------------------------------------------------------------


def cmd_schedule(_: argparse.Namespace) -> None:
    # The base interpreter, not a project venv's: the task must not depend on a repo's .venv.
    pythonw = Path(sys.base_prefix) / "pythonw.exe"
    if not pythonw.exists():
        sys.exit(f"no pythonw.exe in {sys.base_prefix}")
    for tool in ("hc", "herdr-app"):
        if not shutil.which(tool):
            sys.exit(f"{tool} not on PATH")
    action = f'"{pythonw}" "{Path(__file__).resolve()}" save'
    subprocess.run(
        ["schtasks", "/Create", "/F", "/TN", TASK_NAME, "/SC", "MINUTE", "/MO", "2", "/TR", action],
        check=True,
    )
    print(f"task {TASK_NAME} runs every 2 minutes: {action}")


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("save").set_defaults(func=cmd_save)
    sub.add_parser("list").set_defaults(func=cmd_list)
    restore = sub.add_parser("restore")
    restore.add_argument("snapshot", nargs="?", help="a snapshot file (default: newest before this boot)")
    restore.add_argument("--dry-run", action="store_true", help="print what would be made")
    restore.set_defaults(func=cmd_restore)
    sub.add_parser("schedule").set_defaults(func=cmd_schedule)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
