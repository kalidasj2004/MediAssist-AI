"""Prepare the Doctor's Handwritten Prescription BD dataset (pure Python + Pillow).

Works with the official Kaggle / Mendeley Data ZIP or extracted folder — NO pyarrow
or pylance required (avoids Windows Application Control DLL blocks).

Dataset source (free download):
  - Kaggle:  https://www.kaggle.com/datasets/mamun1113/doctors-handwritten-prescription-bd-dataset
  - Mendeley Data: "Prescription Word Dataset for Machine Learning"
  - License: ODbL (Open Database License)
  - Splits preserved directly from the dataset (no data leakage):
      * Training:   3,120 PNG images + training_labels.csv
      * Validation:   780 PNG images + validation_labels.csv
      * Testing:      780 PNG images + testing_labels.csv

Usage:
  python prepare_dataset.py --source "C:/path/to/archive.zip"
  python prepare_dataset.py --source "C:/path/to/extracted_folder"
"""

from __future__ import annotations

import argparse
import csv
import shutil
import zipfile
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent / "data" / "rx_bd"

SPLIT_SPECS = [
    ("train", ["training_words", "train"], ["training_labels.csv", "train_labels.csv", "train.csv"]),
    ("validation", ["validation_words", "validation", "val"], ["validation_labels.csv", "val_labels.csv", "validation.csv"]),
    ("test", ["testing_words", "test"], ["testing_labels.csv", "test_labels.csv", "test.csv"]),
]


def _find_csv(root: Path, candidates: list[str]) -> Path | None:
    lower_set = {c.lower() for c in candidates}
    for p in root.rglob("*.csv"):
        if p.name.lower() in lower_set:
            return p
    return None


def _find_image_dir(root: Path, candidates: list[str], csv_path: Path) -> Path | None:
    lower_set = {c.lower() for c in candidates}
    # Check siblings of the CSV first
    for p in csv_path.parent.iterdir():
        if p.is_dir() and p.name.lower() in lower_set:
            return p
    for p in root.rglob("*"):
        if p.is_dir() and p.name.lower() in lower_set:
            return p
    return None


def export_split(root: Path, split_name: str, dir_candidates: list[str], csv_candidates: list[str]) -> int:
    csv_path = _find_csv(root, csv_candidates)
    if csv_path is None:
        print(f"[WARN] Could not find CSV for split '{split_name}' (looked for {csv_candidates})")
        return 0
    img_dir = _find_image_dir(root, dir_candidates, csv_path)
    if img_dir is None:
        print(f"[WARN] Could not find image folder for split '{split_name}' near {csv_path}")
        return 0

    out_csv = OUT_DIR / f"{split_name}.csv"
    out_img_dir = OUT_DIR / "images" / split_name
    out_img_dir.mkdir(parents=True, exist_ok=True)

    count = 0
    with csv_path.open("r", encoding="utf-8-sig", newline="") as fin, out_csv.open(
        "w", encoding="utf-8", newline=""
    ) as fout:
        reader = csv.DictReader(fin)
        writer = csv.DictWriter(fout, fieldnames=["image_path", "label", "generic_name"])
        writer.writeheader()
        for row in reader:
            lower_row = {(k or "").strip().upper(): (v or "").strip() for k, v in row.items()}
            fname = lower_row.get("IMAGE") or lower_row.get("FILENAME") or lower_row.get("IMAGE_PATH") or ""
            label = lower_row.get("MEDICINE_NAME") or lower_row.get("LABEL") or ""
            generic = lower_row.get("GENERIC_NAME") or ""
            if not fname or not label:
                continue
            src = img_dir / Path(fname).name
            if not src.exists():
                continue
            dst = out_img_dir / src.name
            if not dst.exists():
                shutil.copy2(src, dst)
            writer.writerow({"image_path": str(dst), "label": label, "generic_name": generic})
            count += 1

    print(f"[{split_name}] exported {count} images -> {out_csv}")
    return count


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, help="Path to Kaggle/Mendeley ZIP or extracted folder")
    args = parser.parse_args()

    src = Path(args.source).resolve()
    if not src.exists():
        raise FileNotFoundError(f"Source path not found: {src}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    work_root = src
    if src.is_file() and src.suffix.lower() == ".zip":
        extract_dir = OUT_DIR / "_raw_extracted"
        extract_dir.mkdir(parents=True, exist_ok=True)
        print(f"Extracting {src} -> {extract_dir} ...")
        with zipfile.ZipFile(src, "r") as zf:
            zf.extractall(extract_dir)
        work_root = extract_dir

    totals = {}
    for split_name, dir_cands, csv_cands in SPLIT_SPECS:
        totals[split_name] = export_split(work_root, split_name, dir_cands, csv_cands)

    print("Dataset preparation complete:", totals)


if __name__ == "__main__":
    main()
