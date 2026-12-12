# Run the RAPTOR detection model on another computer

This guide is for **running** the trained model (detection + tracking) on any computer. Training a model or rebuilding the
datasets is a different job and needs much more: see [`PLAN.md`](PLAN.md).

- **Model:** [`weights/raptor_yolo26s_round4.pt`](weights/) (YOLO26s, round 4, current). Classes: `0 person`, `1 rc_car`,
  `2 rover`. The round-3 file next to it is kept for the Test Document; use round 4 otherwise.
  Details and scores: [`weights/README.md`](weights/README.md).
- **The `.pt` file is self-contained:** it holds the network, the trained weights and the class names.
- **Not needed:** datasets, `runs/`, a Roboflow key, or the config files.
- **Tested 2026-12-03** on Windows 10, following steps 2, 3 and 5 below:
  - in a fresh environment with Python 3.12, CPU-only PyTorch 2.15.0 and Ultralytics 8.4.220;
  - on GPU with PyTorch 2.14.1+cu126 (my training laptop).

## What you need

| | |
|---|---|
| Python | 3.12 (tested). 3.10 or 3.11 should also work. |
| Packages | PyTorch and **Ultralytics 8.4.220**. Older Ultralytics versions (below 8.4) cannot load YOLO26. |
| GPU | Recommended: an NVIDIA GPU with a current driver. A laptop RTX 3060 runs the model at about 70–90 FPS. On CPU only it runs at about 10–16 FPS, too slow for following a target live. On a Mac with Apple silicon, use `--device mps`. |
| Internet | For the install and the **first** run. On the first run the tracker installs the `lap` package and Ultralytics downloads a font for the labels. After that it works offline. |

## 1. Get the repository

```powershell
git clone https://github.com/hkeremakts/FORGE-ee493.git     # first time; afterwards: git pull
cd FORGE-ee493/HuseyinKeremAktas/raptor-detection
```

## 2. Create the Python environment

**Windows (PowerShell):**
```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
# NVIDIA GPU:
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126
# no NVIDIA GPU (CPU only) instead:
#   pip install torch torchvision
pip install "ultralytics==8.4.220"
```
If `activate` fails with *"running scripts is disabled on this system"*, Windows blocks PowerShell scripts. Either:
- allow them for this window only (nothing changes permanently), then activate again:
  ```powershell
  Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
  .venv\Scripts\activate
  ```
- or skip activation and call the environment's Python directly, e.g. `.venv\Scripts\python.exe -m pip install ...` and
  `.venv\Scripts\python.exe scripts/demo.py ...` instead of `pip ...` and `python ...`.

**Linux / macOS:**
```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126   # Linux + NVIDIA GPU
# macOS or CPU only instead:  pip install torch torchvision
pip install "ultralytics==8.4.220"
```

Check the GPU. This should print `True` on a computer with an NVIDIA GPU:
```powershell
python -c "import torch; print(torch.__version__, torch.cuda.is_available())"
```
If it prints `False` although the computer has an NVIDIA GPU:
- run `nvidia-smi` to check the driver;
- reinstall PyTorch with the wheel that matches the CUDA version shown there (pytorch.org/get-started).

## 3. Quick test (no camera needed)

Ultralytics ships a sample photo with people in it (`bus.jpg`). This command should list several `person` detections
(in my test with round 4: `[('person', 0.88), ('person', 0.87), ('person', 0.78)]`; round 3 also lists the man cut off
at the left edge with 0.43):
```powershell
python -c "from ultralytics import YOLO; from ultralytics.utils import ASSETS; m = YOLO('weights/raptor_yolo26s_round4.pt'); r = m(ASSETS / 'bus.jpg', device='cpu', verbose=False)[0]; print([(m.names[int(c)], round(float(s), 2)) for c, s in zip(r.boxes.cls, r.boxes.conf)])"
```

## 4. Live demo (detection + tracking)

```powershell
python scripts/demo.py --weights weights/raptor_yolo26s_round4.pt                       # webcam 0, NVIDIA GPU
python scripts/demo.py --weights weights/raptor_yolo26s_round4.pt --device cpu          # no NVIDIA GPU
python scripts/demo.py --weights weights/raptor_yolo26s_round4.pt --source video.mp4 --save
```
A window shows the boxes with class, confidence and track ID. Press **q** in the window to quit.
On the first run Ultralytics installs `lap` and prints `Restart runtime or rerun command for updates to take effect`.
Tracking still worked in the same run in my test. If it doesn't, start the command again.

| Option | Default | Meaning |
|---|---|---|
| `--weights` | (required) | the model file |
| `--source` | `0` | webcam number (`0`, `1`, …) or a video file path |
| `--device` | `0` | `0` = first NVIDIA GPU, `cpu`, or `mps` (Apple silicon) |
| `--conf` | `0.4` | minimum confidence for a box |
| `--tracker` | `botsort.yaml` | `botsort.yaml` (keeps IDs through camera turns) or `bytetrack.yaml` (faster) |
| `--save` | off | also save the annotated video, under `runs/` in the current folder |

On large frames (1080p), BoT-SORT limits the speed to about 19 FPS. Use 720p or smaller frames, or ByteTrack (see
[`results/fps_benchmark.md`](results/fps_benchmark.md)).

## 5. Use it in your own code

```python
from ultralytics import YOLO

model = YOLO("weights/raptor_yolo26s_round4.pt")
# source: webcam number, video file or image; device: 0 (NVIDIA GPU), "cpu" or "mps"
for r in model.track(source=0, stream=True, persist=True, conf=0.4, device=0, tracker="botsort.yaml"):
    if r.boxes.id is None:          # no tracked object in this frame
        continue
    for (x1, y1, x2, y2), c, tid in zip(r.boxes.xyxy.tolist(), r.boxes.cls.tolist(), r.boxes.id.tolist()):
        print(model.names[int(c)], int(tid), round(x1), round(y1), round(x2), round(y2))  # pixels in the frame
```
- `model.names` maps class numbers to names.
- Track IDs stay the same for an object across frames while it stays tracked.
- For single images without tracking, use `model.predict(...)` or `model(...)` instead of `model.track(...)`.

## Problems

| Symptom | Fix |
|---|---|
| Error about CUDA or `device=0` | No usable NVIDIA GPU: add `--device cpu`, or install the CUDA build of PyTorch (step 2). |
| Error while loading the `.pt` file | Ultralytics is too old or too new: `pip install "ultralytics==8.4.220"`. |
| The webcam does not open | Try `--source 1`. Close other programs that use the camera. |
| No window appears (e.g. over SSH, no display) | `demo.py` always opens a window. Use the Python code in step 5 instead. |
| Very slow | Check that it runs on the GPU (step 2). Use frames of 720p or smaller. |

**Not tested yet:**
- reading the Raspberry Pi camera stream (Ömer's TCP stream, port 8888) as `--source`;
- running the model on the Pi itself.

Both belong to the live demo (PLAN.md step 10). The plan is that the Pi streams the video and a laptop runs the model.
