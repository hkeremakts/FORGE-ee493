# 2026-12-15 – RC car photos with the Pi 3 (OD-2, second attempt) and first detection results

**Who:** Ömer Furkan Dirier with Hüseyin Kerem Aktaş (his test, FR4.2). **Where:** lab, flat floor.
**Photos:** `HuseyinKeremAktas/raptor-detection/data/test_photos/OD-2/attempt2/` (`od2a2_01–08.jpg`, list
`photos_od2_attempt2.csv`), committed by Ömer with Kerem's permission.
**Files here:** `detections_od2_attempt2.csv` (every box, both models), `od2_attempt2_round4.jpg` (round 4 boxes on all 8 photos).

## Setup
- Camera: OV5647 on the **Pi 3** (`navio`, Raspbian 10), mounted upside down → pictures rotated by 180° (`--rotate`).
  640 × 480, full-view mode 4, `raspivid` MJPEG (no exposure / gain values with this program).
- Laptop: Ömer's PC, **Ethernet** over a USB-to-Ethernet adapter (ASIX AX88179A), laptop 192.168.50.1/24,
  Pi 3 192.168.50.2 (found as `navio.local`). SSH name `pi3`.
- Tool: Kerem's `scripts/quick_photos.py --rotate --car --pi pi3` (version before his OD-2 rename, so it saved the photos
  under the old 90-mark names `NNNN_dX_side_hYYY`; those names are **not** the real positions, see `taken_as` in the list).
- Detection: `weights/raptor_yolo26s_round3.pt` and `round4.pt`, imgsz 640, τ = 0.25 (the test threshold).
  "Found" = a box of the right class at τ ≥ 0.25 on the object. No hand labels yet, so no IoU; the round 4 boxes were
  checked by eye (`od2_attempt2_round4.jpg`): every rc_car / rover box is on the object.

## Results (τ = 0.25)

| Photo | Content | round 3 | round 4 |
|---|---|---|---|
| od2a2_01 | **our rover** (red pickup body, camera mast, cables), side view, about 1 m | nothing | nothing |
| od2a2_02 | printed RC car (+ printed legs) | rc_car 0.88, person 0.90 | rc_car 0.89, person 0.83 |
| od2a2_03 | printed RC car | rc_car 0.91 | rc_car 0.90 |
| od2a2_04 | printed RC car, close and cut by the edge | rc_car 0.37 (+ person 0.66, false) | rc_car 0.83 |
| od2a2_05 | printed RC car | rc_car 0.92 (+ person 0.50) | rc_car 0.93 (+ person 0.28: the hand holding the print) |
| od2a2_06 | printed rover (+ printed person) | rover 0.78 | rover 0.81, person 0.51 |
| od2a2_07 | printed rover (+ printed person) | rover 0.89 | rover 0.88, person 0.79 |
| od2a2_08 | printed RC car | rc_car 0.85 | rc_car 0.81 |

- **Printed pictures: 5/5 RC cars and 2/2 rovers found by both models** (round 4: rc_car 0.81–0.93, rover 0.81–0.88).
  The Pi 3 camera, the room light and the paper do not stop the model.
- **Our own rover: not found by either model**, not even at τ = 0.05. Only round 4 at imgsz 960 gives rc_car 0.38
  (not the test setting). This matches Kerem's first attempt (14 Dec: 2 of 30 rover photos found as rc_car).
  Likely reason: the training set has no car like ours (pickup body with a camera mast, open cables and boards on top);
  the car is large in the picture (about 310 × 100 px), so size is not the cause.
- False persons: the hand holding the print at the edge (od2a2_05), and one in od2a2_04 with round 3.

## Notes / limits
- Only 8 photos, all at about 1 m; the planned OD-2 set is 30 photos at 0.6–1, 1–2 and 2–4 m (Kerem's Test Document v3).
  The photo window was still open when this was written; later photos are not in this file.
- Distances were not measured; the `d1` in the original names comes from the tool's plan, not from a tape.
- Photos taken with the Pi 3, not the Pi 4 named in the Test Document (write it in Section 8.1, as Kerem noted on 14 Dec).

## Suggestion
Train with photos of our own rover (several views and distances, this room and others), or add our rover as its own
class. Decision: Kerem.
