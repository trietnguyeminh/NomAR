"""Character-level consensus on one horizontal region. No catalogue lookups."""
from collections import defaultdict
from statistics import mean

import cv2
import numpy as np
from PIL import Image, ImageOps

from .ordering import la_han


def eligible(text):
    return 3 <= len(text) <= 8 and all(map(la_han, text))


def quality(scores):
    return 0.8 * mean(scores) + 0.2 * min(scores)


def combine(base, reads):
    """One vote per recognizer. Never align strings of different lengths by index."""
    winners = {}
    for row in reads:
        name, text, probs = row["model"], row["text"], row["scores"]
        if not eligible(text) or len(probs) != len(text) or min(probs) < 0.10:
            continue
        q = quality(probs)
        if q >= 0.45 and (name not in winners or q > quality(winners[name]["scores"])):
            winners[name] = row

    lengths = defaultdict(list)
    for row in winners.values():
        lengths[len(row["text"])].append(row)
    if not lengths:
        return None
    n = max(lengths, key=lambda k: (len(lengths[k]), k == len(base),
                                    sum(quality(r["scores"]) for r in lengths[k])))
    aligned = lengths[n]
    anchor = eligible(base) and len(base) == n
    if not anchor and (len(aligned) < 2 or max(quality(r["scores"]) for r in aligned) < 0.60):
        return None

    result, scores, unsure = [], [], []
    for i in range(n):
        votes = defaultdict(list)
        for row in aligned:
            votes[row["text"][i]].append(row["scores"][i])
        prior = base[i] if anchor else None
        def weight(ch):
            return sum(votes[ch]) + (0.65 if ch == prior else 0.0)
        ch = max(votes, key=weight)
        if anchor and ch != prior and (len(votes[ch]) < 2 or mean(votes[ch]) < 0.55):
            ch = prior
        support = votes.get(ch, [])
        score = round(mean(support), 4) if support else None
        if len(support) < 2 or len(votes) > 1 or (score or 0) < 0.8 or ch != prior:
            unsure.append(i)
        result.append(ch)
        scores.append(score)
    if not anchor and sum(len({r["text"][i] for r in aligned}) == 1 for i in range(n)) < n/2:
        return None
    return "".join(result), scores, unsure


def region(bgr, box, manual):
    """Warp only the selected polygon. For a wide manual selection, keep the user's edges."""
    h, w = bgr.shape[:2]
    if manual and 1.35 <= w / h <= 9:
        return Image.fromarray(bgr[:, :, ::-1]), [[0, 0], [w, 0], [w, h], [0, h]]
    if box is None:
        return None
    pts = np.float32(box["points"])
    width, height = (round(float(np.linalg.norm(pts[0]-pts[j]))) for j in (1, 3))
    if min(width, height) < 6 or not 1 <= width / height <= 10:
        return None
    scale = min(1.0, 1500 / width)
    width, height = round(width*scale), round(height*scale)
    dst = np.float32([[0, 0], [width-1, 0], [width-1, height-1], [0, height-1]])
    cropped = cv2.warpPerspective(bgr, cv2.getPerspectiveTransform(pts, dst),
                                  (width, height), borderMode=cv2.BORDER_REPLICATE)
    return Image.fromarray(cropped[:, :, ::-1]), box["points"]


def compare(models, image, base, rtl):
    reads = []
    def read(name, model, view, picture):
        text, scores = model.predict(picture)
        reads.append({"model": name, "view": view, "text": text[::-1] if rtl else text,
                      "scores": scores[::-1] if rtl else scores})

    for name, model in models.items():
        read(name, model, "color", image)
    if any(r["text"] != base or min(r["scores"], default=0) < .80 for r in reads):
        gray = ImageOps.invert(ImageOps.autocontrast(image.convert("L"), cutoff=4))
        for name, model in models.items():
            read(name, model, "contrast", gray)
    return combine(base, reads), reads


def refine(models, bgr, boxes, text, detail, huong, manual):
    from .ordering import sap_thu_tu

    chosen = detail["status"] in ("selected", "ocr_box")
    area = region(bgr, boxes[0] if chosen else None, manual)
    if area is None:
        detail["ensemble"] = {"reason": "no_region"}
        return boxes, text, detail

    image, points = area
    rtl = huong == "phai_sang_trai"
    decision, reads = compare(models, image, text, rtl)
    info = {"base_text": text, "base_status": detail["status"], "reads": reads}
    if decision is None:
        detail["ensemble"] = dict(info, reason="insufficient_support")
        return boxes, text, detail

    final, scores, review = decision
    if detail["status"] == "selected" and len(text) == len(final):
        original = [len(text)-1-i if rtl else i for i in detail["review"]]
        review = sorted(set(review + original))
    raw = final[::-1] if rtl else final
    updated, ordered = sap_thu_tu([{"text": raw, "points": points, "score": None}], huong)
    return updated, ordered, {
        "status": "voted", "requested": "ensemble", "review": review,
        "ensemble": dict(info, scores=scores, reason="combined"),
    }
