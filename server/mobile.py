"""Small CPU backend for local snapshots. Uses official PP-OCRv5 Mobile ONNX weights."""

import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image

from .plaque_rec import Reader


def _regions(prob, shape):
    """DB-style masks. Expand a fitted rectangle and undo the detector resize."""
    H, W = shape
    contours, _ = cv2.findContours(
        (prob > 0.3).astype("uint8"), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE
    )
    for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:400]:
        (x, y), (w, h), angle = cv2.minAreaRect(contour)
        if min(w, h) < 3:
            continue
        bx, by, bw, bh = cv2.boundingRect(contour)
        mask = np.zeros((bh, bw), np.uint8)
        cv2.fillPoly(mask, [contour - (bx, by)], 1)
        if cv2.mean(prob[by : by + bh, bx : bx + bw], mask)[0] < 0.6:
            continue
        pad = 1.5 * w * h / (2 * (w + h))
        pts = cv2.boxPoints(((x, y), (w + 2 * pad, h + 2 * pad), angle))
        pts = pts * np.array([W / prob.shape[1], H / prob.shape[0]], dtype=np.float32)
        pts = np.clip(pts, [0, 0], [W - 1, H - 1]).astype("float32")
        left, right = np.split(pts[np.argsort(pts[:, 0])], 2)
        tl, bl = left[np.argsort(left[:, 1])]
        tr, br = right[np.argsort(right[:, 1])]
        corners = np.float32([tl, tr, br, bl])
        if abs(cv2.contourArea(corners)) > 20:
            yield corners


class MobileBackend:
    name = "mobile"
    mock = False

    def __init__(self, root):
        self.reader = Reader(root / "mobile")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 3
        opts.inter_op_num_threads = 1
        opts.log_severity_level = 3
        self.det = ort.InferenceSession(
            str(root / "det.onnx"),
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )

    def info(self):
        return {
            "backend": self.name,
            "mock": False,
            "actual_device": "cpu",
            "device_label": "ONNX CPU",
            "models": {
                "detection": "PP-OCRv5_mobile_det",
                "recognition": "PP-OCRv5_mobile_rec",
            },
        }

    def predict(self, bgr, proposals=None):
        h, w = bgr.shape[:2]
        factor = min(2.0, 960 / max(w, h))
        size = tuple(max(32, round(v * factor / 32) * 32) for v in (w, h))
        x = cv2.resize(bgr, size).astype("float32") / 255.0
        x -= (0.485, 0.456, 0.406)
        x /= (0.229, 0.224, 0.225)
        prob = self.det.run(
            None, {self.det.get_inputs()[0].name: x.transpose(2, 0, 1)[None]}
        )[0][0, 0]
        result = []
        for pts in _regions(prob, (h, w)):
            width, height = (
                round(float(np.linalg.norm(pts[0] - p))) for p in (pts[1], pts[3])
            )
            if min(width, height) < 4:
                continue
            scale = min(1.0, 1280 / max(width, height))
            width, height = max(4, round(scale * width)), max(4, round(scale * height))
            dst = np.float32(
                [[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]]
            )
            img = cv2.warpPerspective(
                bgr,
                cv2.getPerspectiveTransform(pts, dst),
                (width, height),
                borderMode=cv2.BORDER_REPLICATE,
            )
            if height >= 1.5 * width:
                img = np.rot90(img)
            text, scores = self.reader.predict(Image.fromarray(img[:, :, ::-1]))
            if proposals is not None:
                # Even a poor first transcription can have a useful polygon.
                proposals.append({"points": pts.tolist(), "text": text})
            if scores and np.mean(scores) >= 0.5:
                result.append(
                    {
                        "points": pts.tolist(),
                        "text": text,
                        "score": round(float(np.mean(scores)), 4),
                    }
                )
            if len(result) >= 40:
                break
        return result
