"""Shared helpers for the RAPTOR detection scripts."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "datasets.yaml"
RAW_DIR = ROOT / "data" / "raw"
MERGED_DIR = ROOT / "data" / "merged"
RESULTS_DIR = ROOT / "results"

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def merge_report_path(data_dir: Path) -> Path:
    """results/merge_report.md for data/merged, results/merge_report_<folder>.md for any other merged folder."""
    data_dir = Path(data_dir).resolve()
    if data_dir == MERGED_DIR.resolve():
        return RESULTS_DIR / "merge_report.md"
    return RESULTS_DIR / f"merge_report_{data_dir.name}.md"


def load_config(path: Path = CONFIG_PATH) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def read_names(data_yaml: Path) -> list:
    """Return class names from a YOLO data.yaml (names may be a list or a dict)."""
    with open(data_yaml, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    names = data.get("names", [])
    if isinstance(names, dict):
        names = [names[k] for k in sorted(names, key=int)]
    return [str(n) for n in names]


def find_split_dirs(dataset_dir: Path) -> dict:
    """Map our split names (train/val/test) to the dataset's image folders.

    Supports the Roboflow layout (train/images, valid/images, test/images).
    """
    splits = {}
    for ours, candidates in {"train": ["train"], "val": ["valid", "val"], "test": ["test"]}.items():
        for c in candidates:
            img_dir = dataset_dir / c / "images"
            if img_dir.is_dir():
                splits[ours] = img_dir
                break
    return splits
