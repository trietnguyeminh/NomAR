import io
from collections import Counter

from fastapi.testclient import TestClient
from PIL import Image

from server.app import create_app
from server.ocr_backend import FakeBackend, OCR_PROFILES, create_backend
from server.ordering import sap_thu_tu
from server.research_profiles import order_for_backend


def test_exp09_model_selection(monkeypatch):
    import server.ocr_backend as ob
    monkeypatch.setattr(ob, "PaddleBackend", lambda **kw: kw)
    assert create_backend({"NOMAR_OCR_BACKEND":"paddle","NOMAR_OCR_PROFILE":"exp09"})["ocr_profile"] == "exp09"
    assert create_backend({"NOMAR_OCR_BACKEND":"paddle"})["ocr_profile"] == "baseline"
    assert OCR_PROFILES["exp09"] == ("PP-OCRv6_medium_det", "PP-OCRv6_medium_rec")


def test_exp09_api_order_and_legacy_direction():
    class FixtureBackend(FakeBackend):
        ocr_profile = "exp09"
        def predict(self, bgr):
            def region(t,x,y):
                return {"text":t, "points":[[x,y],[x+20,y],[x+20,y+40],[x,y+40]],"score":.9}
            return [region("乙",104,50),region("甲",100,0),region("丁",54,50),region("𠀀",50,0)]
    backend=FixtureBackend()
    im=io.BytesIO()
    Image.new("RGB",(160,100),"white").save(im,"PNG")
    client=TestClient(create_app(backend))
    for direction in ("phai_sang_trai","trai_sang_phai"):
        response=client.post("/ocr",params={"huong":direction},files={"file":("sample.png",im.getvalue(),"image/png")})
        assert response.status_code==200
        d=response.json()
        assert d["mock"] is True and d["ocr_profile"]=="exp09"
        assert d["text"]=="".join(b["doc_text"] for b in d["boxes"])
        assert Counter(d["text"])==Counter("甲乙𠀀丁")
        if direction=="phai_sang_trai":
            assert d["text"]=="甲乙𠀀丁" and "reordered=True" in d["order_reason"]
        else:
            assert d["text"]==sap_thu_tu(backend.predict(None),direction)[1]
            assert d["order_reason"]=="original_order"
