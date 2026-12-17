"""Conservative character review on a rectified, horizontal Han line."""
from functools import lru_cache

import cv2
import numpy as np

from .ensemble import eligible
from .ordering import la_han


@lru_cache(maxsize=1)
def _traditional():
    from opencc import OpenCC
    return OpenCC("s2t").convert


def boundaries(image, count):
    """Find low-edge gutters near an evenly spaced layout, in visual order."""
    w, h = image.size
    step = w / count
    if h < 12 or step < 10 or not .42 <= step / h <= 2.1:
        return []
    gray = cv2.cvtColor(np.asarray(image.convert("RGB")), cv2.COLOR_RGB2GRAY)
    core = gray[h // 10:h - h // 10]
    edges = np.abs(cv2.Sobel(core, cv2.CV_32F, 1, 0))
    edges += np.abs(cv2.Sobel(core, cv2.CV_32F, 0, 1))
    energy = cv2.GaussianBlur(edges.mean(axis=0)[None, :], (0, 1), max(1, step * .04))[0]
    if float(energy.max()) < 1:
        return []
    energy /= energy.max()
    cuts = [0]
    for i in range(1, count):
        center = step * i
        x = np.arange(round(center - step * .22), round(center + step * .22) + 1)
        cost = energy[x] + 5 * ((x - center) / step) ** 2
        cuts.append(int(x[cost.argmin()]))
    return cuts + [w]


def decide(original, prior, isolated):
    """Require cross-model support, including at least one isolated reading."""
    candidates = []
    for ch, score in isolated.values():
        if ch == original or score < .60:
            continue
        support = {m: max([p for c, p in (prior.get(m, ("", 0)), isolated[m]) if c == ch],
                          default=0) for m in isolated}
        if min(support.values()) < .5:
            continue
        strength = sum(support.values()) / 2
        current = max((p for c, p in [*prior.values(), *isolated.values()] if c == original),
                      default=0)
        # Do not convert the whole line. Accept an observed traditional form
        # only when both isolated reads agree and the variant is confirmed.
        variant = (all(c == ch and p >= .60 for c, p in isolated.values())
                   and _traditional()(original) == ch)
        # A shared cut can contain the neighbouring character. It cannot
        # overrule two matching line reads on its own. Also avoid swapping
        # two plausible symbols when the crops still support the original.
        if not variant and (sum(c == original for c, _ in prior.values()) >= 2
                            or any(c == original for c, _ in isolated.values())):
            continue
        # Both line predictions are weak and contradictory. Let a matching
        # pair of independent recognizers on the same crop break this tie.
        weak_line = (len({c for c, _ in prior.values()}) == 2
                     and all(p < .5 for _, p in prior.values())
                     and all(c == ch and p >= .5 for c, p in isolated.values()))
        if (weak_line and strength > current + .10) or (
                strength >= .72 and (variant or strength > current + .10)):
            candidates.append((strength, ch))
    return max(candidates, default=None)


def fuse(image, text, reads, rtl, medium, get_server):
    if not eligible(text):
        return []
    cuts = boundaries(image, len(text))
    if not cuts:
        return []
    # Never pair positions across unequal line lengths.
    aligned = [r for r in reads if len(r["text"]) == len(r["scores"]) == len(text)]
    primary = next((r for r in aligned if r["text"] == text), None)
    if primary is None:
        return []
    chars, scores = list(text), primary["scores"].copy()
    segments = []
    for i, ch in enumerate(text):
        j = len(text) - i - 1 if rtl else i
        left, right = cuts[j:j+2]
        item = dict(index=i, span=[left, right], before=ch, after=ch, isolated={})
        segments.append(item)
        prior = {r["model"]: (r["text"][i], r["scores"][i]) for r in aligned}
        if scores[i] >= .88 and all(c == ch for c, _ in prior.values()):
            continue
        crop = image.crop((left, 0, right, image.height))
        votes = {}
        for name, model in (("medium", medium), ("server", get_server())):
            value, prob = model.predict(crop)
            valid = len(value) == len(prob) == 1 and la_han(value)
            votes[name] = (value, prob[0]) if valid else ("", 0)
            item["isolated"][name] = dict(text=value, scores=prob)
        winner = decide(ch, prior, votes)
        if winner:
            score, value = winner
            chars[i], scores[i], item["after"] = value, round(score, 4), value
    result = "".join(chars)
    if result != text:
        reads.append(dict(model="fusion", text=result, scores=scores, view="glyphs"))
    return segments
