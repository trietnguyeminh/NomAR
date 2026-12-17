"""Run both FastAPI routes on identical uploads. Predictions never receive labels or filenames."""

import argparse
import csv
import io
import json
from pathlib import Path
from statistics import median

from fastapi.testclient import TestClient
from PIL import Image

from server.app import _default_phien_am, app
from server.hv_readings import Readings


def edits(a, b):
    d = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        r = [i]
        for j, y in enumerate(b, 1):
            r.append(min(d[j] + 1, r[-1] + 1, d[j - 1] + (x != y)))
        d = r
    return d[-1]


def measure(ref, truth, text, reading):
    return [edits(ref, text), edits(truth.split(), reading.split())]


def run(out, quality, mode):
    out.mkdir(parents=True, exist_ok=True)
    modes = ["full", "plaque", "precision"] if mode == "both" else [mode]
    base = _default_phien_am()
    improved = Readings(base, Path("server/data/hanviet.csv"))
    rows = []
    with TestClient(app) as api:
        info = api.get("/info").json()
        assert info["mock"] is False
        (out / "info.json").write_text(
            json.dumps(info, ensure_ascii=False, indent=2), encoding="utf8"
        )
        with Path("data/nom/label.csv").open(encoding="utf-8-sig") as stream:
            labels = list(csv.DictReader(stream))
        for item in labels:
            path = Path(item["path"].replace(chr(92), "/"))
            ref = item["nguyên văn"]
            truth = item["phiên âm"]
            raw = path.read_bytes()
            if quality:
                buf = io.BytesIO()
                Image.open(io.BytesIO(raw)).convert("RGB").save(
                    buf, "JPEG", quality=quality
                )
                raw = buf.getvalue()
            for profile in modes:
                result = api.post(
                    "/ocr",
                    params={"mode": profile, "huong": "phai_sang_trai"},
                    files={"file": ("frame.jpg", raw, "image/jpeg")},
                )
                result.raise_for_status()
                d = result.json()
                assert not d["mock"]
                p = d.get("plaque", {})
                text, pa = d["text"], d["phien_am"]
                ce, we = measure(ref, truth, text, pa)
                row = {
                    "image": path.name,
                    "mode": profile,
                    "status": p.get("status", "full"),
                    "label_status": "UNVERIFIED",
                    "backend": d["backend"],
                    "ref": ref,
                    "expected": truth,
                    "text": text,
                    "reading": pa,
                    "chars": len(ref),
                    "tokens": len(truth.split()),
                    "edits": ce,
                    "word_edits": we,
                    "base_dict_errors": edits(truth.split(), base(ref)[0].split()),
                    "new_dict_errors": edits(truth.split(), improved(ref)[0].split()),
                    "traditional": p.get("traditional", text),
                    "traditional_edits": edits(ref, p.get("traditional", text)),
                    "method": p.get("view", "full"),
                    "crop_only": p.get("crop_text", ""),
                    "crop_edits": edits(ref, p["crop_text"])
                    if "crop_text" in p
                    else "",
                    "review_count": len(p.get("review", [])),
                    "ms": d["server_ms"],
                }
                rows.append(row)
                print(
                    path.stem[7:], profile, text, pa, ce, we, d["server_ms"], flush=True
                )
                with (out / "scores.csv").open(
                    "w", encoding="utf-8-sig", newline=""
                ) as f:
                    writer = csv.DictWriter(f, fieldnames=list(row))
                    writer.writeheader()
                    writer.writerows(rows)
    for profile in modes:
        subset = [r for r in rows if r["mode"] == profile]
        print(
            profile,
            {
                k: sum(r[k] for r in subset)
                for k in (
                    "chars",
                    "tokens",
                    "edits",
                    "word_edits",
                    "base_dict_errors",
                    "new_dict_errors",
                    "traditional_edits",
                )
            },
            "exact",
            sum(r["edits"] == 0 for r in subset),
            "read_exact",
            sum(r["word_edits"] == 0 for r in subset),
            "median_ms",
            median(r["ms"] for r in subset),
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument(
        "--mode", choices=["both", "full", "plaque", "precision"], default="both"
    )
    p.add_argument("--quality", type=int, default=0)
    args = p.parse_args()
    run(args.out, args.quality, args.mode)
