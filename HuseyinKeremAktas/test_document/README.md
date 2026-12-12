# Test Document – Object Detection part

Our part of the team Test Document, for the critical subsystem **object detection with the camera (human target)**.
Detection runs on saved images from the robot camera (allowed for the Module Test Demo).

- **Newer version:** the merged team document
  [`documents/RAPTOR_Subsystem_Test_Documents.pdf`](../../documents/RAPTOR_Subsystem_Test_Documents.pdf) (all three
  subsystems, object detection on pages 26–39). It has the expected recall values and changed pass criteria. Use it for
  the test. The files and the generator below are the first version (2026-12-04) and do not contain these changes.
- The first version of the section is in the root folder: [`documents/RAPTOR_Test_Document_Object_Detection.docx`](../../documents/RAPTOR_Test_Document_Object_Detection.docx)
  / [`.pdf`](../../documents/RAPTOR_Test_Document_Object_Detection.pdf). It was the input for the team document.
- This folder only holds the generator.
- The Actual and Error columns are empty and are filled in on the test day.
- The expected recall and count-accuracy cells are also left empty here (filled in in the team document).

Contents, following the Test Document assessment guidelines:
- aim and pass criteria;
- fixed settings;
- expected performance;
- parameters with range and step;
- measurement devices with ground truth and verification;
- test environment (two figures);
- step-by-step procedure;
- seven test tables (OD-1 to OD-7), a device verification table and a summary table;
- analysis methods with equations;
- planned plots.

## Rebuilding
`source/` holds the generator.

1. `python figs.py out` draws the two figures.
2. `node build.js out` writes the .docx into `out/`. Copy the result to `documents/`. It needs the `docx` npm package.
3. LibreOffice converts the .docx to PDF. The PDF needs the `libreoffice-math` package, or the equations are missing.

## Before the test
- Measure the real camera height `h_cam` (0.25 m assumed) and update Eq. 1 and the distance–visibility mapping.
- If the temporary OV5647 camera is still mounted, use its FOV (53.5° × 41.4°).
- Write the evaluation script used in steps 7.5–7.6 and verify it as described in check V6.
