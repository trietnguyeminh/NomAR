"""Offline recognition of a single inscription, independent of the test catalogue."""

import math
from pathlib import Path

import numpy as np
import onnxruntime as ort
import yaml
from PIL import Image, ImageFilter, ImageOps

from .ordering import la_han
from .plaque_detect import channels, locate


class Reader:
    def __init__(self, model_dir):
        folder = Path(model_dir)
        config = yaml.safe_load((folder / "inference.yml").read_text(encoding="utf8"))
        self.chars = [""] + config["PostProcess"]["character_dict"] + [" "]
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 5 if folder.name == "strong" else 3
        opts.inter_op_num_threads = 1
        opts.log_severity_level = 3
        self.session = ort.InferenceSession(
            str(folder / "inference.onnx"),
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )
        self.input = self.session.get_inputs()[0].name

    def predict(self, image):
        w = min(640, math.ceil(image.width * 48 / image.height))
        x = np.zeros((1, 3, 48, max(320, w)), dtype=np.float32)
        rgb = image.convert("RGB").resize((w, 48), Image.Resampling.BILINEAR)
        x[0, :, :, :w] = (
            np.asarray(rgb, dtype=np.float32)[:, :, ::-1].transpose(2, 0, 1) / 127.5 - 1
        )
        probs = self.session.run(None, {self.input: x})[0][0]
        ids = probs.argmax(-1)
        steps = [i for i, k in enumerate(ids) if k and (i == 0 or ids[i - 1] != k)]
        return (
            "".join(self.chars[ids[i]] for i in steps),
            [round(float(probs[i, ids[i]]), 4) for i in steps],
        )


def aligned(crop, line):
    """Centre each detected glyph vertically to handle bowed and slanted baselines."""
    ox, oy, _, _ = line.rect
    h = max(d - b for a, b, c, d in line.glyphs)
    pad = max(2, round(h * 0.08))
    parts = []
    for a, b, c, d in line.glyphs:
        x, y = (a + c) // 2 - ox, (b + d) // 2 - oy
        r = round((d - b) / 2) + pad
        left = max(0, x - max((c - a) // 2 + pad, r))
        right = min(crop.width, x + max((c - a) // 2 + pad, r))
        part = crop.crop((left, max(0, y - r), right, min(crop.height, y + r)))
        parts.append(part.resize((50, 54), Image.Resampling.BILINEAR))
    canvas = Image.new(crop.mode, (50 * len(parts), 54))
    for i, p in enumerate(parts):
        canvas.paste(p, (50 * i, 0))
    return canvas


def variants(bgr, line):
    x, y, r, b = line.rect
    cut = bgr[y:b, x:r]
    color = Image.fromarray(cut[:, :, ::-1])
    gray = ImageOps.autocontrast(color.convert("L"), cutoff=8)
    planes = channels(cut)
    plane = Image.fromarray(planes[line.channel])
    mono = ImageOps.autocontrast(plane, cutoff=8)
    binary = plane.filter(ImageFilter.GaussianBlur(radius=1.0)).point(
        lambda v: 255 if v > line.threshold else 0
    )
    yield "color", color
    yield "row", aligned(color, line)
    yield "gray", gray
    yield "contrast", mono
    yield "contrast_row", aligned(ImageOps.invert(mono), line)
    yield "mask", binary
    yield "negative", ImageOps.invert(binary)


def rank_reads(reads, expected):
    # Pick an actual output, never join characters from different predictions.
    valid = [
        (k, t, s)
        for k, t, s in reads
        if len(t) == expected
        and len(s) == expected
        and all(la_han(c) for c in t)
        and min(s) >= 0.12
    ]
    if not valid:
        return []
    alternatives = {}
    for kind, text, scores in valid:
        mean = sum(scores) / len(scores)
        if mean < 0.46:
            continue
        support = sum(
            sum(a == b for a, b in zip(t, text)) / expected for _, t, _ in valid
        ) / len(valid)
        quality = 0.6 * mean + 0.15 * min(scores) + 0.25 * support
        if text not in alternatives or alternatives[text]["quality"] < quality:
            alternatives[text] = {
                "text": text,
                "view": kind,
                "quality": round(quality, 4),
                "score": round(mean, 4),
                "scores": scores,
            }
    return sorted(alternatives.values(), key=lambda r: -r["quality"])


def read_plaque(reader, bgr, strong=None):
    line = locate(bgr)
    if line is None:
        return None, {"status": "no_line"}
    views = dict(variants(bgr, line))
    reads = [(key, *reader.predict(pic)) for key, pic in views.items()]
    expected = len(line.glyphs)
    candidates = rank_reads(reads, expected)
    # A second recognizer on the contrast mask can recover ornate strokes.
    # Require adequate evidence from every glyph and overlap with a Mobile reading.
    if strong is not None:
        text, probs = strong.predict(views["negative"])
        refined = rank_reads([("server_mask", text, probs)], expected)
        similar = any(
            sum(a == b for a, b in zip(text, row["text"])) >= expected * 0.60
            for row in candidates
        )
        if refined and similar and min(probs) >= 0.3 and refined[0]["score"] >= 0.6:
            candidates = refined + [r for r in candidates if r["text"] != text]
        reads.append(("server_mask", text, probs))
    if not candidates or candidates[0]["quality"] < 0.51:
        return None, {"status": "weak_read", "regions": expected}
    winner = candidates[0]
    x, y, r, b = line.rect
    box = {
        "points": [[x, y], [r, y], [r, b], [x, b]],
        "text": winner["text"],
        "score": winner["score"],
    }
    review = [
        i
        for i, (ch, s) in enumerate(zip(winner["text"], winner["scores"]))
        if s < 0.8
        or any(
            len(t) == expected and t[i] != ch and prob[i] > 0.60
            for _, t, prob in reads
            if len(prob) == expected
        )
    ]
    return [box], {
        "status": "selected",
        "regions": expected,
        "view": winner["view"],
        "review": review,
        "views": len(reads),
        "candidates": candidates,
        "crop_text": reads[0][1],
        "glyphs": line.glyphs,
    }
