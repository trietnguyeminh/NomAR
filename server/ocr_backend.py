"""Backend OCR: `FakeBackend` (MOCK, offline) và `PaddleBackend` (PaddleOCR PP-OCRv5 server).

Hợp đồng chung: `predict(bgr)` nhận ảnh BGR `numpy.ndarray` (H×W×3, uint8) và trả
danh sách `{"points": [[x, y], ...], "text": str, "score": float | None}` với tọa độ
theo đúng ảnh đầu vào (không phải ảnh đã resize nội bộ).

Chọn backend bằng `NOMAR_OCR_BACKEND=fake|paddle` (mặc định `fake`) và thiết bị bằng
`NOMAR_DEVICE=gpu:0|cpu` (mặc định `gpu:0` cho PaddleBackend).
Không có tự động fallback GPU→CPU: yêu cầu GPU mà không xác minh được GPU thì khởi tạo lỗi.
"""
import os
import platform
import subprocess
import time

import numpy as np

MODEL_DET = "PP-OCRv5_server_det"
MODEL_REC = "PP-OCRv5_server_rec"
OCR_PROFILES = {
    "baseline": (MODEL_DET, MODEL_REC),
    "exp09": ("PP-OCRv6_medium_det", "PP-OCRv6_medium_rec"),
}


class OcrBackend:
    name = "base"
    mock = False

    def predict(self, bgr):
        raise NotImplementedError

    def info(self):
        raise NotImplementedError


class FakeBackend(OcrBackend):
    """Backend giả, deterministic, không cần mạng/GPU/model. Kết quả là **MOCK**.

    Mô phỏng một hoành phi `饮河思源` (đọc phải→trái, OCR trả theo chiều trái→phải trong ảnh
    nên chuỗi thô là `源思河饮`) cùng hai khung Latin/số. Vị trí các khung tính theo tỷ lệ
    kích thước ảnh đầu vào để có thể kiểm tra căn chỉnh overlay với ảnh bất kỳ.
    """
    name = "fake"
    mock = True

    # (x0, y0, x1, y1) theo tỷ lệ ảnh; text thô; score
    LAYOUT = (
        ((0.20, 0.40, 0.80, 0.60), "源思河饮", 0.98),
        ((0.05, 0.05, 0.35, 0.12), "NOMAR-FAKE", 0.91),
        ((0.70, 0.88, 0.95, 0.95), "2026", None),
    )

    def predict(self, bgr):
        h, w = bgr.shape[:2]
        out = []
        for (x0, y0, x1, y1), text, score in self.LAYOUT:
            a, b, c, d = x0 * w, y0 * h, x1 * w, y1 * h
            out.append({"points": [[a, b], [c, b], [c, d], [a, d]], "text": text, "score": score})
        return out

    def info(self):
        return {
            "backend": self.name,
            "mock": True,
            "requested_device": None,
            "actual_device": "none (mock)",
            "device_label": "MOCK",
            "note": "FakeBackend: kết quả cố định, không phải PaddleOCR; không dùng làm bằng chứng OCR/GPU.",
        }


def _run(cmd, timeout=10):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def _nvidia_smi_query(fields, section="gpu"):
    out = _run(["nvidia-smi", f"--query-{section}={fields}", "--format=csv,noheader,nounits"])
    return [ln.split(", ") for ln in out.splitlines()] if out else []


def _gpu_used_mib(index=0):
    rows = _nvidia_smi_query("memory.used")
    try:
        return int(rows[index][0])
    except (IndexError, ValueError):
        return None


def _own_gpu_mib():
    """GPU memory (MiB) mà nvidia-smi gán cho tiến trình hiện tại, hoặc None nếu không thấy."""
    for row in _nvidia_smi_query("pid,used_memory", section="compute-apps"):
        if row and row[0].isdigit() and int(row[0]) == os.getpid():
            return int(row[1])
    return None


class PaddleBackend(OcrBackend):
    """PaddleOCR 3.x, PP-OCRv5 server det + rec, cấu hình tường minh.

    API (`device`, `enable_mkldnn`, `predict` → `rec_polys/rec_texts/rec_scores`) được đối chiếu với
    paddleocr 3.8.0 + paddlepaddle 3.3.1 (CPU, Windows) khi viết; việc chạy GPU phải được xác minh
    trên runtime GPU bằng smoke test (xem `device_evidence`).
    """
    name = "paddle"

    def __init__(self, device=None, enable_mkldnn=False, ocr_profile="baseline"):
        import paddle  # noqa: WPS433 — nhập muộn để FakeBackend/test không cần Paddle
        import paddleocr
        from paddleocr import PaddleOCR

        self.requested_device = device or os.environ.get("NOMAR_DEVICE", "gpu:0")
        self._paddle, self._paddleocr = paddle, paddleocr
        is_gpu = self.requested_device.startswith("gpu")
        if is_gpu and (not paddle.is_compiled_with_cuda() or paddle.device.cuda.device_count() < 1):
            # PaddleOCR 3.8.0 tự in "specified device (GPU) is not available! Switching to CPU instead."
            # rồi chạy CPU; ta chặn trước để không có fallback im lặng.
            raise RuntimeError(
                f"Yêu cầu {self.requested_device} nhưng paddle.is_compiled_with_cuda()="
                f"{paddle.is_compiled_with_cuda()}, số GPU thấy được="
                f"{paddle.device.cuda.device_count() if paddle.is_compiled_with_cuda() else 0}. "
                "Cài đúng paddlepaddle-gpu trên runtime có GPU NVIDIA, hoặc đặt NOMAR_DEVICE=cpu "
                "để chạy CPU_FALLBACK có chủ ý."
            )
        self.enable_mkldnn = None if is_gpu else enable_mkldnn
        if ocr_profile not in OCR_PROFILES:
            raise ValueError(f"Invalid OCR profile: {ocr_profile}")
        self.ocr_profile = ocr_profile
        det, rec = OCR_PROFILES[ocr_profile]
        self.options = dict(
            text_detection_model_name=det,
            text_recognition_model_name=rec,
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False,
        )
        gpu_before = _gpu_used_mib() if is_gpu else None
        t0 = time.perf_counter()
        kwargs = dict(self.options, device=self.requested_device)
        if not is_gpu:
            kwargs["enable_mkldnn"] = enable_mkldnn
        self._ocr = PaddleOCR(**kwargs)
        self.init_ms = round((time.perf_counter() - t0) * 1000)
        # Suy luận thật trên ảnh tổng hợp: làm nóng model và là cơ sở để xác minh thiết bị.
        t0 = time.perf_counter()
        self.predict(self._warmup_image())
        self.first_inference_ms = round((time.perf_counter() - t0) * 1000)
        self.device_evidence = self._verify_device(is_gpu, gpu_before)
        self.actual_device = self.device_evidence["actual_device"]
        if is_gpu and not self.actual_device.startswith("gpu"):
            if os.environ.get("NOMAR_SKIP_DEVICE_CHECK") != "1":
                raise RuntimeError(
                    f"Yêu cầu {self.requested_device} nhưng không xác minh được suy luận trên GPU. "
                    f"Bằng chứng: {self.device_evidence}. Không tự fallback CPU; đặt NOMAR_DEVICE=cpu "
                    "để chạy CPU_FALLBACK có chủ ý (hoặc NOMAR_SKIP_DEVICE_CHECK=1 để bỏ qua kiểm tra)."
                )

    @staticmethod
    def _warmup_image():
        """Ảnh tổng hợp có chữ Latin để cả detection lẫn recognition đều chạy."""
        from PIL import Image, ImageDraw, ImageFont

        im = Image.new("RGB", (480, 120), "white")
        ImageDraw.Draw(im).text((20, 25), "NOMAR 2026", fill="black", font=ImageFont.load_default(size=64))
        return np.ascontiguousarray(np.asarray(im)[:, :, ::-1])

    def _verify_device(self, is_gpu, gpu_before):
        paddle = self._paddle
        ev = {
            "paddle_default_device": paddle.device.get_device(),
            "compiled_with_cuda": paddle.is_compiled_with_cuda(),
        }
        if not is_gpu:
            ev["actual_device"] = "cpu"
            return ev
        ev["nvidia_smi_own_process_mib"] = _own_gpu_mib()
        after = _gpu_used_mib()
        ev["gpu_used_mib_before_init"], ev["gpu_used_mib_after_inference"] = gpu_before, after
        own = ev["nvidia_smi_own_process_mib"]
        delta = (after - gpu_before) if (after is not None and gpu_before is not None) else None
        ev["gpu_used_delta_mib"] = delta
        if ev["compiled_with_cuda"] and ((own or 0) > 0 or (delta or 0) >= 200):
            ev["actual_device"] = self.requested_device
        else:
            ev["actual_device"] = "unverified"
        return ev

    def predict(self, bgr):
        res = self._ocr.predict(np.ascontiguousarray(bgr))
        if not res:
            return []
        r = res[0]
        texts, scores, polys = r["rec_texts"], r["rec_scores"], r["rec_polys"]
        return [
            {"points": np.asarray(p, dtype=float).tolist(), "text": str(t), "score": float(s)}
            for p, t, s in zip(polys, texts, scores)
        ]

    def info(self):
        paddle = self._paddle
        is_gpu = self.requested_device.startswith("gpu")
        gpu = {}
        if is_gpu:
            rows = _nvidia_smi_query("name,driver_version")
            if rows:
                gpu = {"gpu_name": rows[0][0], "nvidia_driver": rows[0][1]}
        return {
            "backend": self.name,
            "mock": False,
            "requested_device": self.requested_device,
            "actual_device": self.actual_device,
            "device_label": "GPU" if self.actual_device.startswith("gpu") else (
                "CPU_FALLBACK" if self.actual_device == "cpu" else "UNVERIFIED"),
            "device_evidence": self.device_evidence,
            **gpu,
            "cuda_runtime": paddle.version.cuda() if paddle.is_compiled_with_cuda() else None,
            "cudnn": paddle.version.cudnn() if paddle.is_compiled_with_cuda() else None,
            "paddle_compiled_with_cuda": paddle.is_compiled_with_cuda(),
            "paddle_version": paddle.__version__,
            "paddleocr_version": self._paddleocr.__version__,
            "python_version": platform.python_version(),
            "ocr_profile": self.ocr_profile,
            "models": {"detection": self.options["text_detection_model_name"],
                       "recognition": self.options["text_recognition_model_name"]},
            "options": self.options,
            "enable_mkldnn": self.enable_mkldnn,
            "init_ms": self.init_ms,
            "first_inference_ms": self.first_inference_ms,
        }


def create_backend(env=None):
    env = os.environ if env is None else env
    kind = env.get("NOMAR_OCR_BACKEND", "fake").lower()
    if kind == "fake":
        return FakeBackend()
    if kind == "paddle":
        return PaddleBackend(device=env.get("NOMAR_DEVICE", "gpu:0"),
                             ocr_profile=env.get("NOMAR_OCR_PROFILE", "baseline"))
    raise ValueError(f"NOMAR_OCR_BACKEND không hợp lệ: {kind!r} (dùng 'fake' hoặc 'paddle')")
