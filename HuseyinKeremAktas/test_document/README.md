# Test Document – Object Detection part

Our part of the team Test Document, for the critical subsystem **object detection with the camera (human and RC car)**.
Detection runs on saved images from the robot camera (allowed for the Module Test Demo).

- **v4, current (2026-12-15):** two files.
  - Report: [`RAPTOR_Test_Document_Object_Detection_v4.docx`](RAPTOR_Test_Document_Object_Detection_v4.docx) /
    [`.pdf`](RAPTOR_Test_Document_Object_Detection_v4.pdf), 16 pages. Same content as v3, but the **result tables of
    Section 8 are empty** (planned rows and expected values only). Word limits: every procedure step ≤ 25 words,
    every section's explanation ≤ 400 words (also in the tables file).
  - Filled tables: [`RAPTOR_Test_Tables_Object_Detection_v4.docx`](RAPTOR_Test_Tables_Object_Detection_v4.docx) /
    [`.pdf`](RAPTOR_Test_Tables_Object_Detection_v4.pdf), 7 pages: Section 8 with all results.
- v3 (2026-12-15):
  [`RAPTOR_Test_Document_Object_Detection_v3.docx`](RAPTOR_Test_Document_Object_Detection_v3.docx) /
  [`.pdf`](RAPTOR_Test_Document_Object_Detection_v3.pdf). As v2, plus: all device checks passed (Table OD-V), new
  Section 11 *Discussion*, result "mostly passed, with a couple of small problems" (criterion (d) and two OD-1 bearing
  rows). OD-2 uses **printed pictures** (no real RC car available): 7 photos at about 1 m (5 RC cars, 2 rovers, from
  `dataset_samples/`), taken 15 Dec with the Pi 3 by Ömer Furkan Dirier and me. **All 7 found** by round 4 (confidence
  0.81–0.93), Table OD-2 filled (`scripts/eval_od2_prints.py`). Discussion: improve RC car detection, test a real RC car.
- v2 (2026-12-15):
  [`RAPTOR_Test_Document_Object_Detection_v2.docx`](RAPTOR_Test_Document_Object_Detection_v2.docx) /
  [`.pdf`](RAPTOR_Test_Document_Object_Detection_v2.pdf). All person tests filled in for the **round-4 model**. The RC car test
  is now **OD-2**; it is being repeated, so **Table OD-2 is empty** (photo plan: Table OD-P, 30 photos at free
  positions). No lighting test and no CPU laptop. The plan gives the photos that were taken (OD-1: 135, OD-5: 3 per
  row, OD-6: 56). Result: criteria (a), (b), (c), (e) met, **(d) fails** (8 false persons in 56 person-free images).
  First OD-2 attempt (14 Dec, `data/test_photos/OD-2/attempt1`): rover found in 2 of 30 photos.
- v1 (2026-12-13), round-3 model:
  [`RAPTOR_Test_Document_Object_Detection_v1.docx`](RAPTOR_Test_Document_Object_Detection_v1.docx) /
  [`.pdf`](RAPTOR_Test_Document_Object_Detection_v1.pdf).
- Team version (plan, empty tables):
  [`documents/RAPTOR_Subsystem_Test_Documents.pdf`](../../documents/RAPTOR_Subsystem_Test_Documents.pdf), pages 26–39.
- Earlier draft without results (2026-12-04):
  [`documents/RAPTOR_Test_Document_Object_Detection.docx`](../../documents/RAPTOR_Test_Document_Object_Detection.docx).

## Rebuilding
`source/` holds the generator. The measured values come from `raptor-detection/results/module_test/tables.md`. In
`raptor-detection/`, run first: `eval_module_test.py` (person tests), `rc_car_expected.py` (RC car size curve),
`eval_od2_prints.py` (OD-2), `eval_rover_photos.py` (OD-6), then `module_test_tables.py`.

1. `python figs.py out` draws the two figures.
2. `node build.js out` writes the report (empty result tables) into `out/`; `MODE=tables node build.js out` writes the
   file with the filled tables. It needs the `docx` npm package.
3. `powershell -File topdf.ps1 <full path .docx> <full path .pdf>` makes the PDF with Microsoft Word.

## Still open
- Criterion (d): confirm a higher person threshold (τ = 0.50) on new person-free photos, or train with photos of this room.
- OD-2 with a real RC car, at 0.6–4 m, when one is available.
- RC car: train with photos of our own rover (not the OD-2 test photos).
