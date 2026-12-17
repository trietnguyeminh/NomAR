"""Conservative Vietnamese glosses for complete horizontal inscriptions."""
from pathlib import Path


def load_entries(path):
    entries = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        forms, kind, vi = line.split("|")
        keys = forms.split()
        if not keys or not vi.strip() or kind not in {"name", "hall", "phrase"}:
            raise ValueError(f"Invalid glossary entry: {line}")
        for key in keys:
            if key in entries:
                raise ValueError(f"Duplicate inscription: {key}")
            entries[key] = (keys[0], kind, vi)
    return entries


ENTRIES = load_entries(Path(__file__).with_name("meanings.txt"))


def lookup(text):
    # Keep internal whitespace and punctuation. Never skip an unknown glyph.
    match = ENTRIES.get(text.strip())
    if not match:
        return None
    headword, kind, vi = match
    return {"headword": headword, "kind": kind, "vi": vi, "method": "dictionary"}
