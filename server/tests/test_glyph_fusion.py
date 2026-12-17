import pytest

pytest.importorskip("cv2")
from PIL import Image, ImageDraw
from server.glyph_fusion import boundaries, fuse, decide


def sample():
    im = Image.new("RGB", (144, 48), "white")
    pen = ImageDraw.Draw(im)
    for x in (6, 54, 102):
        pen.rectangle((x, 6, x+32, 42), fill="black")
    return im


class Fixed:
    def __init__(self, ch):
        self.ch = ch

    def predict(self, crop):
        assert 30 <= crop.width <= 65
        return self.ch, [.94] * len(self.ch)


def test_gutters_and_unusable_layouts():
    left, a, b, right = boundaries(sample(), 3)
    assert left == 0 and right == 144
    assert 38 < a < 54 and 86 < b < 102
    assert not boundaries(Image.new("RGB", (130, 40)), 3)
    assert not boundaries(Image.new("RGB", (30, 80)), 3)


@pytest.mark.parametrize("rtl", [True, False])
def test_isolated_agreement_changes_only_uncertain_position(rtl):
    rows = [dict(model="medium", text="山水寺", scores=[.3, .99, .93])]
    result = fuse(sample(), "山水寺", rows, rtl, Fixed("天"), lambda: Fixed("天"))
    cuts = boundaries(sample(), 3)
    assert result[0]["span"] == (cuts[-2:] if rtl else cuts[:2])
    assert result[1]["isolated"] == {}
    assert rows[-1]["text"] == "天水寺"
    assert rows[0]["text"] == "山水寺"


def test_no_index_vote_from_shorter_line_or_non_han():
    rows = [dict(model="medium", text="山水寺", scores=[.21, .93, .95]),
            dict(model="server", text="天寺", scores=[.98,.95])]
    fuse(sample(), "山水寺", rows, False, Fixed("天"), lambda: Fixed("A"))
    assert len(rows) == 2
    assert not fuse(sample(), "XXX", rows, True, Fixed("天"), lambda: Fixed("天"))


def test_conflicting_evidence_and_high_confidence_are_preserved():
    assert decide("山", {"medium": ("山", .9)},
                  {"medium": ("天", .92), "server": ("天", .97)}) is None
    rows = [dict(model="medium", text="山水寺", scores=[.98]*3)]
    fuse(sample(), "山水寺", rows, True, Fixed("天"), lambda: pytest.fail())
    assert len(rows) == 1


def test_observed_traditional_form_requires_both_crops():
    prior = {"medium": ("学", .85)}
    agree = {"medium": ("學", .82), "server": ("學", .81)}
    assert decide("学", prior, agree)[1] == "學"
    assert decide("学", prior, dict(agree, server=("字", .92))) is None


def test_shared_bad_cut_and_unresolved_disagreement_cannot_override_line():
    assert decide("山", {"medium": ("山", .45), "server": ("山", .52)},
                  {"medium": ("川", .99), "server": ("川", .99)}) is None
    assert decide("山", {"medium": ("山", .45), "server": ("川", .89)},
                  {"medium": ("川", .94), "server": ("山", .6)}) is None


def test_two_weak_conflicting_lines_require_two_supporting_crops():
    prior = {"medium": ("日", .22), "server": ("白", .25)}
    pair = {"medium": ("目", .74), "server": ("目", .58)}
    assert decide("日", prior, pair)[1] == "目"
    assert decide("日", prior, dict(pair, server=("田", .6))) is None
    assert decide("日", dict(prior, medium=("日", .67)), pair) is None
