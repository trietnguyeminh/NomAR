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
from .ordering import HUONG_HOP_LE, prominent_box, sap_thu_tu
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

    enabled = backend.name == "mobile" or (backend.name == "paddle" and os.getenv("NOMAR_PLAQUE") == "1")
    can_vote = enabled and all(
        (HERE / "data" / model / file).is_file()
        for model in ("small", "medium") for file in ("inference.onnx", "inference.yml")
    )
    can_hybrid = enabled and all(
        (HERE / "data" / model / file).is_file()
        for model in ("medium", "strong") for file in ("inference.onnx", "inference.yml")
    )
    if enabled:
        from .hv_readings import Readings
        from .plaque_rec import Reader, read_plaque

        reader = backend.reader if backend.name == "mobile" else Reader(HERE / "data" / "mobile")
        readings = Readings(phien_am, HERE / "data" / "hanviet.csv")

    @app.get("/health")
    def health():
        return {"ok": True, "backend": backend.name}

    @app.get("/info")
    def info():
        if "info" not in cache:
            cache["info"] = {
                "api_version": API_VERSION,
                "plaque": enabled,
                "ensemble": can_vote, "hybrid": can_hybrid,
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
    def ocr(file: UploadFile = File(...), huong: str = Query("phai_sang_trai"),
            mode: str = Query("full"), roi: str | None = Query(None)):
        t_start = time.perf_counter()
        if huong not in HUONG_HOP_LE:
            raise HTTPException(422, f"huong phải là một trong {list(HUONG_HOP_LE)}")
        if mode not in ("full", "plaque", "precision", "ensemble", "hybrid"):
            raise HTTPException(422, "Chọn hybrid, full, plaque, precision hoặc ensemble.")
        if mode != "full" and not enabled:
            raise HTTPException(422, "Máy chủ chưa bật đọc hoành phi. Chọn Toàn ảnh.")
        if mode == "ensemble" and not can_vote:
            raise HTTPException(422, "Thiếu mô hình PP-OCRv6. Hãy chạy server.setup_plaque hoặc chọn Hoành phi đọc kỹ.")
        if mode == "hybrid" and not can_hybrid:
            raise HTTPException(422, "Cần tải Medium và V5 Server bằng server.setup_plaque.")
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
        left = top = 0
        quad = None
        if roi is not None and mode == "hybrid" and roi.count(",") == 7:
            from .hybrid import corners
            try:
                coords = list(map(int, roi.split(",")))
                quad = corners(coords, width, height)
            except (ValueError, OverflowError):
                raise HTTPException(422, "Kiểm tra bốn góc, kích thước và thứ tự khung.")
        elif roi is not None:
            try:
                left, top, right, bottom = map(int, roi.split(","))
            except ValueError:
                raise HTTPException(422, "Khung cần bốn tọa độ nguyên.") from None
            if not (0 <= left < right <= width and 0 <= top < bottom <= height
                    and right - left >= 24 and bottom - top >= 16):
                raise HTTPException(422, "Khung phải nằm trong ảnh và rộng ít nhất 24 × 16 px.")
            img = img.crop((left, top, right, bottom))
        bgr = np.ascontiguousarray(np.array(img)[:, :, ::-1])

        try:
            with lock:
                t_inf = time.perf_counter()
                detail = None
                raw_boxes = None
                proposals = []
                if quad is not None:
                    raw_boxes, detail = [], {"status": "quad", "requested": mode}
                elif mode != "full":
                    if mode in ("precision", "ensemble") and "strong" not in cache:
                        cache["strong"] = Reader(HERE / "data" / "strong")
                    strong = cache.get("strong") if mode in ("precision", "ensemble") else None
                    raw_boxes, detail = read_plaque(reader, bgr, strong)
                    detail["requested"] = mode
                if mode == "hybrid" and roi is None and backend.name == "mobile":
                    detected = backend.predict(bgr, proposals=proposals)
                    if raw_boxes is None:
                        raw_boxes = detected
                elif raw_boxes is None:
                    raw_boxes = backend.predict(bgr)
                    proposals = raw_boxes
                boxes, text = sap_thu_tu(raw_boxes, huong)
                use_line = detail and detail["status"] == "selected"
                if detail and not use_line:
                    winner = prominent_box(boxes)
                    if winner:
                        detail.update(fallback_reason=detail["status"], status="ocr_box",
                                      detected_boxes=len(boxes))
                        boxes, text = [winner], winner["doc_text"]
                if mode == "hybrid":
                    from .hybrid import refine, review_options, region_options

                    def get_server():
                        if "strong" not in cache:
                            cache["strong"] = Reader(HERE / "data" / "strong")
                        return cache["strong"]

                    if "medium" not in cache:
                        cache["medium"] = Reader(HERE / "data" / "medium")
                    boxes, text, detail = refine(
                        cache["medium"], get_server, bgr, boxes, text, detail,
                        huong, quad, roi is not None
                    )
                    use_line = detail["status"] == "selected"
                    info = detail["hybrid"]
                    if "points" in info:
                        info["points"] = [[x + left, y + top] for x, y in info["points"]]
                    if roi is None:
                        info["regions"] = region_options(proposals, width, height, huong)
                    review_options(info, readings)
                if mode == "ensemble":
                    from .ensemble import refine
                    if "v6" not in cache:
                        cache["v6"] = {
                            name: Reader(HERE / "data" / name)
                            for name in ("medium", "small")
                        }
                    boxes, text, detail = refine(
                        cache["v6"], bgr, boxes, text, detail, huong, roi is not None
                    )
                    use_line = detail["status"] == "selected"
                inference_ms = _ms(t_inf)
        except Exception:
            log.exception("Backend OCR lỗi")
            raise HTTPException(500, "Lỗi backend OCR") from None

        pronounce = readings if detail and detail["status"] in ("selected", "ocr_box", "voted") else phien_am
        if detail and detail["status"] == "voted":
            detail["characters"] = [
                {"char": ch, "reading": readings(ch)[0], "alternatives": readings.choices(ch)}
                for ch in text
            ]
        if use_line:
            rtl = huong == "phai_sang_trai"
            for item in detail["candidates"]:
                item["doc_text"] = item["text"][::-1] if rtl else item["text"]
                item["phien_am"] = readings(item["doc_text"])[0]
            detail["review"] = sorted(len(text)-1-i if rtl else i for i in detail["review"])
            detail["crop_text"] = detail["crop_text"][::-1] if rtl else detail["crop_text"]
            detail["characters"] = [
                {"char": ch, "reading": readings(ch)[0], "alternatives": readings.choices(ch)}
                for ch in text
            ]
            detail["traditional"] = readings.traditional(text)
            detail["model"] = ("PP-OCRv5_server_rec" if detail["view"] == "server_mask" else "PP-OCRv5_mobile_rec") + " ONNX CPU"
            detail["crop_phien_am"] = phien_am(detail["crop_text"])[0]
        for b in boxes:
            b["points"] = [[round(x + left, 1), round(y + top, 1)] for x, y in b["points"]]
            b["cx"] += left
            b["cy"] += top
            b["meaning"] = lookup(b["doc_text"])
            b["phien_am"], b["phien_am_coverage"] = pronounce(b["doc_text"])
        if roi is not None and use_line:
            detail["glyphs"] = [[x+left, y+top, r+left, b+top] for x,y,r,b in detail["glyphs"]]
        pa, coverage = pronounce(text)
        return {
            **({"roi": coords if quad is not None else [left, top, right, bottom]} if roi is not None else {}),
            **({"plaque": detail} if detail else {}),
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
            "backend": ("hybrid-onnx" if mode == "hybrid" and detail["status"] == "voted"
                        else "ensemble-onnx" if detail and detail["status"] == "voted"
                        else "plaque-onnx" if use_line else backend.name),
            "mock": backend.mock,
        }

    return app


app = create_app()
