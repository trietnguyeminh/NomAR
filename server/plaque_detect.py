"""Find one row of 3–8 prominent glyphs on a horizontal plaque. Input BGR."""

from dataclasses import dataclass
from itertools import combinations, pairwise
from math import radians, tan

import cv2
import numpy as np


@dataclass(frozen=True)
class Glyph:
    x: int
    y: int
    w: int
    h: int
    fill: float

    @property
    def cx(self):
        return self.x + self.w / 2

    @property
    def cy(self):
        return self.y + self.h / 2


@dataclass
class Line:
    rect: tuple
    glyphs: list
    channel: str
    threshold: int
    score: float


def _groups(components):
    chars = sorted(sorted(components, key=lambda g: -g.h)[:60], key=lambda g: g.x)
    for i, j in combinations(range(len(chars)), 2):
        a, b = chars[i], chars[j]
        h = (a.h + b.h) / 2
        if not 0.62 * h <= b.cx - a.cx <= 2.05 * h or b.x < a.x + a.w - 0.15 * h:
            continue
        if abs(a.h - b.h) > 0.5 * h or abs(a.cy - b.cy) > 0.47 * h:
            continue
        row = [a, b]
        for c in chars[j + 1 :]:
            prev = row[-1]
            gap = (prev.cx - a.cx) / (len(row) - 1)
            if c.cx - prev.cx > gap * 1.52:
                break
            if c.cx - prev.cx < gap * 0.58 or c.x < prev.x + prev.w - 0.15 * h:
                continue
            if abs(c.h - prev.h) > 0.235 * (c.h + prev.h) or abs(c.h - h) > 0.55 * h:
                continue
            if abs(c.cy - prev.cy) > 0.49 * h or abs(c.cy - a.cy) > 0.46 * h + 0.27 * (
                c.cx - a.cx
            ):
                continue
            row.append(c)
            yield row.copy()
            if len(row) == 8:
                break


def _repeated(row, mask):
    first = None
    for c in row:
        sig = (
            cv2.resize(
                mask[c.y : c.y + c.h, c.x : c.x + c.w],
                (12, 12),
                interpolation=cv2.INTER_AREA,
            )
            > 127
        )
        if (
            np.count_nonzero(np.diff(sig, axis=0))
            + np.count_nonzero(np.diff(sig, axis=1))
        ) > 98:
            return False
        if first is None:
            first = sig
        elif np.count_nonzero(sig != first) > 15:
            return False
    return True


def _rank(row, shape):
    H, W = shape
    n = len(row)
    h = sum(c.h for c in row) / n
    w = sum(c.w for c in row) / n
    cx = sum(c.cx for c in row) / n
    cy = sum(c.cy for c in row) / n
    slope = sum((c.cx - cx) * (c.cy - cy) for c in row) / sum(
        (c.cx - cx) ** 2 for c in row
    )
    span = row[-1].x + row[-1].w - row[0].x
    gap = (row[-1].cx - row[0].cx) / (n - 1)
    if (
        abs(slope) > tan(radians(15))
        or span < W * 0.135
        or not 0.68 * h <= gap <= 1.95 * h
    ):
        return 0.0
    dh = sum(abs(c.h - h) for c in row) / (n * h)
    dy = sum(abs(c.cy - cy - slope * (c.cx - cx)) for c in row) / (n * h)
    ds = sum(abs(b.cx - a.cx - gap) for a, b in pairwise(row)) / ((n - 1) * gap)
    if dh > 0.21 or dy > 0.26 or ds > 0.23:
        return 0.0
    dw = sum(abs(c.w - w) / h + abs(c.fill - 0.43) for c in row) / n
    penalty = 2.8 * dh + 2 * dy + 2.4 * ds + dw
    return (
        1.12 * min(n, 5)
        + 2.6 * (span * h / (W * H)) ** 0.5
        - 2.6 * penalty
        + 0.22 * min(1, h / 60)
    )


def channels(bgr):
    return {
        "dark": cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY),
        "light": bgr[:, :, 1],
        "neutral": np.ptp(bgr, axis=2),
    }


def locate(bgr):
    oh, ow = bgr.shape[:2]
    if ow < 54 or oh < 24:
        return None
    scale = min(1.0, 720 / max(ow, oh))
    W, H = max(1, round(ow * scale)), max(1, round(oh * scale))
    if W < 54 or H < 24:
        return None
    small = cv2.resize(bgr, (W, H), interpolation=cv2.INTER_AREA)
    minimum = max(12, min(W, H) * 0.072, W * 0.036)
    cross = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
    best = None
    for key, plane in channels(small).items():
        cuts = (
            (48, 86, 125)
            if key == "neutral"
            else (45, 55, 65, 75, 86, 100, 115, 145, 175, 205, 232)
        )
        for cutoff in cuts:
            mask = cv2.compare(
                plane, cutoff, cv2.CMP_GT if key == "light" else cv2.CMP_LT
            )
            clean = cv2.medianBlur(mask, 3)
            merged = cv2.dilate(clean, cross)
            _, labels, boxes, _ = cv2.connectedComponentsWithStats(
                merged, connectivity=4
            )
            chars = []
            for i, (x, y, w, h, area) in enumerate(boxes[1:].tolist(), 1):
                if h < minimum or h > 0.94 * H or not 0.35 <= w / h <= 1.42:
                    continue
                if x == 0 or y == 0 or x + w >= W or y + h >= H or area < 0.145 * h * w:
                    continue
                fill = np.count_nonzero(
                    (labels[y : y + h, x : x + w] == i)
                    & (clean[y : y + h, x : x + w] > 0)
                ) / (w * h)
                if 0.145 <= fill <= 0.80:
                    chars.append(Glyph(x, y, w, h, fill))
            for row in _groups(chars):
                score = _rank(row, (H, W))
                if score <= (best.score if best else 1.95) or _repeated(row, clean):
                    continue
                m = round(0.14 * sum(c.h for c in row) / len(row))
                x0 = max(0, round((row[0].x - m) * ow / W))
                x1 = min(ow, round((row[-1].x + row[-1].w + m) * ow / W))
                y0 = max(0, round((min(c.y for c in row) - m) * oh / H))
                y1 = min(oh, round((max(c.y + c.h for c in row) + m) * oh / H))
                glyphs = [
                    (
                        round(c.x * ow / W),
                        round(c.y * oh / H),
                        round((c.x + c.w) * ow / W),
                        round((c.y + c.h) * oh / H),
                    )
                    for c in row
                ]
                best = Line((x0, y0, x1, y1), glyphs, key, cutoff, score)
    if best is None:
        return None
    # Small horizontal fragments are common on tall pages of vertical text.
    if oh > ow and best.rect[3] - best.rect[1] < 0.20 * oh:
        return None
    if _possible_truncation(small, best, W / ow, H / oh):
        return None
    return best


def _possible_truncation(small, line, sx, sy):
    """Abstain if a short group appears to cut off another glyph at either end."""
    if len(line.glyphs) != 3:
        return False
    a = np.asarray(line.glyphs, dtype=float) * [sx, sy, sx, sy]
    centres = (a[:, :2] + a[:, 2:]) / 2
    step = (centres[-1] - centres[0]) / (len(centres) - 1)
    rx = round(0.39 * step[0])
    ry = round(0.46 * np.mean(a[:, 3] - a[:, 1]))
    plane = channels(small)[line.channel]
    mask = plane > line.threshold if line.channel == "light" else plane < line.threshold
    for cx, cy in (centres[0] - step, centres[-1] + step):
        x, y = round(cx), round(cy)
        if x - rx < 0 or y - ry < 0 or x + rx > mask.shape[1] or y + ry > mask.shape[0]:
            continue
        cell = mask[y - ry : y + ry, x - rx : x + rx]
        if (
            0.12 < cell.mean() < 0.56
            and np.mean(np.diff(cell, axis=0)) > 0.025
            and np.mean(np.diff(cell, axis=1)) > 0.025
        ):
            return True
    return False
