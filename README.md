# Construction Skills for Claude Code

Open-source skills that give Claude Code the working knowledge of a Project Engineer. Split drawings, parse specs, extract schedules, tabulate and evaluate bids, review submittals, draft RFIs, generate subcontracts, and more — directly from your terminal or IDE.

The skills ship as a Claude Code plugin named `construction` and work on Windows and macOS. Linux is expected to work but is untested.

## Prerequisites

| | Windows | macOS | Linux |
|---|---|---|---|
| [Claude Code](https://code.claude.com/docs/en/setup) (needs a paid Claude plan or an Anthropic API account) | ✓ | ✓ | ✓ |
| Shell for the skills' commands | [Git for Windows](https://git-scm.com/download/win) (Git Bash) | built in | built in |
| Python 3.10 or newer | `winget install --id Python.Python.3.12 -e`, or the [python.org](https://www.python.org/downloads/) installer (the `py` launcher is fine) | `brew install python` — Apple's built-in `python3` is 3.9, too old | `sudo apt install python3 python3-venv` (or your distribution's `python3`, 3.10+, with `venv`) |
| `git` | included in Git for Windows (`winget install --id Git.Git -e`) | `brew install git` or `xcode-select --install` | your package manager |

You also need your construction project documents (drawings, specs, bids, etc.). No documents yet? [The Quickstart](docs/QUICKSTART.md#no-documents-yet) has a small sample project to try.

## Setup

Install the plugin one of two ways. [The Quickstart](docs/QUICKSTART.md#install) walks through Option A step by step, with the checks; Claude Code can follow it for you.

### Option A — install from the marketplace (recommended)

Inside Claude Code:

```
/plugin marketplace add dleerdefi/claude-code-construction
/plugin install construction@construction-skills
```

From a terminal, the same is `claude plugin marketplace add dleerdefi/claude-code-construction` and `claude plugin install construction@construction-skills`.

No separate marketplace is needed: this repository is the marketplace. The Python environment is created automatically the first time a skill runs a script (about a minute). Updates arrive when a new version is released; turn on auto-update under `/plugin` → Marketplaces.

### Option B — clone into your skills directory

For contributors, or to use the newest unreleased skills. On Windows, run these commands in **Git Bash**.

```bash
# Available in every project
git clone https://github.com/dleerdefi/claude-code-construction ~/.claude/skills/construction
cd ~/.claude/skills/construction && ./setup

# Or for one project only: run from your project folder
git clone https://github.com/dleerdefi/claude-code-construction .claude/skills/construction
.claude/skills/construction/setup
```

Claude Code loads the clone as the `construction` plugin in new sessions (or run `/reload-plugins` in an open one). Update later with `git pull` in the clone.

`./setup` writes, outside the clone: the Python environment at `~/.construction-skills/venv`, and beside it a `config` file (the Python path) and an empty `sessions` folder; skill links left by older versions are removed and older skill copies moved to `~/.construction-skills/old-skill-copies/`. With `--global` or `--project` it copies the clone to `~/.claude/skills/construction` or `.claude/skills/construction`. When it finds Codex (`~/.codex`) or Kiro (`~/.kiro`), it asks before copying the skills to `~/.codex/skills/construction` or `~/.kiro/skills/construction`; run without a terminal it copies nothing unless you pass `--other-tools`. [SECURITY.md](SECURITY.md#what-the-plugin-does-on-your-machine) lists the same.

### Start using skills

Open Claude Code in your project folder and run:

```
/construction:project-setup
```

This inventories your project files, classifies document types, and adds construction context to your project's `CLAUDE.md` (run `/init` first if you don't have one).

In a project folder (one with `.construction/`, or a `CLAUDE.md` with project-setup's section), the plugin's project-rules hook refuses three kinds of tool call that the skills' rules forbid: inline Python, writes under `.construction/` outside `.construction/skills/`, and database clients. [Troubleshooting](docs/TROUBLESHOOTING.md#blocked-by-the-construction-plugins-project-rules) explains the message and how to turn the hook off.

To check that everything works on your machine, follow [Validating your install](docs/VALIDATING.md).

## Skills

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/skills-by-phase-dark.svg">
  <img alt="The fourteen skills on a project schedule: setup splits the drawing set and project manual, document review extracts schedules, counts tags, researches codes and checks coordination, buyout builds the submittal register, tabulates and evaluates bids and writes the subcontract, and contract administration reviews submittals and drafts RFIs, with the operating guide under every phase." src="docs/images/skills-by-phase-light.svg" width="900">
</picture>

Each bar marks where in the project a skill does most of its work, and the tag beside its name is the kind of file it leaves in your project folder.

| Command | What it does |
|---------|-------------|
| `/construction:project-setup` | Inventory project files, classify documents, establish context |
| `/construction:sheet-splitter` | Split a bound drawing set PDF into individual sheet PDFs |
| `/construction:spec-splitter` | Split a bound project manual into individual spec section PDFs + text |
| `/construction:schedule-extractor` | Extract door, finish, window, or panel schedules to Excel |
| `/construction:submittal-log-generator` | Parse every spec section and generate a submittal register in Excel |
| `/construction:bid-tabulator` | Tabulate multiple subcontractor bids into a comparison spreadsheet |
| `/construction:bid-evaluator` | Evaluate tabulated bids — scope gaps, risk scoring, award recommendation |
| `/construction:code-researcher` | Research applicable building codes, standards, and jurisdiction requirements |
| `/construction:subcontract-writer` | Generate a scope-specific subcontract from your firm's template |
| `/construction:rfi-drafter` | Draft RFIs and review the issues other skills have flagged |
| `/construction:submittal-review` | Review a submittal against specs, drawings, code questions and trade coordination, with trade routing, a completeness gate and a draft GC review |
| `/construction:pe-review` | Review drawings, specs, submittals or RFIs with Project Engineer judgment |
| `/construction:tag-audit-and-takeoff` | Count tagged elements across sheets and audit tag completeness |
| `/construction:construction-guide` | Operating guide Claude loads before working with your documents (data-access rules, conventions, document precedence) |

Type `/construction:` in Claude Code to list every skill. Claude starts four on its own when your request matches: construction-guide, code-researcher, pe-review and spec-splitter. The other ten start only when you type them.

### With AgentCM or without

With AgentCM, AgentCM splits the drawing sets (Split & Rename) and reads the spec manuals' text, and `/construction:project-setup` only reports its orientation. `/construction:sheet-splitter` splits nothing and points you to Split & Rename. `/construction:spec-splitter` splits and extracts only the manuals AgentCM couldn't read, and builds section PDFs of a manual AgentCM has read only when you ask for them. Without AgentCM, each skill does its own work on the project folder.

## How the skills work together

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/skill-handoffs-dark.svg">
  <img alt="Three chains of skills. The project manual becomes the submittal log through spec-splitter and submittal-log-generator. Bids become a subcontract through bid-tabulator and bid-evaluator, a hold point where you choose the award, and subcontract-writer. Issues that six skills log while they work become RFIs after a hold point where you pick them, through rfi-drafter. Every file is a draft; nothing is sent, signed or approved for you." src="docs/images/skill-handoffs-light.svg" width="900">
</picture>

One skill's output is the next one's input, so a bid tab feeds the evaluation and an issue logged during a review becomes an RFI later. Where the work needs your decision, such as an award or which issues to send, the skill stops and waits for you.

### Inside a submittal review

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/submittal-review-steps-dark.svg">
  <img alt="The nine steps of a submittal review: intake, tracing every requirement from the contract documents before the submittal is opened, inventory of the submittal, a checkpoint with you on facility type, jurisdiction and code research, review of each element, package questions, code questions and trade routing, a completeness gate that re-runs until nothing is unaccounted for, and a draft GC review with a marked-up PDF. You decide the disposition and send it." src="docs/images/submittal-review-steps-light.svg" width="900">
</picture>

The review lists what the contract documents require before it looks at the submittal, so a missing item shows up as a finding instead of going unnoticed. Its completeness gate must pass before it writes the draft GC review.

## Tested with

Tested in Claude Code with **Claude Opus 5.5** and **Claude Sonnet 5.5** on Windows and macOS.

Every skill has an eval case that passed on Windows with Sonnet through the eval harness (one run each, 2026-10-02 to 2026-10-04); see the [eval suite README](evals/plugin/README.md) for what each case checks and the suite's known issues.

### Test documents

The real-document evals run on the plans and specifications of Sanibel Fire and Rescue Station 172 (Sanibel, Florida; 100% Construction Documents, January 2024). They are optional: the smoke cases and a first try need only the small sample projects built into the repository. To run the real-document cases yourself, you need these six files, under `evals/test_docs/SANIBEL FIRE AND RESCUE STATION 172/`:

- `SFRD #172_BID SET - Architectural Set_2024.01.05.pdf`
- `SFRD #172_BID SET - Civil_2023.12.22.pdf`
- `SFRD #172_BID SET - Electrical_2024.01.05.pdf`
- `SFRD #172_BID SET - Mechanical_2024.01.05.pdf`
- `2024-01-05 - SANIBEL FS - CD SPECS - VOL-1.pdf`
- `2024-01-05 - SANIBEL FS - CD SPECS - VOL-2.pdf`

Download them from the owner's Google Drive folders, which anyone with the link can view: `01 - Plans` (https://drive.google.com/drive/folders/1daHRgQ7AZW71MWdTbeO5TPXpVR47Ux9t) holds the four drawing sets, which go in the repository's `01 - Drawings/` folder, and `02 - Specifications` (https://drive.google.com/drive/folders/1rAUukoAtcYixLcrwOtbMtAKQ0Jx3RKHj) holds both volumes. The original source is the Sanibel Fire and Rescue District, which posted them with its Invitation to Bid 24-001 (https://sfrd.specialdistrict.org/itb-24-001); that page may no longer list them. **The district's procurement page now lists Station 171's bid set (files named `SFRD #171_...`), a different building:** those files are not the test set. [`docs/RUNNING_EVALS.md`](docs/RUNNING_EVALS.md#get-test-documents) gives each file's size and folder.

[Running Evals](docs/RUNNING_EVALS.md) has the file list, where each goes, and the commands. Without the downloads the real-document cases are skipped, not failed.

Found a problem? [Open an issue](https://github.com/dleerdefi/claude-code-construction/issues) with your OS, model, and the skill's output.

## Output

Deliverables — Excel workbooks, Word documents, split sheet and spec PDFs, reports — are saved in your project folder where you can open them, and each skill tells you where. Skills keep their working data (extraction progress, extracted spec text, the issue registry) in a hidden `.construction/skills/` folder that you don't need to open. In AgentCM projects, `.construction/` also holds AgentCM's data, which skills read but never write.

## Documentation

- [Quickstart Guide](docs/QUICKSTART.md) — try your first skill in 5 minutes
- [Validating your install](docs/VALIDATING.md) — check the plugin works on your machine
- [Troubleshooting](docs/TROUBLESHOOTING.md) — common issues and fixes
- [CM Skills SOP](docs/CM_SKILLS_SOP.md) — skill architecture and design standard
- [Running Evals](docs/RUNNING_EVALS.md) and the [plugin eval suite](evals/plugin/README.md) — the scored evals for contributors
- For contributors: the [contributor guide](.claude/CLAUDE.md), the [skill roadmap](docs/SKILL_ROADMAP.md), and the [submittal-review design record](docs/SUBMITTAL_REVIEW_DECISIONS.md)

## For contributors

Changes reach `main` only through pull requests, and `bash dev/gate` passes before every commit (the [contributor guide](.claude/CLAUDE.md) has the rules).

### Releasing

Marketplace installs come from a release tag, not from `main`: the plugin entry in `.claude-plugin/marketplace.json` names the tag (`ref`) and its commit (`sha`). So `main` can hold unreleased skills, which a clone gets (Setup, Option B), and a release is the commit that moves the pin.

1. **The release pull request:** `version` in `.claude-plugin/plugin.json` and `VERSION`, a section in `CHANGELOG.md`, and the evals the change touches, passing. When AgentCM's contract or its contract fixture changes, that means the whole AgentCM-mode suite.
2. **The tag,** on the release pull request's merge commit:
   ```bash
   git tag -a vX.Y.Z -m "vX.Y.Z" <merge commit> && git push origin vX.Y.Z
   ```
3. **The release commit:** one commit on `main`, by pull request, that moves the plugin entry's `ref` to `vX.Y.Z` and its `sha` to the tag's commit. `git rev-parse "vX.Y.Z^{commit}"` prints it; use all 40 characters. Installs and auto-updates follow it once it merges.
4. **Check before merging it:**
   - `claude plugin validate --strict .claude-plugin/marketplace.json` passes;
   - a test install in a throwaway config folder (outside the system's temp folder) gets the new version. Run `claude plugin marketplace add <your checkout>`, then `claude plugin install construction@construction-skills`, with `CLAUDE_CONFIG_DIR` set to that folder. Then `claude plugin list` should show the new version.

The entry uses a `url` source over HTTPS, so installing needs no GitHub SSH key.

## Requirements

Python dependencies are installed into an isolated venv at `~/.construction-skills/venv/`, by `./setup` or automatically on first use, and re-synced whenever `requirements.txt` changes. No manual activation needed — all scripts run through `bin/construction-python`.

Packages: `pdfplumber`, `pymupdf`, `openpyxl`, `Pillow`, `PyYAML`, `python-docx`, `fpdf2`, and `claude-agent-sdk` (used only by the eval harness)

## License

MIT

---

Made with 👷 by [dleerdefi](https://github.com/dleerdefi)
