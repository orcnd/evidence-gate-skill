#!/usr/bin/env python3
"""evidence.py: a checklist row may only be ticked when captured evidence backs it.

Files (in the project root, the folder that holds CHECKLIST.md):
  CHECKLIST.md        rows like  "- [x] Page 2 starts at item 11 — ev: ev-003"
                                 "- [ ] Deployed to production — unverified: no DEPLOY_TOKEN here"
  .evidence/ev-NNN.md one file per capture: command, exit code, time, output excerpt, hashes
  .evidence/files/    attached files (screenshots, snapshots, responses)

Commands:
  init [ROW ...]                       create CHECKLIST.md (or append rows to it)
  add [opts] -- COMMAND ...            run COMMAND, keep its output as a new ev id
  add [opts] --file PATH               attach a file (screenshot, saved response) as a new ev id
      opts: --row N|TEXT   tick that row and cite the new id (only when the command exited as expected)
            --claim TEXT   one line: what this evidence shows
            --covers F...  files this evidence is about; editing them later makes it stale
            --expect-exit N  the exit code that counts as success (default 0)
  unverified --row N|TEXT REASON       untick a row and say honestly why it could not be checked
  status                               every row with its state
  check [--strict]                     exit 1 with a list when a ticked row is not proven
                                       (--strict: open rows also need an "unverified:" reason)
  hook                                 Claude Code Stop hook (reads the hook JSON on stdin)

Standard library only. Python 3.8+.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

CHECKLIST = "CHECKLIST.md"
EVDIR = ".evidence"
ROW = re.compile(r"^(\s*[-*]\s+\[)([ xX])(\]\s+)(.*)$")
EV_ID = re.compile(r"\bev-(\d+)\b")
UNVERIFIED = re.compile(r"\s*(?:—|--|-)?\s*unverified:.*$", re.I)
HEAD_LINES, TAIL_LINES, MAX_LINES = 120, 180, 320

TEMPLATE = """# Checklist

Tick a row only with evidence: `python3 evidence.py add --row N -- <command>` captures the proof and ticks it.
A row that cannot be checked here stays open with `— unverified: <reason>`.

"""


# ---------------------------------------------------------------- helpers

def find_root(start):
    p = Path(start).resolve()
    for d in [p, *p.parents]:
        if (d / CHECKLIST).is_file():
            return d
    return p


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).astimezone().isoformat(timespec="seconds")


def read_rows(root):
    """[(line_index, checked, text)] for every checkbox row in CHECKLIST.md."""
    path = root / CHECKLIST
    if not path.is_file():
        return [], []
    lines = path.read_text(encoding="utf-8").splitlines()
    rows = []
    for i, line in enumerate(lines):
        m = ROW.match(line)
        if m:
            rows.append((i, m.group(2).lower() == "x", m.group(4).strip()))
    return lines, rows


def pick_row(rows, key):
    if key.isdigit():
        n = int(key)
        if 1 <= n <= len(rows):
            return n
        sys.exit(f"evidence: there is no row {n} (the checklist has {len(rows)} rows)")
    hits = [n for n, (_, _, text) in enumerate(rows, 1) if key.lower() in text.lower()]
    if len(hits) != 1:
        sys.exit(f"evidence: '{key}' matches {len(hits)} rows; give the row number (see `status`)")
    return hits[0]


def write_lines(root, lines):
    (root / CHECKLIST).write_text("\n".join(lines) + "\n", encoding="utf-8")


def next_id(root):
    d = root / EVDIR
    nums = [int(m.group(1)) for p in d.glob("ev-*.md") for m in [EV_ID.fullmatch(p.stem)] if m] if d.is_dir() else []
    return f"ev-{(max(nums) + 1) if nums else 1:03d}"


def excerpt(text):
    lines = text.splitlines()
    if len(lines) <= MAX_LINES:
        return text.rstrip("\n"), len(lines)
    cut = len(lines) - HEAD_LINES - TAIL_LINES
    return "\n".join(lines[:HEAD_LINES] + [f"... [{cut} lines cut] ..."] + lines[-TAIL_LINES:]), len(lines)


def fence(text):
    ticks = "```"
    while ticks in text:
        ticks += "`"
    return f"{ticks}text\n{text}\n{ticks}"


def digest_of(text):
    """Hash of an evidence file with its own digest line left out, so edits after capture show."""
    body = "\n".join(l for l in text.splitlines() if not l.startswith("- digest: "))
    return sha256_bytes(body.encode("utf-8"))


def parse_evidence(path):
    text = path.read_text(encoding="utf-8", errors="replace")
    meta = {"covers": [], "files": []}
    for line in text.splitlines():
        if line.strip() == "---":
            break
        m = re.match(r"^- (\w+): (.*)$", line)
        if not m:
            continue
        key, value = m.group(1), m.group(2).strip()
        if key in ("covers", "file"):
            name, _, h = value.rpartition(" sha256=")
            meta["covers" if key == "covers" else "files"].append((name, h))
        else:
            meta[key] = value
    meta["_text"] = text
    return meta


# ---------------------------------------------------------------- evidence checks

def evidence_problems(root, ev):
    """What is wrong with one cited ev id, as plain sentences. Empty list = it holds."""
    path = root / EVDIR / f"{ev}.md"
    if not path.is_file():
        return [f"{ev} is cited but {EVDIR}/{ev}.md does not exist"]
    meta = parse_evidence(path)
    if meta.get("id") != ev or "digest" not in meta:
        return [f"{ev} was not captured with evidence.py (no id/digest header); capture it with `add`"]
    out = []
    if digest_of(meta["_text"]) != meta["digest"]:
        out.append(f"{ev} was edited after it was captured; capture it again")
    if meta.get("kind") == "command":
        exit_code, expect = meta.get("exit", "?"), meta.get("expect_exit", "0")
        if exit_code != expect:
            out.append(f"{ev}: the command exited {exit_code}, expected {expect}, so it does not prove the row")
    for name, h in meta["files"]:
        p = root / name
        if not p.is_file():
            out.append(f"{ev}: attached file {name} is missing")
        elif sha256_file(p) != h:
            out.append(f"{ev}: attached file {name} changed after capture")
    for name, h in meta["covers"]:
        p = root / name
        if not p.exists():
            out.append(f"{ev} is stale: {name} no longer exists")
        elif h and p.is_file() and sha256_file(p) != h:
            out.append(f"{ev} is stale: {name} changed after it was captured; run the check again")
    return out


def row_state(root, checked, text):
    """(state, problems) for one row. States: proven, unproven, open, unverified."""
    ids = [f"ev-{m.group(1)}" for m in EV_ID.finditer(text)]
    unverified = bool(re.search(r"unverified:", text, re.I))
    if not checked:
        return ("unverified" if unverified else "open"), []
    problems = []
    if unverified:
        problems.append("is ticked but also says unverified; untick it or prove it")
    if not ids:
        problems.append("is ticked without evidence (no ev- id)")
    for ev in ids:
        problems += evidence_problems(root, ev)
    return ("unproven" if problems else "proven"), problems


def collect(root, strict=False):
    lines, rows = read_rows(root)
    report, problems = [], []
    for n, (_, checked, text) in enumerate(rows, 1):
        state, probs = row_state(root, checked, text)
        report.append((n, state, text))
        short = UNVERIFIED.sub("", text)
        short = re.sub(r"\s*(?:—|--)\s*ev:.*$", "", short)
        for p in probs:
            problems.append(f"row {n} \"{short[:70]}\" {p}" if p.startswith("is ") else f"row {n} \"{short[:70]}\": {p}")
        if strict and state == "open":
            problems.append(f"row {n} \"{short[:70]}\" is open with no reason; prove it, or write `— unverified: <reason>`")
    return rows, report, problems


# ---------------------------------------------------------------- commands

def cmd_init(root, a):
    path = root / CHECKLIST
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else TEMPLATE.rstrip("\n").splitlines() + [""]
    for r in a.rows:
        lines.append(f"- [ ] {r.strip()}")
    write_lines(root, lines)
    (root / EVDIR).mkdir(exist_ok=True)
    print(f"{path}: {len(read_rows(root)[1])} rows")
    return 0


def cmd_add(root, a):
    command = a.command
    if command and command[0] == "--":
        command = command[1:]
    if not command and not a.file:
        sys.exit("evidence: give a command after -- or --file PATH")
    lines, rows = read_rows(root)
    row_n = pick_row(rows, a.row) if a.row else None
    ev = next_id(root)
    evdir = root / EVDIR
    evdir.mkdir(exist_ok=True)
    head = [f"# {ev}", "", f"- id: {ev}", f"- captured: {now_iso()}"]
    if a.claim:
        head.append(f"- claim: {a.claim.strip()}")
    if row_n:
        head.append(f"- row: {row_n} {rows[row_n - 1][2][:100]}")
    body = []
    ok = True
    if command:
        shell = len(command) == 1
        shown = command[0] if shell else shlex.join(command)
        try:
            done = subprocess.run(command[0] if shell else command, shell=shell, cwd=a.cwd or root,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=a.timeout)
            output, code = done.stdout.decode("utf-8", "replace"), done.returncode
        except subprocess.TimeoutExpired as e:
            output, code = (e.stdout or b"").decode("utf-8", "replace") + f"\n[timed out after {a.timeout}s]", 124
        except FileNotFoundError as e:
            output, code = str(e), 127
        sys.stdout.write(output if output.endswith("\n") or not output else output + "\n")
        sys.stdout.flush()
        text, total = excerpt(output)
        head += ["- kind: command", f"- cwd: {os.path.relpath(a.cwd or root, root)}", f"- command: {shown}",
                 f"- exit: {code}", f"- expect_exit: {a.expect_exit}", f"- output_lines: {total}"]
        body += ["", "Output (stdout and stderr):", "", fence(text or "[no output]")]
        ok = code == a.expect_exit
    else:
        head.append("- kind: file")
    if a.file:
        src = Path(a.file)
        if not src.is_absolute():
            src = (Path.cwd() / src)
        if not src.is_file():
            sys.exit(f"evidence: {a.file} is not a file")
        (evdir / "files").mkdir(exist_ok=True)
        dest = evdir / "files" / f"{ev}-{src.name}"
        shutil.copy2(src, dest)
        rel = dest.relative_to(root).as_posix()
        head.append(f"- file: {rel} sha256={sha256_file(dest)}")
        raw = dest.read_bytes()
        if b"\0" not in raw[:4096]:
            text, _ = excerpt(raw.decode("utf-8", "replace"))
            body += ["", f"Attached {src.name}:", "", fence(text)]
        else:
            body += ["", f"Attached {src.name} ({len(raw)} bytes, binary): open {rel}"]
    for c in a.covers or []:
        p = (Path.cwd() / c).resolve() if not Path(c).is_absolute() else Path(c)
        try:
            rel = p.relative_to(root).as_posix()
        except ValueError:
            rel = str(p)
        h = sha256_file(p) if p.is_file() else ""
        head.append(f"- covers: {rel} sha256={h}")
    head.append("---")
    text = "\n".join(head + body) + "\n"
    head.insert(-1, f"- digest: {digest_of(text)}")
    (evdir / f"{ev}.md").write_text("\n".join(head + body) + "\n", encoding="utf-8")
    msg = f"evidence {ev} saved to {EVDIR}/{ev}.md"
    if command:
        msg += f" (exit {code})"
    if row_n:
        if ok:
            i, _, rtext = rows[row_n - 1]
            m = ROW.match(lines[i])
            rtext = UNVERIFIED.sub("", rtext).rstrip()
            if " ev: " in rtext or rtext.endswith(" ev:"):
                rtext = f"{rtext}, {ev}"
            else:
                rtext = f"{rtext} — ev: {ev}"
            lines[i] = f"{m.group(1)}x{m.group(3)}{rtext}"
            write_lines(root, lines)
            msg += f"; row {row_n} ticked"
        else:
            msg += f"; row {row_n} NOT ticked: the command exited {code}, expected {a.expect_exit}"
    print(msg, file=sys.stderr)
    return 0 if ok else 1


def cmd_unverified(root, a):
    lines, rows = read_rows(root)
    n = pick_row(rows, a.row)
    i, _, text = rows[n - 1]
    m = ROW.match(lines[i])
    text = UNVERIFIED.sub("", text).rstrip()
    lines[i] = f"{m.group(1)} {m.group(3)}{text} — unverified: {a.reason.strip()}"
    write_lines(root, lines)
    print(f"row {n} left open: unverified: {a.reason.strip()}")
    return 0


def cmd_status(root, a):
    rows, report, problems = collect(root)
    if not rows:
        print(f"no checklist rows in {root / CHECKLIST}")
        return 0
    marks = {"proven": "PROVEN    ", "unproven": "UNPROVEN  ", "open": "open      ", "unverified": "UNVERIFIED"}
    for n, state, text in report:
        print(f"{n:>3}  {marks[state]}  {text}")
    counts = {s: sum(1 for _, st, _ in report if st == s) for s in marks}
    print(f"\n{counts['proven']} proven, {counts['unproven']} unproven, {counts['unverified']} unverified, {counts['open']} open")
    for p in problems:
        print(f"  - {p}")
    return 0


def cmd_check(root, a):
    rows, report, problems = collect(root, a.strict)
    if not rows:
        print(f"evidence check: no checklist rows in {root / CHECKLIST}")
        return 0
    if problems:
        print("evidence check FAILED:")
        for p in problems:
            print(f"  - {p}")
        return 1
    opened = [n for n, s, _ in report if s in ("open", "unverified")]
    tail = f"; {len(opened)} row(s) still open: {', '.join(map(str, opened))}" if opened else ""
    print(f"evidence check ok: {sum(1 for _, s, _ in report if s == 'proven')} ticked row(s) proven{tail}")
    return 0


def cmd_hook(root_arg, a):
    """Stop hook: block once when a ticked row is not proven. Silent where there is no CHECKLIST.md."""
    try:
        payload = json.load(sys.stdin)
    except (ValueError, OSError):
        payload = {}
    if payload.get("stop_hook_active"):
        return 0
    base = Path(root_arg or payload.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    root = find_root(base)
    if not (root / CHECKLIST).is_file():
        return 0
    try:
        _, report, problems = collect(root)
    except Exception as e:  # a broken checklist must never wedge the session
        print(f"evidence hook skipped: {e}", file=sys.stderr)
        return 0
    if not problems:
        return 0
    opened = [f"row {n}: {t}" for n, s, t in report if s == "open"]
    reason = ("Evidence gate: CHECKLIST.md has ticked rows that are not proven.\n- " + "\n- ".join(problems) +
              "\nFor each: capture proof with `evidence.py add --row N -- <command>` (or --file for a screenshot), "
              "or untick it with `evidence.py unverified --row N \"<reason>\"`. Then report honestly which rows are proven.")
    if opened:
        reason += "\nAlso still open without a reason: " + "; ".join(opened)
    print(json.dumps({"decision": "block", "reason": reason}))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="evidence.py", description=__doc__.split("\n")[0])
    ap.add_argument("--root", help="project folder holding CHECKLIST.md (default: nearest one above the current folder)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init", help="create CHECKLIST.md or append rows")
    p.add_argument("rows", nargs="*")
    p = sub.add_parser("add", help="capture evidence: run a command and/or attach a file")
    p.add_argument("--row")
    p.add_argument("--claim")
    p.add_argument("--file")
    p.add_argument("--covers", nargs="+")
    p.add_argument("--expect-exit", type=int, default=0)
    p.add_argument("--timeout", type=int, default=600)
    p.add_argument("--cwd", help="run the command here (default: the project root)")
    p.add_argument("command", nargs=argparse.REMAINDER)
    p = sub.add_parser("unverified", help="untick a row with an honest reason")
    p.add_argument("--row", required=True)
    p.add_argument("reason")
    sub.add_parser("status", help="list rows and their state")
    p = sub.add_parser("check", help="fail when a ticked row is not proven")
    p.add_argument("--strict", action="store_true", help="open rows also need an unverified: reason")
    sub.add_parser("hook", help="Claude Code Stop hook")
    a = ap.parse_args(argv)
    if a.cmd == "hook":
        return cmd_hook(a.root, a)
    root = Path(a.root).resolve() if a.root else find_root(Path.cwd())
    return {"init": cmd_init, "add": cmd_add, "unverified": cmd_unverified,
            "status": cmd_status, "check": cmd_check}[a.cmd](root, a)


if __name__ == "__main__":
    sys.exit(main())
