"""Smoke test suy luận thật qua backend, ghi bằng chứng ra file JSON.

Chạy:  python -m server.smoke_test --image data/nom/hoanh_phi/tnvnpf-hp-001.jpg --out evidence/smoke.json [--runs 3]

Dùng cùng biến môi trường với server (`NOMAR_OCR_BACKEND`, `NOMAR_DEVICE`). Với paddle + gpu, `PaddleBackend`
tự từ chối khi không xác minh được GPU, nên script thoát lỗi thay vì báo thành công. Với `NOMAR_OCR_BACKEND=fake`
kết quả được ghi `status: "MOCK"` và không phải bằng chứng OCR/GPU.
"""
import argparse
import datetime
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from .ocr_backend import create_backend
from .ordering import sap_thu_tu
from .research_profiles import order_for_backend

ROOT = Path(__file__).resolve().parent.parent


def _git_sha():
    try:
        r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=10)
        return r.stdout.strip() or None
    except (OSError, subprocess.TimeoutExpired):
        return None


def run(image_path, runs=3):
    img = ImageOps.exif_transpose(Image.open(image_path)).convert("RGB")
    bgr = np.ascontiguousarray(np.asarray(img)[:, :, ::-1])
    backend = create_backend()
    timings, boxes = [], []
    for _ in range(runs):
        t0 = time.perf_counter()
        boxes = backend.predict(bgr)
        timings.append(round((time.perf_counter() - t0) * 1000, 1))
    ordered, text, order_reason = order_for_backend(boxes, "phai_sang_trai", backend, sap_thu_tu)
    info = backend.info()
    inside = all(0 <= x <= img.width and 0 <= y <= img.height for b in boxes for x, y in b["points"])
    if backend.mock:
        status = "MOCK"
    elif info["actual_device"].startswith("gpu"):
        status = "VERIFIED_GPU_INFERENCE"       # chỉ khi PaddleBackend đã xác minh thiết bị sau suy luận thật
    elif info["actual_device"] == "cpu":
        status = "CPU_FALLBACK"
    else:
        status = "UNVERIFIED"
    return {
        "status": status,
        "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "git_sha": _git_sha(),
        "image": Path(image_path).name,
        "image_size": [img.width, img.height],
        "runs": runs,
        "inference_ms_each_run": timings,
        "note": "Lượt đầu có thể gồm warm-up; không dùng làm số benchmark (xem eval/latency_sweep.py).",
        "n_boxes": len(boxes),
        "all_points_inside_image": inside,
        "raw_texts": [b["text"] for b in boxes],
        "reading_order_text": text,
        "order_reason": order_reason,
        "info": info,
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--runs", type=int, default=3)
    a = ap.parse_args(argv)
    result = run(a.image, a.runs)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("status", "n_boxes", "reading_order_text", "inference_ms_each_run")},
                     ensure_ascii=False))
    print("actual_device:", result["info"]["actual_device"], "| ghi:", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
