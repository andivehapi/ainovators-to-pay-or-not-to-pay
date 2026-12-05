"""PaddleOCR transcripts of the scanned invoices, written to cache/ for the pipeline.

    make ocr-paddle                    # OCR every scan in data/train and data/test
    uv run python ocr/paddle_ocr.py --no-ocr data/train data/test   # text again from the boxes
    python ocr/paddle_ocr.py --device gpu:0 data/train data/test     # on an NVIDIA GPU

PaddleOCR 3.8 with the open PP-OCRv6 medium detection and recognition models (Apache-2.0).
Pages are rendered at 200 DPI with pypdfium2 (at most 4, like the pipeline). For each scan:

- cache/paddle/<key>.json: the raw result per page: texts, scores, boxes, polygons;
- cache/ocr/<key>.txt: the transcript the pipeline reads, built from the boxes by
  elsinore.paddle_lines (tilt removed, lines rebuilt, labels kept with their values).

<key> is the first 24 hex digits of the SHA-256 of the PDF, as for every cache of the
pipeline. PDFs with a text layer (80 characters or more, the pipeline's rule) are skipped:
the pipeline reads their text directly. A scan whose JSON exists is not OCR-ed again.

PaddlePaddle has no wheels for Python 3.14 yet, so the OCR runs in its own Python 3.12
environment (see the Makefile). Each worker is a separate process that is replaced after 20
invoices, because PaddleOCR's memory grows with every page (from 2.5 to almost 4 GB).

On a GPU (`--device gpu:0`, with paddlepaddle-gpu instead of paddlepaddle) a scan took 0.77 s
on one NVIDIA L40S, with 6.9 GB of GPU memory per worker, and the same transcripts as on the CPU
for 158 of the 182 test scans (the rest differ mostly in spacing).
"""

import argparse
import hashlib
import json
import os
import sys
import time
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from elsinore import paddle_lines

CACHE = ROOT / "cache"
MIN_TEXT_CHARS = 80  # as in elsinore.documents: less text than this means a scan or a photo
MAX_PAGES = 4
SCALE = 200 / 72  # 200 DPI

_engine = None


def key_of(pdf):
    return hashlib.sha256(pdf.read_bytes()).hexdigest()[:24]


def is_scan(pdf):
    from pypdf import PdfReader

    try:
        text = "\n\n".join((p.extract_text() or "") for p in PdfReader(str(pdf)).pages).strip()
    except Exception:  # noqa: BLE001 - a broken PDF is treated like a scan, as in the pipeline
        text = ""
    return len(text) < MIN_TEXT_CHARS


def engine():
    global _engine
    if _engine is None:
        os.environ.setdefault("PADDLE_PDX_MODEL_SOURCE", "BOS")
        os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
        from paddleocr import PaddleOCR

        # With paddleocr 3.8.0, lang="de" loads PP-OCRv6_medium_det and PP-OCRv6_medium_rec.
        _engine = PaddleOCR(
            lang="de",
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False,
            cpu_threads=4,
            **({"device": os.environ["OCR_DEVICE"]} if os.environ.get("OCR_DEVICE") else {}),
        )
    return _engine


def raw_pages(pdf):
    """PaddleOCR's result for every page: what cache/paddle/<key>.json holds."""
    import numpy as np
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(str(pdf))
    pages = []
    for i in range(min(len(doc), MAX_PAGES)):
        img = np.array(doc[i].render(scale=SCALE).to_pil().convert("RGB"))
        res = engine().predict(img)[0]
        pages.append(
            {
                "size": [int(img.shape[1]), int(img.shape[0])],
                "texts": list(res["rec_texts"]),
                "scores": [round(float(s), 4) for s in res["rec_scores"]],
                "boxes": [[int(v) for v in b] for b in res["rec_boxes"]],
                "polys": [[[int(x), int(y)] for x, y in p] for p in res["rec_polys"]],
            }
        )
    return pages


def ocr_one(pdf):
    """OCR one scan into cache/paddle/<key>.json (written whole or not at all)."""
    target = CACHE / "paddle" / f"{key_of(pdf)}.json"
    if target.exists():
        return pdf.stem, 0.0
    start = time.time()
    pages = raw_pages(pdf)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(pages))
    tmp.rename(target)
    return pdf.stem, time.time() - start


def write_transcript(pdf):
    key = key_of(pdf)
    raw = CACHE / "paddle" / f"{key}.json"
    if not raw.exists():
        return False
    (CACHE / "ocr" / f"{key}.txt").write_text(paddle_lines.transcript(json.loads(raw.read_text())))
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folders", nargs="+", type=Path, help="folders with invoice PDFs")
    parser.add_argument("--workers", type=int, default=3, help="OCR processes (about 3 GB each)")
    parser.add_argument("--no-ocr", action="store_true", help="only rebuild the transcripts")
    parser.add_argument(
        "--device", help='PaddlePaddle device, for example "gpu:0" (default: the CPU)'
    )
    args = parser.parse_args()
    if args.device:
        os.environ["OCR_DEVICE"] = args.device  # the worker processes inherit it

    pdfs = sorted(p for folder in args.folders for p in folder.rglob("*.pdf"))
    scans = [p for p in pdfs if is_scan(p)]
    print(f"{len(pdfs)} PDFs, {len(scans)} scans", flush=True)
    (CACHE / "paddle").mkdir(parents=True, exist_ok=True)
    (CACHE / "ocr").mkdir(parents=True, exist_ok=True)

    if not args.no_ocr:
        todo = [p for p in scans if not (CACHE / "paddle" / f"{key_of(p)}.json").exists()]
        print(f"{len(todo)} scans to OCR with {args.workers} workers", flush=True)
        with Pool(args.workers, maxtasksperchild=20) as pool:
            for n, (stem, seconds) in enumerate(pool.imap_unordered(ocr_one, todo), 1):
                print(f"{n}/{len(todo)} {stem} {seconds:.1f}s", flush=True)

    written = sum(write_transcript(p) for p in scans)
    print(f"{written} transcripts written to {CACHE / 'ocr'}", flush=True)


if __name__ == "__main__":
    main()
