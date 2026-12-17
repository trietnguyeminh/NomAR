"""Fetch pinned public weights and lexicons. No user images are read or uploaded."""

import hashlib
import io
import json
import urllib.request
import zipfile
from pathlib import Path

from .build_unihan import build

DATA = Path(__file__).resolve().parent / "data"
HF = "https://huggingface.co/PaddlePaddle/PP-OCRv5_mobile_"
REC = HF + "rec_onnx/resolve/ed152b8b495f84de93cda5709d768548a9127622/"
DET = HF + "det_onnx/resolve/e6f4fa85f00e168c862bc462aebca69eef9b3d3d/"
HV = "https://raw.githubusercontent.com/ph0ngp/hanviet-pinyin-wordlist/b9923df92c8b55f013001390e37cddd35e986dc1/"
STRONG = "https://huggingface.co/PaddlePaddle/PP-OCRv5_server_rec_onnx/resolve/b70df217f4fd99d14f970bad092cebe7d74cc4d1/"
RESOURCES = {
    "medium/inference.yml": (
        "https://huggingface.co/PaddlePaddle/PP-OCRv6_medium_rec_onnx/resolve/50c7eacafc52fa7bcf4194e8cd08e46f8558504b/inference.yml",
        "991b700facf5b50a7de193468207d5f4255b538dde0d312ae3b7c7a9b6873129",
    ),
    "medium/inference.onnx": (
        "https://huggingface.co/PaddlePaddle/PP-OCRv6_medium_rec_onnx/resolve/50c7eacafc52fa7bcf4194e8cd08e46f8558504b/inference.onnx",
        "9c09abf0957f7968c7586464b7397b84ad2387a0497a351af40e9acc71b673ba",
    ),
    "small/inference.yml": (
        "https://huggingface.co/PaddlePaddle/PP-OCRv6_small_rec_onnx/resolve/b8f84f0b80c529de40b4fbb3544b84fa7233a513/inference.yml",
        "ab078671bb49f06228eadccd34f1bb501e157f7a047095ffb943ba81512c77d1",
    ),
    "small/inference.onnx": (
        "https://huggingface.co/PaddlePaddle/PP-OCRv6_small_rec_onnx/resolve/b8f84f0b80c529de40b4fbb3544b84fa7233a513/inference.onnx",
        "5435fd747c9e0efe15a96d0b378d5bd157e9492ed8fd80edf08f30d02fa24634",
    ),
    "strong/inference.onnx": (
        STRONG + "inference.onnx",
        "d9dc333c9c7b042c6dffb8e33d72b6f65c9c1d463d0a3c2f78174fea55e94752",
    ),
    "strong/inference.yml": (
        STRONG + "inference.yml",
        "2c719dba044c4e2228aef8ff92f5f575394d75d24c16de096a33b7cfd902f66d",
    ),
    "mobile/inference.onnx": (
        REC + "inference.onnx",
        "da72dc72ca4dc220df0dfde68c1dedc31c58d3e76a25871122e5056227d50092",
    ),
    "mobile/inference.yml": (
        REC + "inference.yml",
        "5dfeb2777f6d0db8177d8128a8acfcf6e6276dc4ac73ea3bf0dc06d6a5e85d8e",
    ),
    "det.onnx": (
        DET + "inference.onnx",
        "a431985659dc921974177a95adcfbb90fd9e51989a5e04d70d0b75f597b6e61d",
    ),
    "hanviet.csv": (
        HV + "hanviet.csv",
        "dd90d59db1265a47317477c9f741baeff7cb4dfed58d9a0c2be5f69b9ed14d66",
    ),
    "Unihan.zip": (
        "https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip",
        "4c93ea9c1f636451729a840978f1667a53886af37ba854fdcce109721c63d43e",
    ),
}


def traditional_map(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        rows = z.read("Unihan_Variants.txt").decode().splitlines()
    by_char = {}
    for row in rows:
        if not row.startswith("U+"):
            continue
        cp, key, choices = row.split("\t")
        if key in {"kJapaneseOldVariant", "kTraditionalVariant"}:
            ch = chr(int(cp.removeprefix("U+"), 16))
            for variant in choices.split():
                by_char.setdefault(ch, set()).add(
                    chr(int(variant.split("<")[0].removeprefix("U+"), 16))
                )
    return {c: next(iter(v)) for c, v in by_char.items() if len(v) == 1 and c not in v}


def setup(root=DATA):
    for name, (url, sha) in RESOURCES.items():
        dest = root / name
        dest.parent.mkdir(exist_ok=True, parents=True)
        if dest.exists():
            blob = dest.read_bytes()
        else:
            print("Downloading", name, flush=True)
            with urllib.request.urlopen(url, timeout=120) as r:
                blob = r.read()
        if hashlib.sha256(blob).hexdigest() != sha:
            raise ValueError(
                f"Unexpected SHA256 for {name}. Check source and local file."
            )
        if not dest.exists():
            dest.write_bytes(blob)
    unihan = (root / "Unihan.zip").read_bytes()
    for file, table in [
        ("unihan_vi.json", build(unihan)),
        ("traditional.json", traditional_map(unihan)),
    ]:
        path = root / file
        if not path.exists():
            path.write_text(json.dumps(table, ensure_ascii=False), encoding="utf-8")
    print("Ready:", root)


if __name__ == "__main__":
    setup()
