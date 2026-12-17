import io
from collections import Counter

from fastapi.testclient import TestClient
from PIL import Image

from server.app import create_app
from server.ocr_backend import FakeBackend
from server.ordering import sap_thu_tu
from server.research_profiles import columns_relaxed, PROFILES


def region(text, x, y):
    return {"text": text, "points": [[x,y],[x+20,y],[x+20,y+40],[x,y+40]], "score": .9}


def test_frozen_columns_preserve_text_and_regions():
    raw = [region("乙",104,50),region("甲",100,0),region("丁",54,50),region("𠀀",50,0)]
    before, old = sap_thu_tu(raw)
    after, new, reason = columns_relaxed(raw, sap_thu_tu)
    assert old == "乙甲丁𠀀"
    assert new == "甲乙𠀀丁"
    assert Counter(old) == Counter(new) and len(before) == len(after) == len(raw)
    assert "reordered=True" in reason
    assert all("doc_text" not in b for b in raw)


def test_api_profiles_and_legacy_contract():
    client = TestClient(create_app(FakeBackend()))
    im = io.BytesIO()
    Image.new("RGB",(160,100),"white").save(im,"PNG")
    def post(profile=None, huong="phai_sang_trai"):
        params={"huong":huong}
        if profile is not None: params["profile"]=profile
        return client.post("/ocr",params=params,files={"file":("a.png",im.getvalue(),"image/png")})
    assert client.get("/info").json()["profiles"] == list(PROFILES)
    for p in PROFILES:
        r=post(p)
        assert r.status_code==200
        d=r.json()
        assert d["profile"]==p and d["mock"] is True and d["models"] is None
        assert (d["image_width"],d["image_height"])==(160,100)
        assert "".join(b["doc_text"] for b in d["boxes"])==d["text"]
    assert post().json()["profile"]=="baseline"
    assert post("missing").status_code==422
    assert post("book","trai_sang_phai").status_code==422


def test_launcher_book_default_does_not_remove_baseline(monkeypatch):
    monkeypatch.setenv("NOMAR_DEFAULT_PROFILE", "book")
    client = TestClient(create_app(FakeBackend()))
    im = io.BytesIO()
    Image.new("RGB", (160,100), "white").save(im, "PNG")
    def send(params):
        return client.post("/ocr", params=params, files={"file": ("a.png", im.getvalue(), "image/png")})
    assert client.get("/info").json()["default_profile"] == "book"
    assert send({}).json()["profile"] == "book"
    assert send({"profile":"baseline"}).json()["profile"] == "baseline"
    assert send({"profile":"plaque"}).json()["profile"] == "plaque"
    assert send({"huong":"trai_sang_phai"}).status_code == 422
