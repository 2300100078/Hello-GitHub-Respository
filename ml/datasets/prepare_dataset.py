"""Prepare either the offline proxy corpus or a folder of real labelled audio.

Real metadata CSV columns: path,label
Accepted labels: genuine/bonafide/real and synthetic/spoof/fake.
Paths may be relative to the CSV file.
"""

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ml" / "datasets"))

from synthesize import build_proxy_dataset  # noqa: E402


def load_labelled_csv(metadata_path):
    metadata_path = Path(metadata_path)
    items = []
    with metadata_path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            label = row["label"].strip().lower()
            if label in {"genuine", "bonafide", "real"}:
                normalized = "genuine"
            elif label in {"synthetic", "spoof", "fake"}:
                normalized = "synthetic"
            else:
                raise ValueError(f"Unrecognised label '{row['label']}'.")
            audio_path = Path(row["path"])
            if not audio_path.is_absolute():
                audio_path = metadata_path.parent / audio_path
            items.append((audio_path, normalized))
    if not items:
        raise ValueError("The metadata file has no rows.")
    return items


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(ROOT / "ml" / "datasets" / "proxy_wavs"))
    parser.add_argument("--per-class", type=int, default=80)
    parser.add_argument("--metadata", default="")
    args = parser.parse_args()
    if args.metadata:
        items = load_labelled_csv(args.metadata)
        print(f"Loaded {len(items)} labelled files from {args.metadata}.")
        return
    _rows, metadata = build_proxy_dataset(args.out, per_class=args.per_class)
    print(f"Wrote proxy dataset metadata to {metadata}.")


if __name__ == "__main__":
    main()
