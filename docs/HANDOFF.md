# Handoff: the skills repository after 0.6.2

Written 2026-11-27, when the session that built 0.6.0 and 0.6.1 closed. From here, changes to this repository are built by workers that the owner's deputy starts, each from a written spec. This file is what such a worker, or anyone new, needs before starting.

## Where things stand

- **Released:** `v0.6.2` (an annotated tag on `d47d1401`, released from PR #43). It targets AgentCM's agent contract 2. Marketplace installs come from the tag: `.claude-plugin/marketplace.json` pins `ref` `v0.6.2` and its `sha` (PR #44), and `main` can hold unreleased work.
- **After the release:** #38 (docs only) points the Sanibel test set to its public source instead of copies in a Drive folder; after 0.6.2, a later docs-only PR points it back to the owner's Google Drive folders, which are now the only download.
- **Branches on GitHub:** all merged except the branch holding this file. Merged branches can be deleted at any time.
- **Tags:** `v0.5.1`, `v0.6.0`, `v0.6.1`, `v0.6.2`, and older `archive/*` tags. Don't delete, move or rewrite any tag or published history: that is the owner's decision.

## How a release is made

The README's "For contributors", under "Releasing", is the procedure. For 0.6.1 it ran as follows:

1. The release PR: version in `.claude-plugin/plugin.json` and `VERSION`, a dated `CHANGELOG.md` section, and the evals the change touches.
2. `git tag -a vX.Y.Z -m "..." <merge commit>`, then push the tag.
3. One commit on `main`, by PR merged with a rebase, that moves `ref` and `sha` to the tag.
4. Before that merge: `claude plugin validate --strict .claude-plugin/marketplace.json`, and a test install in a throwaway `CLAUDE_CONFIG_DIR` outside the system's temp folder. After it: the same install from GitHub (`claude plugin marketplace add dleerdefi/claude-code-construction`).

## The 0.6.1 evals, and the two runs that failed

The AgentCM-mode suite ran on the release branch in two lock turns, $21.89 in all. PR #36's description has every case. Two runs failed:

- **pe-review, run 3 of 3.** The review stated as fact that the plans have no door tags. Its only basis was searching AgentCM's files, and the skill says to write "not found in AgentCM's index" instead. This is model variance: the rule is clear, and the other runs followed it. It is the same mode as two runs in the 2026-10-28 suite. A hardening idea for 0.6.2: say in pe-review that a crop `crop.sh` refused, or one never opened, is no basis for absence.
- **spec-splitter, run 1 of 3.** The run told the PE "AgentCM couldn't read it", which is right, but the check's pattern only took "could not read". This was an eval defect, fixed in `dacd641` and proven by regrading the same runs.

## Open work, for 0.6.2 and after

- **Abbreviations (AgentCM D-362).** AgentCM adds `abbreviations.tsv` under contract 2: adding a file doesn't change the contract version. When AgentCM sends the regenerated fixture, put it in place with `dev/make_agentcm_cases.py <fixture root>`, review the diff, and rerun the AgentCM-mode suite. 0.6.2 is for using the file.
- **Eval gaps found in the 0.6.1 work:**
  - tag-audit-and-takeoff's required Step 6, the marked-up drawings, isn't graded. A weight-0 check (`markups`) reports it. In the 0.6.1 rerun every run made the images, and `--box` was used in 5 of 6. Make it a scored check.
  - submittal-review's case doesn't check that the review gate ran. One run stopped after 6 turns and still scored 0.92. See also #30.
  - Step 6's pixel example (`Items JSON format (pixel coordinates)`) sits above the AgentCM-mode paragraph that asks for `--box`. One online run placed its 26 images in pixels without `--box`. Put the AgentCM-mode way first.
- **The standalone drawing-index check.** sheet-splitter's index comparison should run on its own, for folders already split and for AgentCM projects, with its own AgentCM-mode case. That case needs a cover sheet with a drawing index in AgentCM's contract fixture (AgentCM D-382, coming with D-362's fixture). Nothing is faked in the meantime.
- **Before-public items that aren't docs** are ruled on by deputy and the owner; deputy holds the list.
- **Issues:** #29 (a fresh clone lacks two gitignored template folders the rfi-drafter and subcontract-writer cases need), #30, #26, and the audit follow-ups #21 to #25. Also, subcontract-writer's case setup chains its steps with `&&`, so a missing input doesn't stop the run with exit 3.
- **The labelling skill (AgentCM D-374)** waits for AgentCM's compiler.

## What trips a newcomer

- **The commit gate:** `bash dev/gate`. Commit only when its own exit code is 0. Piping it into `tail` hides a failure; that happened once, and the bad commit had to be amended.
- **The eval cases for AgentCM mode are generated.** Edit `dev/make_agentcm_cases.py`, not the files under `evals/plugin/agentcm-mode-*` or `evals/plugin/_checks/agentcm_trace.py`, then regenerate from AgentCM's contract fixture.
  - The generator writes LF over a CRLF checkout. After `git add`, compare `git diff --cached --stat` with `--ignore-cr-at-eol` to see the real change.
  - `agentcm_trace.py` lives inside the generator as a plain string, so every backslash in it is written twice.
- **Eval runs are heavy jobs.** One at a time on the machine, under AgentCM's smoke lock, on a turn the AgentCM coordinator grants. Release the lock as soon as the runs end, and never hold it while writing a fix.
  - A foreground command stops at 10 minutes, so run one case, or for tag-audit-and-takeoff one run, per command.
  - `--regrade <results folder>` re-grades saved runs at no cost. It reads a failed run's leftover workspace in the temp folder first, and that may have lost its files. To check a single run, run its check script with `EVAL_WORKSPACE=<run>/workspace EVAL_TRACE=<run>/trace.jsonl`.
- **The harness needs a native `claude.exe`.** The Agent SDK refuses npm's `claude.cmd` ("Refusing to execute batch script"). If the native install is missing, put the folder holding the npm package's own `claude.exe` (inside `node_modules/@anthropic-ai/claude-code/bin`) first on `PATH` for the harness command.
- **The eval guard lets `curl` reach only the case's stand-in address, written out in the command.** A skill's commands carry `api_url`'s value; a URL held in a shell variable is refused.
- **The one-command send** (`curl --fail-with-body … && mkdir -p … && mv …`, in `reference/agentcm-mode.md`) is POSIX shell. Skills run Bash, as Git Bash on Windows; a skill that ever runs under PowerShell needs its own form of it.
- **A fresh worktree lacks gitignored inputs** (#29): `evals/plugin/_fixtures/synthetic/templates` and the Sanibel `generated` folder. Copy them from a worktree that has them, or a case fails on setup.
- **The marketplace entry is a `url` source over HTTPS.** A `github` source clones over SSH and fails for anyone without a GitHub SSH key.
- **Test installs** go in a throwaway `CLAUDE_CONFIG_DIR` outside the system's temp folder, never in your own config.
- **The repository is public.** No path from your machine, no session id, no client's name or data, no answer key, no PDF from a real project. Each rule above has its reason in `.claude/CLAUDE.md` or the evals README.

## What I'd do next

1. The before-public items that aren't docs, as deputy and the owner rule.
2. 0.6.2: score the two eval gaps above, use `abbreviations.tsv` once AgentCM's fixture arrives, and add the pe-review hardening. Run the whole AgentCM-mode suite on the release branch. At 0.6.1's prices (one partial suite cost $21.89), the full suite (17 cases, 3 runs each) is two lock turns and passes $25, so it needs deputy's word first.
3. The standalone drawing-index check, when AgentCM's fixture has its cover sheet.

## The skills worker

**The folder:** a worker uses the worktree `../claude-code-construction-contract2`, beside the main checkout. It is left clean, detached at `main` after 0.6.1, and it holds the gitignored eval inputs. The repository has no test database. Deputy has the folder's full path.

**The agent file.** Deputy can save this as `skills-builder.md` in its agents folder:

```
---
name: skills-builder
description: Builds one change to the construction skills plugin (claude-code-construction) from deputy's written spec, in the skills worktree it is given.
model: claude-opus-5-5
effort: medium
---
You build one change to the construction skills plugin from the spec you are given, in the folder you are given, and nowhere else. Don't call the advisor tool. If you are stuck, stop and report.

Before you start: read .claude/CLAUDE.md, docs/HANDOFF.md, evals/plugin/README.md and the README's "For contributors" section.

How you work:
- git fetch, then a new branch from origin/main in your folder, unless the spec names a branch.
- One commit per change. Before each: `claude plugin validate --strict .claude-plugin/plugin.json` and `bash dev/gate`, and commit only when the gate's own exit code is 0 (never read it through a pipe). A changed script gets its unit test first, and you see it fail on the old code.
- AgentCM-mode cases are generated: change dev/make_agentcm_cases.py and regenerate; never edit the generated files by hand.
- Evals run only under the smoke lock, on a turn the AgentCM coordinator (agentcm-bd) grants. Estimate the cost first and send it with the request. At most $25 a run without deputy's word. One case at a time, in the foreground. Release the lock the moment the runs end, and never hold it while writing a fix.
- A release is: the release PR with the version and a dated CHANGELOG section, then the tag on its merge commit, then one commit on main that moves the marketplace pin's ref and sha to that tag (README, Releasing). Releasing waits for deputy's word.
- Never put a path from this machine, a session id, a client's name or a client's data in the repository, a commit message or a pull request. The repository is public.
- Never read or write AgentCM's database or its folder, and never use the owner's running app.
- Push your branch, never main. Never force-push, never rewrite pushed history, never merge a pull request.
- Stay inside the spec. Something else that looks wrong is a discovery to report, not to fix. If the spec is unclear or looks wrong, stop and say so.

Your report, 15 lines or fewer: the branch and its tip as git printed it; each test added and that you saw it fail first; the gate's result; each eval run with its printed cost and result; the files changed; open questions; anything that surprised you. Give no number or id you haven't seen printed.
```
