# Security policy

## Reporting a vulnerability

Please never report a vulnerability in a public issue, a discussion or a pull request. Report it privately, through GitHub: on the repository's page, open the **Security** tab and choose **Report a vulnerability**. Only you and the maintainers see the report and what is said about it. No email address is published for this.

Please include:

- the plugin's version (`version` in `.claude-plugin/plugin.json`, or `claude plugin list`), your operating system, and the skill you ran;
- what an attacker can do, and the steps that show it;
- for a problem with a document, a small PDF made for the purpose, never a client's drawings or specifications.

Please give us a chance to fix it before you tell anyone else. We will tell you when a fix is out.

## Supported versions

Fixes go into the latest release only. Marketplace installs update when a new version is released; a clone updates with `git pull`.

| Version | Gets security fixes |
| --- | --- |
| The latest release | Yes |
| Any earlier release | No: update to the latest |

## What the plugin does on your machine

The plugin is a set of Claude Code skills and the Python scripts they run. It has no server and no service of its own.

- **Files it reads:** the project documents in the folder Claude Code is opened in. With AgentCM, also AgentCM's files under `.construction/`. It never reads AgentCM's database: the commit gate (`dev/check_no_queries.py`) fails on any query wrapper, `query_command` or `psql` in what the plugin ships.
- **Files it writes:** deliverables (spreadsheets, Word documents, split PDFs) in the project folder, and working data in `.construction/skills/`. Nothing else under `.construction/`. Outside the project, a skill writes only its Python environment, `~/.construction-skills/venv`.
- **What `./setup` writes** (clones only; a marketplace install never runs it), outside the clone:
  - the Python environment, `~/.construction-skills/venv`;
  - in `~/.construction-skills/`: a `config` file holding that environment's Python path, and an empty `sessions` folder;
  - the per-skill links and copies that versions before the plugin left in `~/.claude/skills/` (and in a project's `.claude/skills/`): it removes the links and moves the copies to `~/.construction-skills/old-skill-copies/<date and time>/`;
  - with `--global`, a copy of the clone at `~/.claude/skills/construction`; with `--project`, at `.claude/skills/construction` in the folder you run it from; with `--dev`, a link at `~/.claude/skills/construction` (macOS and Linux);
  - when `~/.codex` or `~/.kiro` exists and you say yes, or pass `--other-tools`, a copy of the skills at `~/.codex/skills/construction` or `~/.kiro/skills/construction`. Run without a terminal and without `--other-tools`, it copies nothing there.
- **Scripts:** skills run only the scripts in this repository and never write their own. The evals grade this.
- **Hook:** in a construction project (a folder with `.construction/`, or a `CLAUDE.md` with project-setup's "Construction Project Context" section), a PreToolUse hook (`hooks/hooks.json`, `scripts/hooks/project_rules.py`) checks each file write and shell command Claude is about to run. It refuses only inline Python, writes under `.construction/` outside `.construction/skills/`, and database clients, and tells Claude what to do instead. It reads the tool call and those two markers, and writes and sends nothing. In any other folder it does nothing. It is a guardrail, not a sandbox.
- **Network:**
  - The first time a script runs, `pip` installs `requirements.txt` from PyPI into that environment.
  - With AgentCM, two skills use AgentCM's local API at the `api_url` in `.construction/database.yaml`, on 127.0.0.1 (`reference/agentcm-mode.md`). schedule-extractor and tag-audit-and-takeoff send to its three write endpoints. schedule-extractor also makes its one read, a schedule's rows, for the Excel round trip.
  - code-researcher uses Claude Code's web search to confirm which code edition a jurisdiction has adopted, and the code's exact wording.
  - Nothing else goes out from the plugin. What Claude Code itself sends (the documents it reads, under your own account) is governed by your Claude Code settings and Anthropic's terms.

## What counts as a vulnerability

Some examples:

- a skill or script that writes outside the project folder, `.construction/skills/` and its own environment, or under `.construction/` outside `skills/`;
- a skill that reads AgentCM's database, or sends anything to a place the Network list above doesn't name;
- a crafted PDF, Word or Excel file that makes a script do more than read it.

A problem in Claude Code, Python or the packages in `requirements.txt` themselves should go to them. If you are not sure, send it to us.

## Keeping your documents private

Drawings, specifications, bids and submittals are often confidential. Never attach a client's documents to an issue or a pull request without permission. A crop of the area in question is enough.
