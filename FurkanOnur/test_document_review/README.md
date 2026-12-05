# Test document review (Object Detection)

Reviewed and corrected version of Kerem's test document section, for handover to Kerem.
The originals live in `HuseyinKeremAktas/test_document/` and `documents/` and were not changed.

| File | What |
|---|---|
| `RAPTOR_Test_Document_Object_Detection.docx` | Corrected document, rebuilt from the patched generator |
| `build.js` | Patched generator; replaces `HuseyinKeremAktas/test_document/source/build.js` (figures unchanged) |

Kerem: copy `build.js` into `test_document/source/`, rebuild as described in your README, copy the result to `documents/`.
Open item: the CPU time basis "≈ 160 ms" in Table OD-B has no source in `raptor-detection/results/` (`fps_benchmark.md` gives ≈ 62 ms on the i7-11370H CPU incl. ByteTrack). Please confirm or correct.
