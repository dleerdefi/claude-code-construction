#!/usr/bin/env python3
"""Merge the subagents' batch files into the submittal items file.

Usage:
    merge_submittal_batches.py --dir .construction/skills/submittal-log-generator

Reads every submittal_batch_*.json in --dir (each a bare JSON array of submittal items), in file-name order,
and adds their items to submittal_items in submittal_extraction_items.json there. An items file already present
(sequential work, or an earlier merge before a resume) keeps its project_info, qa_sections and items; an item
already in it is not added again. Without one, the file is written with an empty project_info and qa_sections,
which Step 3 fills.

Refuses, writing nothing, when there is no batch file or when a batch is not a JSON array; each bad file is
named. Works on any platform, unlike jq.
"""
import argparse
import json
import os
import sys
from pathlib import Path

ITEMS = "submittal_extraction_items.json"


def merge(d):
    d = Path(d)
    batches = sorted(d.glob("submittal_batch_*.json"))
    if not batches:
        print(f"ERROR: no submittal_batch_*.json files in {d}")
        return 1
    loaded, bad = [], []
    for b in batches:
        try:
            data = json.loads(b.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            bad.append(f"{b.name}: not valid JSON ({e})")
            continue
        if not isinstance(data, list) or not all(isinstance(i, dict) for i in data):
            bad.append(f"{b.name}: not a JSON array of items")
            continue
        loaded.append((b.name, data))
    if bad:
        for line in bad:
            print(f"ERROR: {line}")
        print("Nothing written. Re-run the agent for each file named.")
        return 1

    target = d / ITEMS
    doc = {"project_info": {}, "submittal_items": [], "qa_sections": []}
    if target.exists():
        doc = json.loads(target.read_text(encoding="utf-8"))
        doc.setdefault("project_info", {})
        doc.setdefault("submittal_items", [])
        doc.setdefault("qa_sections", [])
    seen = {json.dumps(i, sort_keys=True) for i in doc["submittal_items"]}
    before = len(doc["submittal_items"])
    for name, data in loaded:
        for i in data:
            key = json.dumps(i, sort_keys=True)
            if key not in seen:
                seen.add(key)
                doc["submittal_items"].append(i)
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, target)
    added = len(doc["submittal_items"]) - before
    print(f"OK: {added} items from {len(loaded)} batch files added to {target} "
          f"({len(doc['submittal_items'])} items in all)")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--dir", required=True, help="the skill's working folder, holding the batch files")
    return merge(p.parse_args(argv).dir)


if __name__ == "__main__":
    sys.exit(main())
