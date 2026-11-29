# RAPTOR – First Detection Model: Training Plan

**Owner:** Hüseyin Kerem Aktaş (Target and Obstacle Detection)
**Related requirements:** FR4.2 (detect the target ≤ 2 s), FR4.3 (keep target in FOV ≥ 90 %), FR4.4 (reacquire ≤ 3 s)
**Goal:** Fine-tune a COCO-pretrained YOLO model to detect the three possible RAPTOR targets
(**person**, **rc_car**, **rover**) and prepare a real-time detection + tracking demo.

> **For Claude Code:** this file is your task description. Work through the steps in order.
> Stop at every **🛑 CHECKPOINT** and show the user what is asked there before continuing.
> Rules: never ask the user to paste the Roboflow API key into the chat; never commit
> `data/`, `runs/` or `*.pt` files to Git; do not delete anything outside `data/` and `runs/`
> without asking; if a step fails twice, stop and report instead of improvising.
> This folder lives in the team repository at `FORGE-ee493/HuseyinKeremAktas/raptor-detection/`.
> Follow `../../RULEBOOK.md`: change files only inside `HuseyinKeremAktas/`, stage with
> `git add HuseyinKeremAktas/` (never `git add .`), commit as `[HuseyinKeremAktas] short description`,
> never force push.

---

## Decisions

**Decision:** Fine-tune COCO-pretrained YOLO weights (`yolo11s.pt`) instead of training from scratch.
**Alternatives considered:** Training from scratch (`yolo11s.yaml`); RF-DETR.
**Reason:** Our classes are ordinary camera images, which COCO already covers. Fine-tuning needs far
less data and time and is more accurate, especially for `person`. RF-DETR is heavier and slower to
train. It's kept as an option if YOLO accuracy turns out to be too low.

**Decision:** YOLO11s as the baseline, then YOLO26s with identical settings for comparison.
**Alternatives considered:** Nano (n) and medium/large (m/l) sizes.
**Reason:** Detection runs on the PC, so nano isn't needed, but real-time following rules out large models.
Both models use the same Ultralytics API, so the comparison costs one extra training run.

**Decision:** One merged dataset with all three classes, including person images.
**Alternatives considered:** Training only on RC car / rover images.
**Reason:** Fine-tuning replaces the 80 COCO classes with our list. If `person` isn't in the training
data, the final model forgets how to detect people.

**Decision:** Automatically add person boxes to RC car / rover images (pseudo-labelling with `yolo11x.pt`).
**Reason:** These datasets may show unlabelled people. Training on them would teach the model that people are background.

---

## Datasets

| Name in config | Class | Source | Notes |
|---|---|---|---|
| coco_person | person | COCO val2017 (cocodataset.org) | ~2,500 images, no API key needed |
| person_cctv_indoor | person | [Roboflow](https://universe.roboflow.com/cctvindoorperson/cctv-indoor-person-detection) | 1,350 indoor images |
| rc_car_hugo | rc_car | [Roboflow](https://universe.roboflow.com/hugo-miquel/rc-car-detection-rpaw4) | 7,194 images (capped to 3,000 train) |
| rc_car_cranfield | rc_car | [Roboflow](https://universe.roboflow.com/yo-lo/rc-car-dataset-gdp-avdc-2023-cranfield) | size unknown |
| rover_turtlebot2 | rover | [Roboflow](https://universe.roboflow.com/charm-lqi9x/turtlebot2) | size unknown |
| rover_turtlebot_liam | rover | [Roboflow](https://universe.roboflow.com/liam-q39pj/turtlebot-y5xg8) | size unknown |
| rover_robomaster | rover | [Roboflow](https://universe.roboflow.com/godwyll-aikins/robomaster-i5ydd) | size unknown; check classes carefully |

All settings live in `config/datasets.yaml` (class list, versions, class mapping, per-dataset caps).
**Known limitation:** none of these match our robot's low camera angle or the real rover/RC car. Our own
photos from the arena will be added in a later iteration, once the instructor confirms which target is used.

---

## Folder layout

```
raptor-detection/
├── PLAN.md                  ← this file
├── requirements.txt
├── config/datasets.yaml     ← dataset list + class mapping
├── scripts/                 ← all steps below
├── data/raw/                ← downloaded datasets (created by scripts, not in Git)
├── data/merged/             ← merged training set + raptor.yaml
├── runs/                    ← training outputs and weights
└── results/                 ← merge_report.md, comparison.md
```

---

## Steps

### Step 0 – Get the folder
First time: `git clone https://github.com/hkeremakts/FORGE-ee493.git`. Afterwards: `git pull` in the repo.
Then `cd FORGE-ee493/HuseyinKeremAktas/raptor-detection`.

### Step 1 – Environment (Windows, NVIDIA GPU)
Run all commands from inside the `raptor-detection` folder.
```powershell
nvidia-smi                                   # GPU visible? note the CUDA version shown
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126
pip install -r requirements.txt
python -c "import torch; print(torch.__version__, torch.cuda.is_available(), torch.cuda.get_device_name(0))"
```
`cuda.is_available()` must print `True`. If it doesn't, check pytorch.org/get-started for the right CUDA wheel. Don't continue on CPU.

### Step 2 – Roboflow API key (done by the user, not by Claude Code)
1. Create a free account at roboflow.com → **Settings → API Keys** → copy the *Private API Key*.
2. In a terminal: `setx ROBOFLOW_API_KEY "your-key"`, then **open a new terminal** (and restart Claude Code) so it takes effect.

### Step 3 – Download
```powershell
python scripts/prepare_coco_person.py        # COCO person subset (~250 MB annotations + images)
python scripts/download_datasets.py          # all Roboflow datasets
```
A failed Roboflow dataset (e.g. no published version) doesn't stop the others. Note the failures for the checkpoint.

### Step 4 – Class mapping 🛑 CHECKPOINT
```powershell
python scripts/merge_datasets.py --dry-run
```
This prints, for every dataset, how each source class maps to `person` / `rc_car` / `rover` / `DROPPED`
(based on a keyword guess). **Guesses can be wrong.** For example, in RoboMaster data "car" means the robot,
so it must map to `rover`, not `rc_car`. Open a few images of each dataset in `data/raw/<name>/train/images`
to see what the classes really are.
Then write the final mapping explicitly into `map:` for each dataset in `config/datasets.yaml`, e.g.:
```yaml
map: {car: rover, robot: rover, armor: null}
```
**Show the user:** the mapping table, the download failures, and the images-per-dataset table. Wait for approval.

### Step 5 – Merge + person pseudo-labels 🛑 CHECKPOINT
```powershell
python scripts/merge_datasets.py --clean
python scripts/add_person_labels.py
```
Check `results/merge_report.md`. **Show the user:** boxes per class (train/val). If one class has far fewer
boxes than the others (e.g. rover < 1/5 of rc_car), lower the `max_train` caps of the large datasets and
re-merge, or report it as a known gap.

### Step 6 – Smoke test
```powershell
python scripts/train.py --model yolo11s.pt --name smoke --epochs 1 --fraction 0.05
```
Must finish without errors. Open `runs/smoke/train_batch0.jpg` and `runs/smoke/labels.jpg`. The boxes must sit
on the right objects with the right class names. If the batch size is too large for the GPU memory (CUDA out of memory), use `--batch 8`.
**Note:** `--fraction` takes the *first* 5 % of the alphabetically sorted files, so the smoke run only contains
`coco_person` images. Check rc_car and rover labels separately (e.g. plot a batch of those images from the
Ultralytics training loader).
Delete `runs/smoke` afterwards.

### Step 7 – Baseline training (long: run overnight)
```powershell
python scripts/train.py --model yolo11s.pt --name yolo11s_baseline
```
100 epochs with early stopping (patience 20). Training curves are in `runs/yolo11s_baseline/results.png`.

### Step 8 – Comparison training (same settings)
```powershell
python scripts/train.py --model yolo26s.pt --name yolo26s_baseline
```

### Step 9 – Evaluate 🛑 CHECKPOINT
```powershell
python scripts/evaluate.py runs/yolo11s_baseline/weights/best.pt runs/yolo26s_baseline/weights/best.pt
```
Writes `results/comparison.md`: mAP50-95, mAP50, precision, recall, per-class mAP and single-image FPS.
**Show the user** the table with a recommendation. Rules of thumb: prefer the model with the higher
mAP50-95 **for person, rc_car and rover individually**, as long as it runs at ≥ 30 FPS. Per-class
values matter more than the overall average.

### Step 10 – Live demo (detection + tracking)
```powershell
python scripts/demo.py --weights runs/<best_run>/weights/best.pt              # webcam
python scripts/demo.py --weights runs/<best_run>/weights/best.pt --source video.mp4 --save
```
Uses the BoT-SORT tracker, so each object keeps an ID across frames. Test with a person walking in and out of view
(reacquisition) and, if available, an RC car.

### Step 11 – Record results and push
Add a dated entry at the top of `../LOG.md` (HuseyinKeremAktas/LOG.md) in the RULEBOOK format:
what was done, the decisions above (and any changes to them), the comparison table, problems, next steps.
Update `../README.md` (current status). `results/comparison.md` and `results/merge_report.md` are small and
get committed. Datasets, `runs/` and weights do not (the folder's `.gitignore` excludes them). The user uploads
the best weights to the team Google Drive. Put the link in `../README.md`.
Then: `git pull`, `git add HuseyinKeremAktas/`, check `git status` shows only files under `HuseyinKeremAktas/`,
`git commit -m "[HuseyinKeremAktas] First detection model trained and evaluated"`, `git push`.

---

## Next iteration (after the first model)
- Ask the instructor which target will be used (person, rover or RC car) and what the obstacles look like.
- Photograph the real target and obstacles in the arena from the robot's camera height. Label a few hundred
  images, add them as a new dataset in `config/datasets.yaml`, and retrain from the best weights.
- Decide on obstacle handling (generic `obstacle` class vs. class-agnostic detection) and arena boundary detection.
