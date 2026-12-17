import pytest
from fastapi.testclient import TestClient

from server.app import create_app
from server.meaning import ENTRIES, load_entries, lookup
from server.ocr_backend import FakeBackend
from server.phien_am_service import PhienAmService


def test_forms_and_kind():
    assert lookup("  佛日增辉 ") == lookup("佛日增輝")
    assert lookup("華嚴寺")["kind"] == "name"
    assert lookup("大雄宝殿")["kind"] == "hall"
    assert lookup("飲水思源")["vi"] == "Uống nước nhớ nguồn."
    for form in ENTRIES:
        assert lookup(form) == lookup(lookup(form)["headword"])


@pytest.mark.parametrize("text", ["", "華麗寺", "源思水飲", "123佛日增輝", "佛日 增輝", "𠀀", "戒定慧?"])
def test_no_guess(text):
    assert lookup(text) is None


def test_duplicate(tmp_path):
    f = tmp_path / "bad.txt"
    f.write_text("甲|name|a\n乙 甲|name|b", encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate"):
        load_entries(f)


def test_manual_lookup():
    with TestClient(create_app(FakeBackend(), PhienAmService({}))) as client:
        def ask(text):
            return client.get("/meaning", params={"text": text})
        assert ask("佛光普照").json()["meaning"] == lookup("佛光普照")
        assert ask("佛光").json() == {"meaning": None}
        assert ask("字" * 129).status_code == 422
