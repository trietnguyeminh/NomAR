import io
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from server.app import create_app
from server.ocr_backend import FakeBackend, OcrBackend, create_backend
from server.phien_am_service import PhienAmService

BANG = {"飲": "ẩm", "河": "hà", "思": "tư", "源": "nguồn"}


def s2t_gia(ch):
    return {"饮": "飲"}.get(ch, ch)


def jpeg(size=(400, 300), exif_orientation=None):
    im = Image.new("RGB", size, (200, 200, 200))
    buf = io.BytesIO()
    if exif_orientation:
        exif = Image.Exif()
        exif[0x0112] = exif_orientation
        im.save(buf, "JPEG", exif=exif)
    else:
        im.save(buf, "JPEG")
    return buf.getvalue()


@pytest.fixture
def client():
    app = create_app(FakeBackend(), PhienAmService(BANG, s2t=s2t_gia), cors_origins=["*"])
    return TestClient(app)


def post(client, data, huong="phai_sang_trai", name="a.jpg"):
    return client.post("/ocr", files={"file": (name, data, "image/jpeg")}, params={"huong": huong})


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"ok": True, "backend": "fake"}


def test_info_ghi_ro_mock(client):
    d = client.get("/info").json()
    assert d["backend"] == "fake" and d["mock"] is True
    assert d["actual_device"] == "none (mock)" and d["device_label"] == "MOCK"
    assert d["phien_am"]["entries"] == len(BANG)
    assert d["limits"]["max_upload_bytes"] > 0 and d["api_version"] == "1"


def test_ocr_hop_dong(client):
    r = post(client, jpeg((400, 300)))
    assert r.status_code == 200
    d = r.json()
    assert d["image_width"] == 400 and d["image_height"] == 300
    assert d["mock"] is True and d["backend"] == "fake" and d["time_unit"] == "ms"
    assert d["huong"] == "phai_sang_trai"
    for k in ("inference_ms", "server_ms", "latency_ms", "phien_am", "phien_am_coverage", "text", "boxes"):
        assert k in d
    assert d["server_ms"] >= d["inference_ms"] >= 0
    # trường cũ mà frontend/video_demo đang dùng vẫn còn
    for b in d["boxes"]:
        for k in ("points", "text", "doc_text", "score", "phien_am", "phien_am_coverage", "la_han", "doc", "cx", "cy"):
            assert k in b
        assert len(b["points"]) == 4
        for x, y in b["points"]:
            assert 0 <= x <= 400 and 0 <= y <= 300


def test_ocr_noi_dung_fake(client):
    d = post(client, jpeg()).json()
    han = next(b for b in d["boxes"] if b["la_han"])
    assert han["doc_text"] == "饮河思源" and han["text"] == "源思河饮"
    assert d["meaning"] is None and han["meaning"]["headword"] == "飲河思源"
    assert han["phien_am"] == "ẩm hà tư nguồn" and han["phien_am_coverage"] == 1.0
    latin = [b for b in d["boxes"] if not b["la_han"]]
    assert {b["doc_text"] for b in latin} == {"NOMAR-FAKE", "2026"}
    assert all(b["phien_am_coverage"] is None for b in latin)
    # thứ tự phải→trái theo cx: "2026" (x≈0.83) → khung Hán (x=0.50) → "NOMAR-FAKE" (x=0.20)
    assert d["text"] == "2026饮河思源NOMAR-FAKE"
    assert d["phien_am_coverage"] == 1.0
    assert any(b["score"] is None for b in d["boxes"])   # score thiếu phải là null, không tự bịa


def test_tai_lap_deterministic(client):
    img = jpeg()
    a, b = post(client, img).json(), post(client, img).json()
    for d in (a, b):
        for k in ("inference_ms", "server_ms", "latency_ms"):
            d.pop(k)
    assert a == b


def test_polygon_ty_le_theo_anh_dau_vao(client):
    a = post(client, jpeg((400, 300))).json()["boxes"]
    b = post(client, jpeg((800, 600))).json()["boxes"]
    for ba, bb in zip(a, b):
        assert bb["points"][0][0] == pytest.approx(2 * ba["points"][0][0], abs=0.2)


@pytest.mark.parametrize("orientation, expected", [(None, (200, 100)), (1, (200, 100)), (6, (100, 200)), (8, (100, 200)), (3, (200, 100))])
def test_exif_orientation(client, orientation, expected):
    d = post(client, jpeg((200, 100), orientation)).json()
    assert (d["image_width"], d["image_height"]) == expected
    for b in d["boxes"]:
        assert all(0 <= x <= expected[0] and 0 <= y <= expected[1] for x, y in b["points"])


def test_anh_hong(client):
    r = post(client, b"khong phai anh")
    assert r.status_code == 400 and "detail" in r.json()


def test_file_rong(client):
    assert post(client, b"").status_code == 400


def test_thieu_file(client):
    assert client.post("/ocr").status_code == 422


def test_huong_sai(client):
    assert post(client, jpeg(), huong="tren_xuong").status_code == 422


def test_file_qua_lon():
    c = TestClient(create_app(FakeBackend(), PhienAmService(BANG, s2t=None), max_upload_bytes=1000))
    r = post(c, jpeg((400, 300)))
    assert r.status_code == 413


def test_anh_qua_nhieu_diem_anh():
    c = TestClient(create_app(FakeBackend(), PhienAmService(BANG, s2t=None), max_pixels=1000))
    assert post(c, jpeg((400, 300))).status_code == 413


class Rong(OcrBackend):
    name, mock = "rong", True

    def predict(self, bgr):
        return []

    def info(self):
        return {"backend": "rong", "mock": True}


class Hong(Rong):
    def predict(self, bgr):
        raise RuntimeError("CUDA out of memory")


def test_ket_qua_rong():
    c = TestClient(create_app(Rong(), PhienAmService(BANG, s2t=None)))
    d = post(c, jpeg()).json()
    assert d["boxes"] == [] and d["text"] == "" and d["phien_am"] == "" and d["phien_am_coverage"] is None


def test_backend_loi_tra_500_khong_ro_ri_chi_tiet():
    c = TestClient(create_app(Hong(), PhienAmService(BANG, s2t=None)))
    r = post(c, jpeg())
    assert r.status_code == 500 and "CUDA" not in r.text


class DoDongThoi(Rong):
    """Đếm số lời gọi predict chạy chồng nhau."""

    def __init__(self):
        self.dang_chay = self.toi_da = 0
        self.guard = threading.Lock()

    def predict(self, bgr):
        with self.guard:
            self.dang_chay += 1
            self.toi_da = max(self.toi_da, self.dang_chay)
        time.sleep(0.03)
        with self.guard:
            self.dang_chay -= 1
        return []


def test_nhieu_request_dong_thoi_duoc_serialize():
    backend = DoDongThoi()
    app = create_app(backend, PhienAmService(BANG, s2t=None))
    img = jpeg()

    def goi(_):
        return post(TestClient(app), img).status_code

    with ThreadPoolExecutor(8) as ex:
        codes = list(ex.map(goi, range(8)))
    assert codes == [200] * 8
    assert backend.toi_da == 1


def test_cors_header():
    c = TestClient(create_app(FakeBackend(), PhienAmService(BANG, s2t=None), cors_origins=["http://localhost:5173"]))
    r = c.get("/health", headers={"Origin": "http://localhost:5173"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_fake_backend_offline_va_deterministic():
    import numpy as np
    img = np.zeros((300, 400, 3), dtype=np.uint8)
    assert FakeBackend().predict(img) == FakeBackend().predict(img)


def test_create_backend_tu_env():
    assert create_backend({}).name == "fake"
    assert create_backend({"NOMAR_OCR_BACKEND": "fake"}).mock is True
    with pytest.raises(ValueError):
        create_backend({"NOMAR_OCR_BACKEND": "khac"})
