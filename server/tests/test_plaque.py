"""Offline: no uncached models, pictures or network access."""

import io
import json

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from server.app import create_app
from server.hv_readings import Readings
from server.ocr_backend import FakeBackend
from server.phien_am_service import PhienAmService


def test_readings_preserve_ambiguity_and_overrides(tmp_path):
    d = tmp_path / "dictionary.csv"
    d.write_text(
        "char,hanviet,pinyin\n所,['sở'],*\n難,['nan'],nan2\n難,['nạn'],nan4\n北,['khác'],*\n顯,['hiển'],*\n",
        encoding="utf8",
    )
    (tmp_path / "traditional.json").write_text(
        json.dumps({"顕": "顯", "神": "神"}), encoding="utf8"
    )
    base = PhienAmService({"所": "sỡ", "難": "nan"}, s2t=None, overrides={"北": "bắc"})
    hv = Readings(base, d)
    assert hv("所難北顕") == ("sở nan bắc hiển", 1)
    assert hv.choices("難") == ["nan", "nạn"]
    assert hv.traditional("神顕") == "神顯"
    assert base("所") == ("sỡ", 1)
    assert hv("無")[0] == "[?]"


def post(api, mode, huong="phai_sang_trai", **params):
    f = io.BytesIO()
    Image.new("RGB", (160, 60), "white").save(f, "PNG")
    return api.post(
        "/ocr",
        files={"file": ("sample.png", f.getvalue(), "image/png")},
        params={"mode": mode, "huong": huong, **params},
    )


def test_old_backend_never_claims_enhancement():
    with TestClient(create_app(FakeBackend(), PhienAmService({}))) as api:
        assert not api.get("/info").json()["plaque"]
        assert post(api, "precision").status_code == 422
        assert post(api, "unknown").status_code == 422
        assert "plaque" not in post(api, "full").json()


@pytest.fixture
def impl():
    pytest.importorskip("cv2")
    pytest.importorskip("onnxruntime")
    from server import plaque_rec

    return plaque_rec


def test_rank_does_not_invent_or_mix_text(impl):
    reads = [
        ("a", "山河人", [0.8, 0.8, 0.6]),
        ("b", "山山人", [0.8, 0.7, 0.8]),
        ("c", "山河", [1.0, 1.0]),
        ("d", "ABC", [1.0, 1.0, 1.0]),
    ]
    assert {r["text"] for r in impl.rank_reads(reads, 3)} == {"山河人", "山山人"}
    assert impl.rank_reads([("weak", "山河人", [0.1, 0.1, 0.1])], 3) == []


def test_blank_is_rejected(impl):
    assert impl.locate(np.zeros((220, 620, 3), np.uint8)) is None
    assert impl.locate(np.zeros((1, 1, 3), np.uint8)) is None


def test_fallback_and_read_direction(impl, monkeypatch, tmp_path):
    from server import app as api_module
    from server.plaque_detect import Line

    target = tmp_path / "data"
    target.mkdir()
    (target / "hanviet.csv").write_text(
        "char,hanviet,pinyin\n山,['sơn'],*\n水,['thủy'],*\n人,['nhân'],*\n",
        encoding="utf8",
    )
    (target / "traditional.json").write_text("{}", encoding="utf8")
    monkeypatch.setattr(api_module, "HERE", tmp_path)

    class Backend(FakeBackend):
        name = "mobile"
        reader = object()

    with TestClient(create_app(Backend(), PhienAmService({}))) as api:
        fallback = post(api, "plaque").json()
        assert fallback["plaque"]["status"] == "ocr_box"
        assert fallback["plaque"]["fallback_reason"] == "no_line"
        assert fallback["text"] == "饮河思源"
        assert len(post(api, "full").json()["boxes"]) == 3
        assert post(api, "plaque", "trai_sang_phai").json()["text"] == "源思河饮"
        manual = post(api, "plaque", roi="15,10,115,50").json()
        assert manual["roi"] == [15, 10, 115, 50]
        assert manual["boxes"][0]["points"][0] == [35, 26]
        assert manual["boxes"][0]["cx"] == 65
        assert manual["image_width"] == 160
        for bad in ["1,2", "0,0,200,99", "a,b,1,3", "0,0,2,2", "-1,2,90,56"]:
            assert post(api, "plaque", roi=bad).status_code == 422
        monkeypatch.setattr(Backend, "LAYOUT", Backend.LAYOUT[1:])
        fallback = post(api, "plaque").json()
        assert fallback["plaque"]["status"] == "no_line"
        assert fallback["text"] == post(api, "full").json()["text"]
        monkeypatch.setattr(
            impl,
            "locate",
            lambda im: Line(
                (4, 5, 144, 58),
                [(5, 6, 31, 45), (39, 6, 70, 48), (80, 6, 125, 51)],
                "dark",
                55,
                4,
            ),
        )

        class Stub:
            def predict(self, pic):
                return "山水人", [0.5, 0.98, 0.98]

        monkeypatch.setattr(
            impl, "variants", lambda im, line: [("color", None), ("negative", None)]
        )
        original = impl.read_plaque
        monkeypatch.setattr(
            impl, "read_plaque", lambda reader, im, strong: original(Stub(), im, strong)
        )
    with TestClient(create_app(Backend(), PhienAmService({}))) as api:
        rtl = post(api, "plaque").json()
        assert rtl["text"] == "人水山" and rtl["phien_am"] == "nhân thủy sơn"
        assert rtl["plaque"]["review"] == [2]
        assert rtl["boxes"][0]["points"][0] == [4, 5]
        ltr = post(api, "plaque", "trai_sang_phai").json()
        assert ltr["text"] == "山水人" and ltr["plaque"]["review"] == [0]


def test_strong_reader_checked_against_mobile(impl, monkeypatch):
    from server.plaque_detect import Line

    class Engine:
        def __init__(self, text):
            self.text = text

        def predict(self, pic):
            return self.text, [0.95] * len(self.text)

    monkeypatch.setattr(
        impl,
        "locate",
        lambda bgr: Line((5, 3, 145, 40), [(1, 2, 3, 4)] * 4, "dark", 50, 4),
    )
    monkeypatch.setattr(
        impl, "variants", lambda bgr, line: [("color", None), ("negative", None)]
    )
    mobile = Engine("山水天人")
    for alternative, expected in [
        ("山水天文", "山水天文"),
        ("天玄地黃", "山水天人"),
        ("山水天", "山水天人"),
    ]:
        boxes, details = impl.read_plaque(mobile, None, Engine(alternative))
        assert boxes[0]["text"] == expected
        assert boxes[0]["points"][2] == [145, 40]
        assert details["views"] == 3


def test_adjacent_strokes_trigger_abstention(impl):
    from server.plaque_detect import Line, _possible_truncation

    frame = np.full((100, 350, 3), 255, np.uint8)
    line = Line(
        (105, 20, 275, 78),
        [(110, 25, 150, 75), (170, 25, 210, 75), (230, 25, 270, 75)],
        "dark",
        120,
        4.0,
    )
    assert not _possible_truncation(frame, line, 1, 1)
    frame[30:70:4, 50:90] = 0
    frame[30:70, 50:90:6] = 0
    assert _possible_truncation(frame, line, 1, 1)

def test_prominent_box_priority():
    from server.ordering import prominent_box, sap_thu_tu

    def box(w, h, text):
        return {"points": [[0,0],[w,0],[w,h],[0,h]], "text": text}

    reject = [box(200,20,"ABC人"), box(10,90,"天地人"), box(90,20,"天地")]
    assert prominent_box(sap_thu_tu(reject)[0]) is None
    boxes, _ = sap_thu_tu(reject + [box(90,20,"天地人"), box(110,20,"山水天地")])
    assert prominent_box(boxes)["doc_text"] == "人地天"
