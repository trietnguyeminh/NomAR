"""Prefer a specific Hán–Việt reading only when the local lexicon is unambiguous."""

import ast
import csv
import json
from collections import defaultdict
from unicodedata import normalize

from .phien_am_service import PhienAmService


class Readings(PhienAmService):
    def __init__(self, base, path):
        words = defaultdict(list)
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                key = row["char"]
                for reading in ast.literal_eval(row["hanviet"]):
                    if reading and reading not in words[key]:
                        words[key].append(reading)
        self.words = dict(words)
        self.variants = json.loads(
            (path.parent / "traditional.json").read_text(encoding="utf8")
        )
        self.base = base
        self.s2t = base.s2t
        self.overrides = base.overrides

    def traditional(self, text):
        return "".join(
            c if c in self.words else normalize("NFC", self.variants.get(c, c))
            for c in text
        )

    def choices(self, ch):
        if ch in self.overrides:
            return [self.overrides[ch]]
        key = ch if ch in self.words else self.traditional(ch)
        if key not in self.words and self.s2t:
            key = self.s2t(ch)
        return self.words.get(key, [])

    def tra(self, ch):
        options = self.choices(ch)
        if len(options) == 1:
            return options[0]
        return self.base.tra(ch)
