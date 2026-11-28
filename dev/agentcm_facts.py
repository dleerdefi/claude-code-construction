"""Facts dev/make_agentcm_cases.py writes into the cases' graders, kept apart so they can be tested without a fixture."""


def references_text(rows: list[list[str]]) -> str:
    """The references an answer must name, from xrefs.tsv rows (from, x, y, view, kind, to, ..., text). A drawing
    list's entry (kind `list`) is only the sheet's row in an index that lists every sheet, not a reference a reader
    follows, so an answer may name it and need not."""
    def one(x):
        return f'{x[0]} ({x[4]} "{x[-1]}")'
    drawn = [x for x in rows if x[4] != "list"]
    listed = [x for x in rows if x[4] == "list"]
    text = f"({'; '.join(one(x) for x in drawn)}), each with its source in AgentCM's files."
    if listed:
        text += (f" It may also name {'; '.join(one(x) for x in listed)}, a drawing list's entry for the sheet, "
                 "which lists every sheet and is not required.")
    return text
