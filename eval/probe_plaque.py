"""Additional stress cases. These generated examples are not field photos."""

import argparse
import csv
import io
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from server.app import app

from .compare_plaque import edits

PHRASES = [
    "天下太平",
    "國泰民安",
    "萬事如意",
    "風調雨順",
    "海闊天空",
    "天道酬勤",
    "飲水思源",
    "自強不息",
    "平安喜樂",
    "福祿壽",
    "春暖花開",
    "仁義禮智信",
]


def sample(text, idx, fonts):
    bg, fg = [("#790e15", "#edb742"), ("#e7bd6f", "#142733"), ("#392e24", "#fff5d9")][
        idx % 3
    ]
    font = ImageFont.truetype(
        str(fonts / ("msjhbd.ttc", "STKAITI.TTF", "simsun.ttc")[idx // 4]), 85
    )
    width = 106 * len(text) + 122
    panel = Image.new("RGB", (width, 174), bg)
    draw = ImageDraw.Draw(panel)
    draw.rectangle((7, 7, width - 8, 166), outline=fg, width=2)
    for pos, ch in enumerate(text[::-1]):
        draw.text((112 + pos * 106, 85), ch, font=font, fill=fg, anchor="mm")
    photo = Image.new("RGB", (800, 360), "#5e4e37")
    angle = (0, 4, -6, 9)[idx % 4]
    panel = panel.rotate(
        angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor="#5e4e37"
    )
    photo.paste(panel, ((800 - panel.width) // 2, (360 - panel.height) // 2))
    buf = io.BytesIO()
    photo.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def run(out, fonts):
    rows = []
    with TestClient(app) as api:
        assert api.get("/info").json()["backend"] == "mobile"
        for idx, ref in enumerate(PHRASES):
            buf = sample(ref, idx, fonts)
            for mode in ("full", "precision"):
                res = api.post(
                    "/ocr",
                    files={"file": ("input.jpg", buf, "image/jpeg")},
                    params={"mode": mode},
                )
                res.raise_for_status()
                d = res.json()
                rows.append(
                    {
                        "idx": idx,
                        "ref": ref,
                        "mode": mode,
                        "status": d.get("plaque", {}).get("status", "full"),
                        "text": d["text"],
                        "edits": edits(ref, d["text"]),
                    }
                )
            print(rows[-2], rows[-1], flush=True)
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--fonts", type=Path, default=Path("C:/Windows/Fonts"))
    a = p.parse_args()
    run(a.out, a.fonts)
