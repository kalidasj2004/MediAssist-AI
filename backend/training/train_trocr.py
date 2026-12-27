"""Fine-tune microsoft/trocr-small-handwritten on Doctor's Handwritten Prescription BD.

Designed to run locally on CPU (16 GB RAM) by freezing the ViT encoder by default,
OR full end-to-end fine-tuning on GPU/Google Colab with `--full-finetune`.

Saves the best validation checkpoint to: backend/models/trocr-rx-finetuned/
"""

from __future__ import annotations

import argparse
import csv
import random
import time
from pathlib import Path
from PIL import Image, ImageEnhance
import torch
from torch.utils.data import DataLoader, Dataset
from transformers import TrOCRProcessor, VisionEncoderDecoderModel

BASE_MODEL = "microsoft/trocr-small-handwritten"
DATA_DIR = Path(__file__).resolve().parent / "data" / "rx_bd"
DEFAULT_OUT = Path(__file__).resolve().parents[1] / "models" / "trocr-rx-finetuned"


class RxWordDataset(Dataset):
    def __init__(self, csv_path: Path, processor: TrOCRProcessor, augment: bool = False, max_samples: int = 0):
        with csv_path.open("r", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        if max_samples and len(rows) > max_samples:
            rng = random.Random(42)
            rows = rng.sample(rows, max_samples)
        self.rows = rows
        self.processor = processor
        self.augment = augment

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, idx: int) -> dict:
        row = self.rows[idx]
        with Image.open(row["image_path"]) as im:
            img = im.convert("RGB")

        if self.augment:
            if random.random() < 0.45:
                img = img.rotate(random.uniform(-4.0, 4.0), fillcolor=(255, 255, 255))
            if random.random() < 0.45:
                img = ImageEnhance.Contrast(img).enhance(random.uniform(0.82, 1.22))
            if random.random() < 0.35:
                img = ImageEnhance.Brightness(img).enhance(random.uniform(0.88, 1.12))

        pixel_values = self.processor(images=img, return_tensors="pt").pixel_values.squeeze(0)
        labels = self.processor.tokenizer(
            row["label"].strip(),
            padding="max_length",
            max_length=24,
            truncation=True,
            return_tensors="pt",
        ).input_ids.squeeze(0)
        labels[labels == self.processor.tokenizer.pad_token_id] = -100
        return {"pixel_values": pixel_values, "labels": labels}


def train(args) -> None:
    device = "cuda" if torch.cuda.is_available() else "cpu"
    torch.set_num_threads(max(1, min(6, torch.get_num_threads())))
    print(f"Device: {device} | Base model: {BASE_MODEL}")

    processor = TrOCRProcessor.from_pretrained(BASE_MODEL, local_files_only=True)
    model = VisionEncoderDecoderModel.from_pretrained(BASE_MODEL, local_files_only=True).to(device)
    model.config.decoder_start_token_id = processor.tokenizer.cls_token_id
    model.config.pad_token_id = processor.tokenizer.pad_token_id
    model.config.eos_token_id = processor.tokenizer.sep_token_id
    model.config.vocab_size = model.config.decoder.vocab_size

    if not args.full_finetune:
        for p in model.encoder.parameters():
            p.requires_grad = False
        print("Frozen ViT encoder (fast decoder fine-tuning mode for CPU).")
    else:
        print("Full encoder + decoder fine-tuning mode enabled.")

    train_ds = RxWordDataset(DATA_DIR / "train.csv", processor, augment=True, max_samples=args.max_train)
    val_ds = RxWordDataset(DATA_DIR / "validation.csv", processor, augment=False, max_samples=args.max_val)
    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True, num_workers=0)
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False, num_workers=0)

    params = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(params, lr=args.lr, weight_decay=0.01)

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    best_val_loss = float("inf")

    for epoch in range(1, args.epochs + 1):
        t0 = time.time()
        model.train()
        running_loss = 0.0
        for step, batch in enumerate(train_loader, start=1):
            pv = batch["pixel_values"].to(device)
            labels = batch["labels"].to(device)
            optimizer.zero_grad()
            loss = model(pixel_values=pv, labels=labels).loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            optimizer.step()
            running_loss += float(loss.item())
            if step % 20 == 0 or step == len(train_loader):
                print(f"  Epoch {epoch}/{args.epochs} step {step}/{len(train_loader)} loss={loss.item():.4f}", flush=True)

        avg_train_loss = running_loss / max(len(train_loader), 1)

        model.eval()
        val_loss = 0.0
        with torch.no_grad():
            for batch in val_loader:
                pv = batch["pixel_values"].to(device)
                labels = batch["labels"].to(device)
                val_loss += float(model(pixel_values=pv, labels=labels).loss.item())
        avg_val_loss = val_loss / max(len(val_loader), 1)
        elapsed = round(time.time() - t0, 1)
        print(f"Epoch {epoch} done in {elapsed}s | train_loss={avg_train_loss:.4f} | val_loss={avg_val_loss:.4f}", flush=True)

        if avg_val_loss < best_val_loss:
            best_val_loss = avg_val_loss
            model.save_pretrained(str(out_dir))
            processor.save_pretrained(str(out_dir))
            print(f"  -> Saved new best checkpoint to {out_dir} (val_loss={best_val_loss:.4f})", flush=True)

    print(f"Training complete. Best val_loss={best_val_loss:.4f}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--epochs", type=int, default=2)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--lr", type=float, default=5e-5)
    parser.add_argument("--max-train", type=int, default=400, help="0 = use all 3,120 train images")
    parser.add_argument("--max-val", type=int, default=120, help="0 = use all 780 validation images")
    parser.add_argument("--full-finetune", action="store_true")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUT))
    args = parser.parse_args()
    train(args)


if __name__ == "__main__":
    main()
