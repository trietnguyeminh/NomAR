"""NomAR OCR server (FastAPI). Chạy:  uvicorn server.app:app --host 0.0.0.0 --port 8000

Biến môi trường:
- NOMAR_OCR_BACKEND=fake|paddle   (mặc định fake — kết quả MOCK, `/info` và `/ocr` có `mock: true`)
- NOMAR_DEVICE=gpu:0|cpu          (chỉ cho paddle; mặc định gpu:0, không tự fallback CPU)
- NOMAR_UNIHAN_PATH               (mặc định server/data/unihan_vi.json, tạo bằng `python -m server.build_unihan`)
- NOMAR_MAX_UPLOAD_MB (10), NOMAR_MAX_PIXELS (40000000)
- NOMAR_CORS_ORIGINS              (danh sách origin cách nhau dấu phẩy; mặc định `*` vì API không dùng
                                   cookie/credentials và URL tunnel thay đổi mỗi phiên — siết lại khi triển khai thật)

Hợp đồng chi tiết: docs/API.md.
"""
import io
import logging
import os
import threading
import time
from pathlib import Path

import numpy as np
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image, ImageOps

from .meaning import lookup
from .ocr_backend import create_backend
from .ordering import HUONG_HOP_LE, sap_thu_tu
from .phien_am_service import PhienAmService, load_overrides, load_table

API_VERSION = "1"
HERE = Path(__file__).resolve().parent
log = logging.getLogger("nomar")


def _ms(t0):
    return round((time.perf_counter() - t0) * 1000, 1)


def _default_phien_am():
    table, meta = load_table(os.environ.get("NOMAR_UNIHAN_PATH", HERE / "data" / "unihan_vi.json"))
    if not meta["loaded"]:
        log.warning("Không tìm thấy bảng Unihan %s — phiên âm sẽ là [?]. Chạy: python -m server.build_unihan",
                    meta["path"])
    return PhienAmService(table, overrides=load_overrides(HERE / "phien_am_overrides.tsv"), meta=meta)


def create_app(backend=None, phien_am=None, max_upload_bytes=None, max_pixels=None, cors_origins=None):
    backend = backend or create_backend()
    phien_am = phien_am or _default_phien_am()
    max_upload_bytes = max_upload_bytes or int(float(os.environ.get("NOMAR_MAX_UPLOAD_MB", "10")) * 1024 * 1024)
    max_pixels = max_pixels or int(os.environ.get("NOMAR_MAX_PIXELS", "40000000"))
    origins = cors_origins or [o.strip() for o in os.environ.get("NOMAR_CORS_ORIGINS", "*").split(",") if o.strip()]

    app = FastAPI(title="NomAR OCR", version=API_VERSION)
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])
    # Chỉ serialize suy luận trong cùng process; không bảo đảm gì giữa nhiều process/worker.
    lock = threading.Lock()
    cache = {}

    @app.get("/health")
    def health():
        return {"ok": True, "backend": backend.name}

    @app.get("/info")
    def info():
        if "info" not in cache:
            cache["info"] = {
                "api_version": API_VERSION,
                **backend.info(),
                "phien_am": phien_am.info(),
                "limits": {"max_upload_bytes": max_upload_bytes, "max_pixels": max_pixels},
                "cors_origins": origins,
            }
        return cache["info"]

    @app.get("/meaning")
    def meaning(text: str = Query(..., min_length=1, max_length=128)):
        return {"meaning": lookup(text)}

    @app.post("/ocr")
    def ocr(file: UploadFile = File(...), huong: str = Query("phai_sang_trai")):
        t_start = time.perf_counter()
        if huong not in HUONG_HOP_LE:
            raise HTTPException(422, f"huong phải là một trong {list(HUONG_HOP_LE)}")
        raw = file.file.read(max_upload_bytes + 1)
        if len(raw) > max_upload_bytes:
            raise HTTPException(413, f"Ảnh vượt quá {max_upload_bytes} byte")
        if not raw:
            raise HTTPException(400, "File rỗng")
        try:
            img = Image.open(io.BytesIO(raw))
            if img.width * img.height > max_pixels:
                raise HTTPException(413, f"Ảnh vượt quá {max_pixels} điểm ảnh")
            # exif_transpose: tọa độ trả về theo ảnh đã xoay đúng chiều (cùng ảnh mà server suy luận)
            img = ImageOps.exif_transpose(img).convert("RGB")
        except HTTPException:
            raise
        except Exception as e:  # Pillow ném nhiều loại lỗi cho ảnh hỏng/không hỗ trợ
            raise HTTPException(400, f"Không đọc được ảnh: {type(e).__name__}") from e
        width, height = img.size
        bgr = np.ascontiguousarray(np.array(img)[:, :, ::-1])

        try:
            with lock:
                t_inf = time.perf_counter()
                raw_boxes = backend.predict(bgr)
                inference_ms = _ms(t_inf)
        except Exception:
            log.exception("Backend OCR lỗi")
            raise HTTPException(500, "Lỗi backend OCR") from None

        boxes, text = sap_thu_tu(raw_boxes, huong)
        for b in boxes:
            b["points"] = [[round(x, 1), round(y, 1)] for x, y in b["points"]]
            b["meaning"] = lookup(b["doc_text"])
            b["phien_am"], b["phien_am_coverage"] = phien_am(b["doc_text"])
        pa, coverage = phien_am(text)
        return {
            "boxes": boxes,
            "text": text,
            "meaning": lookup(text) if len(boxes) == 1 else None,
            "phien_am": pa,
            "phien_am_coverage": coverage,
            "huong": huong,
            "image_width": width,
            "image_height": height,
            "coordinate_space": "pixels of the decoded, EXIF-corrected input image",
            "latency_ms": round(inference_ms),  # tương thích cũ: thời gian suy luận
            "inference_ms": inference_ms,
            "server_ms": _ms(t_start),
            "time_unit": "ms",
            "backend": backend.name,
            "mock": backend.mock,
        }

    return app


app = create_app()
