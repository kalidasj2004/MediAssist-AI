"""Evaluate any TrOCR checkpoint on the held-out test split (real CER, WER, Exact Match)."""

from __future__ import annotations

import argparse
import csv
import json
import time
from pathlib import Path
from PIL import Image
import torch
from transformers import TrOCRProcessor, VisionEncoderDecoderModel

DATA_DIR = Path(__file__).resolve().parent / "data" / "rx_bd"


def levenshtein(a, b) -> int:
    if len(a) < len(b):
        return levenshtein(b, a)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a):
        curr = [i + 1]
        for j, cb in enumerate(b):
            curr.append(min(prev[j + 1] + 1, curr[j] + 1, prev[j] + (ca != cb)))
        prev = curr
    return prev[-1]


def evaluate(model_path: str, csv_path: Path, max_samples: int = 120) -> dict:
    device = "cuda" if torch.cuda.is_available() else "cpu"
    torch.set_num_threads(max(1, min(6, torch.get_num_threads())))

    processor = TrOCRProcessor.from_pretrained(model_path, local_files_only=True)
    model = VisionEncoderDecoderModel.from_pretrained(model_path, local_files_only=True).to(device)
    model.eval()

    with csv_path.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    # Deterministic evenly spaced slice if max_samples < len(rows)
    if max_samples and len(rows) > max_samples:
        step = len(rows) / float(max_samples)
        rows = [rows[int(i * step)] for i in range(max_samples)]

    total_chars = 0
    total_char_err = 0
    total_words = 0
    total_word_err = 0
    exact_matches = 0
    samples_preview = []

    t0 = time.time()
    with torch.no_grad():
        for idx, row in enumerate(rows):
            ref = row["label"].strip().lower()
            with Image.open(row["image_path"]) as im:
                img = im.convert("RGB")
            pixel_values = processor(images=img, return_tensors="pt").pixel_values.to(device)
            seq = model.generate(pixel_values, max_new_tokens=32)
            pred = processor.batch_decode(seq, skip_special_tokens=True)[0].strip().lower()

            c_err = levenshtein(list(ref), list(pred))
            ref_w, pred_w = ref.split(), pred.split()
            w_err = levenshtein(ref_w, pred_w)

            total_chars += max(len(ref), 1)
            total_char_err += c_err
            total_words += max(len(ref_w), 1)
            total_word_err += w_err
            if pred == ref:
                exact_matches += 1

            if idx < 12:
                samples_preview.append({"ref": row["label"], "pred": pred, "match": pred == ref})

    elapsed = round(time.time() - t0, 1)
    n = max(len(rows), 1)
    result = {
        "model_path": str(model_path),
        "split_file": str(csv_path.name),
        "samples_evaluated": len(rows),
        "device": device,
        "cer": round(total_char_err / max(total_chars, 1), 4),
        "wer": round(total_word_err / max(total_words, 1), 4),
        "exact_match_accuracy": round(exact_matches / n, 4),
        "elapsed_sec": elapsed,
        "sample_predictions": samples_preview,
    }
    print(json.dumps(result, indent=2))
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="microsoft/trocr-small-handwritten")
    parser.add_argument("--split", default="test", choices=["train", "validation", "test"])
    parser.add_argument("--max-samples", type=int, default=120)
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    csv_path = DATA_DIR / f"{args.split}.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"Missing {csv_path}. Run prepare_dataset.py first.")

    res = evaluate(args.model, csv_path, max_samples=args.max_samples)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(res, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
