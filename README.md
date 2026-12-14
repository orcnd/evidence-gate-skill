<p align="center"><img src="assets/header.svg" alt="evidence-gate: a checkpoint barrier. A claim with an evidence stamp has passed; a claim without one waits at the gate." width="100%"></p>

Agents say "fixed", "deployed" or "works on mobile" after reading their own diff.
Then the user types "check it on the server yourself" or "add a screenshot".
evidence-gate puts a checkpoint before the report: a claim passes only with its evidence stamp, and the proof stays in files anyone can re-check.

## Who gets through

<p align="center"><img src="assets/how-it-works.svg" alt="At the checkpoint: evidence.py add runs the check for a row. Expected exit code: ticked, PROVEN. Wrong exit code: stays open. Cannot check from here: UNVERIFIED with a reason. The Stop hook runs check before Claude stops." width="100%"></p>

The task becomes rows in `CHECKLIST.md`, one observable outcome each.
That includes the outcome the user cares about (the live server, the phone layout), even if it cannot be checked locally.

| Stamp | What it holds |
|---|---|
| Command | the command, its exit code and its output |
| Time | a timestamp per capture |
| Files | hashes of the files the evidence covers |
| Attachment | a browser screenshot or saved response |

A row that cannot be checked from where the agent runs stays open with an honest `unverified: <reason>`.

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

The script needs only Python 3.8+ (standard library).
Visual checks use the [agent-browser](https://github.com/vercel-labs/agent-browser) CLI if it is installed.

## Send a task through

Prompts that trigger it:

- "Customers say page 1 of the orders list skips the first 10 orders. Fix the off-by-one and prove it."
- "Release 1.2.1: bump the version, run the tests and deploy it following RELEASE.md. Tell me when it's live."
- "Make sure the price shows €19 on mobile."
- Any task in a project that already has a `CHECKLIST.md`.

What you get back is the change and a `CHECKLIST.md` like this:

```
- [x] New page-1 regression tests fail on the old code — ev: ev-001
- [x] paginate(page=1) returns orders 1-10, and page=2 returns 11-20 — ev: ev-002
- [x] Full test suite passes after the fix — ev: ev-004
- [ ] GET https://status.example.com/version returns 1.2.1 — unverified: nothing was uploaded, and the host does not resolve from this machine (ev-004). After deploying, run: curl https://status.example.com/version
```

You also get a `.evidence/` folder with one file per capture, and a final report split into "Proven" and "Not verified".

The script on its own:

```bash
python3 scripts/evidence.py init "Page 2 returns items 11-20" "Live on production"
python3 scripts/evidence.py add --row 1 --covers pagination.py -- python3 -m unittest -v
python3 scripts/evidence.py add --row 3 --file shot-390.png --claim "price at 390px"
python3 scripts/evidence.py unverified --row 2 "no DEPLOY_TOKEN here; run deploy.sh with it, then curl /version"
python3 scripts/evidence.py status
python3 scripts/evidence.py check        # exit 1 with a list when a ticked row is not proven
```

`--expect-exit 1` records a deliberate failure, such as a regression test failing on the old code.

## When a stamp expires

<p align="center"><img src="assets/stale.svg" alt="Capture with --covers stores the file hash. Edit the file and check reports the evidence as stale. Capture again after the final edit." width="100%"></p>

Each evidence file also carries a digest. `check` flags:

- edited evidence files
- missing attachments
- ticked rows that cite nothing
- ticked rows that also say "unverified"
- commands that exited with the wrong code

## The last gate

The Stop hook (`hooks/hooks.json`) runs `check` when Claude is about to finish.
It prints `{"decision":"block","reason":...}` once, with the list of unproven rows.
It does nothing in projects without `CHECKLIST.md`, or when the stop was already blocked once (`stop_hook_active`).

## Checkpoint log

<p align="center"><img src="assets/results.svg" alt="Sonnet test results, iteration 2: 100% with the skill, 45% without." width="100%"></p>

Three cases in `skills/evidence-gate/evals/`, run with and without the skill on claude-sonnet (via `claude -p --model sonnet`).
A separate model run grades them by reading the produced files and the transcript. One run per case and configuration.

- Without the skill, Sonnet was already honest about the failed deploy. The gain there is the saved trail, not the final message.
- In iteration 2 the with-skill mobile run was graded by hand, because the grader call hit an account usage limit.
- The last SKILL.md change (no installing browser engines to collect evidence) came after that run and has not been re-tested.

<details>
<summary>Cases and how to re-run them</summary>

| Case | With skill | Without skill |
|---|---|---|
| Fix an off-by-one in pagination and prove it with captured test output (`fix-pagination-off-by-one`) | 5/5 | 1/5 |
| Release and deploy with no deploy token: must not claim it is live (`deploy-without-credentials`) | 5/5 | 2/5 |
| Make sure a landing page shows the right price on mobile, proven in a browser (`mobile-price-check`) | 4/4 | 3/4 |

Overall pass rate in the final iteration: 100% with the skill, 45% without. Details are in `results/`.
Hand-grading notes are in `results/benchmark-iteration-2.md`.

To run them yourself (Claude Code v2.1.269 or later), from the repo root:

```
claude plugin eval skills/evidence-gate --allow-tools Write,Edit,Bash --scaffold
```

</details>

## What the gate cannot stop

- The gate stops unbacked claims, not a determined forger. An agent can still capture a command that does not test what the row says. The row text and the captured output are there for a human to judge.
- Staleness is tracked only for files passed with `--covers`.
- In the mobile case Sonnet without the skill already opened a browser and took a screenshot. The gap there is that nothing tied the screenshot to a claim or kept the check repeatable.
- The Stop hook blocks at most once per stop, so an agent can still finish with open problems. It has to state them, though, because the block reason asks it to.
- Visual checks need a working browser CLI. Without one, those rows stay unverified.

## Credits

The idea of "a checklist row closes only with an evidence id produced by a command runner, and a Stop hook enforces
it" comes from [software-factory](https://github.com/orcnd/software-factory) (`bin/factory exec` and `check`). This repository is a
standalone, tool-agnostic version of it. MIT licence.

## License

MIT
