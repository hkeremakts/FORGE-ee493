"""Write the filled Tables OD-1 to OD-7 and OD-S (results/module_test/tables.md) from the metrics files.
Run scripts/eval_module_test.py and scripts/eval_rover_photos.py first. Main values: round-4 model (the one used in the
Test Document v2), tau = 0.25; round 3 is next to it for comparison. Expected values: Test Document, Section 3, computed
here from the round-4 lower-body test."""
import math
import statistics as st

from eval_module_test import FX, OUT, condition, read

MAIN, OTHER = "round4", "round3"
# Lower-body test, round 4, 217 people (results/lowerbody_test.md): visible share of the height (%) -> recall (%)
CURVE = [(25, 59.4), (40, 78.3), (60, 85.7), (100, 92.2)]
MIN_R = 70                                                                         # FR4.2 minimum (Section 3)


def curve(v):
    """Recall (%) for a visible share v (%), linear between the measured points."""
    for (x0, y0), (x1, y1) in zip(CURVE, CURVE[1:]):
        if x0 <= v <= x1:
            return round(y0 + (v - x0) / (x1 - x0) * (y1 - y0), 6)


down = lambda v: math.floor(round(v, 6))
WHOLE = down(curve(100))                                                           # whole person visible
E1 = {1: (down(curve(40)), .65), 2: (down(curve(66)), .65), 3: (down(curve(92)), .70), 4: (WHOLE, .75), 5: (WHOLE, .75), 6: (WHOLE, .75)}
TESTCAM = [down(curve(v)) for v in (35, 56, 78, 99)]                               # camera used in the test, 1-4 m

pm2 = lambda m, k: f"{T[m, '0'][k + '_mean']:.1f} ± {T[m, '0'][k + '_sd']:.1f}"
M = {(r["model"], r["tau"], r["test"], r["group"], r["key"]): {k: float(v) if v not in ("", None) and k not in ("model", "test", "group", "key") else v
     for k, v in r.items()} for r in read(OUT / "metrics.csv")}
g = lambda t, key, m=MAIN, tau="0.25", grp="row": M[m, tau, t, grp, key]
sg = lambda v, n=0: f"{v:+.{n}f}"
pm = lambda r, k, n=2: f"{r[k]:.{n}f} ± {r[k + '_sd']:.{n}f}"                    # mean ± standard deviation
T = {(r["model"], r["device"]): {k: float(v) for k, v in r.items() if k not in ("model", "device")} for r in read(OUT / "timing.csv")}
rec = lambda r: f"{r['recall']:.0f} ({r['lo']:.0f}–{r['hi']:.0f})"
L = ["# Module test: filled tables", "", f"Made by `scripts/eval_module_test.py`, `scripts/eval_rover_photos.py` and `scripts/module_test_tables.py`. Model: {MAIN} "
     f"(used in Test Document v2), τ = 0.25. {OTHER.capitalize()} is given for comparison. Recall in % with the 95 % Wilson interval; Error = Actual − Expected. "
     "± is the standard deviation of the single values (sample standard deviation, n − 1), for the bearing MAE that of the absolute errors.", "",
     f"Expected person recall from the round-4 lower-body test (217 people; 100 / 60 / 40 / 25 % visible: {' / '.join(f'{y}' for _, y in reversed(CURVE))} %), "
     f"interpolated and rounded down: d = 1 m {E1[1][0]}, 2 m {E1[2][0]}, 3 m {E1[3][0]}, ≥ 4 m {WHOLE} %. For the camera used in the test (35 / 56 / 78 / 99 % visible at 1–4 m): "
     f"{' / '.join(map(str, TESTCAM))} %.", "",
     "**Read first:**",
     "- **The person labels are not hand-drawn.** The boxes were drafted by a standard YOLO11x (COCO) and checked by eye (3 of 294 corrected). That is safe for recall, "
     "but IoU and the label-based bearing error may be slightly too good. Check V5 (second annotator, 10 %) passed (2026-12-15). The rover boxes of the first OD-2 attempt (Table OD-2a) were drawn by eye.",
     "- **Bearing error:** \"label\" = against the centre of the labelled box (detector part only). \"Floor mark\" = full error against the 0° axis, only possible at the "
     "centre marks; it contains the camera direction and how exactly the person stood.",
     "- **Light:** no lux meter. The camera estimates about 120–195 lux; the plan asks for 300–600 lux.",
     f"- 36 pictures show part of another person at the left edge (x < 60 px). That strip is ignored: 5 detections ({MAIN}) and 3 ({OTHER}) there are not counted.", "",
     "## Table OD-1. Distance and bearing", "",
     f"| Row | d (m) | Planned θ (°) | Measured θ (°) | N | Recall exp. | Recall actual | Error (pp) | IoU exp. | IoU actual | Error | Bearing exp. (°) | Floor-mark MAE (°) | Error | Label MAE (°) | {OTHER.capitalize()}: recall / IoU / label MAE |",
     "|" + "---|" * 16]
n, missed_b = 0, []
for d in range(1, 7):
    for side, th in (("left", -25), ("centre", 0), ("right", 25)):
        if (MAIN, "0.25", "OD-1", "row", f"{d} m {side}") not in M:
            continue                                                             # not photographed: not part of the test
        n += 1
        e, i = E1[d]
        b = 3 if th or d == 1 else 2
        r, q = g("OD-1", f"{d} m {side}"), g("OD-1", f"{d} m {side}", OTHER)
        if not th and r["mae_floor"] > b:
            missed_b.append(f"1.{n} ({r['mae_floor']:.2f}° > {b}°, detector part {r['mae']:.2f}°)")
        L.append(f"| 1.{n} | {d} | {th if not th else format(th, '+d')} | {r['theta']:.1f} | {r['n']:.0f} | {e} | {rec(r)} | {sg(r['recall'] - e)} | {i:.2f} | {pm(r, 'iou')} | {sg(r['iou'] - i, 2)} | "
                 f"{b} | {pm(r, 'mae_floor') if not th else '–'} | {sg(r['mae_floor'] - b, 2) if not th else '–'} | {pm(r, 'mae')} | {q['recall']:.0f} / {q['iou']:.2f} / {q['mae']:.2f} |")
L += ["", f"15 marks, 135 pictures (no photos at 5 m right, 6 m left and 6 m right). The left/right marks were at about 12–20°, not 25° (measured θ = bearing of the label centre), "
      f"so the floor-mark error exists only for θ = 0. Missed bearing target: {', '.join(missed_b) or 'none'}.", "",
      "## Table OD-3. Occlusion", "", f"| Row | Target o (%) | Measured o (%), mean ± SD (range) | N | Recall exp. | Recall actual | Error (pp) | IoU exp. | IoU actual | Error | {OTHER.capitalize()}: recall / IoU |", "|" + "---|" * 11]
W = {condition(r["image"])[1:]: float(r["x2"]) - float(r["x1"]) for r in read(OUT / "labels.csv") if r["ignore"] == "0" and condition(r["image"])[0] == "OD-3"}
for n, (o, i) in enumerate(((0, .75), (25, .70), (50, .65), (75, .55)), 1):
    e = down(curve(100 - o))                                                     # visible width read as visible height
    h = [100 * (1 - w / W[0, p, q]) for (k, p, q), w in W.items() if k == o]
    r, q = g("OD-3", str(o)), g("OD-3", str(o), OTHER)
    L.append(f"| 3.{n} | {o} | {f'{st.mean(h):.0f} ± {st.stdev(h):.0f} ({min(h):.0f}–{max(h):.0f})' if o else '0 (reference)'} | {r['n']:.0f} | {e} | {rec(r)} | {sg(r['recall'] - e)} | {i:.2f} | {pm(r, 'iou')} | {sg(r['iou'] - i, 2)} | {q['recall']:.0f} / {q['iou']:.2f} |")
L += ["", "Missed: person 1 at 75 % in all three orientations (measured 52–66 % hidden), by both models. Deviations: less hidden than planned; the distance was about 4.6 m, not 4 m. "
      "The expected values belong to the target o, so compare the recall with the measured o.", "",
      "## Table OD-4. Walking speed", "", f"| Row | Target v (m/s) | Measured v (m/s), mean ± SD (range) | Exposure (ms) / blur (px) | N | Recall exp. | Recall actual | Error (pp) | IoU exp. | IoU actual | Error | Bearing exp. (°) | Label MAE (°) | Error | {OTHER.capitalize()}: recall / IoU / label MAE |", "|" + "---|" * 15]
F = {r["clip"]: float(r["v_measured"]) for r in read(OUT / "od4_frames.csv")}
for n, (v, e, i, b) in enumerate(((0.0, WHOLE, .75, 2), (0.5, WHOLE, .75, 2), (1.0, MIN_R, .70, 2.5)), 1):
    s = [x for c, x in F.items() if f"_{v:g}mps_" in c]
    r, q = g("OD-4", str(v)), g("OD-4", str(v), OTHER)
    L.append(f"| 4.{n} | {v:g} | {f'{st.mean(s):.2f} ± {st.stdev(s):.2f} ({min(s):.2f}–{max(s):.2f})' if v else '0'} | 33.2 / {st.mean(s) * .0332 * FX / 4:.1f} | {r['n']:.0f} | {e} | {rec(r)} | {sg(r['recall'] - e)} | {i:.2f} | {pm(r, 'iou')} | "
             f"{sg(r['iou'] - i, 2)} | {b} | {pm(r, 'mae')} | {sg(r['mae'] - b, 2)} | {q['recall']:.0f} / {q['iou']:.2f} / {q['mae']:.2f} |")
L += ["", "Deviations: no timing marks are visible and most walks did not reach ±1.0 m on both sides, so the speed and the 5 frames come from x = −0.8 to +0.8 m, with x computed from the picture (4 m assumed). "
      f"{sum(abs(x / (1 if '_1mps' in c else .5) - 1) <= .1 for c, x in F.items() if '_0mps' not in c)} of 12 passes are within ±10 % of the target speed. The 30 frames of a row come from 6 clips, so they are not independent and the interval is too narrow.", "",
      "## Table OD-5. Several persons", "", f"| Row | Configuration | k | Images | GT boxes | Recall exp. | Recall actual | Error (pp) | Count accuracy exp. | Count accuracy actual | Error (pp) | {OTHER.capitalize()}: recall / count |", "|" + "---|" * 12]
P1 = WHOLE / 100
for n, (c, name, k, rs) in enumerate((("one", "One person (reference)", 1, [P1]), ("two_apart", "Two, 0.5 m apart", 2, [P1, P1]), ("two_overlap", "Two, overlapping", 2, [P1, .7]),
                                      ("three_apart", "Three, side by side", 3, [P1] * 3), ("three_overlap", "Three, staggered, overlapping", 3, [P1, .7, .7])), 1):
    e, a = round(100 * st.mean(rs)), round(100 * math.prod(rs))
    r, q = g("OD-5", c), g("OD-5", c, OTHER)
    ca = 100 * r["count"] / r["images"]
    L.append(f"| 5.{n} | {name} | {k} | {r['images']:.0f} | {r['n']:.0f} | {e} | {rec(r)} | {sg(r['recall'] - e)} | {a} | {ca:.0f} | {sg(ca - a)} | {q['recall']:.0f} / {100 * q['count'] / q['images']:.0f} |")
L += ["", "3 images per row (one set of positions × front, side, back), so every row is only a first indication. Rear persons were hidden about 20–40 % (5.3) and 0–20 % (5.5), less than the planned 30–50 %. "
      "A fourth person took the place of person 3. Round 4 gives the same result at τ = 0.40 in every person table; round 3 misses the rear person in one picture of row 5.3 there.", ""]

# ---- OD-2 (RC car: our rover) and OD-6 (person-free), from eval_rover_photos.py ----
C2 = {(r["model"], r["tau"], r["group"]): r for r in read(OUT / "metrics_od2_attempt1.csv")}
F6 = {(r["model"], r["tau"], r["scene"]): r for r in read(OUT / "metrics_od6.csv")}
ROWS2 = ["d < 1 m", "1 m ≤ d < 2 m", "d ≥ 2 m", "front or rear to the camera", "side or corner to the camera", "all"]
L += ["## Table OD-2a. RC car (our rover), first attempt (14 Dec 2026, data/test_photos/OD-2/attempt1)", "", f"| Row | Condition | N | Recall exp. | Recall actual | Error (pp) | IoU exp. | IoU actual | Wrong class (rover box) | τ = 0.40: recall | {OTHER.capitalize()}: recall |", "|" + "---|" * 11]
for n, key in enumerate(ROWS2, 1):
    r, r4, q = C2[MAIN, "0.25", key], C2[MAIN, "0.4", key], C2[OTHER, "0.25", key]
    iou = f"{float(r['iou']):.2f}" + (f" ± {float(r['iou_sd']):.2f}" if r["iou_sd"] else "") if r["iou"] else "–"
    L.append(f"| 2.{n} | {key} | {r['n']} | {r['expected']} | {float(r['recall']):.0f} ({float(r['lo']):.0f}–{float(r['hi']):.0f}) | {sg(float(r['recall']) - int(r['expected']))} | 0.75 | {iou} | {r['wrong_class']} | "
             f"{float(r4['recall']):.0f} | {float(q['recall']):.0f} |")
L += ["", "Distances 0.6–3.7 m, estimated from the bottom edge of the labelled box (camera height and horizon fitted on the 12 photos with the front or rear to the camera, "
      "distance between the wheels 0.22 m). Expected recall: recall of the model on public RC cars of the same size in the picture (`rc_car_expected.md`), mean over the photos of a row.", "",
      "## Table OD-6. Person-free scenes", "", f"| Row | Scene | Images | FPI exp. τ = 0.25 | False boxes τ = 0.25 | FPI τ = 0.25 (95 % interval) | False boxes τ = 0.40 | FPI τ = 0.40 | False boxes τ = 0.50 | {OTHER.capitalize()}: false boxes τ = 0.25 / 0.40 |", "|" + "---|" * 10]
for n, (key, name) in enumerate((("empty", "Empty room"), ("obstacles", "Room with obstacles (chairs)"), ("robots", "Robots: our rover (photos of 14 Dec without a person)"),
                                  ("clutter", "Clutter (coats on chairs, bags)"), ("all", "All scenes")), 1):
    r, r4, r5 = F6[MAIN, "0.25", key], F6[MAIN, "0.4", key], F6[MAIN, "0.5", key]
    L.append(f"| 6.{n} | {name} | {r['images']} | ≤ 0.05 | {r['person_boxes']} | {float(r['fpi']):.3f} ({float(r['lo']):.3f}–{float(r['hi']):.3f}) | {r4['person_boxes']} | {float(r4['fpi']):.3f} | "
             f"{r5['person_boxes']} | {F6[OTHER, '0.25', key]['person_boxes']} / {F6[OTHER, '0.4', key]['person_boxes']} |")
L += ["", "Most false persons are a white plastic bag next to a box on the far desk; once the coat on a chair. The τ = 0.50 column was added after the test.", "",
      "## Table OD-7. Processing time (GPU laptop)", "", "| Row | Platform | N | t_inf mean exp. / actual (ms) | t_inf p95 exp. / actual | t_total mean exp. / actual | t_total max limit / actual |", "|" + "---|" * 7,
      *(f"| {n} | {name} | 3 × 100 | 20 / {pm2(m, 'inf')} | 30 / {T[m, '0']['inf_p95']:.1f} | 60 / {pm2(m, 'total')} | 500 / {T[m, '0']['total_max']:.1f} |"
        for n, name, m in (("7.1", f"GPU laptop (RTX 3060 Laptop), {MAIN}", MAIN), ("", f"same, {OTHER}", OTHER))),
      "", "On mains power; other programs were not closed. Only 9 pictures exist at 6 m, so the distances are not exactly equal in number.", "",
      "## Table OD-S. Pass criteria", "", f"| Criterion | Required | Measured ({MAIN}) | {OTHER.capitalize()} | Result |", "|---|---|---|---|---|"]
S = lambda k, m=MAIN: g("OD-S", k, m, grp="pass")
for c, k, name, q in (("a", "a: d=4-6 m, centre", "Recall, d = 4–6 m, θ = 0°", 90), ("b1", "b: d=1 m", "Recall, d = 1 m, all bearings", 70), ("b2", "b: d=2 m", "Recall, d = 2 m, all bearings", 70)):
    r = S(k)
    L.append(f"| ({c}) {name} | ≥ {q} % | {r['tp']:.0f}/{r['n']:.0f} = {rec(r)} % | {S(k, OTHER)['recall']:.0f} % | {'pass' if r['recall'] >= q else 'fail'}* |")
r, q = S("c: centre, d>=2 m"), S("c: centre, d>=2 m", OTHER)
f6, f6o = F6[MAIN, "0.25", "all"], F6[OTHER, "0.25", "all"]
L += [f"| (c) Bearing MAE, θ = 0°, d ≥ 2 m (floor mark) | ≤ 2° | {pm(r, 'mae_floor')}° | {pm(q, 'mae_floor')}° | {'pass' if r['mae_floor'] <= 2 else 'fail'}* |",
      f"| (d) False person boxes per person-free image, τ = 0.25 (OD-6, {f6['images']} images) | ≤ 0.05 | {f6['person_boxes']}/{f6['images']} = {float(f6['fpi']):.3f} ({float(f6['lo']):.3f}–{float(f6['hi']):.3f}) | "
      f"{f6o['person_boxes']}/{f6o['images']} = {float(f6o['fpi']):.3f} | {'pass' if float(f6['fpi']) <= .05 else 'fail'} |",
      f"| (e) Time from saved image to result, GPU laptop | ≤ 500 ms | max {T[MAIN, '0']['total_max']:.1f} ms | {T[OTHER, '0']['total_max']:.1f} ms | {'pass' if T[MAIN, '0']['total_max'] <= 500 else 'fail'} |", "",
      "\\* With the deviations above, mainly less light than planned."]
# ---- OD-2 (RC car, printed pictures), from eval_od2_prints.py ----
from eval_module_test import wilson
P2 = read(OUT / "od2_prints.csv")
L += ["", "## Table OD-2. RC car (printed pictures)", "", f"| Row | Condition | N | Recall exp. | Recall actual | Error (pp) | Mean confidence | Wrong class | τ = 0.40: recall | {OTHER.capitalize()}: recall |", "|" + "---|" * 10]
for n, (name, sel) in enumerate((("Printed RC car pictures", ("rc_car",)), ("Printed rover pictures", ("rover",)), ("All printed pictures", ("rc_car", "rover"))), 1):
    r = [x for x in P2 if x["model"] == MAIN and x["cls"] in sel]
    q = [x for x in P2 if x["model"] == OTHER and x["cls"] in sel]
    k, N = sum(int(x["found_025"]) for x in r), len(r)
    e = round(100 * sum(int(x["found_digital"]) for x in r) / N)
    lo, hi = wilson(k, N)
    conf = [float(x["best_conf"]) for x in r if x["found_025"] == "1"]
    L.append(f"| 2.{n} | {name} | {N} | {e} | {100 * k / N:.0f} ({lo:.0f}–{hi:.0f}) | {sg(100 * k / N - e)} | {st.mean(conf):.2f} ({min(conf):.2f}–{max(conf):.2f}) | "
             f"{sum(int(x['wrong_class_025']) for x in r)} | {100 * sum(int(x['found_040']) for x in r) / N:.0f} | {100 * sum(int(x['found_025']) for x in q) / len(q):.0f} |")
L += ["", "Photos `data/test_photos/OD-2/attempt2/od2a2_02–08.jpg` (15 Dec 2026, Pi 3, about 1 m), each a print of a picture in `dataset_samples/`. "
      "Found = a box of the right class at confidence ≥ τ on the vehicle (no hand labels, checked by eye). Expected = result on the same picture in digital form."]
(OUT / "tables.md").write_text("\n".join(L) + "\n", encoding="utf-8")
