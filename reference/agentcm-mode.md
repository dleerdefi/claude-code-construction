# AgentCM mode

The rules every skill follows when AgentCM manages the project folder. Written against AgentCM's contract version 2. AgentCM's own `.construction/CLAUDE.md` is the map of the folder; this file adds only what a skill must do with it.

## The mode

- `.construction/project.yaml` present and readable means AgentCM mode; absent means flat-file mode. Decide once, at the skill's first step, and never switch mid-task. Nothing else decides it: `.construction/skills/` exists in every project, AgentCM or not.
- Read `contract_version` in `project.yaml`. If it is missing (AgentCM older than contract 1) or above 2, tell the PE which, and continue. Contract 1 reads the same, except that its `xrefs.tsv` has no `callout_kind` column: read that file by its header, never by column number.

## Where things are

Follow `.construction/CLAUDE.md` for where things are; it is authoritative about this folder, except its database section. Skills never run `query.sh` or `query.ps1`, whatever the guide offers: the files hold the same data (Which file answers what, below). Start at `.construction/INDEX.md`: every sheet (number, title, revision, discipline, how complete its text is, PDF and page, 1-based), every specification section with its text file, the schedules and legends, and how many rooms are known. Never re-do AgentCM's work: no splitting sheets, extracting specification text or rasterizing whole sheets AgentCM has processed. The one exception is a sheet or section AgentCM can't give you (When AgentCM can't give you a sheet, below).

**Specification text** is in `.construction/specs/<section>.txt` (`08 71 00` is `08-71-00.txt`; each line starts with its page in the manual), one file per section INDEX.md lists under Specification sections. A section's text is never extracted again from the PDF, unless its file is missing (When AgentCM can't give you a sheet, below). Two things are not in `specs/`:
- **A read manual's pages in no section** (covers, a table of contents, an appendix). INDEX.md lists them under "Spec manuals read". Read those pages, and only those, in the PDF: `pdf_text.py --pages <n>`, or `rasterize_page.py` on that page.
- **A manual INDEX.md lists under "Spec manuals not read"** (a scan, or no SECTION headings). spec-splitter splits and extracts it, and its sections are read from `.construction/skills/spec_text/`.

## Which source wins

AgentCM's data comes ahead of anything a skill could extract itself; the documents stay above both. Highest first:

1. **The drawing or specification itself.** A drawing is seen through `crop.sh`: used to check, never as the first stop. A specification section is read in its `specs/` file, never extracted again from the PDF to check it: text that looks incomplete (a part missing, a "B." with no "A.") is reported as incomplete.
2. **What a person confirmed in AgentCM:** lines marked `accepted`, rows marked `schedule`, accepted zones' tables, confirmed sheet names and vocabularies.
3. **What AgentCM read from the text alone:** lines marked `text` or `pending`, estimated view areas, sheets marked `partial`. Leads to check, not facts.
4. **The skill's own extraction**, only for what AgentCM does not hold (the meaning of a schedule's rows, a symbol count), or for a sheet AgentCM can't give you (below). Say beside each such value that it is your own reading of the PDF, not AgentCM's.

## When a file is missing, or a search finds nothing

- A file the contract promises is missing (`sheets/A-501.tsv`, say): AgentCM has not processed it. AgentCM can't give you that sheet: follow the next section.
- `.construction/pending.tsv`, when it exists, lists what AgentCM is behind on. Read its columns by their header names: `sheet`, `since`, `state`, `file`, `reason`.
  - `queued`: the sheet's files will show its edits within seconds.
  - `failed`: a refresh did not complete; `reason` says why.
  - `edited`: the file was changed outside AgentCM, which no longer refreshes it, so its content may be stale or wrong.

  Check it before trusting a sheet's files. No file means every file is current.
- A search of `tags.tsv`, `xrefs.tsv` or a `.groups.tsv` that finds nothing proves nothing: they hold only what was accepted or found in the text. Say "not found in AgentCM's index", never "does not exist".

## When AgentCM can't give you a sheet

AgentCM can't give you a sheet (or a specification section) when:
- a file the contract promises for it is missing (`sheets/A-501.tsv`, `specs/08-71-00.txt`);
- `pending.tsv` marks it `failed`, or marks a file you need `edited`;
- INDEX.md shows no text for it (Text `pending` or `failed`);
- `crop.sh` exits with an error on it, other than a box too large (exit 2), which a smaller box fixes.

A `queued` sheet is not one of these: its files catch up within seconds, so read them again before anything else.

1. **Tell the PE first:** which sheet, what AgentCM is missing for it, and that you are reading that sheet from its PDF instead. This is a notice, not a question: go on without waiting for an answer.
2. **Then read that sheet only, from the PDF,** by construction-guide's reading order from step 2. The PDF and page are in INDEX.md (1-based): `pdf_text.py --pages <n>` or `extract_text_region.py` on that page to find where to look, `rasterize_page.py` on that page and `crop_region.py` to look, and the Read tool on that one page (`"pages": "<n>"`) only if `rasterize_page.py` fails. For a section, read its pages INDEX.md lists, those pages only.
3. **What you read this way is your own extraction** (Which source wins, 4): say so beside each value. Keep it in your skill's own files under `.construction/skills/<skill>/`, never in AgentCM's: AgentCM fills in the sheet once it processes it.
4. **Every other sheet still comes from AgentCM's files and `crop.sh`.**

A skill whose own steps say what to do with such a sheet follows its own: tag-audit-and-takeoff counts a sheet `pending.tsv` lists from its files and marks every tag on it to confirm.

## Looking at a drawing

```bash
sh .construction/crop.sh <sheet> <x> <y> <w> <h>
powershell -File .construction/crop.ps1 <sheet> <x> <y> <w> <h>
```

`<sheet>` is the sheet's number as INDEX.md names it (its file name in `sheets/`); the box is the one the sheet files give, 0 to 1 from the top left of the sheet (a view's heading gives its area, a `.tsv` line its own box). The script prints the PNG's path: read that PNG. A box too large to read sharply is refused (exit 2): crop a smaller one. Never ask for `rasters/`, `graph/export`, `extractions/` or `exports/`: they are not in the contract.

**What the drawing adds sits beside the text, not inside its box.** A callout bubble, a leader, a keynote, a revision cloud or delta, or a tag drawn as linework has no line of its own in the sheet files, and may say something the text does not (a bubble reading 6 beside a note citing 5). So check what a line of text refers to by cropping its box with room around it, about the box's own size again on each side, and widen toward the symbols it seems to point at. A whole sheet in one crop is too small to read a symbol: crop where the text points, a view or a quadrant at a time.

## Which file answers what

Skills read AgentCM's files, never its database. A skill that only reads works the same with AgentCM closed.

- **Orientation** (how many sheets, sections, schedules, rooms): INDEX.md's headings, found by name, never by position: Drawing sheets (N), Specification sections (N), Schedules and legends (N), and the line "Rooms known".
- **A sheet's contents:** `sheets/<sheet>.tsv` (every line of text with its box, view and zone; `how` says accepted or pending), `sheets/<sheet>.txt` (the paragraphs under `## view` headings), `sheets/<sheet>.groups.tsv` (the accepted callouts and tags).
- **Rooms, doors and other identifiers:** `tags.tsv`, by `id` and `kind` (the lines starting with `101` and a tab are room 101 wherever it occurs). INDEX.md says when its room list is incomplete; then search the sheet files.
- **References** between sheets, details and specification sections: `xrefs.tsv` (what refers to A-101: the lines with a tab, `A-101` and a tab).
- **Schedules, legends and keyed notes:** INDEX.md's Schedules and legends table, then the table's own `schedules/<sheet>-<n>.tsv`. Its comment line gives the table's box on the sheet and, for a schedule ingested into AgentCM, `schedule_id=<id>` (`schedule_id=none` for a table read from the text alone).
- **Specification text:** `specs/<section>.txt` (above).

From `.construction/database.yaml` read only `project_id` and `api_url`; nothing else in it is a skill's to use. AgentCM's API is read in one place only, the one read the contract promises: schedule-extractor's `GET {api_url}/projects/{project_id}/schedules/{schedule_id}/rows`, through `xlsx_to_changeset.py`, for the Excel round trip. Everything else, a takeoff's existing tags included, comes from the files.

## Writing back

- Never write under `.construction/` outside `.construction/skills/`. AgentCM regenerates its files and leaves alone any file changed since it wrote it, so an edited file goes stale and fixes nothing.
- AgentCM's data changes only through its write endpoints, `{api_url}/projects/{project_id}/...`: `schedules/ingest`, `schedules/reconcile`, `tag-detections/ingest`. Tell the PE what you sent; AgentCM refreshes the files it affects.
- A write names a sheet by its id: the `id` of the entry in `.construction/index/sheet_index.yaml` whose `sheet_number` matches. Never guess it from the number. If that file is missing or its entries have no `id` (an older sheet-splitter wrote a `pages:` list with `filename` and `page_index`), say so and stop.
- A reconcile names its schedule by the `schedule_id` in the schedule file's comment line (or INDEX.md); a table with `schedule_id=none` was never ingested, so there is nothing to reconcile.
- **Sending a write, and AgentCM closed.** Put the payload in `.construction/skills/<skill>/outbox/<endpoint>-<sheet>-<YYYYMMDD-HHMMSS>.json` (with the Write tool, or the script your skill names for it). Then send it and file it in one command, with `api_url`'s value and the file's full name written out, so the PE sees where it goes:
  ```bash
  curl -sS --fail-with-body -X POST "<api_url>/projects/<project_id>/<endpoint>" -H "Content-Type: application/json" -d @"<file>" -w "\nHTTP %{http_code}\n" && mkdir -p ".construction/skills/<skill>/sent" && mv "<file>" ".construction/skills/<skill>/sent/"
  ```
  It prints AgentCM's answer, then its status on the last line, and moves the file only when AgentCM took it. The attempt is the check that AgentCM answers:
  - HTTP 200 (any 2xx): AgentCM took it, and the file is now in `sent/`. Tell the PE what was sent. A tag ingest's answer says what became of each detection (`results[]`, one `outcome` each): read and report every one, as tag-audit-and-takeoff does; a 200 alone is not success.
  - curl cannot connect (exit 7, "Failed to connect"): AgentCM is not running and nothing was sent. The file stays in `outbox/`. Finish the rest of the task from the files, and tell the PE to start AgentCM and rerun the write step, which sends what waits in `outbox/`.
  - Any other status (exit 22): AgentCM refused it. Show the PE its answer; the file stays in `outbox/`.
  - curl older than 7.76 doesn't know `--fail-with-body`: send without it and the `&& …` part, and move the file yourself only after a 2xx.
- A skill's own working data goes in `.construction/skills/<skill>/`, never in `/tmp` or the system temp folder. To reuse a value in a later command (the payload's time stamp, its file name), write the value itself into that command, never into a file outside the project.

### Tag types

A `tag_type` sent to AgentCM is one of the contract's canonical names, and nothing else: `room_tag`, `door_tag`, `element_tag`, `simple_callout`, `multi_detail_callout`, `grid_label`, `view_label`, `note_block`, `schedule_block`, `schedule_zone`, `annotation`, `viewport_highlight`. Fixtures, devices and equipment are all `element_tag`; a skill's own grouping of them (plumbing fixtures, light fixtures) is its report's wording, never a type. Never invent a name: AgentCM registers an unknown one as a new kind and answers `new_type: true`, which means the skill has a bug. `.groups.tsv`'s `type` uses the same names; `tags.tsv`'s `kind` is another vocabulary (`room`, `door`, `grid`, ...), never a `tag_type`.

## When AgentCM is wrong

Never edit `.construction/` to fix it. Use the document's value in the task at hand and say so, with the crop as evidence: "AgentCM's index has room N141 as EXISTING DT WOMEN'S RESTROOM; the drawing shows EXISTING WOMEN'S RESTROOM (crop); I used the drawing's." Then send the correction back for the PE to confirm, never into accepted data:

- **A missed tag or callout:** `POST {api_url}/projects/{project_id}/tag-detections/ingest`, as tag-audit-and-takeoff sends it. It waits as a pending card in AgentCM's review.
- **Anything else on a sheet** (a wrong text, a room name, a wrong zone): one line in `.construction/skills/corrections.tsv`, appended only with the plugin's `scripts/corrections_append.py`, run through the plugin's Python as your skill's script list gives it. Never write the file any other way. Its arguments: `--sheet` (the sheet's number as INDEX.md names it), `--x --y --w --h` (the box from the sheet files, the numbers `crop.sh` took), `--kind` (text, room, tag, callout, zone, view, sheet or other), `--crop` (the PNG `crop.sh` printed), `--agentcm` (AgentCM's value) and `--drawing` (the drawing's value). It refuses a value it cannot check, says why, and writes nothing.
