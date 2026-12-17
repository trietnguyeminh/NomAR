import pytest
import numpy as np

pytest.importorskip('cv2')
from server.hybrid import corners, rectify, predict


class Model:
    def __init__(self, text, score):
        self.value = text, [score]*len(text)

    def predict(self, image):
        return self.value


def test_skip_server_on_clear_medium():
    result, review, reads = predict(Model('人天山', .92), lambda: pytest.fail(), None, True)
    assert result == '山天人' and not review and len(reads) == 1


def test_server_needs_margin():
    primary = Model('山天人', .73)
    for score, expected in [(.8, '山天人'), (.94, '水天人')]:
        result, review, reads = predict(primary, lambda: Model('水天人', score), None, False)
        assert result == expected and 0 in review and len(reads) == 2


@pytest.mark.parametrize('points', [
    [0, 0, 100, 50, 100, 0, 0, 50],
    [0, 0, 101, 0, 100, 50, 0, 50],
    [0, 0, 100, 0, 100, 3, 0, 3],
])
def test_invalid_quad(points):
    with pytest.raises(ValueError):
        corners(points, 100, 50)


def test_perspective():
    pts = corners([10, 10, 93, 2, 88, 35, 12, 45], 100, 50)
    bgr = np.zeros((50, 100, 3), dtype=np.uint8)
    bgr[2, 93, 2] = 255
    image = rectify(bgr, pts)
    assert image.getpixel((image.width-1, 0)) == (255, 0, 0)


def test_regions_exclude_invalid_and_vertical_but_keep_weak_reads():
    from server.hybrid import region_options
    boxes = [
        dict(points=[[1, 2], [40, 2], [40, 19], [1, 19]], text=""),
        dict(points=[[0, 0], [28, 0], [28, 70], [0, 70]], text="文字"),
        dict(points=[[0, 0], [50, 0], [50, 4], [0, 4]], text="文字"),
        dict(points=[[0, 0], [68, 0], [68, 33], [0, 33]], text="寺恩國"),
    ]
    items = region_options(boxes, 80, 80, "phai_sang_trai")
    assert [x["preview"] for x in items] == ["國恩寺", ""]
    for item in items:
        corners(item["roi"], 80, 80)


def test_review_confidence_and_disagreement():
    from server.hybrid import review_options

    class Pronounce:
        def __call__(self, text):
            return text, 1

        def choices(self, ch):
            return [ch]

    info = {"reads": [{"text":"國思寺", "scores":[.8,.91,.7]},
                      {"text":"國恩寺", "scores":[.99,.4,.9]}]}
    review_options(info, Pronounce())
    chars = info["reads"][0]["characters"]
    assert [c["low"] for c in chars] == [False, False, True]
    assert [c["different"] for c in chars] == [False, True, False]
    info["reads"][1]["text"] = "國寺"
    review_options(info, Pronounce())
    assert all(c["different"] for row in info["reads"] for c in row["characters"])
