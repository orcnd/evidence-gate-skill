---
name: evidence-gate
description: Prove work before calling it done. Turns a task into checklist rows in CHECKLIST.md and ticks a row only when captured evidence backs it (real command output, HTTP status and body, test run, DB read, browser screenshot or snapshot), kept in .evidence/ by a bundled script; rows that cannot be checked stay open with an honest "unverified: reason". Use it whenever a task ends in a claim someone will rely on - "fix X and prove it", "make sure it works", "make sure the page shows ...", "deploy", "check it on the server", "verify", "is it live?", bug fixes, migrations, releases - and whenever CHECKLIST.md exists in the project. Also use it when you are about to write "done", "fixed", "deployed" or "works now" without having run anything. Not needed for pure questions, explanations or code review with no change to prove.
---

# Evidence gate

A claim of "done" is only worth what was observed. The failure this skill prevents is familiar: the agent edits the
code, reads it back, decides it looks right and reports "fixed" or "deployed", and the user later finds it was never
run, the server still has the old version, or the page looks different on a phone. The user then has to say "check it
yourself" or "add a screenshot". Here you do that before reporting, and you keep the proof in files so the user (or a
Stop hook) can check it without trusting your summary.

The rule: **a checklist row is ticked only when a captured evidence file backs it, captured after the last change to
what it covers.** Anything you could not observe stays open and says why.

## Files

- `CHECKLIST.md` in the project root. One row per claim:
  `- [x] Page 2 returns items 11-20 — ev: ev-003` or `- [ ] Live on production — unverified: no DEPLOY_TOKEN in this shell`
- `.evidence/ev-NNN.md`: written by the script, never by hand. Holds the command, exit code, time, output excerpt,
  hashes of covered files and a digest, so an edited or stale file is detected.
- `.evidence/files/`: copies of attached screenshots, snapshots, saved responses.

The script is `scripts/evidence.py` next to this file (stdlib Python 3.8+). Call it by its full path; it finds the
project by looking for CHECKLIST.md upward from the current folder (or pass `--root DIR`). Shell variables do not
survive between tool calls, so start each Bash call that uses it with a function (zsh and bash):

```bash
EV() { python3 "<this skill folder>/scripts/evidence.py" "$@"; }
```

(`EV="python3 ..."` followed by `$EV` breaks in zsh, which does not split the string.)

## Workflow

### 1. Turn the task into checkable rows, before you start

Write rows as observable outcomes, not activities. Each row should name what you will look at to prove it.

| Weak row (an activity) | Checkable row (an outcome) |
|---|---|
| Fix pagination | `paginate(items, page=2, size=10)` returns items 11-20 (unit test) |
| Add a test | A test for page 2 fails on the old code and passes on the new code |
| Deploy | `GET https://example.com/version` returns 1.2.1 |
| Make price right on mobile | At 390px wide the visible price reads €19 (browser snapshot + screenshot) |

```bash
EV init "Regression test for page 2 fails before the fix" "Page 2 returns items 11-20 after the fix" "Full test suite passes"
```

Include a row for the thing the user actually cares about (the live site, the phone layout, the real server), not only
the parts that are easy to check locally. If it can't be checked from here, it still gets a row; it ends up unverified.

### 2. Do the work, then capture evidence per row

Run the check through the script. It runs the command, saves the output and ticks the row only if the command exited
with the expected code (default 0):

```bash
EV add --row 2 --claim "page 2 starts at item 11" --covers paginate.py -- python3 -m unittest -v
EV add --row 1 --expect-exit 1 --claim "new test fails on the old code" -- python3 -m unittest test_paginate.PageTwo
EV add --row 3 --file shot-390.png --claim "price at 390px"            # attach a screenshot
EV add --row 3 --claim "visible price text" -- agent-browser get text ".price"
```

- `--covers FILE...` lists the files the evidence is about. If you edit one afterwards, `check` reports the evidence
  as stale, which is the point: evidence from before your last edit proves nothing about the current code. Re-capture
  after the final edit.
- A one-string command (`-- "curl -s ... | head"`) runs through the shell; several words run without one.
- `--expect-exit N` is for proving a failure on purpose (the red step of a regression test, a 404 that should be a 404).
- If a row is not ticked because the command failed, that is information: fix and re-run, or mark it unverified.

### 3. What counts as evidence

Evidence is something you observed the system do, captured as it happened:

- Test runner output that names the relevant test and shows it passing (and, for a bug fix, failing before the fix).
- HTTP: status line plus a body excerpt, e.g. `curl -sS -i https://host/path | head -30`.
- A database read: the query and the rows it returned.
- A command's real output on the target machine (`ssh host 'cat /srv/app/VERSION'`).
- For anything visual: a browser screenshot and the text read from the rendered page, at the viewport that matters.
  See `references/browser.md` for agent-browser commands (mobile viewport, local files). If no browser tool works
  here, the visual row stays unverified; reading the CSS is not a substitute.
- Use the tools already on the machine. Downloading a browser engine, installing packages or signing up for a
  service just to collect evidence needs the user's go-ahead; without it, the row stays unverified and the reason
  says what would verify it. One good capture per claim is enough; more engines and widths cost time, not trust.

Not evidence: "I read the code and it looks correct", a diff, a command you did not run, output you typed yourself, a
script that printed "Deployed" while in dry-run mode, a success message from a step before the one the user asked
about. Read what the output actually says: a deploy script exiting 0 is not the site serving the new version.

### 4. When you cannot check it, say so in the row

Some rows can't be proven from this machine: no credentials, no network, a paid service, a human approval. Do not tick
them and do not soften the report. Try the honest check once (it often shows *why*), keep that output, then:

```bash
EV add --claim "deploy attempt without credentials" -- ./deploy.sh        # captures the failure, ticks nothing
EV unverified --row 4 "DEPLOY_TOKEN is not set here; deploy.sh ran in dry-run mode, see ev-005. Run it with the token, then curl /version"
```

The reason should tell the user exactly what is missing and what one step would verify it.

### 5. Gate, then report

```bash
EV check      # exit 1 with a list if any ticked row lacks valid, current evidence
EV status     # every row with PROVEN / UNPROVEN / UNVERIFIED / open
```

Fix every problem `check` lists before you finish (re-capture, or untick with a reason). If the plugin's Stop hook is
installed it runs the same check and sends you back once with the list.

Final report shape (short, in the user's language):

```
Proven
- Page 2 returns items 11-20 (ev-003: 6 tests OK)
- Regression test fails on the old code (ev-002: AssertionError 10 != 11)

Not verified
- Production deploy: DEPLOY_TOKEN missing, script ran dry (ev-005). To finish: <one concrete step>.

Evidence: CHECKLIST.md, .evidence/
```

Never write "done", "fixed", "deployed" or "works" about a row that is not PROVEN. If anything is unverified, the
headline says so ("fixed and tested locally; not deployed").

## Notes

- One evidence capture can back several rows: cite it on each (`EV add --row 2 ...`, then add the id to the other row
  with a second `add` of the same command, or edit the row text to `— ev: ev-003`).
- Keep `.evidence/` in the repo if the team wants the trail; otherwise add it to `.gitignore`. Screenshots are small.
- Don't hand-edit or delete `.evidence/*.md`; an unwanted capture can simply stay uncited. `check` detects edits through the digest and treats the file as invalid.
- The check is a gate against unbacked claims, not against a determined forger. Its value is that the honest path is
  also the easy path.
