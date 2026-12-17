"""Phân loại chữ Hán và sắp thứ tự đọc.

Logic được chép từ cell server của `server/nom_ar_demo.ipynb` (hàm `sap_thu_tu`)
và bổ sung việc phân loại chữ Hán theo yêu cầu T1. Quy tắc sắp thứ tự giữ nguyên:

- `phai_sang_trai`: sắp theo (-cx, cy); khung ngang chủ yếu là chữ Hán thì đảo chuỗi
  trong khung (hoành phi đọc phải→trái, OCR trả chữ theo chiều trái→phải trong ảnh).
  Khung dọc và khung không phải chữ Hán (Latin, số) giữ nguyên chuỗi.
- `trai_sang_phai`: sắp theo (cy, cx); không đảo chuỗi.
"""

HUONG_HOP_LE = ("phai_sang_trai", "trai_sang_phai")

# Các khối chữ Hán (CJK Unified Ideographs, các phần mở rộng, CJK Compatibility Ideographs).
_KHOI_HAN = (
    (0x3400, 0x4DBF),    # Extension A
    (0x4E00, 0x9FFF),    # CJK Unified Ideographs
    (0xF900, 0xFAFF),    # CJK Compatibility Ideographs
    (0x20000, 0x2A6DF),  # Extension B
    (0x2A700, 0x2EBEF),  # Extension C–F
    (0x2EBF0, 0x2EE5F),  # Extension I
    (0x2F800, 0x2FA1F),  # CJK Compatibility Ideographs Supplement
    (0x30000, 0x323AF),  # Extension G–H
)


def la_han(ch):
    """True nếu `ch` (một ký tự) là chữ Hán."""
    cp = ord(ch)
    return any(lo <= cp <= hi for lo, hi in _KHOI_HAN)


def prominent_box(boxes):
    """Choose a horizontal Han line by polygon area per character, in image pixels."""
    def size(box):
        points = box["points"]
        double_area = sum(a[0]*b[1] - b[0]*a[1] for a,b in zip(points, points[1:]+points[:1]))
        return abs(double_area) / (2 * len(box["doc_text"]))

    eligible = [b for b in boxes if not b["doc"] and 3 <= len(b["doc_text"]) <= 8
                and all(map(la_han, b["doc_text"])) and size(b) > 0]
    return max(eligible, key=size, default=None)


def phan_lon_la_han(chuoi, nguong=0.5):
    """True nếu hơn `nguong` số ký tự không phải khoảng trắng là chữ Hán."""
    ky_tu = [c for c in chuoi if not c.isspace()]
    if not ky_tu:
        return False
    return sum(la_han(c) for c in ky_tu) / len(ky_tu) > nguong


def sap_thu_tu(boxes, huong="phai_sang_trai"):
    """Sắp các khung theo thứ tự đọc.

    `boxes`: danh sách dict có `points` (danh sách [x, y]) và `text`.
    Trả về `(danh_sach_khung_da_sap, chuoi_ghep)`. Mỗi khung mới có thêm
    `cx`, `cy`, `doc` (khung dọc), `la_han` (khung chủ yếu là chữ Hán) và `doc_text`.
    Không sửa các dict đầu vào.
    """
    if huong not in HUONG_HOP_LE:
        raise ValueError(f"huong không hợp lệ: {huong!r}")
    ds = []
    for b in boxes:
        xs = [p[0] for p in b["points"]]
        ys = [p[1] for p in b["points"]]
        ds.append({**b, "cx": sum(xs) / len(xs), "cy": sum(ys) / len(ys),
                   "doc": (max(ys) - min(ys)) > (max(xs) - min(xs)),
                   "la_han": phan_lon_la_han(b["text"])})
    if huong == "phai_sang_trai":
        ds.sort(key=lambda b: (-b["cx"], b["cy"]))
    else:
        ds.sort(key=lambda b: (b["cy"], b["cx"]))
    for b in ds:
        dao = huong == "phai_sang_trai" and not b["doc"] and b["la_han"]
        b["doc_text"] = b["text"][::-1] if dao else b["text"]
    return ds, "".join(b["doc_text"] for b in ds)
