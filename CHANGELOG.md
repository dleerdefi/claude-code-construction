# Changelog

What each release changes for the people using the skills. Releases before 0.6.1 are described by their tags (`v0.5.1`, `v0.6.0`) and their pull requests.

## Unreleased

- **A hook holds the skills' hard rules.** In a construction project, a PreToolUse hook refuses reading a PDF directly other than one page at a time, writing a Python file or running inline Python, writing, moving or deleting anything under `.construction/` outside `.construction/skills/` (and `corrections.tsv` other than through `corrections_append.py`), and querying AgentCM's database. Until now these were rules in the skills that the evals graded afterwards; inline Python showed up in every schedule-extractor and rfi-drafter run on 2026-10-13. The hook uses the eval guard's shell parsing (`evals/harness/guard.py`), does nothing in other folders, lets the call through if it fails, and turns off with `CONSTRUCTION_SKILLS_NO_RULES_HOOK=1` (docs/TROUBLESHOOTING.md).
- **One reading order for PDFs.** construction-guide reads a PDF in this order: AgentCM's files and `crop.sh`, the text layer (`pdf_text.py`, `extract_text_region.py`), a rasterized image (`rasterize_page.py`, `crop_region.py`), and last, one page of the PDF with the Read tool, only when rasterizing fails. In AgentCM mode, a sheet AgentCM can't give (a promised file missing, a sheet that failed, was edited or has no text, `crop.sh` failing) no longer stops that part of the work: the skill tells the PE and reads that sheet from its PDF in the same order. bid-evaluator and subcontract-writer no longer say to read drawing sheets directly from the PDF. Reasoning: docs/PROJECT_RULES_DECISIONS.md.

## 0.6.1 (2026-11-27)

- **AgentCM contract 2.** The skills target AgentCM's agent contract version 2: `xrefs.tsv` has a `callout_kind` column before `text`. A folder written under contract 1 reads the same, and a skill tells you only when the version is missing or newer than 2. The AgentCM-mode evals run against AgentCM's contract fixture at `1ce35832`.
- **sheet-splitter checks the drawing index.** It compares the cover sheet's drawing index with the title blocks. Each mismatch goes in a finding under `.construction/skills/sheet-splitter/findings/`, and the summary names that file.
  - A title that differs gets a suggested RFI and an entry in the issue registry, for rfi-drafter. So does a listed sheet the folder lacks, when it is the only sheet of its discipline missing.
  - Two or more sheets of a discipline missing, or all of them, get one folder finding per discipline instead ("3 of 10 E sheets aren't in the folder: ... Check whether a PDF wasn't added."), with no RFI.
  - A number written differently, or a sheet missing from the index, is a note.
- **tag-audit-and-takeoff** matches an AgentCM group to a tag by its box, never by its label's wording, which AgentCM may change.
- **Writing to AgentCM** (schedule-extractor, tag-audit-and-takeoff): one command sends the payload and moves it to `sent/` only when AgentCM takes it. The command carries `api_url`'s value and the file's full name, so you see where it goes. Nothing is kept in `/tmp`. It uses curl's `--fail-with-body` (curl 7.76 or newer); with an older curl the skill sends without it and moves the file after a 2xx.
- **Specification text with AgentCM** is read only from its `specs/` files. A section that looks incomplete is reported as incomplete, never extracted again from the PDF.
- **tag-audit-and-takeoff markups:** `markup_tags.py --box` places sheet positions on a crop by the crop's own size, so no step needs an image's size (a run had measured them with inline Python). The fix is unit-tested, not yet proven end to end: the evals now report whether each run makes the marked-up drawings, without scoring it, and 0.6.2 grades the step.
- **Marketplace installs come from the release tag.** `.claude-plugin/marketplace.json` pins the release tag and its commit, so `main` can hold unreleased skills. The README's new contributor section gives the release steps.
- **Install steps:** the Quickstart's install is self-contained and agrees with AgentCM's install guide, which links to it. The README recommends the marketplace (Option A); the clone (Option B) is for contributors and the newest unreleased skills.
- **SECURITY.md:** report a vulnerability privately through GitHub (the Security tab, Report a vulnerability), as AgentCM does; what the plugin reads, writes and sends; what counts as a vulnerability.
- **Evals:** four checks that failed correct runs are fixed (a page list read together with its `2>&1`, the guard's message for an address held in a variable, the offline rubric's wording for the step that sends, spec-splitter's "couldn't read"), and tag-audit reports its marked-up images.
- **README:** three diagrams, drawn as construction sheets in light and dark versions: the skills by project phase, the skills that hand off to each other, and the steps of a submittal review.
