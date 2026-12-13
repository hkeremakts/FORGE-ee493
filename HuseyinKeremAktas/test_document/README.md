# Test Document – Object Detection part

Our part of the team Test Document, for the critical subsystem **object detection with the camera (human target)**.
Detection runs on saved images from the robot camera (allowed for the Module Test Demo).

- **v1, with results (2026-12-13):**
  [`RAPTOR_Test_Document_Object_Detection_v1.docx`](RAPTOR_Test_Document_Object_Detection_v1.docx) /
  [`.pdf`](RAPTOR_Test_Document_Object_Detection_v1.pdf). Text of the team version, plus the RC car test (OD-8), without
  the lighting test (OD-2), with the measured values in the tables.
- Team version (plan, empty tables):
  [`documents/RAPTOR_Subsystem_Test_Documents.pdf`](../../documents/RAPTOR_Subsystem_Test_Documents.pdf), pages 26–39.
- Earlier draft without results (2026-12-04):
  [`documents/RAPTOR_Test_Document_Object_Detection.docx`](../../documents/RAPTOR_Test_Document_Object_Detection.docx).

## Rebuilding
`source/` holds the generator. The measured values come from `raptor-detection/results/module_test/tables.md`, so run
`eval_module_test.py` and `module_test_tables.py` there first. Table OD-8 is still empty in `build.js`.

1. `python figs.py out` draws the two figures.
2. `node build.js out` writes the .docx into `out/`. It needs the `docx` npm package.
3. `powershell -File topdf.ps1 <full path .docx> <full path .pdf>` makes the PDF with Microsoft Word.

## Still to do
- Measure the real camera height `h_cam` (0.23 m assumed).
- Measure the RC car, run `rc_car_expected.py --car <length> <width> <height>` and update Tables OD-B and OD-8.
- Take and label the 90 RC car photos. Take OD-6 and the CPU laptop timing for pass criteria (d) and (e).
