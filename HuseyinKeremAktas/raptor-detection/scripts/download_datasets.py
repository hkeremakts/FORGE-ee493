"""Download the Roboflow Universe datasets listed in config/datasets.yaml.

Needs a free Roboflow account. The API key is read from the ROBOFLOW_API_KEY
environment variable (set it yourself; never write it into a file in this folder).

Usage:
    python scripts/download_datasets.py            # download all
    python scripts/download_datasets.py --only rc_car_hugo
"""
import argparse
import os
import sys

from common import RAW_DIR, load_config


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", nargs="*", help="names of datasets to download")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    api_key = os.environ.get("ROBOFLOW_API_KEY")
    if not api_key:
        sys.exit("ROBOFLOW_API_KEY is not set. Create a free Roboflow account, copy the "
                 "private API key from Settings > API Keys, and set it as an environment variable.")

    from roboflow import Roboflow
    rf = Roboflow(api_key=api_key)

    cfg = load_config()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    report = []

    for ds in cfg.get("roboflow", []):
        name = ds["name"]
        if args.only and name not in args.only:
            continue
        target = RAW_DIR / name
        if target.exists() and any(target.iterdir()) and not args.overwrite:
            report.append((name, "skipped (already downloaded)"))
            continue
        try:
            project = rf.workspace(ds["workspace"]).project(ds["project"])
            if str(ds.get("version", "latest")) == "latest":
                versions = project.versions()
                if not versions:
                    raise RuntimeError("project has no published versions")
                version_no = max(int(v.version) for v in versions)
            else:
                version_no = int(ds["version"])
            print(f"\n=== {name}: {ds['workspace']}/{ds['project']} v{version_no} ===")
            project.version(version_no).download("yolov8", location=str(target), overwrite=True)
            report.append((name, f"ok (v{version_no})"))
        except Exception as e:  # keep going with the other datasets
            report.append((name, f"FAILED: {e}"))

    print("\nDownload summary")
    for name, status in report:
        print(f"  {name:<24} {status}")


if __name__ == "__main__":
    main()
