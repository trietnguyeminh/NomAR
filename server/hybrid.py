"""One horizontal line, in source coordinates. Confidence thresholds are heuristic."""
import numpy as np

from PIL import Image

from .meaning import lookup
from .ensemble import eligible, quality, region
from .ordering import sap_thu_tu


def region_options(proposals, w, h, huong):
    """Selectable horizontal lines, including weak reads. Reuse the ROI validator."""
    boxes, _ = sap_thu_tu(proposals, huong)
    options = []
    for b in boxes:
        if b["doc"]:
            continue
        coords = [round(v) for point in b["points"] for v in point]
        try:
            pts = corners(coords, w, h)
        except ValueError:
            continue
        area = abs(float(np.linalg.det(np.stack([pts[1]-pts[0], pts[3]-pts[0]]))))
        options.append(dict(roi=coords, preview=b["doc_text"], area=area))
    return sorted(options, key=lambda x: -x["area"])[:12]


def review_options(info, readings):
    """Keep proposals separate from the automatic decision and its audit trail."""
    reads = info.get("reads", [])
    for row in reads:
        text = row["text"]
        row["meaning"] = lookup(text)
        row["phien_am"], row["coverage"] = readings(text)
        row["characters"] = []
        for i, ch in enumerate(text):
            score = row["scores"][i] if i < len(row["scores"]) else None
            different = any(len(r["text"]) != len(text) or r["text"][i] != ch for r in reads)
            row["characters"].append(dict(char=ch, reading=readings(ch)[0],
                                          alternatives=readings.choices(ch), score=score,
                                          low=score is None or score < .8, different=different))


def corners(values, w, h):
    pts = np.array(values, dtype=np.float32).reshape(4, 2)
    if (pts < 0).any() or (pts > [w, h]).any():
        raise ValueError
    edges = np.roll(pts, -1, axis=0) - pts
    turns = np.linalg.det(np.stack([edges, np.roll(edges, -1, axis=0)], axis=1))
    lengths = np.linalg.norm(edges, axis=1)
    if (turns < 100).any() or (lengths < [24, 16, 24, 16]).any():
        raise ValueError
    return pts


def rectify(bgr, points):
    import cv2
    a, b, c, d = np.linalg.norm(np.roll(points, -1, axis=0)-points, axis=1)
    w, h = max(a, c), max(b, d)
    scale = min(1, 1600 / max(w, h))
    w, h = max(2, round(w*scale)), max(2, round(h*scale))
    dst = np.float32([[0, 0], [w-1, 0], [w-1, h-1], [0, h-1]])
    matrix = cv2.getPerspectiveTransform(points, dst)
    crop = cv2.warpPerspective(bgr, matrix, (w, h), borderMode=cv2.BORDER_REPLICATE)
    return Image.fromarray(crop[:, :, ::-1])


def predict(medium, get_server, image, rtl):
    reads = []

    def run(name, model):
        text, scores = model.predict(image)
        if rtl:
            text, scores = text[::-1], scores[::-1]
        reads.append(dict(model=name, text=text, scores=scores, view="color"))
        return text, scores

    text, scores = run("medium", medium)
    result = text
    review = {i for i, score in enumerate(scores) if score < .8}
    if not eligible(text) or review:
        other, probs = run("server", get_server())
        if eligible(other) and min(probs) >= .65 and (
            not eligible(text) or quality(probs) > quality(scores) + .12
        ):
            result = other
        review.update(i for i in range(len(result)) if len(text) != len(other) or text[i] != other[i])
    return result, sorted(i for i in review if i < len(result)), reads


def refine(medium, get_server, bgr, boxes, text, detail, huong, quad, manual):
    if quad is not None:
        area = rectify(bgr, quad), quad.tolist()
    else:
        chosen = detail["status"] in ("selected", "ocr_box")
        area = region(bgr, boxes[0] if chosen else None, manual)
    if area is None:
        detail["hybrid"] = {"reason": "no_region"}
        return boxes, text, detail
    image, points = area
    rtl = huong == "phai_sang_trai"
    result, review, reads = predict(medium, get_server, image, rtl)
    info = {"reads": reads, "source": detail["status"], "base_text": text,
            "points": points}
    if not eligible(result) and not manual:
        detail["hybrid"] = dict(info, reason="fallback")
        return boxes, text, detail
    from .glyph_fusion import fuse
    info["segments"] = fuse(image, result, reads, rtl, medium, get_server)
    info["crop_width"] = image.width
    if reads[-1]["model"] == "fusion":
        review = sorted(set(review) | {i for i, (a, b) in enumerate(zip(result, reads[-1]["text"])) if a != b})
        result = reads[-1]["text"]
    raw = result[::-1] if rtl else result
    updated, _ = sap_thu_tu([dict(points=points, text=raw, score=None)], huong)
    updated[0]["doc_text"] = result
    info["reason"] = "fusion" if reads[-1]["model"] == "fusion" else (
        "medium" if result == reads[0]["text"] else "server")
    return updated, result, dict(status="voted", requested="hybrid", review=review, hybrid=info)
