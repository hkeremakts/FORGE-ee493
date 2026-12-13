"""Write the filled Tables OD-1, OD-3, OD-4, OD-5 and OD-S (results/module_test/tables.md) from metrics.csv.
Run scripts/eval_module_test.py first. Expected values: Test Document, Section 8. Main values: round-3 model (frozen in the
document), tau = 0.25; round 4 is next to it for comparison."""
import statistics as st

from eval_module_test import FX, OUT, condition, read

pm2 = lambda m, k: f"{T[m, '0'][k + '_mean']:.1f} ± {T[m, '0'][k + '_sd']:.1f}"
M = {(r["model"], r["tau"], r["test"], r["group"], r["key"]): {k: float(v) if v not in ("", None) and k not in ("model", "test", "group", "key") else v
     for k, v in r.items()} for r in read(OUT / "metrics.csv")}
g = lambda t, key, m="round3", tau="0.25", grp="row": M[m, tau, t, grp, key]
sg = lambda v, n=0: f"{v:+.{n}f}"
pm = lambda r, k, n=2: f"{r[k]:.{n}f} ± {r[k + '_sd']:.{n}f}"                    # mean ± standard deviation
T = {(r["model"], r["device"]): {k: float(v) for k, v in r.items() if k not in ("model", "device")} for r in read(OUT / "timing.csv")}
rec = lambda r: f"{r['recall']:.0f} ({r['lo']:.0f}–{r['hi']:.0f})"
L = ["# Module test: filled tables", "", "Made by `scripts/eval_module_test.py` and `scripts/module_test_tables.py`. Model: round 3 (the one frozen in the Test "
     "Document), τ = 0.25. Round 4 is given for comparison. Recall in % with the 95 % Wilson interval; Error = Actual − Expected. "
     "± is the standard deviation of the single values (sample standard deviation, n − 1), for the bearing MAE that of the absolute errors.", "",
     "**Read first:**",
     "- **The labels are not hand-drawn yet.** The boxes were drafted by a standard YOLO11x (COCO) and checked by eye (3 of 294 corrected). That is safe for recall, "
     "but IoU and the label-based bearing error are probably too good, because YOLO11x draws boxes in a similar way to our model. Check V7 (second annotator, 10 %) is open.",
     "- **Bearing error:** \"label\" = against the centre of the labelled box (detector part only). \"Floor mark\" = full error against the 0° axis, only possible at the "
     "centre marks; it contains the camera direction and how exactly the person stood.",
     "- **Light:** no lux meter. The camera estimates about 120–195 lux; the plan asks for 300–600 lux.",
     "- 36 pictures show part of another person at the left edge (x < 60 px). That strip is ignored: 3 detections (round 3) and 5 (round 4) there are not counted.", "",
     "## Table OD-1. Distance and bearing", "",
     "| Row | d (m) | Planned θ (°) | Measured θ (°) | N | Recall exp. | Recall actual | Error (pp) | IoU exp. | IoU actual | Error | Bearing exp. (°) | Floor-mark MAE (°) | Error | Label MAE (°) | Round 4: recall / IoU / label MAE |",
     "|" + "---|" * 16]
E1 = {1: (76, .65), 2: (86, .65), 3: (89, .70), 4: (90, .75), 5: (90, .75), 6: (90, .75)}
n = 0
for d in range(1, 7):
    for side, th in (("left", -25), ("centre", 0), ("right", 25)):
        n += 1
        e, i = E1[d]
        b = 3 if th or d == 1 else 2
        if ("round3", "0.25", "OD-1", "row", f"{d} m {side}") not in M:
            L.append(f"| 1.{n} | {d} | {th if not th else format(th, "+d")} | – | 0 | {e} | not measured | – | {i:.2f} | – | – | {b} | – | – | – | – |")
            continue
        r, q = g("OD-1", f"{d} m {side}"), g("OD-1", f"{d} m {side}", "round4")
        L.append(f"| 1.{n} | {d} | {th if not th else format(th, "+d")} | {r['theta']:.1f} | {r['n']:.0f} | {e} | {rec(r)} | {sg(r['recall'] - e)} | {i:.2f} | {pm(r, 'iou')} | {sg(r['iou'] - i, 2)} | "
                 f"{b} | {pm(r, 'mae_floor') if not th else '–'} | {sg(r['mae_floor'] - b, 2) if not th else '–'} | {pm(r, 'mae')} | {q['recall']:.0f} / {q['iou']:.2f} / {q['mae']:.2f} |")
L += ["", "Deviations: rows 1.15, 1.16 and 1.18 were not recorded (135 of 162 pictures). The left/right marks were at about 12–20°, not 25° (measured θ = bearing of the label centre), "
      "so the floor-mark error exists only for θ = 0. Rows 1.2 and 1.11 miss their bearing target (3.42° > 3°, 2.18° > 2°); the detector part is at most 0.22° there, so the rest is camera direction and foot position.", "",
      "## Table OD-3. Occlusion", "", "| Row | Target o (%) | Measured o (%), mean ± SD (range) | N | Recall exp. | Recall actual | Error (pp) | IoU exp. | IoU actual | Error | Round 4: recall / IoU |", "|" + "---|" * 11]
W = {condition(r["image"])[1:]: float(r["x2"]) - float(r["x1"]) for r in read(OUT / "labels.csv") if r["ignore"] == "0" and condition(r["image"])[0] == "OD-3"}
for n, (o, e, i) in enumerate(((0, 90, .75), (25, 87, .70), (50, 81, .65), (75, 54, .55)), 1):
    h = [100 * (1 - w / W[0, p, q]) for (k, p, q), w in W.items() if k == o]
    r, q = g("OD-3", str(o)), g("OD-3", str(o), "round4")
    L.append(f"| 3.{n} | {o} | {f"{st.mean(h):.0f} ± {st.stdev(h):.0f} ({min(h):.0f}–{max(h):.0f})" if o else "0 (reference)"} | {r['n']:.0f} | {e} | {rec(r)} | {sg(r['recall'] - e)} | {i:.2f} | {pm(r, 'iou')} | {sg(r['iou'] - i, 2)} | {q['recall']:.0f} / {q['iou']:.2f} |")
L += ["", "Missed: person 1 at 75 % in all three orientations (measured 52–66 % hidden), by both models. Deviations: less hidden than planned; the distance was about 4.6 m, not 4 m. "
      "The expected values belong to the target o, so compare the recall with the measured o.", "",
      "## Table OD-4. Walking speed", "", "| Row | Target v (m/s) | Measured v (m/s), mean ± SD (range) | Exposure (ms) / blur (px) | N | Recall exp. | Recall actual | Error (pp) | IoU exp. | IoU actual | Error | Bearing exp. (°) | Label MAE (°) | Error | Round 4: recall / IoU / label MAE |", "|" + "---|" * 15]
F = {r["clip"]: float(r["v_measured"]) for r in read(OUT / "od4_frames.csv")}
for n, (v, e, i, b) in enumerate(((0.0, 90, .75, 2), (0.5, 90, .75, 2), (1.0, 70, .70, 2.5)), 1):
    s = [x for c, x in F.items() if f"_{v:g}mps_" in c]
    r, q = g("OD-4", str(v)), g("OD-4", str(v), "round4")
    L.append(f"| 4.{n} | {v:g} | {f'{st.mean(s):.2f} ± {st.stdev(s):.2f} ({min(s):.2f}–{max(s):.2f})' if v else '0'} | 33.2 / {st.mean(s) * .0332 * FX / 4:.1f} | {r['n']:.0f} | {e} | {rec(r)} | {sg(r['recall'] - e)} | {i:.2f} | {pm(r, 'iou')} | "
             f"{sg(r['iou'] - i, 2)} | {b} | {pm(r, 'mae')} | {sg(r['mae'] - b, 2)} | {q['recall']:.0f} / {q['iou']:.2f} / {q['mae']:.2f} |")
L += ["", "Deviations: no timing marks are visible and most walks did not reach ±1.0 m on both sides, so the speed and the 5 frames come from x = −0.8 to +0.8 m, with x computed from the picture (4 m assumed). "
      f"{sum(abs(x / (1 if '_1mps' in c else .5) - 1) <= .1 for c, x in F.items() if '_0mps' not in c)} of 12 passes are within ±10 % of the target speed. The 30 frames of a row come from 6 clips, so they are not independent and the interval is too narrow.", "",
      "## Table OD-5. Several persons", "", "| Row | Configuration | k | Images | GT boxes | Recall exp. | Recall actual | Error (pp) | Count accuracy exp. | Count accuracy actual | Error (pp) | Round 4: recall / count |", "|" + "---|" * 12]
for n, (c, name, k, e, a) in enumerate((("one", "One person (reference)", 1, 90, 90), ("two_apart", "Two, 0.5 m apart", 2, 90, 81), ("two_overlap", "Two, overlapping", 2, 80, 63),
                                        ("three_apart", "Three, side by side", 3, 90, 73), ("three_overlap", "Three, staggered, overlapping", 3, 77, 44)), 1):
    r, q = g("OD-5", c), g("OD-5", c, "round4")
    ca = 100 * r["count"] / r["images"]
    L.append(f"| 5.{n} | {name} | {k} | {r['images']:.0f} | {r['n']:.0f} | {e} | {rec(r)} | {sg(r['recall'] - e)} | {a} | {ca:.0f} | {sg(ca - a)} | {q['recall']:.0f} / {100 * q['count'] / q['images']:.0f} |")
L += ["", "Deviations: 3 of 6 images per row (one set of positions), so every row is only a first indication. Rear persons were hidden about 20–40 % (5.3) and 0–20 % (5.5), less than the planned 30–50 %. "
      "A fourth person took the place of person 3. At τ = 0.40 round 3 misses the rear person in one picture of row 5.3; nothing else changes in any table.", "",
      "## Table OD-7. Processing time (this laptop only)", "", "| Row | Platform | N | t_inf mean exp. / actual (ms) | t_inf p95 exp. / actual | t_total mean exp. / actual | t_total max limit / actual |", "|" + "---|" * 7,
      *(f"| {n} | {name} | 3 × 100 | 20 / {pm2(m, 'inf')} | 30 / {T[m, '0']['inf_p95']:.1f} | 60 / {pm2(m, 'total')} | 500 / {T[m, '0']['total_max']:.1f} |"
        for n, name, m in (("7.1", "GPU laptop (RTX 3060 Laptop), round 3", "round3"), ("", "same, round 4", "round4"))),
      "| 7.2 | CPU laptop (Intel Iris Xe) | – | not measured | | | |", "", "On mains power; other programs were not closed. Only 9 pictures exist at 6 m, so the distances are not exactly equal in number.", "",
      "## Table OD-S. Pass criteria", "", "| Criterion | Required | Measured (round 3) | Round 4 | Result |", "|---|---|---|---|---|"]
S = lambda k, m="round3": g("OD-S", k, m, grp="pass")
for c, k, name, q in (("a", "a: d=4-6 m, centre", "Recall, d = 4–6 m, θ = 0°", 90), ("b1", "b: d=1 m", "Recall, d = 1 m, all bearings", 70), ("b2", "b: d=2 m", "Recall, d = 2 m, all bearings", 70)):
    r = S(k)
    L.append(f"| ({c}) {name} | ≥ {q} % | {r['tp']:.0f}/{r['n']:.0f} = {rec(r)} % | {S(k, 'round4')['recall']:.0f} % | {'pass' if r['recall'] >= q else 'fail'}* |")
r, q = S("c: centre, d>=2 m"), S("c: centre, d>=2 m", "round4")
L += [f"| (c) Bearing MAE, θ = 0°, d ≥ 2 m (floor mark) | ≤ 2° | {pm(r, 'mae_floor')}° | {pm(q, 'mae_floor')}° | {'pass' if r['mae_floor'] <= 2 else 'fail'}* |",
      "| (d) False detections per person-free image (OD-6) | ≤ 0.05 | not measured | – | open |", f"| (e) Time from saved image to result, both laptops | ≤ 500 ms | GPU: max {T['round3', '0']['total_max']:.1f} ms; CPU: not measured | {T['round4', '0']['total_max']:.1f} ms | open |", "",
      "\\* With the deviations above: less light than planned and labels without the second annotator."]
(OUT / "tables.md").write_text("\n".join(L) + "\n", encoding="utf-8")
