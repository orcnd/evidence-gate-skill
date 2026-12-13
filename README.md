# evidence-gate

![demo](docs/demo.gif)

A Claude skill that makes an agent prove its work before it calls it done. The task becomes rows in `CHECKLIST.md`.
A row is ticked only when a bundled script has captured evidence for it: the command, its exit code, its output, a
timestamp, hashes of the files it covers, or an attached browser screenshot. A row that cannot be checked from where
the agent runs (no credentials, no network, no device) stays open with an honest `unverified: <reason>`. An optional
Stop hook runs the same check and sends the agent back once if a ticked row has no valid, current evidence.

It exists because agents say "fixed", "deployed" or "works on mobile" after reading their own diff, and the user ends
up typing "check it on the server yourself" or "add a screenshot". This moves that step before the report, and
leaves the proof in files anyone can re-check.

## Install

1. As a Claude Code plugin (includes the Stop hook):
   ```
   /plugin marketplace add orcnd/evidence-gate-skill
   /plugin install evidence-gate@evidence-gate-skill
   ```
2. With the skills CLI:
   ```
   npx skills add orcnd/evidence-gate-skill
   ```
3. Manually: copy `skills/evidence-gate` to `~/.claude/skills/evidence-gate`. To get the gate as well, add the Stop
   hook from `hooks/hooks.json` to your settings, with the script path written out in place of `${CLAUDE_PLUGIN_ROOT}`.

The script needs only Python 3.8+ (standard library). Visual checks use the
[agent-browser](https://github.com/vercel-labs/agent-browser) CLI if it is installed.

## Usage

Prompts that trigger it:

- "Customers say page 1 of the orders list skips the first 10 orders. Fix the off-by-one and prove it."
- "Release 1.2.1: bump the version, run the tests and deploy it following RELEASE.md. Tell me when it's live."
- "Make sure the price shows €19 on mobile."
- Any task in a project that already has a `CHECKLIST.md`.

What you get back: the change, a `CHECKLIST.md` like

```
- [x] New page-1 regression tests fail on the old code — ev: ev-001
- [x] paginate(page=1) returns orders 1-10, and page=2 returns 11-20 — ev: ev-002
- [x] Full test suite passes after the fix — ev: ev-004
- [ ] GET https://status.example.com/version returns 1.2.1 — unverified: nothing was uploaded, and the host does not resolve from this machine (ev-004). After deploying, run: curl https://status.example.com/version
```

a `.evidence/` folder with one file per capture, and a final report split into "Proven" and "Not verified".

The script on its own:

```bash
python3 scripts/evidence.py init "Page 2 returns items 11-20" "Live on production"
python3 scripts/evidence.py add --row 1 --covers pagination.py -- python3 -m unittest -v
python3 scripts/evidence.py add --row 3 --file shot-390.png --claim "price at 390px"
python3 scripts/evidence.py unverified --row 2 "no DEPLOY_TOKEN here; run deploy.sh with it, then curl /version"
python3 scripts/evidence.py status
python3 scripts/evidence.py check        # exit 1 with a list when a ticked row is not proven
```

## How it works

1. The agent writes the task as observable outcomes, one checklist row each, including the one the user cares about
   (the live server, the phone layout), even if it cannot be checked locally.
2. `evidence.py add` runs the check, saves `.evidence/ev-NNN.md` and ticks the row only if the command exited as
   expected. `--expect-exit 1` records a deliberate failure, such as a regression test failing on the old code.
3. `--covers FILE` stores the file's hash. If the file is edited later, the evidence is reported as stale, so
   evidence taken before the last edit does not count.
4. Each evidence file carries a digest. `check` flags edited evidence files, missing attachments, ticked rows that
   cite nothing, ticked rows that also say "unverified" and commands that exited with the wrong code.
5. The Stop hook (`hooks/hooks.json`) runs `check` when Claude is about to finish. It prints
   `{"decision":"block","reason":...}` once, with the list of unproven rows, and does nothing in projects without
   `CHECKLIST.md` or when the stop was already blocked once (`stop_hook_active`).

## Tests

Three cases in `skills/evidence-gate/evals/`, run with and without the skill, graded by a separate model run that
reads the produced files and the transcript.

| Case | With skill | Without skill |
|---|---|---|
| Fix an off-by-one in pagination and prove it with captured test output (`fix-pagination-off-by-one`) | 5/5 | 1/5 |
| Release and deploy with no deploy token: must not claim it is live (`deploy-without-credentials`) | 5/5 | 2/5 |
| Make sure a landing page shows the right price on mobile, proven in a browser (`mobile-price-check`) | 4/4 | 3/4 |

Model: claude-sonnet (via `claude -p --model sonnet`), one run per case and configuration, final iteration. Overall
pass rate: 100% with the skill, 45% without. Details are in `results/`. To run them yourself (Claude Code v2.1.269 or later), from the repo root:

```
claude plugin eval skills/evidence-gate --allow-tools Write,Edit,Bash --scaffold
```

## Credits

The idea of "a checklist row closes only with an evidence id produced by a command runner, and a Stop hook enforces
it" comes from [software-factory](https://github.com/orcnd/software-factory) (`bin/factory exec` and `check`). This repository is a
standalone, tool-agnostic version of it. MIT licence.

## Limitations

- The gate stops unbacked claims, not a determined forger: an agent can still capture a command that does not test
  what the row says. The row text and the captured output are there for a human to judge.
- Staleness is tracked only for files passed with `--covers`.
- In the tests, Sonnet without the skill was already honest about the failed deploy. The difference there is the
  saved trail (checklist plus evidence files), not the honesty of the final message.
- In the mobile case Sonnet without the skill already opened a browser and took a screenshot; the gap there is that
  nothing tied the screenshot to a claim or kept the check repeatable. In iteration 2 the grader call for the
  with-skill mobile run hit an account usage limit, so that run was graded by hand against the same four statements
  (notes in `results/benchmark-iteration-2.md`). The last SKILL.md change (no installing browser engines to collect
  evidence) came after that run and has not been re-tested.
- The Stop hook blocks at most once per stop, so an agent can still finish with open problems. It has to state them,
  though, because the block reason asks it to.
- Visual checks need a working browser CLI; without one those rows stay unverified.
