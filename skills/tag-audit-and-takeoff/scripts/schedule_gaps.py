#!/usr/bin/env python3
"""The plan-against-schedule report, from AgentCM's files (AgentCM mode).

Two lists, matched on kind and code together, never on code alone (most door numbers are also room numbers):

1. Scheduled, with no tag found: each kind and code a schedule lists (a `schedule` line of tags.tsv), in the
   first state that holds: accepted (counted, not listed); accepted, kind not set (an accepted line of kind
   `-`); pending, not accepted (a pending line of the kind's tag type in a sheet's .tsv, as Step 1.5 reads
   them); found as text only (a `text` line of the kind, with the other kinds that schedule the same code);
   not found in AgentCM's index. Grouped by kind and by schedule, as INDEX.md names it, with its sheet.
2. Tags in no list: each accepted line whose kind and code no schedule lists (the takeoff's
   "not in any schedule" group); a line of kind `-` is in it only when no schedule of any kind lists its code.

Each kind gets its totals first. A kind with no `schedule` line gets its count of tags and the line "no
schedule codes of this kind in AgentCM's tags.tsv". A kind with scheduled codes and no accepted tag of its own
gets one line counting its not-found codes ("no accepted tags of this kind yet: ..."), and lists only its other
states. A pending text matches when any one word of it equals the code; a pending element tag carries no kind,
so it matches a code of any element kind. Last, the schedule tables INDEX.md names whose sheet has no `schedule` line: read as tables
but with no codes in tags.tsv, so not compared (no key column is read and no kind is guessed from a title).
Doors and rooms come first. A tag on any sheet counts; no thresholds, no fuzzy matching. The ingested row type
`fixture` is `plumbing_fixture`; no other kind is renamed. Finding nothing proves nothing.

Reads .construction/tags.tsv, INDEX.md, schedules/ and sheets/*.tsv; writes
.construction/skills/tag-audit-and-takeoff/schedule_gaps.md and prints each kind's totals.

Usage: construction-python schedule_gaps.py [--project <project root>] [--output <report path>]
"""
import argparse
import re
import sys
from pathlib import Path

ACCEPTED, NOT_SET, PENDING, TEXT, NOT_FOUND = ("accepted", "accepted, kind not set", "pending, not accepted",
                                               "found as text only", "not found in AgentCM's index")
STATES = (ACCEPTED, NOT_SET, PENDING, TEXT, NOT_FOUND)
RENAME = {"fixture": "plumbing_fixture"}  # the only name that differs across sources
TAG_TYPE = {"room": "room_tag", "door": "door_tag"}  # every other kind is an element tag
NO_SCHEDULE = "no schedule codes of this kind in AgentCM's tags.tsv"
UNCONFIRMED = "Schedule tables with no codes in AgentCM's tags.tsv"
UNCONFIRMED_NOTE = ("AgentCM read these as tables, but its tags.tsv holds no codes from them, so none is compared above. "
                    "Confirming a table in AgentCM's Confirm schedule identifiers brings its codes into this report. "
                    "This goes by sheet: where a sheet has codes from one table and none from another, the other is "
                    "not listed here.")
NO_ACCEPTED = ("no accepted tags of this kind yet: {n} scheduled codes not found in AgentCM's index; review this "
               "kind's tags in AgentCM first")
PENDING_NOTE = ("A pending text matches when any one word of it equals the code, and a pending element tag carries "
                "no kind, so it matches a code of any element kind.")
RULE = ("Finding nothing proves nothing: \"not found in AgentCM's index\" says what AgentCM's files hold, not that "
        "the tag does not exist. Check each code of list 1 on the drawings before calling it a gap.")
SCHEDULED_NOTE = ("A scheduled code comes from a list a person confirmed in AgentCM, or from a schedule-extractor run "
                  "that nobody reviewed there. AgentCM's files don't say which, so check the code against the drawing "
                  "before relying on it.")


def read_tsv(path):
    try:
        rows = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    if not rows:
        return []
    head = rows[0].split("\t")
    return [dict(zip(head, r.split("\t"))) for r in rows[1:] if r.strip()]


def code_of(value):
    return (value or "").strip().upper()


def kind_of(value):
    k = (value or "").strip()
    return RENAME.get(k, k)


def schedule_table(construction):
    """INDEX.md's Schedules and legends table: [(file, sheet, title)]."""
    try:
        index = (construction / "INDEX.md").read_text(encoding="utf-8")
    except OSError:
        return []
    part = re.split(r"^## Schedules and legends.*$", index, maxsplit=1, flags=re.M)
    if len(part) < 2:
        return []
    rows = [r for r in part[1].split("\n## ", 1)[0].splitlines() if r.startswith("|") and not set(r) <= set("|- :")]
    out = []
    for r in rows[1:]:
        cells = [c.strip() for c in r.strip().strip("|").split("|")]
        if len(cells) >= 4:
            out.append((cells[0], cells[1], cells[3]))
    return out


def schedule_names(construction):
    """name(sheet, code): the schedule on `sheet` whose rows hold `code` as a cell, as INDEX.md names it."""
    table = schedule_table(construction)
    cells = {}
    for file, _, _ in table:
        try:
            text = (construction / file).read_text(encoding="utf-8")
        except OSError:
            text = ""
        cells[file] = {code_of(c) for l in text.splitlines()[1:] for c in l.split("\t")}

    def name(sheet, code):
        on_sheet = [(f, t) for f, s, t in table if s == sheet]
        holding = [(f, t) for f, t in on_sheet if code in cells.get(f, ())] or (on_sheet if len(on_sheet) == 1 else [])
        if not holding:
            return f"schedule on {sheet}"
        return "; ".join(f"{t} ({sheet})" for _, t in holding)
    return name


def pending_tags(construction):
    """{(tag type, code)} from the sheets' .tsv lines with pending in how: a line's text, or a word of it."""
    out = set()
    for f in sorted((construction / "sheets").glob("*.tsv")):
        if f.name.endswith(".groups.tsv"):
            continue
        for row in read_tsv(f):
            if (row.get("how") or "").strip() != "pending":
                continue
            text = code_of(row.get("text"))
            for code in {text, *text.split()}:
                if code:
                    out.add(((row.get("tag") or "").strip(), code))
    return out


def order(kinds):
    first = [k for k in ("door", "room") if k in kinds]
    rest = sorted(k for k in kinds if k not in first and k != "-")
    return first + rest + (["-"] if "-" in kinds else [])


def analyse(construction):
    construction = Path(construction)
    tags = [dict(t, code=code_of(t.get("id")), kind=kind_of(t.get("kind")), how=(t.get("how") or "").strip())
            for t in read_tsv(construction / "tags.tsv")]
    tags = [t for t in tags if t["code"]]
    have = {(t["how"], t["kind"], t["code"]) for t in tags}
    scheduled_kinds = {}  # code -> kinds whose schedule lists it
    for t in tags:
        if t["how"] == "schedule":
            scheduled_kinds.setdefault(t["code"], set()).add(t["kind"])
    pending = pending_tags(construction)
    name = schedule_names(construction)

    kinds = {}
    for k in order({t["kind"] for t in tags}):
        kinds[k] = {"scheduled": [], "unlisted": [], "accepted_tags": 0, "has_schedule": False}
    seen = set()
    for t in tags:
        k, code = t["kind"], t["code"]
        if t["how"] == "schedule":
            kinds[k]["has_schedule"] = True
            schedule = name(t.get("sheet", "").strip(), code)
            if (k, code, schedule) in seen:
                continue
            seen.add((k, code, schedule))
            if ("accepted", k, code) in have:
                state = ACCEPTED
            elif ("accepted", "-", code) in have:
                state = NOT_SET
            elif (TAG_TYPE.get(k, "element_tag"), code) in pending:
                state = PENDING
            elif ("text", k, code) in have:
                state = TEXT
            else:
                state = NOT_FOUND
            entry = {"code": code, "schedule": schedule, "state": state}
            if state == TEXT:
                entry["also_scheduled_as"] = sorted(scheduled_kinds[code] - {k})
            kinds[k]["scheduled"].append(entry)
        elif t["how"] == "accepted":
            kinds[k]["accepted_tags"] += 1
            # kind `-`: a code any schedule lists is in list 1 as "accepted, kind not set", not in no list
            if not (code in scheduled_kinds if k == "-" else k in scheduled_kinds.get(code, set())):
                kinds[k]["unlisted"].append({"code": code, "sheet": t.get("sheet", "").strip()})
    for k, v in kinds.items():
        v["counts"] = {s: sum(1 for e in v["scheduled"] if e["state"] == s) for s in STATES}
        v["collapsed"] = v["has_schedule"] and not v["accepted_tags"]  # by accepted tags, no threshold
    confirmed_sheets = {t.get("sheet", "").strip() for t in tags if t["how"] == "schedule"}
    unconfirmed = [{"title": title, "sheet": sheet} for _, sheet, title in schedule_table(construction)
                   if sheet not in confirmed_sheets]
    return {"kinds": kinds, "unconfirmed_tables": unconfirmed}


def unconfirmed_lines(data):
    tables = data["unconfirmed_tables"]
    return ([f"## {UNCONFIRMED}", "", UNCONFIRMED_NOTE, ""]
            + ([f"- {t['title']} ({t['sheet']})" for t in tables] or ["None."]) + [""])


def totals(k, v):
    c = v["counts"]
    tags = f"{v['accepted_tags']} accepted tag{'' if v['accepted_tags'] == 1 else 's'}, {len(v['unlisted'])} in no list"
    if not v["has_schedule"]:
        return f"Totals: 0 scheduled. {tags}. Nothing to compare: {NO_SCHEDULE}."
    return f"Totals: {len(v['scheduled'])} scheduled (" + "; ".join(f"{c[s]} {s}" for s in STATES) + f"). {tags}."


def collapsed_line(v):
    """A kind with scheduled codes and no accepted tag of its own: its not-found codes as one count."""
    return NO_ACCEPTED.format(n=v["counts"][NOT_FOUND]) if v["collapsed"] else ""


def render(data):
    out = ["# Plan against schedule: scheduled items with no tag found, and tags in no list", "",
           "From AgentCM's files (tags.tsv, INDEX.md, schedules/, the sheets' pending tags). Matched on kind and "
           "code together, never on code alone. " + PENDING_NOTE + " A tag on any sheet counts.", "", RULE, "",
           SCHEDULED_NOTE, ""]
    kinds = data["kinds"]
    if not kinds:
        out += ["No identifiers in tags.tsv: nothing to compare.", ""]
        return "\n".join(out + unconfirmed_lines(data))
    for k, v in kinds.items():
        out += [f"## {k}" if k != "-" else "## - (kind not set)", "", totals(k, v), ""]
        if not v["has_schedule"]:
            continue
        listed = [e for e in v["scheduled"] if e["state"] != ACCEPTED]
        if v["collapsed"]:
            out += [collapsed_line(v), ""]
            listed = [e for e in listed if e["state"] != NOT_FOUND]
            if not listed:
                continue
        out += ["### 1. Scheduled, with no tag found", ""]
        if not listed:
            out += ["None: every scheduled code has an accepted tag of this kind.", ""]
        for schedule in dict.fromkeys(e["schedule"] for e in listed):
            out += [f"#### {schedule}", ""]
            for e in listed:
                if e["schedule"] != schedule:
                    continue
                note = ""
                if e.get("also_scheduled_as"):
                    note = (f" (also scheduled as {', '.join(e['also_scheduled_as'])}: the text line exists for "
                            "each kind and may be the other one)")
                out.append(f"- {e['code']}: {e['state']}{note}")
            out.append("")
        if v["collapsed"]:
            continue  # no accepted tag of this kind, so none in no list
        out += ["### 2. Tags in no list", ""]
        out += [f"- {t['code']} ({t['sheet']})" for t in v["unlisted"]] or ["None."]
        out.append("")
    return "\n".join(out + unconfirmed_lines(data))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--project", default=".", help="the project root, holding .construction/")
    ap.add_argument("--output", help="the report (default .construction/skills/tag-audit-and-takeoff/schedule_gaps.md)")
    args = ap.parse_args(argv)
    construction = Path(args.project) / ".construction"
    if not (construction / "tags.tsv").is_file():
        print(f"No tags.tsv in {construction}: not found in AgentCM's index, which proves nothing. No report written.")
        return 2
    data = analyse(construction)
    out = Path(args.output) if args.output else construction / "skills" / "tag-audit-and-takeoff" / "schedule_gaps.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(data), encoding="utf-8", newline="\n")
    for k, v in data["kinds"].items():
        print(f"{k}: {totals(k, v)}" + (f" {collapsed_line(v)}." if v["collapsed"] else ""))
    if not data["kinds"]:
        print("No identifiers in tags.tsv: nothing to compare.")
    tables = data["unconfirmed_tables"]
    print(f"{UNCONFIRMED}: " + ("; ".join(f"{t['title']} ({t['sheet']})" for t in tables) or "none"))
    print(f"Report: {out.as_posix()}")
    print(RULE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
