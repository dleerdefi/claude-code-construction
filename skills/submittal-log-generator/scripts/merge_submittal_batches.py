#!/usr/bin/env python3
"""Merge a run's section files into its submittal items file.

Usage:
    merge_submittal_batches.py --dir .construction/skills/submittal-log-generator/runs/<run_id>

A run folder holds sections/<section>.json, one per spec section done (`03-30-00.json` for 03 30 00), each a
bare JSON array of that section's submittal items (`[]` for a section with none), written by Claude or by a
subagent as the section is finished. This script adds them to submittal_items in the run's
submittal_extraction_items.json, in section order.

A section whose items are already in the items file is not merged again: its file is skipped, whatever Step 3
did to those items (sorted, renumbered, deduplicated). So the merge can run again at any time, after a fan-out,
on resume, or after Step 3, and adds only sections not yet in the file. An items file already present keeps
its project_info, qa_sections and items; without one, it is written with an empty project_info and
qa_sections, which Step 3 fills.

Refuses, writing nothing, when there is no section file or when one is not a JSON array of items; each bad file
is named. Works on any platform, unlike jq.
"""
import argparse
import json
import os
import sys
from pathlib import Path

ITEMS = "submittal_extraction_items.json"


def section_of(path):
    """03-30-00.json -> 03 30 00"""
    return path.stem.replace("-", " ")


def merge(d):
    d = Path(d)
    files = sorted((d / "sections").glob("*.json"))
    if not files:
        print(f"ERROR: no sections/*.json files in {d}")
        return 1
    loaded, bad = [], []
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            bad.append(f"{f.name}: not valid JSON ({e})")
            continue
        if not isinstance(data, list) or not all(isinstance(i, dict) for i in data):
            bad.append(f"{f.name}: not a JSON array of items")
            continue
        loaded.append((f, data))
    if bad:
        for line in bad:
            print(f"ERROR: {line}")
        print("Nothing written. Redo each section named (or re-run the agent that wrote it).")
        return 1

    target = d / ITEMS
    doc = {"project_info": {}, "submittal_items": [], "qa_sections": []}
    if target.exists():
        doc = json.loads(target.read_text(encoding="utf-8"))
        doc.setdefault("project_info", {})
        doc.setdefault("submittal_items", [])
        doc.setdefault("qa_sections", [])
    present = {i.get("spec_section") for i in doc["submittal_items"]}
    added, merged, skipped = 0, 0, []
    for f, data in loaded:
        sec = section_of(f)
        if sec in present or any(i.get("spec_section") in present for i in data):
            skipped.append(sec)
            continue
        doc["submittal_items"].extend(data)
        added += len(data)
        merged += 1
    if merged or not target.exists():
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, target)
    print(f"OK: {added} items from {merged} section files added to {target} "
          f"({len(doc['submittal_items'])} items in all)")
    if skipped:
        print(f"Already in the items file, not merged again: {', '.join(skipped)}")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--dir", required=True, help="the run folder, holding sections/")
    return merge(p.parse_args(argv).dir)


if __name__ == "__main__":
    sys.exit(main())
