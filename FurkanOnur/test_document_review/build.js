// Test Document – critical subsystem: object (human) detection with the camera
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, ShadingType, BorderStyle,
  AlignmentType, HeadingLevel, LevelFormat, PageOrientation, ImageRun, TabStopType, VerticalAlign,
  Footer, PageNumber, Math: M, MathRun: R, MathFraction: F, MathSubScript: Sub, MathSuperScript: Sup,
  MathRadical: Rad, MathSum: Sum, MathFunction: Fn, MathRoundBrackets: RB, TableLayoutType,
} = require("docx");

const OUT = process.argv[2] || "out";
const FONT = "Arial";
const BODY = 22; // 11 pt body
const SMALL = 17; // 8.5 pt tables
const A4W = 11906, A4H = 16838, MARGIN = 1134;
const PW = A4W - 2 * MARGIN;           // 9638 portrait text width
const LW = A4H - 2 * MARGIN;           // 14570 landscape text width
const HEAD_FILL = "DCE6F2", SUB_FILL = "EEF3F9", BLANK_FILL = "FFFFFF", EXP_FILL = "F7F7F7";

// ---------- inline markup: **bold**, *italic*, `code` ----------
function runs(text, opts = {}) {
  const out = [];
  const re = /(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g;
  let last = 0, m;
  const size = opts.size || BODY;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(new TextRun({ text: text.slice(last, m.index), font: FONT, size, bold: opts.bold }));
    const t = m[0];
    if (t.startsWith("**")) out.push(new TextRun({ text: t.slice(2, -2), font: FONT, size, bold: true }));
    else if (t.startsWith("`")) out.push(new TextRun({ text: t.slice(1, -1), font: "Courier New", size: size - 2 }));
    else out.push(new TextRun({ text: t.slice(1, -1), font: FONT, size, italics: true, bold: opts.bold }));
    last = m.index + t.length;
  }
  if (last < text.length) out.push(new TextRun({ text: text.slice(last), font: FONT, size, bold: opts.bold }));
  return out;
}
const P = (text, o = {}) => new Paragraph({
  children: runs(text, o), spacing: { after: o.after ?? 120, before: o.before ?? 0, line: 276 },
  alignment: o.align || AlignmentType.JUSTIFIED, keepNext: o.keepNext,
});
const H1 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun({ text: t, font: FONT })] });
const H2 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun({ text: t, font: FONT })] });
let listInst = 0;
const bullet = (t) => new Paragraph({ children: runs(t), numbering: { reference: "bul", level: 0 },
  spacing: { after: 60, line: 276 }, alignment: AlignmentType.LEFT });
function steps(items) {
  listInst += 1;
  return items.map((t) => new Paragraph({ children: runs(t), numbering: { reference: "num", level: 0, instance: listInst },
    spacing: { after: 60, line: 276 }, alignment: AlignmentType.LEFT }));
}
const caption = (t, before = 120) => new Paragraph({ children: runs(t, { size: 19 }), spacing: { before, after: 80 },
  keepNext: true, alignment: AlignmentType.LEFT });
const figCaption = (t) => new Paragraph({ children: runs(t, { size: 19 }), spacing: { before: 60, after: 200 },
  alignment: AlignmentType.CENTER });

// ---------- equations ----------
let eqNo = 0;
function eq(kids, width = PW) {
  eqNo += 1;
  return new Paragraph({
    tabStops: [{ type: TabStopType.CENTER, position: Math.round(width / 2) }, { type: TabStopType.RIGHT, position: width }],
    spacing: { before: 80, after: 80 },
    children: [new TextRun("\t"), new M({ children: kids }), new TextRun({ text: `\t(${eqNo})`, font: FONT, size: BODY })],
  });
}
const r = (t) => new R(t);
const sub = (b, s) => new Sub({ children: [r(b)], subScript: [r(s)] });
const frac = (n, d) => new F({ numerator: n, denominator: d });

// ---------- tables ----------
const border = { style: BorderStyle.SINGLE, size: 4, color: "9AA5B1" };
const borders = { top: border, bottom: border, left: border, right: border };
function cell(content, width, o = {}) {
  const paras = (Array.isArray(content) ? content : [content]).map((t) => new Paragraph({
    children: runs(String(t), { size: o.size || SMALL, bold: o.bold }),
    alignment: o.align || AlignmentType.LEFT, spacing: { before: 20, after: 20 },
  }));
  return new TableCell({
    children: paras, width: { size: width, type: WidthType.DXA }, borders,
    shading: o.fill ? { type: ShadingType.CLEAR, color: "auto", fill: o.fill } : undefined,
    margins: { top: 40, bottom: 40, left: 70, right: 70 }, verticalAlign: VerticalAlign.CENTER,
    columnSpan: o.span, rowSpan: o.rowSpan,
  });
}
// simple table: header row + body rows (strings)
function table(headers, rows, widths, o = {}) {
  const total = widths.reduce((a, b) => a + b, 0);
  const hdr = new TableRow({ tableHeader: true, children: headers.map((h, i) => cell(h, widths[i], { bold: true, fill: HEAD_FILL })) });
  const body = rows.map((row) => new TableRow({ cantSplit: true, children: row.map((c, i) => cell(c, widths[i], {
    align: o.center && o.center.includes(i) ? AlignmentType.CENTER : AlignmentType.LEFT, bold: o.boldFirst && i === 0 })) }));
  return new Table({ width: { size: total, type: WidthType.DXA }, columnWidths: widths, rows: [hdr, ...body], layout: TableLayoutType.FIXED });
}
// test table: lead columns + metric groups (each: Expected / Actual / Error); actual & error left blank
function testTable(lead, groups, rows, totalWidth) {
  // lead: [{h, w}]; groups: [{h, unit}] ; rows: [[lead values...], [expected per group...]]
  const nG = groups.length;
  const leadW = lead.reduce((a, b) => a + b.w, 0);
  const gW = Math.floor((totalWidth - leadW) / nG);
  const sw = [Math.round(gW * 0.36), Math.round(gW * 0.34)]; sw.push(gW - sw[0] - sw[1]);
  const widths = [...lead.map((l) => l.w)];
  groups.forEach(() => widths.push(...sw));
  const sum = widths.reduce((a, b) => a + b, 0);
  widths[0] += totalWidth - sum;
  const top = new TableRow({ tableHeader: true, children: [
    ...lead.map((l, i) => cell(l.h, widths[i], { bold: true, fill: HEAD_FILL, rowSpan: 2, align: AlignmentType.CENTER })),
    ...groups.map((g) => cell(g.h, gW, { bold: true, fill: HEAD_FILL, span: 3, align: AlignmentType.CENTER })),
  ] });
  const second = new TableRow({ tableHeader: true, children: groups.flatMap(() => [
    cell("Expected", sw[0], { bold: true, fill: SUB_FILL, align: AlignmentType.CENTER }),
    cell("Actual", sw[1], { bold: true, fill: SUB_FILL, align: AlignmentType.CENTER }),
    cell("Error", sw[2], { bold: true, fill: SUB_FILL, align: AlignmentType.CENTER }),
  ]) });
  const body = rows.map(([lv, ev]) => new TableRow({ cantSplit: true, height: { value: 330, rule: "atLeast" }, children: [
    ...lv.map((v, i) => cell(v, widths[i], { align: AlignmentType.CENTER })),
    ...ev.flatMap((e) => [cell(e, sw[0], { align: AlignmentType.CENTER, fill: EXP_FILL }), cell("", sw[1]), cell("", sw[2])]),
  ] }));
  return new Table({ width: { size: totalWidth, type: WidthType.DXA }, columnWidths: widths, rows: [top, second, ...body], layout: TableLayoutType.FIXED });
}
const img = (file, wIn) => {
  const buf = fs.readFileSync(path.join(OUT, file));
  // read PNG size
  const w = buf.readUInt32BE(16), h = buf.readUInt32BE(20);
  const wpx = wIn * 96, hpx = Math.round(wpx * h / w);
  return new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 120 },
    children: [new ImageRun({ type: "png", data: buf, transformation: { width: wpx, height: hpx },
      altText: { title: file, description: file, name: file } })] });
};

// ======================================================================
// CONTENT
// ======================================================================
const portrait = [];
const add = (...x) => portrait.push(...x);

add(new Paragraph({ children: [new TextRun({ text: "FORGE – RAPTOR · Test Document", font: FONT, size: 20, color: "555555" })], spacing: { after: 60 } }));
add(new Paragraph({ heading: HeadingLevel.TITLE, children: [new TextRun({ text: "Critical Subsystem: Object Detection with the Camera (Human Target)", font: FONT })] }));
add(P("**Related requirements:** FR4.2 (detect the target ≤ 2 s); supports FR4.3 and FR4.4  ·  **Status:** procedure ready; result columns are empty and are filled in on the test day.", { align: AlignmentType.LEFT, after: 200 }));

// 1 Aim
add(H1("1. Aim of the Test"));
add(P("This test checks whether the detection subsystem finds a person in still images taken by the robot's own camera, whether the detected box is accurate enough to steer by, and whether the result comes fast enough for the 2 s detection requirement (FR4.2). It also measures how detection changes with the conditions the robot will face: distance, position in the image, lighting, occlusion, walking speed, several people in view and scenes without people. As allowed for this module test, detection runs on saved images, not on the live stream. The live system uses the same model and settings, so the results carry over."));
add(P("The subsystem **passes** the module test if all of the following hold (Table OD-S): (a) a whole visible person (OD-1 rows 1.11, 1.14, 1.17: d = 4–6 m, θ = 0°, E = 300–600 lux, 27 images pooled) is found with a recall of at least 90 %; (b) at both ends of the 1.0–2.0 m following range of FR3.3 (OD-1 rows 1.1–1.3 at d = 1 m and rows 1.4–1.6 at d = 2 m, all three bearings, 27 images pooled each) the recall is at least 70 %, the minimum derived from FR4.2 in Section 3; (c) the bearing MAE at θ = 0°, d ≥ 2 m (OD-1 rows 1.5, 1.8, 1.11, 1.14, 1.17, 45 images pooled) is at most 2°; (d) the false detections over all 40 person-free images stay at or below 0.05 per image at τ = 0.25, that is at most 2 false boxes; and (e) the processing time from a saved image to the result stays at or below 500 ms for every image on both laptops, the share of the 2 s FR4.2 budget given to this subsystem (Section 2). The other tests characterise the subsystem: their expected values are stated, and the measured errors show where it is sensitive."));

// 2 Subsystem under test
add(H1("2. Subsystem Under Test"));
add(P("The camera on the robot takes a 640 × 480 image, the Raspberry Pi 4 saves it as a JPEG, and the image is copied to a laptop. There our detector, a YOLO26s model fine-tuned from COCO weights on three classes (person, rc_car, rover), returns one box per object with class, confidence and position. From the horizontal position of a person's box, the bearing of the person relative to the robot is computed (Eq. 5), which is what the follower controller will use. Only *person* outputs are scored here; boxes of the other two classes are logged but not counted."));
add(P("**Scope with respect to FR4.2.** FR4.2 counts from the moment the target appears. This module test measures the part from the saved image to the result (OD-7). Capturing, encoding and sending the image over Wi-Fi are measured in the video-transfer test of the camera and communication part; the end-to-end detection time is the sum of the two and is checked against 2 s when the parts are integrated. Of the 2 s, this subsystem is given at most 0.5 s per image for processing (t_total max in Table OD-7, pass criterion (e)), which leaves at least 1.5 s for capture and transfer."));
add(caption("**Table OD-A.** Fixed input parameters (kept constant and recorded for every test)."));
add(table(["Item", "Value"], [
  ["Camera", "Raspberry Pi Camera V2 (Sony IMX219), HFOV 62.2°, VFOV 48.8°. If the temporary OV5647 is still mounted: HFOV 53.5°, VFOV 41.4°; use these in Eqs. 1 and 5."],
  ["Sensor mode and image", "Full-view (binned) sensor mode scaled to 640 × 480 px, JPEG quality 93, auto exposure and white balance. Exposure time and analogue gain are saved for every image."],
  ["Camera mounting", "On the robot at height h_cam (measured to the lens centre, about 0.25 m), pitch 0° ± 1°, roll 0° ± 1°, optical axis along θ = 0°."],
  ["Detector", "`raptor_yolo26s_round3.pt` (YOLO26s, 3 classes), SHA-256 `0163b59f…5d152`, frozen for the whole test."],
  ["Inference settings", "Input size 640 px; confidence threshold τ = 0.25 (results also reported at τ = 0.40, the value used by the live tracker); default post-processing; batch size 1."],
  ["Software", "Ultralytics 8.4.220, PyTorch 2.15.0, Python 3.12 (exact versions recorded on the day)."],
  ["Platforms", "GPU laptop: NVIDIA RTX 3060 Laptop GPU. CPU laptop: Intel Iris Xe graphics, no NVIDIA GPU (lower bound)."],
  ["Test images", "Taken only for this test with the robot camera; never used for training or model selection."],
], [2300, PW - 2300]));

// 3 Expected performance
add(H1("3. Expected Performance"));
add(P("A camera close to the floor does not see a person's whole body at short range. With pitch 0°, the highest point visible at distance d is", { keepNext: true }));
add(eq([sub("h", "top"), r("(d)="), sub("h", "cam"), r("+d·"), new Fn({ name: [r("tan")], children: [new RB({ children: [frac([r("VFOV")], [r("2")])] })] })]));
add(P("For h_cam = 0.25 m this gives 0.70 m at 1 m (legs only, 40 % of the height of a 1.75 m person), 1.16 m at 2 m (legs and hips, 66 %), 1.61 m at 3 m (all but the head, 92 %) and the whole body from about 3.3 m on (Figure OD-2). We therefore expect recall to depend on distance mainly through the visible part of the body. The expected values below come from our own earlier measurements: the *lower-body test*, the public test split (person mAP50-95 0.758; 0.772 for all three classes, the value reproduced in check V6) and the speed benchmark. If h_cam differs from 0.25 m, the distance–visibility mapping is recomputed with Eq. 1 before the test."));
add(P("**Expected recall.** In the lower-body test, the frozen round-3 model was run on 217 people from the validation split, which was held out from training and used only to select the checkpoint (τ = 0.25, IoU ≥ 0.5). Each image was cut at a fixed fraction of the person's height, so that only the lower part of the body remained, as a low camera sees it. The model found 90.8 % of whole persons, 86.2 % with 60 % of the height visible, 76.0 % with 40 % visible and 54.4 % with 25 % visible. The visible share at each test distance follows from Eq. 1, and the expected recall is read from these four points by linear interpolation and rounded down: d = 1 m (40 % visible) → ≥ 76 %; d = 2 m (66 %) → ≥ 86 %; d = 3 m (92 %) → ≥ 89 %; d ≥ 4 m (whole person) → ≥ 90 %. The 25 % case corresponds to d ≈ 0.4 m, closer than the floor becomes visible (0.55 m), so it does not occur in the following range. The shares are for a 1.75 m person; they are recomputed with the measured heights of the three test persons before the test. With 217 people these values are uncertain by about ±4 to ±7 percentage points (95 % Wilson interval), and they come from public images rather than our camera, so the measured recall may be lower; Section 9.3 covers this case. At d = 1 m and θ = ±25° part of the body also leaves the image at the side, which may lower recall further."));
add(P("**Minimum recall from FR4.2.** The follower needs a detection within 2 s. The live pipeline processes about 20–30 frames per second, so 2 s contain at least 40 frames. Consecutive frames are almost identical, so we conservatively count only 4 independent chances in 2 s. All 4 are missed with probability (1 − R)⁴; keeping this below 1 % requires R ≥ 68 %, rounded to **70 %**. This minimum is the expected value wherever no direct measurement exists (low light, fast walking, an overlapped person) and the pass limit at both ends of the following range (d = 1 m and 2 m). The expected recall there (≥ 76 % and ≥ 86 %) is above the minimum, but at d = 1 m the margin is small, so this criterion is the most likely to fail if our camera images are harder than the public ones."));
add(caption("**Table OD-B.** Performance metrics and expected values."));
add(table(["Metric", "Condition", "Expected", "Basis"], [
  ["Recall (person found, IoU ≥ 0.5)", "d ≥ 4 m / 3 m / 2 m / 1 m (100 / 92 / 66 / 40 % of the height visible)", "≥ 90 / 89 / 86 / 76 %", "Lower-body test, round-3 model, 217 people (100 / 60 / 40 / 25 % visible: 90.8 / 86.2 / 76.0 / 54.4 %), interpolated, rounded down"],
  ["Minimum recall for following", "Any condition the follower must handle", "≥ 70 %", "FR4.2: (1 − R)⁴ ≤ 1 % (Section 3)"],
  ["Mean IoU of found persons", "d ≥ 4 m (whole) / 3 m / ≤ 2 m and partly hidden", "≥ 0.75 / ≥ 0.70 / ≥ 0.65", "Design target. Person mAP50-95 of 0.758 on the public test split means most boxes overlap their labels well above IoU 0.5, but it is a precision average over IoU 0.5–0.95, not a mean IoU, so no measured value exists. Lower targets for smaller, partly visible boxes, where a few pixels of error weigh more"],
  ["Bearing error (MAE)", "θ = 0°, d ≥ 2 m / θ = ±25° or d = 1 m", "≤ 2° / ≤ 3°", "1° ≈ 9 px; lens distortion at the edges; ±3 cm placement = ±1.7° at 1 m"],
  ["Illuminance", "300 – 1000 lux / 100 lux", "Recall ≥ 90 % / ≥ 70 %; IoU ≥ 0.75 / ≥ 0.70", "300–1000 lux equals the nominal case; at 100 lux more noise and longer exposure, no earlier measurement, so the FR4.2 minimum applies"],
  ["Walking speed", "0 – 0.5 m/s / 1.0 m/s at 4 m", "Recall ≥ 90 % / ≥ 70 %; IoU ≥ 0.75 / ≥ 0.70; bearing ≤ 2° / ≤ 2.5°", "Blur b = 1–4 px (Eq. 9 with t_exp ≈ 15–30 ms, the auto exposure expected at 300–600 lux) is small, but at 1.0 m/s it is largest and H.264 artefacts at 3 Mbit/s grow; no earlier measurement, so the FR4.2 minimum applies"],
  ["Occlusion by a board", "25 / 50 / 75 % of width hidden", "Recall ≥ 87 / 81 / 54 %; IoU ≥ 0.70 / 0.65 / 0.55", "Visible width share (75 / 50 / 25 %) read off the lower-body curve as if it were a visible height share; approximate"],
  ["Several persons", "Separated / overlapping", "Count accuracy ≈ product of the recalls of the persons in view (0.90^k when separated)", "Each person found independently; a hidden rear person is expected at the 70 % minimum"],
  ["False positives", "Person-free images", "≤ 0.05 per image (τ = 0.25)", "Design target; one false box every 20 images"],
  ["Processing time per image", "GPU / CPU laptop", "mean ≤ 20 / 250 ms, p95 ≤ 30 / 400 ms (t_inf)", "Measured ≈ 14 ms (GPU), ≈ 160 ms (CPU)"],
  ["Time from saved image to result (t_total)", "Both laptops, every image", "max ≤ 500 ms", "Share of the FR4.2 budget (2 s) given to processing; ≥ 1.5 s remain for capture and Wi-Fi transfer"],
], [2350, 2550, 2050, PW - 6950]));

// 4 Parameters
add(H1("4. Parameters the Subsystem Is Sensitive To"));
add(P("The parameters below are varied one at a time around the nominal condition (d = 4 m, θ = 0°, E = 300–600 lux, person standing, no occlusion, one person). Person orientation (front, side, back) and the three test persons are varied inside every test, so their effect can be analysed across all images."));
add(caption("**Table OD-C.** Varied parameters, their range and step, and how they are set and measured."));
add(table(["Parameter", "Symbol (unit)", "Range", "Step", "How it is set", "How it is measured", "Test"], [
  ["Distance camera–person", "d (m)", "1 – 6", "1", "Floor marks", "Tape measure (V2)", "OD-1"],
  ["Bearing in the image", "θ (°)", "−25 – +25", "25", "Floor marks at (d·sinθ, d·cosθ)", "Tape measure, geometry", "OD-1"],
  ["Illuminance at the person", "E (lux)", "100 – 1000", "100, 300, 600, 1000", "Ceiling lights, blinds, LED lamp", "Lux meter (V3)", "OD-2"],
  ["Hidden width of the person", "o (%)", "0 – 75", "25", "Person moved behind a board edge", "Tape; checked from labels", "OD-3"],
  ["Walking speed", "v (m/s)", "0 – 1.0", "0.5", "Walking across the axis", "Stopwatch over 2.0 m (V4)", "OD-4"],
  ["Number of persons", "k (–)", "1 – 3", "1; separated or overlapping", "Positions on the floor", "Count", "OD-5"],
  ["Scene without a person", "– ", "4 scene types", "–", "Props", "–", "OD-6"],
  ["Processing platform", "–", "GPU, CPU laptop", "–", "–", "Software timer (V8)", "OD-7"],
  ["Person orientation", "–", "Front, side, back", "90°", "Instruction", "Logged", "OD-1 – OD-3"],
  ["Test person (height, clothing)", "–", "3 persons", "–", "Team members", "Logged", "All"],
  ["Confidence threshold", "τ (–)", "0.05 – 0.95", "0.05", "Software, offline", "–", "Analysis"],
], [2100, 1150, 1150, 1150, 1700, 1600, PW - 8850]));
add(P("Kept fixed but recorded because detection depends on them: camera height h_cam, pitch and roll, exposure time and gain (from the image metadata), background (plain wall or arena), floor colour, and the model file and settings in Table OD-A.", { before: 120 }));

// 5 Devices
add(H1("5. Measurement Devices, Ground Truth and Verification"));
add(P("Every quantity in the test tables comes from one of the devices below. Each device is checked against a known reference before the first image is taken (procedure step 2); the results go into Table OD-V. If a check fails, the device is fixed or replaced and checked again."));
add(caption("**Table OD-D.** Measurement devices with their ground truth and verification."));
add(table(["ID", "Device", "Measures (resolution)", "Ground truth / reference", "Verification", "Acceptance"], [
  ["V1", "Robot camera with `rpicam-still`", "Test images (640 × 480 px)", "Board of known width at known distance; marker on the axis; image header", "(a) Width of view at 1.00 m; (b) marker at 3 m on the axis; (c) image size", "(a) 1.21 m ± 0.04 m (= 2·tan 31.1°); (b) column 320 ± 5 px (± 0.5°); (c) 640 × 480"],
  ["V2", "Tape measure, 8 m", "Distances, floor marks (1 mm)", "Certified 1 m steel ruler", "Compare at 0.50 m and 1.00 m", "± 2 mm"],
  ["V3", "Digital lux meter", "Illuminance E (1 lux)", "Covered sensor (0 lux); second lux meter", "Zero check; compare at ≈ 100, 300, 1000 lux", "0 ± 2 lux; within ± 10 %"],
  ["V4", "Phone stopwatch", "Walking time (0.01 s)", "NTP-synchronised clock (time.is)", "Time a 60 s interval", "± 0.2 s"],
  ["V5", "Spirit level / phone inclinometer", "Camera pitch and roll (0.1°)", "Flat surface, 180° reversal", "Read, reverse, read again", "Difference ≤ 0.5°"],
  ["V6", "Evaluation script", "IoU, matching, recall, bearing", "Synthetic boxes of known IoU; published round-3 test result", "Known cases; rerun the public test split", "IoU exact (± 0.001); mAP50-95 (all three classes) 0.772 ± 0.002"],
  ["V7", "Manual labels (two annotators)", "Ground-truth boxes (1 px)", "Independent second annotator", "Re-label a random 10 % of images", "Presence 100 % equal; mean IoU ≥ 0.85"],
  ["V8", "Software timer `time.perf_counter`", "Processing time (1 µs)", "Known delay; phone stopwatch", "`time.sleep(0.1)` × 50; 60 s run against V4", "100 ± 2 ms; ± 0.2 s"],
], [450, 1550, 1500, 2050, 2000, PW - 7550]));
add(P("**Ground truth for detection.** Whether a person is in the image is known by construction, because every scene is staged. The person's box is labelled by hand around the whole visible person, from the feet to the top of the visible body or the image edge; this matches how the training data was labelled. A person more than 90 % hidden is marked *ignore* and counted neither as found nor as missed. The ground-truth bearing θ_ref comes from the floor mark the person stands on (centre between the feet on the mark). The label also gives a second bearing, from the centre of the hand-drawn box, which separates the detector's error from the camera-geometry error (Section 9). In OD-4 the person moves, so there is no floor mark at the moment of a frame. There the reference is the bearing of the centre of the hand-drawn box (θ_ref = θ of the label, Eq. 5), so OD-4 measures the detector part of the bearing error. As a plausibility check, the position along the path is also interpolated from the frame time between the two timing-mark crossings, x(t) = −1.0 m + 2.0 m · (t − t₁)/(t₂ − t₁), giving θ = arctan(x / 4 m); with the ±10 % speed tolerance this reference is only good to about ±1.5°, so it is not used for the expected values.", { before: 120 }));

// 6 Environment
add(H1("6. Test Environment"));
add(P("The test runs indoors in the lab or in the arena, on at least 8 m × 6 m of free, matte floor, out of direct sunlight. The ceiling lights, the window blinds and one dimmable LED lamp set the illuminance between 100 and 1000 lux, the range our requirements assume. The background is a mostly plain wall with normal lab clutter at the sides; it is photographed once and kept the same for all tests. The camera is mounted on the robot (or on a stand at exactly the same height h_cam if the robot is in use) with its optical axis along the marked θ = 0° line. Eighteen floor marks give the OD-1 positions; the other tests reuse the 4 m mark on the axis (Figure OD-1)."));
add(P("Three team members of different height and clothing act as the target; their height and clothing colours are logged. Props: a 1.2 m × 2.0 m board (cardboard or whiteboard) for OD-3, boxes, chairs and cones for the obstacle scenes, and a TurtleBot, RC car or rover for OD-6 if available. Equipment: the robot with camera and Raspberry Pi 4, both laptops, the devices V1–V8, masking tape and a marker, and the log sheet."));
add(img("fig_topview.png", 5.4));
add(figCaption("**Figure OD-1.** Floor layout (top view): the 18 OD-1 positions on three bearing lines, the OD-3 board, the OD-4 walking path with its timing marks, and the lux meter position."));
add(img("fig_sideview.png", 6.0));
add(figCaption("**Figure OD-2.** Side view: the part of a 1.75 m tall person that a camera at h_cam = 0.25 m sees at 1–4 m (Eq. 1): 40 %, 66 %, 92 % and 100 % of the height."));

// 7 Procedure
add(H1("7. Test Procedure"));
add(H2("7.1 Preparation (once)"));
add(...steps([
  "Mark the camera point O and the θ = 0° axis on the floor. Mark the 18 OD-1 positions at x = d·sinθ, y = d·cosθ (d = 1…6 m, θ = −25°, 0°, +25°) with tape and label each mark (for example `d3 +25`).",
  "Mount the camera at h_cam and measure the height of the lens centre with V2. Level pitch and roll with V5.",
  "Record in the log: model file and SHA-256, software versions, laptop models, h_cam, room, date, time and the persons' heights and clothing.",
  "Create the log sheet `test_log.csv` with the columns: file, test, d, θ, E, o, v, k, person, orientation, exposure time, gain, notes.",
]));
add(H2("7.2 Verification of the measurement devices"));
add(...steps([
  "Carry out checks V1–V8 as described in Table OD-D and enter the readings in Table OD-V.",
  "Continue only when every check passes. Repeat V1 (b) whenever the camera or the robot has been moved.",
]));
add(H2("7.3 Image capture"));
add(P("All still images are taken on the Pi with `rpicam-still -n -t 1000 --mode 1640:1232:10:P --width 640 --height 480 -q 93 --metadata <name>.json -o <name>.jpg` (for the OV5647 use `--mode 1296:972:10:P`). File names encode the condition, for example `OD1_d3_t+25_p2_side.jpg`. After each image the operator checks it on the laptop (sharp, person where expected) and writes the log line at once.", { keepNext: true }));
add(P("**OD-1 Distance and bearing.** Room lights at normal level (300–600 lux, measured once per distance). At each of the 18 marks, each of the three persons stands with the centre of the feet on the mark and is photographed facing the camera, turned 90° and with the back to the camera: 3 × 3 = 9 images per mark, 162 images."));
add(P("**OD-2 Lighting.** Person on the 4 m mark on the axis. Set the illuminance at the person's chest, sensor facing the camera, to 100, 300, 600 and 1000 lux (± 10 %); measure it with V3 before and after each set and note both values. 9 images per level, 36 images."));
add(P("**OD-3 Occlusion.** Board perpendicular to the axis at 3.5 m, its edge on the axis; person on the 4 m mark. Measure each person's shoulder width; move the person sideways so that 0, 25, 50 and 75 % of the width is behind the board. Take the 0 % image first as the reference: the actual hidden share is later computed from the labels (o = 1 − w_visible / w_reference). 9 images per level, 36 images."));
add(P("**OD-4 Walking speed.** Person walks across the axis at 4 m from x = −1.5 m to +1.5 m. The stopwatch (V4) measures the time between the timing marks at x = ±1.0 m: 4.0 s for 0.5 m/s and 2.0 s for 1.0 m/s; a pass is repeated if it is more than 10 % off. Record video with the live-stream settings (`rpicam-vid`, 640 × 480, 30 fps, H.264, 3 Mbit/s) and extract 5 evenly spaced frames between the marks with `ffmpeg`, keeping each frame's time stamp. The times t₁ and t₂ at which the person crosses the timing marks are read from the video. For 0 m/s the person stands side-on at x = 0 for 5 s, once facing each walking direction, recorded with the same video settings so that all three speeds go through the same H.264 path. 3 persons × 2 directions (walking direction, or facing direction at 0 m/s) × 5 frames = 30 frames per speed, 90 frames. The exposure time of each frame is read from the video metadata and used in Eq. 9."));
add(P("**OD-5 Several persons.** All persons at 4 m unless stated: one person (reference); two persons 0.5 m apart; two persons overlapping (second person 1 m behind, 30–50 % hidden); three persons at x = −0.8, 0, +0.8 m; three persons staggered and overlapping. 6 images per configuration (two position sets × front, side, back), 30 images."));
add(P("**OD-6 Person-free scenes.** Ten images each of: the empty room; the arena with obstacles (boxes, chairs, cones); robots (TurtleBot, RC car or rover; extra obstacles if no robot is available); clutter (coats on chairs, backpacks). The robot is turned between images so the views differ. 40 images; no person may be visible, including on posters or screens."));
add(H2("7.4 Labelling"));
add(...steps([
  "Label all images except OD-6 in YOLO format with the class *person*, following the ground-truth rule in Section 5.",
  "A second annotator re-labels a random 10 % (check V7). Disagreements are discussed and corrected before the evaluation.",
]));
add(H2("7.5 Detection and filling in the tables"));
add(...steps([
  "On the GPU laptop, run the evaluation script with the frozen model at τ = 0.25 and τ = 0.40. It writes one CSV line per detection and per ground-truth box, and the metrics for every table row.",
  "Enter the actual values in Tables OD-1 to OD-6 and compute Error = Actual − Expected (Eq. 7). Save every image with the detected and the labelled boxes drawn for the failure review.",
]));
add(H2("7.6 Processing time (OD-7)"));
add(...steps([
  "On each laptop: AC power, other programs closed, the same software versions.",
  "Run 10 warm-up images, then 100 OD-1 images drawn at random with a fixed seed, about the same number from each distance (16 or 17 per distance), one at a time (batch 1). Time the model call alone (t_inf) and the whole path from reading the file to the list of boxes (t_total) with V8. Repeat three times: 300 values per platform.",
]));
add(P("Estimated duration: preparation and verification 1.5 h, capture 2.5 h, labelling 3 h (shared), evaluation 0.5 h.", { before: 120 }));

// ---------- landscape: tables ----------
const land = [];
const L = (...x) => land.push(...x);
L(H1("8. Test Tables"));
L(P("Grey cells hold the expected values (basis in Table OD-B); the Actual and Error columns are filled in on the test day. Error = Actual − Expected; for recall and IoU a negative error means worse than expected, for errors and times a positive one does. Recall is in %, its error in percentage points (pp).", { align: AlignmentType.LEFT }));

L(caption("**Table OD-V.** Verification of the measurement devices (record before the first image)."));
const vW = [600, 2600, 3900, 2400, 1800, 1700, LW - 13000];
L(table(["ID", "Device", "Reference (ground truth)", "Expected", "Measured", "Error", "Pass / fail"], [
  ["V1 a", "Camera: width of view at 1.00 m", "Board of known width at 1.000 m (V2)", "1.21 m ± 0.04 m", "", "", ""],
  ["V1 b", "Camera: axis alignment", "Marker on the axis at 3.000 m", "Column 320 ± 5 px", "", "", ""],
  ["V1 c", "Camera: image size", "Image header", "640 × 480 px", "", "", ""],
  ["V2", "Tape measure", "Certified steel ruler, 0.500 m and 1.000 m", "± 2 mm", "", "", ""],
  ["V3", "Lux meter", "0 lux (covered); second meter at ≈ 100, 300, 1000 lux", "0 ± 2 lux; ± 10 %", "", "", ""],
  ["V4", "Stopwatch", "NTP clock, 60 s", "60.0 ± 0.2 s", "", "", ""],
  ["V5", "Level / inclinometer", "Reversal on a flat surface", "≤ 0.5°", "", "", ""],
  ["V6", "Evaluation script", "Synthetic boxes (IoU 1, 1/3, 0); public test split", "Exact; mAP50-95 (all classes) 0.772 ± 0.002", "", "", ""],
  ["V7", "Labels", "Second annotator on 10 % of images", "100 % presence; IoU ≥ 0.85", "", "", ""],
  ["V8", "Software timer", "`time.sleep(0.1)` × 50; 60 s vs V4", "100 ± 2 ms; ± 0.2 s", "", "", ""],
], vW));

// OD-1
L(caption("**Table OD-1.** Distance and bearing. Parameters: d = 1–6 m, step 1 m; θ = −25° to +25°, step 25°. Fixed: E = 300–600 lux, standing, no occlusion, one person. Trials: 9 images per row (3 persons × front, side, back), 162 in total. Expected recall from the lower-body test (Section 3); for the pass criteria the three bearings at d = 1 m and at d = 2 m, and the three distances d = 4–6 m at θ = 0°, are pooled (27 images each).", 240));
const od1 = [];
for (let d = 1; d <= 6; d++) for (const t of [-25, 0, 25]) {
  const rec = d === 1 ? "≥ 76" : d === 2 ? "≥ 86" : d === 3 ? "≥ 89" : "≥ 90";
  const iou = d <= 2 ? "≥ 0.65" : d === 3 ? "≥ 0.70" : "≥ 0.75";
  const be = (t === 0 && d >= 2) ? "≤ 2" : "≤ 3";
  od1.push([[`1.${od1.length + 1}`, d, t > 0 ? `+${t}` : t, 9], [rec, iou, be]]);
}
L(testTable([{ h: "Row", w: 700 }, { h: "d (m)", w: 800 }, { h: "θ (°)", w: 800 }, { h: "Trials N", w: 900 }],
  [{ h: "Recall (%)" }, { h: "Mean IoU (–)" }, { h: "Bearing MAE (°)" }], od1, LW));

// OD-2
L(caption("**Table OD-2.** Lighting. Parameter: E = 100–1000 lux at 100, 300, 600, 1000 lux (± 10 %). Fixed: d = 4 m, θ = 0°, standing, one person. Trials: 9 images per row.", 240));
L(testTable([{ h: "Row", w: 700 }, { h: "Target E (lux)", w: 1300 }, { h: "Measured E (lux)", w: 1500 }, { h: "Exposure (ms) / gain", w: 1700 }, { h: "Trials N", w: 900 }],
  [{ h: "Recall (%)" }, { h: "Mean IoU (–)" }, { h: "Bearing MAE (°)" }], [
    [["2.1", 100, "", "", 9], ["≥ 70", "≥ 0.70", "≤ 2"]],
    [["2.2", 300, "", "", 9], ["≥ 90", "≥ 0.75", "≤ 2"]],
    [["2.3", 600, "", "", 9], ["≥ 90", "≥ 0.75", "≤ 2"]],
    [["2.4", 1000, "", "", 9], ["≥ 90", "≥ 0.75", "≤ 2"]],
  ], LW));

// OD-3
L(caption("**Table OD-3.** Occlusion. Parameter: hidden width o = 0–75 %, step 25 %. Fixed: d = 4 m, θ = 0°, board at 3.5 m, E = 300–600 lux. Trials: 9 images per row. IoU is measured against the visible part.", 240));
L(testTable([{ h: "Row", w: 700 }, { h: "Target o (%)", w: 1300 }, { h: "Measured o (%)", w: 1500 }, { h: "Trials N", w: 900 }],
  [{ h: "Recall (%)" }, { h: "Mean IoU (–)" }], [
    [["3.1", 0, "", 9], ["≥ 90", "≥ 0.75"]],
    [["3.2", 25, "", 9], ["≥ 87", "≥ 0.70"]],
    [["3.3", 50, "", 9], ["≥ 81", "≥ 0.65"]],
    [["3.4", 75, "", 9], ["≥ 54", "≥ 0.55"]],
  ], LW));

// OD-4
L(caption("**Table OD-4.** Walking speed. Parameter: v = 0–1.0 m/s, step 0.5 m/s. Fixed: d = 4 m, path x = −1.5 to +1.5 m, E = 300–600 lux, live-stream video settings. Trials: 30 frames per row (3 persons × 2 directions × 5 frames). Blur b from Eq. 9. Bearing reference: centre of the labelled box (Section 5).", 240));
L(testTable([{ h: "Row", w: 700 }, { h: "Target v (m/s)", w: 1300 }, { h: "Measured v (m/s)", w: 1500 }, { h: "Exposure (ms) / blur b (px)", w: 1900 }, { h: "Trials N", w: 900 }],
  [{ h: "Recall (%)" }, { h: "Mean IoU (–)" }, { h: "Bearing MAE (°)" }], [
    [["4.1", "0", "", "", 30], ["≥ 90", "≥ 0.75", "≤ 2"]],
    [["4.2", "0.5", "", "", 30], ["≥ 90", "≥ 0.75", "≤ 2"]],
    [["4.3", "1.0", "", "", 30], ["≥ 70", "≥ 0.70", "≤ 2.5"]],
  ], LW));

// OD-5
L(caption("**Table OD-5.** Several persons. Parameter: k = 1–3 persons, step 1, separated or overlapping. Fixed: d = 4 m (rear person 5 m), E = 300–600 lux. Trials: 6 images per row. Count accuracy: share of images in which all k persons are found and there is no false person box (TP = k and FP = 0). Expected: 90 % per visible person and 70 % per partly hidden rear person; count accuracy is the product over the persons in view.", 240));
L(testTable([{ h: "Row", w: 700 }, { h: "Configuration", w: 2600 }, { h: "k", w: 600 }, { h: "Images N", w: 900 }, { h: "GT boxes", w: 900 }],
  [{ h: "Recall (%)" }, { h: "Count accuracy (%)" }], [
    [["5.1", "One person (reference)", 1, 6, 6], ["≥ 90", "≥ 90"]],
    [["5.2", "Two, 0.5 m apart", 2, 6, 12], ["≥ 90", "≥ 81"]],
    [["5.3", "Two, overlapping 30–50 %", 2, 6, 12], ["≥ 80", "≥ 63"]],
    [["5.4", "Three, 0.8 m apart", 3, 6, 18], ["≥ 90", "≥ 73"]],
    [["5.5", "Three, staggered, overlapping", 3, 6, 18], ["≥ 77", "≥ 44"]],
  ], LW));

// OD-6
L(caption("**Table OD-6.** Person-free scenes (false positives). Four scene types, 10 images each. The pass criterion is the pooled rate in row 6.5: at τ = 0.25 at most 2 false person boxes in 40 images (≤ 0.05 per image), at τ = 0.40 none. The scene rows use the same rate, so a single false box in a scene (0.10) shows up as an error and points to its cause. Every rate is given with its exact Poisson interval (Section 9.3).", 240));
L(testTable([{ h: "Row", w: 700 }, { h: "Scene", w: 3400 }, { h: "Images N", w: 900 }],
  [{ h: "False positives per image, τ = 0.25" }, { h: "False positives per image, τ = 0.40" }], [
    [["6.1", "Empty room", 10], ["≤ 0.05", "0"]],
    [["6.2", "Arena with obstacles (boxes, chairs, cones)", 10], ["≤ 0.05", "0"]],
    [["6.3", "Robots (TurtleBot, RC car, rover)", 10], ["≤ 0.05", "0"]],
    [["6.4", "Clutter (coats on chairs, backpacks)", 10], ["≤ 0.05", "0"]],
    [["6.5", "All scenes", 40], ["≤ 0.05 (≤ 2 boxes)", "0"]],
  ], LW));

// OD-7
L(caption("**Table OD-7.** Processing time per image. Platforms: GPU and CPU laptop. Trials: 3 runs × 100 images after 10 warm-up images. Images: 100 OD-1 images, random with a fixed seed, about equal per distance. Pass criterion (e): t_total max ≤ 500 ms, the processing share of the FR4.2 budget; capture and Wi-Fi transfer are measured in the video-transfer test (Section 2).", 240));
L(testTable([{ h: "Row", w: 700 }, { h: "Platform", w: 2600 }, { h: "Trials N", w: 1200 }],
  [{ h: "t_inf mean (ms)" }, { h: "t_inf p95 (ms)" }, { h: "t_total mean (ms)" }, { h: "t_total max (ms)" }], [
    [["7.1", "GPU laptop (RTX 3060 Laptop)", "3 × 100"], ["≤ 20", "≤ 30", "≤ 60", "≤ 500"]],
    [["7.2", "CPU laptop (Intel Iris Xe)", "3 × 100"], ["≤ 250", "≤ 400", "≤ 350", "≤ 500"]],
  ], LW));

// Summary
L(new Paragraph({ children: runs("**Table OD-S.** Summary against the pass criteria.", { size: 19 }), spacing: { before: 0, after: 80 }, keepNext: true, pageBreakBefore: true, alignment: AlignmentType.LEFT }));
L(table(["Criterion", "Required", "Measured", "Pass / fail"], [
  ["Recall, whole person visible (OD-1 rows 1.11, 1.14, 1.17: d = 4–6 m, θ = 0°; 27 images pooled)", "≥ 90 %", "", ""],
  ["Recall at the near end of the following range (OD-1 rows 1.1–1.3: d = 1 m, all bearings; 27 images pooled)", "≥ 70 % (FR4.2 minimum)", "", ""],
  ["Recall at the far end of the following range (OD-1 rows 1.4–1.6: d = 2 m, all bearings; 27 images pooled)", "≥ 70 % (FR4.2 minimum)", "", ""],
  ["Bearing MAE, θ = 0°, d ≥ 2 m (OD-1 rows 1.5, 1.8, 1.11, 1.14, 1.17; 45 images pooled)", "≤ 2°", "", ""],
  ["False positives per person-free image, τ = 0.25 (OD-6 row 6.5, 40 images)", "≤ 0.05 (≤ 2 boxes)", "", ""],
  ["Processing time from saved image to result, every image, both laptops (OD-7, t_total max)", "≤ 500 ms (share of FR4.2)", "", ""],
], [6400, 2600, 3000, LW - 12000]));

// ---------- portrait again: analysis ----------
const ana = [];
const A = (...x) => ana.push(...x);
A(H1("9. Methods for Analysing the Results"));
A(H2("9.1 Matching detections to ground truth"));
A(P("For each image, detections of class *person* with confidence ≥ τ are sorted by confidence and matched greedily to the unmatched ground-truth box with the highest overlap. A match needs"));
A(eq([r("IoU="), frac([r("∣"), sub("B", "det"), r("∩"), sub("B", "ref"), r("∣")], [r("∣"), sub("B", "det"), r("∪"), sub("B", "ref"), r("∣")]), r("≥0.5")]));
A(P("A matched pair is a true positive (TP), an unmatched ground-truth box a false negative (FN), an unmatched detection a false positive (FP). Boxes marked *ignore* are removed together with any detection that overlaps them by IoU ≥ 0.5."));
A(H2("9.2 Performance metrics"));
A(eq([r("R="), frac([r("TP")], [r("TP+FN")]), r(",     P="), frac([r("TP")], [r("TP+FP")]), r(",     "), sub("F", "1"), r("="), frac([r("2PR")], [r("P+R")])]));
A(eq([r("FPI="), frac([sub("FP", "free")], [sub("N", "free")])]));
A(P("R is the recall (detection rate) reported in the tables, FPI the number of false person boxes per person-free image (OD-6). The mean IoU is taken over the true positives of a row. The bearing of a box with horizontal centre u_c is"));
A(eq([sub("θ", "det"), r("="), new Fn({ name: [r("arctan")], children: [new RB({ children: [frac([sub("u", "c"), r("−"), sub("c", "x")], [sub("f", "x")])] })] }),
  r(",     "), sub("f", "x"), r("="), frac([r("W/2")], [new Fn({ name: [r("tan")], children: [new RB({ children: [r("HFOV/2")] })] })]), r("≈530 px")]));
A(P("with image width W = 640 px and principal point c_x = 320 px. The bearing error and its mean absolute value over the N true positives of a row are"));
A(eq([sub("e", "θ"), r("="), sub("θ", "det"), r("−"), sub("θ", "ref"), r(",     "), sub("MAE", "θ"), r("="), frac([r("1")], [r("N")]),
  new Sum({ children: [r("∣"), sub("e", "θ,i"), r("∣")], subScript: [r("i=1")], superScript: [r("N")] })]));
A(P("The error in the performance, as entered in the tables, is"));
A(eq([r("Error=Actual−Expected")]));
A(H2("9.3 Uncertainty of the measured rates"));
A(P("With 6 to 40 trials per row (27 for the pooled pass criteria) a rate is uncertain, so every recall and count accuracy is given with its 95 % Wilson interval (z = 1.96, n trials, measured rate p̂):"));
A(eq([frac([r("p̂+"), frac([new Sup({ children: [r("z")], superScript: [r("2")] })], [r("2n")]), r("±z"),
  new Rad({ children: [frac([r("p̂(1−p̂)")], [r("n")]), r("+"), frac([new Sup({ children: [r("z")], superScript: [r("2")] })], [r("4"), new Sup({ children: [r("n")], superScript: [r("2")] })])] })],
  [r("1+"), frac([new Sup({ children: [r("z")], superScript: [r("2")] })], [r("n")])])]));
A(P("The false-positive rate FPI is a count per image, not a share, so it gets the exact Poisson interval instead: for x false boxes in N images the 95 % bounds are χ²₀.₀₂₅(2x) / 2N and χ²₀.₉₇₅(2x + 2) / 2N. Even with no false box in 40 images the upper bound is 0.09, so 40 images cannot prove FPI ≤ 0.05 with 95 % confidence (about 74 images without a false box would be needed). Criterion (d) is therefore checked on the measured rate and reported with its interval, and more person-free images are added if time allows."));
A(P("A row counts as meeting its expectation if the measured rate reaches the expected value; if only the upper end of the interval does, the row is marked *inconclusive* and repeated with more images when time allows."));
A(H2("9.4 Sensitivity to the parameters"));
A(P("The camera-geometry relations used to set expectations and to read the results are Eq. 1 (visible height) and the motion blur in pixels,"));
A(eq([r("b="), frac([r("v·"), sub("t", "exp"), r("·"), sub("f", "x")], [r("d")])]));
A(P("with t_exp the exposure time from the image metadata. For the expected values t_exp ≈ 15–30 ms is assumed, the auto exposure expected at 300–600 lux; with f_x = 530 px and d = 4 m this gives b ≈ 1 px at 0.5 m/s and up to 4 px at 1.0 m/s. Sensitivity is then analysed from the measured errors in three ways:"));
A(bullet("**One parameter at a time.** For each varied parameter p, the sensitivity of recall is the least-squares slope over its levels, for example in percentage points per metre or per 100 lux:"));
A(eq([sub("S", "p"), r("="), frac([r("ΔR")], [r("Δp")]), r("=")
  , frac([new Sum({ children: [r("("), sub("p", "j"), r("−p̄)("), sub("R", "j"), r("−R̄)")], subScript: [r("j")] })],
    [new Sum({ children: [new Sup({ children: [r("("), sub("p", "j"), r("−p̄)")], superScript: [r("2")] })], subScript: [r("j")] })])]));
A(bullet("**All parameters together.** A logistic regression on every labelled person in OD-1 to OD-4 (about 320 persons) separates effects that the one-at-a-time tests mix, such as distance and visible body part:"));
A(eq([r("logit P(detected)="), sub("β", "0"), r("+"), sub("β", "1"), r("d+"), sub("β", "2"), r("∣θ∣+"), sub("β", "3"), r("E+"), sub("β", "4"), r("o+"), sub("β", "5"), r("v+"), sub("β", "6"), sub("x", "side"), r("+"), sub("β", "7"), sub("x", "back"), r("+"), sub("β", "8"), sub("x", "p2"), r("+"), sub("β", "9"), sub("x", "p3")]));
A(P("x_side, x_back, x_p2 and x_p3 are 0/1 indicators for the orientation and the test person (front-facing and person 1 are the reference), because these are categories, not numbers. Each coefficient gives the change in the odds of detection per unit of its parameter (or relative to the reference category), with a 95 % confidence interval; a coefficient whose interval excludes zero marks a parameter the subsystem is sensitive to."));
A(bullet("**Error decomposition for the bearing.** The total bearing error is split into the detector part (box centre against label centre) and the camera part (label centre against the floor mark). The camera part is fitted against |θ| to show lens distortion; the detector part against d and orientation."));
A(P("The confidence threshold is studied offline: τ is swept from 0.05 to 0.95 in steps of 0.05, and recall (OD-1 to OD-5) and FPI (OD-6) are computed at each step. Processing times are summarised by mean, standard deviation, 95th percentile and maximum; the maximum t_total is entered in Table OD-7, and the share of images above the 2 s limit must be zero."));
A(H1("10. Presentation of the Results"));
A(bullet("The completed Tables OD-V, OD-1 to OD-7 and the summary Table OD-S."));
A(bullet("Recall against distance with one line per bearing, Wilson intervals as error bars, and the expected values as a dashed line; the same data as a heat map over d and θ."));
A(bullet("Recall against illuminance, hidden width and walking speed (one plot each, intervals and expected values marked)."));
A(bullet("Bearing: a scatter plot of θ_det against θ_ref with the line θ_det = θ_ref, and box plots of e_θ for each distance."));
A(bullet("A histogram of the IoU of all true positives."));
A(bullet("A precision–recall curve and a plot of recall and FPI against τ, with τ = 0.25 and 0.40 marked."));
A(bullet("Box plots and histograms of t_inf and t_total for both laptops, with the 2 s limit shown."));
A(bullet("A table of the logistic-regression coefficients with their confidence intervals."));
A(bullet("A gallery of all missed persons and false detections with the boxes drawn, grouped by cause (body part not visible, occlusion, lighting, overlap, other)."));

// ======================================================================
const numbering = { config: [
  { reference: "bul", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
    style: { paragraph: { indent: { left: 500, hanging: 280 } } } }] },
  { reference: "num", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT,
    style: { paragraph: { indent: { left: 500, hanging: 320 } } } }] },
] };
const styles = {
  default: { document: { run: { font: FONT, size: BODY } } },
  paragraphStyles: [
    { id: "Title", name: "Title", basedOn: "Normal", run: { font: FONT, size: 34, bold: true, color: "1F3A5F" },
      paragraph: { spacing: { before: 0, after: 120 }, keepNext: true } },
    { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
      run: { font: FONT, size: 28, bold: true, color: "1F3A5F" }, paragraph: { spacing: { before: 280, after: 120 }, keepNext: true, outlineLevel: 0 } },
    { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
      run: { font: FONT, size: 24, bold: true, color: "1F3A5F" }, paragraph: { spacing: { before: 200, after: 80 }, keepNext: true, outlineLevel: 1 } },
  ],
};
const footer = () => ({ default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [
  new TextRun({ text: "RAPTOR Test Document – Object Detection · page ", font: FONT, size: 16, color: "777777" }),
  new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 16, color: "777777" })] })] }) });
const pPage = { size: { width: A4W, height: A4H }, margin: { top: MARGIN, bottom: MARGIN, left: MARGIN, right: MARGIN } };
const lPage = { size: { width: A4W, height: A4H, orientation: PageOrientation.LANDSCAPE }, margin: { top: MARGIN, bottom: MARGIN, left: MARGIN, right: MARGIN } };

const doc = new Document({
  creator: "FORGE", title: "RAPTOR Test Document – Object Detection", styles, numbering,
  sections: [
    { properties: { page: pPage }, footers: footer(), children: portrait },
    { properties: { page: lPage }, footers: footer(), children: land },
    { properties: { page: pPage }, footers: footer(), children: ana },
  ],
});
Packer.toBuffer(doc).then((b) => {
  fs.writeFileSync(path.join(OUT, "RAPTOR_Test_Document_Object_Detection.docx"), b);
  console.log("written");
});
