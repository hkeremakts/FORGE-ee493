# RAPTOR – First Detection Model: Training Plan

**Owner:** Hüseyin Kerem Aktaş (Target and Obstacle Detection)
**Related requirements:** FR4.2 (detect the target ≤ 2 s), FR4.3 (keep target in FOV ≥ 90 %), FR4.4 (reacquire ≤ 3 s)
**Goal:** Fine-tune a COCO-pretrained YOLO model to detect the three possible RAPTOR targets
(**person**, **rc_car**, **rover**) and prepare a real-time detection + tracking demo.

> **For Claude Code:** this file is your task description. Work through the steps in order.
> Stop at every **🛑 CHECKPOINT** and show the user what is asked there before continuing.
> Rules: never ask the user to paste the Roboflow API key into the chat; never commit
> `data/`, `runs/` or `*.pt` files to Git (only exception: the current best model and the round-3 model of the Test
> Document in `weights/`, force-added one file at a time, Hüseyin's decisions 2026-12-03 and 2026-12-12, see
> `weights/README.md`); do not delete anything outside `data/` and `runs/`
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

## Training rounds after the first model

| Round | Data change | Model | Status |
|---|---|---|---|
| 1 | 7 public datasets (steps 1–9) | YOLO11s, YOLO26s, 100 epochs | Done, YOLO26s recommended (`results/first_model_report.md`) |
| 2 | + F1TENTH RC cars (low camera) | YOLO26s, 65 epochs | Done 2026-12-01 (`runs/yolo26s_f1tenth_e65`). Same val images as round 1: mAP50-95 0.741 vs 0.704, rc_car 0.733 vs 0.630, person/rover equal (`results/round2_report.md`) |
| 3 | + ASL Jackal (second rover type), legs-finder and human-lower-limb (low-camera legs), synthetic lower-body crops | YOLO26s, 65 epochs | Done 2026-12-02 (`runs/yolo26s_round3`); its weights are in Git (`weights/`). Same round-3 val images as round 2: mAP50-95 0.754 vs 0.700, person 0.685 vs 0.602, rover 0.840 vs 0.766, rc_car equal. Lower-body test: hips + legs 76.0 % vs 71.4 %, legs only 54.4 % vs 52.5 % (`results/round3_report.md`) |
| 4 | Focus on the lower half of people seen from ground level: + InOutDoorPeople (robot camera, people walking, split by sequence), 2,500 synthetic crops from COCO train2017 people with visible legs, 444 crops of InOutDoorPeople; new crops cut as a 0.10–0.40 m camera sees a person 0.4–1.8 m away (20–70 % of the person cut away, mostly 40–70 %) | YOLO26s, 65 epochs | Done 2026-12-12, **current model** (`runs/yolo26s_round4`, in Git as `weights/raptor_yolo26s_round4.pt`; `data/merged_v4`, 19,659 / 3,829 / 1,906 images). Same round-4 val images as round 3: person 0.658 vs 0.614, rc_car/rover equal; test person 0.712 vs 0.581 (gain from the robot-view sequence; old test equal). Lower-body test: legs only 59.4 % vs 54.4 %, hips + legs 78.3 % vs 76.0 %; robot-view test: legs only 88.0 % vs 70.5 % (`results/round4_report.md`) |

Why round 3: with a low camera at 1–2 m only the legs/hips of a person are visible. Both round 1 and round 2 find only
about half of the people whose legs alone are visible (`scripts/eval_lowerbody.py`, `results/lowerbody_test.md`).
Rover data is mostly one robot type.
Candidates and verdicts: `results/dataset_search_2026-11-30.md`. Speed headroom: `results/fps_benchmark.md`.

Build a round into its own folder, so earlier rounds stay comparable (data/merged = round 2, data/merged_v3 = round 3).
The config now builds round 4; round 3 was built with the config of commit `be1898e`. Round 4 needs two local sources
first (no Roboflow; downloads described in the script headers):
```powershell
python scripts/prepare_inoutdoor.py --src data/raw/candidates/inoutdoor_people/InOutDoorPeopleRGBD
python scripts/prepare_coco_legs.py --max-images 4399
python scripts/merge_datasets.py --out data/merged_v4 --clean
python scripts/add_person_labels.py --data-dir data/merged_v4 --device 0
python scripts/make_lowerbody_crops.py --data-dir data/merged_v4
python scripts/train.py --model yolo26s.pt --name yolo26s_round4 --epochs 65 --data data/merged_v4/raptor.yaml
```
Old sources keep their splits in every round, so round 3 and round 4 can be compared on the round-4 val/test images
(they contain all round-3 val/test images). For round 4 also run the robot-view lower-body test on the held-out
InOutDoorPeople sequence: `eval_lowerbody.py <weights...> --data-dir data/merged_v4 --sources person_inoutdoor --split test`.
Compare models on the **same** split (`evaluate.py --data ...`) and always run `scripts/eval_lowerbody.py`.
`evaluate.py` overwrites `results/comparison.md` (the round-1 table), so rename its output to
`results/round<N>_comparison_<split>.md` and restore the original with `git checkout -- results/comparison.md`.
Before training, look at sample images of every new source (boxes, crops). The round-3 check found two problems that the
numbers did not show: synthetic crops without a person box, and black side bars in human-lower-limb.
Start long trainings in a separate PowerShell window. Training needs about 10 GB of RAM during validation (4 training +
8 validation data loaders), and Claude Code stops its own background jobs when RAM runs low. Make sure the PC cannot sleep.

**Notes**
- The Roboflow account (younger than 30 days) may download only 20 datasets per week from other workspaces.
  Already downloaded candidates are in `data/raw/candidates/`.
- Step 10 demo: Ultralytics' default BoT-SORT gives only about 19 FPS on 1080p frames because of its camera-motion
  compensation. Use 720p frames (about 30 FPS). Set `track_buffer` to about 90 frames for FR4.4.

## Next iteration (open)
- Ask the instructor which target will be used (person, rover or RC car) and what the obstacles look like.
- Photograph the real target and obstacles in the arena from the robot's camera height (person from behind and legs only,
  the real rover). Label a few hundred images, use them first as an independent test set, then as training data.
- Decide on obstacle handling (generic `obstacle` class vs. class-agnostic detection) and arena boundary detection.
- Try YOLO26m once the data is more diverse.
- Check the `feet` dataset (People/Shoe) once the Roboflow weekly limit has reset (about a week after 2026-11-30).
