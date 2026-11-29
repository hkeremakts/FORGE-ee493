"""Merge all downloaded datasets into one YOLO dataset with our class list.

- Remaps every source class to person / rc_car / rover (or drops it).
- Converts polygon labels to boxes if a dataset was exported with segmentation labels.
- Keeps each dataset's own train/val/test split; carves 10 % of train as val if missing.
- Caps training images per dataset with max_train.
- Writes data/merged/raptor.yaml and results/merge_report.md.

Usage:
    python scripts/merge_datasets.py --dry-run   # only print the class mapping, change nothing
    python scripts/merge_datasets.py             # build data/merged (refuses if it exists)
    python scripts/merge_datasets.py --clean     # delete data/merged first, then rebuild
"""
import argparse
import random
import shutil
from collections import Counter, defaultdict

import yaml

from common import IMAGE_EXTS, MERGED_DIR, RAW_DIR, RESULTS_DIR, find_split_dirs, load_config, read_names

KEYWORDS = [  # checked in this order; first match wins
    ("rover", ["turtlebot", "robomaster", "rover", "robot", "agv"]),
    ("rc_car", ["rc", "racecar", "car", "vehicle", "toy"]),
    ("person", ["person", "people", "human", "pedestrian", "man", "woman"]),
]


def guess(src_name: str, dataset_name: str, n_classes: int):
    s = src_name.lower().replace("-", "_").replace(" ", "_")
    tokens = set(s.split("_")) | {s}
    for target, words in KEYWORDS:
        if any(w in tokens or (len(w) > 3 and w in s) for w in words):
            return target
    if n_classes == 1:  # single-class dataset with an unhelpful name: use the dataset name
        for target in ("person", "rc_car", "rover"):
            if dataset_name.startswith(target):
                return target
    return None


def normalize_map(ds_name: str, raw: dict) -> dict:
    """Turn the YAML `map:` keys into strings so they can match the class names.

    YAML reads unquoted keys like 0 or 1 as integers, and yes/no/on/off/true/false
    as booleans. Integers are converted back safely; booleans and null cannot be
    (both "no" and "false" become False), so those must be quoted in the config.
    """
    explicit = {}
    for k, v in (raw or {}).items():
        if isinstance(k, bool) or k is None:
            raise ValueError(f"{ds_name}: map key {k!r} was read by YAML as a boolean/null. "
                             f"Put the class name in quotes in config/datasets.yaml, e.g. 'no': rover")
        explicit[str(k)] = v
    return explicit


def build_mapping(ds_cfg: dict, names: list, classes: list):
    explicit = normalize_map(ds_cfg["name"], ds_cfg.get("map"))
    unused = sorted(set(explicit) - set(names))  # map keys that match no source class (typo?)
    mapping, source = {}, {}
    for i, n in enumerate(names):
        if n in explicit:
            t, how = explicit[n], "config"
        else:
            t, how = guess(n, ds_cfg["name"], len(names)), "guess"
        if t is not None and t not in classes:
            raise ValueError(f"{ds_cfg['name']}: target '{t}' is not in classes {classes}")
        mapping[i] = None if t is None else classes.index(t)
        source[n] = (t, how)
    return mapping, source, unused


def clip01(v: float) -> float:
    return min(1.0, max(0.0, v))


def convert_line(line: str, mapping: dict):
    parts = line.split()
    if len(parts) < 5:
        return None
    cls = mapping.get(int(float(parts[0])))
    if cls is None:
        return None
    vals = [float(v) for v in parts[1:]]
    if len(vals) == 4:
        x, y, w, h = vals
        x0, x1, y0, y1 = x - w / 2, x + w / 2, y - h / 2, y + h / 2
    else:  # polygon: x1 y1 x2 y2 ... -> bounding box
        xs, ys = vals[0::2], vals[1::2]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    # Clip to the image: Ultralytics rejects the whole image if any coordinate is outside 0..1.
    x0, x1, y0, y1 = clip01(x0), clip01(x1), clip01(y0), clip01(y1)
    x, y, w, h = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
    if w <= 0 or h <= 0:
        return None
    return f"{cls} {x:.6f} {y:.6f} {w:.6f} {h:.6f}"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--clean", action="store_true")
    args = p.parse_args()

    cfg = load_config()
    classes = cfg["classes"]
    rng = random.Random(cfg.get("seed", 0))

    datasets = []
    if cfg.get("coco_person", {}).get("enabled", True):
        datasets.append({"name": cfg["coco_person"]["name"], "map": {"person": "person"},
                         "max_train": None, "has_person_labels": True})
    datasets += cfg.get("roboflow", [])

    if not args.dry_run:
        if MERGED_DIR.exists():
            if not args.clean:
                raise SystemExit(f"{MERGED_DIR} already exists. Use --clean to rebuild it.")
            shutil.rmtree(MERGED_DIR)
        for s in ("train", "val", "test"):
            (MERGED_DIR / "images" / s).mkdir(parents=True, exist_ok=True)
            (MERGED_DIR / "labels" / s).mkdir(parents=True, exist_ok=True)

    report = ["# Merge report", "", f"Classes: {classes}", ""]
    totals = defaultdict(Counter)   # split -> class counts
    img_totals = defaultdict(Counter)  # dataset -> split image counts
    warnings = []

    for ds in datasets:
        name = ds["name"]
        d = RAW_DIR / name
        yaml_path = d / "data.yaml"
        if not yaml_path.exists():
            warnings.append(f"{name}: not downloaded (no data.yaml), skipped")
            continue
        names = read_names(yaml_path)
        mapping, source, unused = build_mapping(ds, names, classes)
        for k in unused:
            warnings.append(f"{name}: map key '{k}' matches no source class {names} – typo?")
            print(f"  WARNING: map key {k!r} matches no source class – typo?")

        print(f"\n=== {name} ===")
        report += [f"## {name}", "", "| Source class | Target | How |", "|---|---|---|"]
        for n, (t, how) in source.items():
            print(f"  {n!r:<30} -> {t if t else 'DROPPED':<8} ({how})")
            report.append(f"| {n} | {t if t else 'dropped'} | {how} |")
            if t is None:
                warnings.append(f"{name}: class '{n}' is dropped – check this is intended")
        report.append("")

        splits = find_split_dirs(d)
        if "train" not in splits:
            warnings.append(f"{name}: no train split found, skipped")
            continue

        files = {s: sorted(f for f in splits[s].iterdir() if f.suffix.lower() in IMAGE_EXTS) for s in splits}
        if "val" not in files:  # carve 10 % of train as val
            rng.shuffle(files["train"])
            k = max(1, len(files["train"]) // 10)
            files["val"], files["train"] = files["train"][:k], files["train"][k:]
            warnings.append(f"{name}: no val split, used 10 % of train ({k} images)")
        cap = ds.get("max_train")
        if cap and len(files["train"]) > cap:
            rng.shuffle(files["train"])
            files["train"] = sorted(files["train"][:cap])

        for split, imgs in files.items():
            for img in imgs:
                lbl = img.parent.parent / "labels" / (img.stem + ".txt")
                lines = []
                if lbl.exists():
                    for line in lbl.read_text(encoding="utf-8").splitlines():
                        out = convert_line(line, mapping)
                        if out:
                            lines.append(out)
                            totals[split][classes[int(out.split()[0])]] += 1
                img_totals[name][split] += 1
                if args.dry_run:
                    continue
                stem = f"{name}__{img.stem}"
                shutil.copy2(img, MERGED_DIR / "images" / split / (stem + img.suffix.lower()))
                (MERGED_DIR / "labels" / split / (stem + ".txt")).write_text("\n".join(lines), encoding="utf-8")

    report += ["## Images per dataset", "", "| Dataset | train | val | test |", "|---|---|---|---|"]
    for name, c in img_totals.items():
        report.append(f"| {name} | {c['train']} | {c['val']} | {c['test']} |")
    report += ["", "## Boxes per class", "", "| Split | " + " | ".join(classes) + " |",
               "|---|" + "---|" * len(classes)]
    for split in ("train", "val", "test"):
        report.append(f"| {split} | " + " | ".join(str(totals[split][c]) for c in classes) + " |")
    if warnings:
        report += ["", "## Warnings", ""] + [f"- {w}" for w in warnings]

    print("\n" + "\n".join(report[report.index("## Images per dataset"):]))

    if not args.dry_run:
        data_yaml = {"path": MERGED_DIR.as_posix(), "train": "images/train", "val": "images/val",
                     "names": {i: c for i, c in enumerate(classes)}}
        if img_totals and any(c["test"] for c in img_totals.values()):
            data_yaml["test"] = "images/test"
        with open(MERGED_DIR / "raptor.yaml", "w", encoding="utf-8") as f:
            yaml.safe_dump(data_yaml, f, sort_keys=False)
        RESULTS_DIR.mkdir(exist_ok=True)
        (RESULTS_DIR / "merge_report.md").write_text("\n".join(report) + "\n", encoding="utf-8")
        print(f"\nWrote {MERGED_DIR / 'raptor.yaml'} and {RESULTS_DIR / 'merge_report.md'}")


if __name__ == "__main__":
    main()
