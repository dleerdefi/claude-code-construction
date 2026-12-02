# Project Rules Hook and PDF Reading Order: Decisions

Why the branch `feat/project-rules-hook` changes what it changes, what each change affects, what was tested, what it can't do, and what is left to decide before it merges. Written 2026-12-02. Nothing here is on `main`: the branch sits on top of `cc56bfa` and has no pull request.

## The commits

| Commit | What it does | Depends on |
|---|---|---|
| `033971d` | `guard.shell_writes`: every shell write, with how it is made | nothing |
| `1371285` | `guard.python_inline_calls`: Python run from inline code | nothing |
| `5cf1eeb` | The PreToolUse hook (`hooks/hooks.json`, `scripts/hooks/project_rules.py`) | the two above |
| `7ad4b53` | One reading order for PDFs in construction-guide and agentcm-mode.md | nothing |
| `3ebbd2c` | The hook allows a direct PDF read of one page | `5cf1eeb`, and makes sense only with `7ad4b53` |

Each commit message has its own before, after and why. This file puts them together and adds what the messages leave out: the alternatives, the limits and the open questions.

## The goal

1. **Rules that hold while a PE works, not only in the evals.** The skills' hard rules (no direct PDF read, no Python of Claude's own, nothing written into AgentCM's files, no queries of AgentCM's database) were prose in the skills. The evals graded them afterwards from the trace. A 2026-10-13 scan of eval runs found inline Python in every schedule-extractor and rfi-drafter run, so the prose alone was not holding. Anthropic's Claude Code docs describe hooks as the way to make a rule hold every time, where an instruction in a skill or CLAUDE.md is advice. That was gap 1 of the best-practice review of 2026-12-02 (delivered outside the repository).
2. **A defined fallback when AgentCM can't be used** (David, 2026-12-02): "For instances where agentcm extraction is not used, or that type of extraction cannot be used, claude vision would be the fallback reading the pdf directly or at least an image(s) generated from the sheet(s) as last case scenario". Before this branch the skills had no such fallback in AgentCM mode, and in flat-file mode two skills contradicted the guide.

## Part 1: the hook (`033971d`, `1371285`, `5cf1eeb`)

### What was there before

- The rules were in `skills/construction-guide/SKILL.md`, each skill's own rules, `reference/agentcm-mode.md`, and the CLAUDE.md template that project-setup appends.
- `evals/harness/guard.py` already parsed shell commands for the graders: where a command writes outside the eval workspace (`shell_write_targets`), and whether it queries AgentCM's database (`database_calls`).
- `dev/check_construction_writes.py` and `dev/check_no_queries.py` check the skills' own text at commit time. Neither acts while Claude works.

### What changed

**`033971d` guard.shell_writes.** `shell_write_targets` kept only writes outside the workspace and threw away how each write was made. The walk now lives in `shell_writes(command, cwd)`, which returns every write as `(how, path)`: a redirect, an output option (`-o`, `--output`), mkdir, touch, rm, rmdir, tee, a cp or mv destination, `sed -i`, and the files a mv takes away (`mv-from`). `shell_write_targets` is now a filter over it and returns the same list as before.
- *Why reuse the guard:* it already handles quoting, heredocs, `cd` chains, variables, Git Bash and Windows paths, and it has a test suite. A second parser in the hook would drift from the graders.
- *Why "how":* the hook needs it. `mkdir .construction` is allowed (a skill creates the folder in a flat-file project) while a write into it is not, and `rm helper.py` is not "writing a Python file".
- *Effect on the evals:* none intended. `shell_write_targets` drops `mv-from`, so a file moved in from outside is still not an outside write, as before. The harness tests pass unchanged plus the new ones.

**`1371285` guard.python_inline_calls.** Finds Python run from inline code: `python -c`, `python -`, a python with no script (fed by a heredoc, a here-string, a pipe or `<`), behind wrappers (`env`, `timeout` and the others the guard knows), inside `$(...)`, backticks, `bash -c` and `powershell -Command`, and through a variable the command sets (`PY=python3; "$PY" -c ...`). A script, `-m`, `--version`, `--help` and a mention of python (`grep python`) are not.
- *Why:* inline Python was the most frequent rule break the evals found. The graders matched it with patterns in each case; the hook needs one function that works on any command.
- *Effect on the evals:* none. No grader calls it yet.

**`5cf1eeb` the hook.** `hooks/hooks.json` registers one PreToolUse hook on Read, Write, Edit, MultiEdit, NotebookEdit, Bash and PowerShell. `scripts/hooks/project_rules.py` refuses, with a reason that says what to do instead:
- a Read of a PDF (narrowed by `3ebbd2c`, Part 2);
- a Python file written by any tool, and inline Python;
- a write, move or delete under `.construction/` outside `.construction/skills/`, and `corrections.tsv` written other than by `corrections_append.py`;
- `query.sh`, `query.ps1` or any other query of AgentCM's database.

Design choices, and why:
- **It acts only in a construction project.** Plugin hooks run in every session the plugin is enabled in, including a PE's unrelated work. It acts only when the session's project folder (`CLAUDE_PROJECT_DIR`) or the folder Claude is in has `.construction/`, or a CLAUDE.md with project-setup's "## Construction Project Context" section. Everywhere else it prints nothing.
- **It fails open.** Any error, bad input or timeout lets the call through (`onFailure: "continue"`, exit 0, the traceback only in the debug log). A broken guardrail must not stop a PE's work. The cost: a hook that silently breaks stops guarding, and only the evals would show it.
- **It refuses, it doesn't ask.** A deny with a reason lets Claude correct course in the same turn. Asking the PE to approve each refused call would train them to click through.
- **It starts without the venv bootstrap.** `CONSTRUCTION_SKILLS_NO_BOOTSTRAP=1` means it never waits on the first `pip install` of `requirements.txt`. It uses only the standard library and `guard.py`.
- **An off switch.** `CONSTRUCTION_SKILLS_NO_RULES_HOOK=1`, documented in TROUBLESHOOTING, for a PE who needs Claude to do one of these things outside a skill.

### What it affects

- **PEs:** a refused call shows as "Blocked by the construction plugin's project rules: ..." and Claude carries on the way the reason says. Measured cost: about 70 ms per checked call in a construction folder, about 57 ms elsewhere.
- **Skills:** none of the 892 shell commands in the skills' and references' code blocks is refused. The only matches were bare `construction-python` fragments with no script, which are not real commands.
- **Evals:** the eval runs load the plugin, so the hook is on in them. A refused call still appears in the trace, and the `tool_used` graders count attempts, so a run that tries inline Python still fails no-inline-python. Other scores may move either way: a refusal can push a run onto the right path, or cost it turns. Compare runs with the hook on and off (the off switch below) before reading a change in scores as the skills' doing.
- **Security posture:** `SECURITY.md` gains a "Hook" line. The hook reads the tool call and the two project markers, and writes and sends nothing.

### Limits

- **A guardrail, not a sandbox.** A command built at run time gets past it: a variable the command never sets, `eval`, a script that writes files, a program that opens a file itself.
- **Refusing is not forbidding.** Claude can still describe or attempt another route. The prose rules stay, and say why.
- **No live session test.** It was tested by its unit tests and by running the exact `hooks.json` command on sample events, not inside a real Claude Code session with the plugin installed, which would have used David's account.

### Alternatives considered

- **Ask instead of deny** (`permissionDecision: "ask"`): turns every slip into a prompt for the PE. Dropped.
- **Hooks in each skill's frontmatter** instead of a plugin hook: they run only while that skill is active, and the rules apply to any work in the project, including Claude's own reading without a skill. Dropped.
- **A separate parser in the hook:** duplicates the guard and would drift from the graders. Dropped.

## Part 2: the PDF reading order (`7ad4b53`, `3ebbd2c`)

### What was there before

- **Flat-file mode.** construction-guide: "NEVER read PDF files directly. ... Always rasterize to PNG first". Text tools first, raster and vision for the value, scans straight to vision. No step for a file the toolkit can't rasterize.
- **Two skills contradicted it.** bid-evaluator and subcontract-writer said, in flat-file mode, "Read drawing sheets directly from PDF." With the hook from Part 1, that instruction would have been refused every time.
- **AgentCM mode.** agentcm-mode.md, when a file AgentCM promises is missing: "Tell the PE and stop that part of the work; do not fall back to your own extraction." Nothing at all for a sheet `pending.tsv` marks `failed`, a sheet with no text, or `crop.sh` failing. Vision meant `crop.sh` only.

### The order (construction-guide, "Reading a PDF: the order")

1. **AgentCM's files and `crop.sh`** (AgentCM mode).
2. **The text layer through the toolkit:** `pdf_text.py` (its TEXT or VISION verdict says whether the page has text at all) and `extract_text_region.py`. The text shows where to look; it is not the answer.
3. **Vision on an image the toolkit makes:** `rasterize_page.py` at 200 DPI, then `crop_region.py`. The value is the one the image shows. A scan starts here.
4. **Last: the PDF page itself, with the Read tool,** one page per call (`"pages": "3"`), only when `rasterize_page.py` fails on that file or page. The answer says so, a value that can't be read clearly is reported as unclear, and the PE is told the page needs a working raster.

"Slow" is not "fails": a large file or a second crop is no reason to go down a step.

### Why this order

- **AgentCM first:** a person may have confirmed its data (precedence 2 in agentcm-mode.md), and AgentCM has already done the extraction once for every skill.
- **Text before image:** the text layer is exact characters and finds where to look across a 30"×42" sheet in one call. It can still put a value under the wrong column, which is why the value comes from the image.
- **The toolkit's image before the PDF itself:** this is the reason the direct read is last. Anthropic's PDF-support documentation says each page is converted to an image, sent with that page's extracted text, and that "each page's image uses at most 1,568 visual tokens". At about 750 pixels per token (Anthropic's image-token estimate), that is about 1.2 megapixels for the whole page: roughly 1,280 × 920 pixels for a 42"×30" sheet, about 30 DPI. The toolkit rasterizes at 200 DPI and crops, so the same note is read at more than six times the resolution. A dimension or a keynote that is sharp in a crop can be a few pixels tall in a direct read. (The arithmetic is from the published cap. How Claude Code's Read tool sizes a PDF page was not measured here.)
- **Why keep the direct read at all:** `rasterize_page.py` needs PyMuPDF and exits with an error without it, or on a file PyMuPDF can't open, while `pdf_text.py` falls back to pdfplumber. A PE whose environment can't rasterize still gets an answer, labeled for what it is, instead of none. That is the "last case scenario" David asked for.

### AgentCM mode: "When AgentCM can't give you a sheet"

The "stop" rule is replaced. AgentCM can't give a sheet (or a specification section) when:
- a file the contract promises for it is missing;
- `pending.tsv` marks it `failed`, or marks a needed file `edited`;
- INDEX.md shows no text for it (Text `pending` or `failed`);
- `crop.sh` fails on it, other than a box too large (exit 2), which a smaller box fixes.

A `queued` sheet is not one: its files catch up within seconds, so the skill reads them again.

Then:
1. **The skill tells the PE first:** which sheet, what is missing, and that it is reading that sheet from its PDF. It is a notice, not a question, so an unattended run is not stuck waiting.
2. **It reads that sheet only, from the PDF,** by the order from step 2, using the PDF and page INDEX.md lists. For a section, it reads the pages INDEX.md lists for it.
3. **What it reads is its own extraction** (precedence 4) and is labeled so beside each value. It stays in the skill's own files under `.construction/skills/<skill>/`, never AgentCM's.
4. **Every other sheet still comes from AgentCM.** The rule "never re-do AgentCM's work" now reads "... whole sheets AgentCM has processed".
5. **A skill with its own rule keeps it.** tag-audit-and-takeoff counts a sheet `pending.tsv` lists from its (possibly stale) files and marks every tag on it "to confirm". A takeoff's detections are sent back to AgentCM by box, which a fallback reading can't supply the same way, so that rule was left alone.

Why replace "stop": the old rule protected AgentCM's role as the single extraction, but left the PE with no answer for a sheet AgentCM hadn't processed, and the PDF is the document itself, precedence 1. The new rule keeps the protection where it matters: one sheet at a time, labeled, never written into AgentCM's files, and announced to the PE, who can fix AgentCM.

### The hook's part (`3ebbd2c`)

- The hook now allows a Read of a PDF when `pages` names exactly one page ("3" or "3-3"). A whole file, a range or a list is still refused, and the refusal now spells out the order.
- **Why one page and not a small range:** step 4 is the page the toolkit failed on. A range would let a whole small set through as low-resolution images in one call, which is the habit the rule exists to stop.
- **What it can't check:** whether rasterizing failed first. The hook sees one call at a time, so it allows any one-page read. The order is held by the guide's prose and by the evals. Holding it in the hook would need state between calls (a PostToolUse hook noting that `rasterize_page.py` failed on a file, which the PreToolUse hook then checks). That is possible but is more machinery than a guardrail should carry, and a stale or wrong state file would block legitimate reads.

### Everything else aligned in `7ad4b53`

- construction-guide: the description and "Data Access Without AgentCM" rule 1 ("Never read a whole PDF directly", with the last step named).
- bid-evaluator and subcontract-writer: the flat-file line now follows the order. bid-evaluator's AgentCM rule against re-extracting a section's pages gains its one exception, a section whose `specs/` file is missing.
- submittal-review and its worker prompt: the order, with a direct page read noted in the record that cites the page.
- project-setup's CLAUDE.md template, `docs/CM_SKILLS_SOP.md` (both copies), QUICKSTART and TROUBLESHOOTING.

### What was deliberately not changed

- **The eval cases and graders.** `no-direct-pdf-read` (construction-guide, pe-review) still fails any Read of a `.pdf`. `check_no_own_extraction` (every agentcm-mode case) still fails any extraction of a drawing PDF. Rasterizing works on those fixtures and every fixture sheet is `complete`, so a run that follows the order never reaches step 4 or the AgentCM fallback there. Leaving them alone keeps scores before and after this branch comparable.
- **AgentCM's own `.construction/CLAUDE.md`** (in AgentCM's repository, not this one). Its "The construction skills" paragraph says "do not split sheets, extract specification text or rasterize whole sheets with a skill; AgentCM has done that". It doesn't contradict the new rule, since a sheet AgentCM can't give is one it hasn't done, but a matching sentence there would make both sides say the same. That is a change for AgentCM's repository.
- **Existing projects' CLAUDE.md.** project-setup only appends, so a project set up before this branch keeps the line "Never read construction PDFs directly". It is stricter than the guide: Claude may refuse step 4 there. A PE can edit that line by hand.
- **Historical records:** `docs/AUDIT_SKILL_LANGUAGE.md` and the 2026-10-04 trigger test quote the old description as it was then.

### Risks

- **Out-of-order direct reads.** With the hook allowing one page, Claude could jump to step 4 because it is easier. Mitigations: the guide says "slow is not failing", the answer must say a direct read was used, and the evals score any direct read in the two graded cases as a failure. Watch the eval traces for one-page Reads after this merges.
- **A fallback that hides an AgentCM problem.** If skills quietly work around a failed sheet, nobody fixes AgentCM. Mitigation: the notice to the PE comes first, and each value is labeled as the skill's own.
- **No eval covers the new paths.** No fixture has a failed sheet or an environment that can't rasterize, so the fallback and step 4 are untested in practice. Two cases would cover them: an agentcm-mode case with one sheet in `pending.tsv` as `failed` (its `check_no_own_extraction` call given that sheet as an allowed exception), and a flat-file case where `rasterize_page.py` can't run.

## Testing

Run on this sandbox with the system `python3`, without the plugin's venv, because building the venv installs `requirements.txt` from PyPI and that needs David's go-ahead:
- `tests/test_project_rules.py`: 28 tests pass: the 24 from `5cf1eeb`, with its one PDF Read test replaced by four (whole file, ranges, one page, the refusal's wording) and one end-to-end test of a one-page read added in `3ebbd2c`.
- Toolkit tests: 121 run; 3 errors, all `No module named 'fitz'` (PyMuPDF not installed here), the same 3 as on `main`.
- Harness tests: 180 run; 1 error, the same missing `fitz`.
- `dev/check_construction_writes.py` and `dev/check_no_queries.py`: pass.
- `claude plugin validate --strict .claude-plugin/plugin.json`: passes.

Not run: the full `dev/gate` (it builds the venv), any eval run, and a live Claude Code session with the plugin installed.

## Decisions for David

1. **Merge the hook (Part 1)?** It is independent of Part 2 except for the one-page allowance.
2. **Merge the reading order (Part 2)?** If yes, the hook change `3ebbd2c` should go with it, or step 4 is refused.
3. **Ask AgentCM's repository for the matching sentence** in its `.construction/CLAUDE.md`?
4. **Add the two eval cases** for a failed sheet and a page that can't be rasterized?
5. **Hold step 4's order in the hook** (state between calls), or leave it to prose and evals as now?

## How to undo any part

- **Turn the hook off without changing code:** set `CONSTRUCTION_SKILLS_NO_RULES_HOOK=1`.
- **Keep the order, drop the hook:** revert `3ebbd2c` and `5cf1eeb`. The guard functions (`033971d`, `1371285`) can stay: the graders read the same lists as before.
- **Keep the hook, drop the order:** revert `7ad4b53` and `3ebbd2c`. The hook then refuses every PDF Read again, as the old rules said.
- **Drop the branch:** don't merge it. `main` is untouched.
