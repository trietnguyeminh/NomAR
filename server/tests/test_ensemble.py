"""Deterministic ensemble decisions without loading weights."""
import pytest

pytest.importorskip("cv2")
import numpy as np
from server.ensemble import combine, refine


def vote(name, text, score=0.9):
    return {"model": name, "text": text, "scores": [score]*len(text)}


def test_new_character_needs_two_votes():
    assert combine("天地人", [vote("medium", "天山人"), vote("small", "天山人")])[0] == "天山人"
    assert combine("天地人", [vote("medium", "天山人"), vote("medium", "天山人")])[0] == "天地人"
    assert combine("天地人", [vote("medium", "天山人"), vote("small", "天山人", 0.15)])[0] == "天地人"


def test_independent_positions_and_ambiguous_lengths():
    chosen, _, flags = combine("天地人", [vote("medium", "天水平"), vote("small", "山水人")])
    assert chosen == "天水人" and flags == [0,1,2]
    assert combine("", [vote("medium", "山水人"), vote("small", "天山水人")]) is None
    assert combine("", [vote("small", "1234"), vote("medium", "寺")]) is None
    assert combine("", [vote("medium", "天地人"), vote("small", "山水天")]) is None


def test_manual_whole_row_and_direction():
    class Model:
        def predict(self, im):
            assert im.size == (110, 32)
            return "人地天", [.95, .97, .80]
    image = np.zeros((32,110,3), np.uint8)
    models = {"medium": Model(), "small": Model()}
    for direction, expected in [("phai_sang_trai","天地人"), ("trai_sang_phai","人地天")]:
        boxes, text, d = refine(models, image, [], "", {"status":"no_line"}, direction, True)
        assert text == expected == boxes[0]["doc_text"]
        assert d["ensemble"]["reads"][0]["text"] == text
        assert boxes[0]["points"][2] == [110, 32]
        assert d["status"] == "voted"
    boxes, text, d = refine(models, image, [], "", {"status":"no_line"}, direction, False)
    assert not boxes and not text and d["ensemble"]["reason"] == "no_region"
