// Test Document – critical subsystem: object detection with the camera (human and RC car).
// Text: team version (documents/RAPTOR_Subsystem_Test_Documents.pdf) + RC car test + results. v2: round-4 model, OD-8 is now OD-2,
// no CPU laptop, the plan matches the photos that were taken. v4: result tables empty here, filled ones built with MODE=tables. v3: device checks done, OD-2 with 7 printed pictures (results of 15 Dec), discussion. Usage: see ../README.md
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, ShadingType, BorderStyle,
  AlignmentType, HeadingLevel, LevelFormat, PageOrientation, ImageRun, TabStopType, VerticalAlign,
  Footer, PageNumber, Math: M, MathRun: R, MathFraction: F, MathSubScript: Sub, MathSuperScript: Sup,
  MathRadical: Rad, MathSum: Sum, MathFunction: Fn, MathRoundBrackets: RB, TableLayoutType,
} = require("docx");

const OUT = process.argv[2] || "out";
// MODE=report: the test document with empty result tables. MODE=tables: only Section 8 with the filled tables.
const MODE = process.env.MODE || "report", EMPTY = MODE === "report";
const TABLES_FILE = "RAPTOR_Test_Tables_Object_Detection_v4";
const bl = (v) => (EMPTY ? "" : v);                 // result value, blank in the report
const FONT = "Arial";
const BODY = 22; // 11 pt body
const SMALL = 17; // 8.5 pt tables
const A4W = 11906, A4H = 16838, MARGIN = 1134;
const PW = A4W - 2 * MARGIN;           // 9638 portrait text width
const LW = A4H - 2 * MARGIN;           // 14570 landscape text width
const HEAD_FILL = "DCE6F2", SUB_FILL = "EEF3F9", EXP_FILL = "F0F0F0", MISS_FILL = "F8D0CC";

// ---------- inline markup: **bold**, *italic*, `code` ----------
function runs(text, opts = {}) {
  text = text.replace(/(\d) (?=(%|px|lux|ms|m|s)(?![A-Za-z0-9]))/g, "$1\u00A0");      // keep number and unit together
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
const H2 = (t, o = {}) => new Paragraph({ heading: HeadingLevel.HEADING_2, pageBreakBefore: o.newPage, children: [new TextRun({ text: t, font: FONT })] });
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
    alignment: o.align || AlignmentType.LEFT, spacing: { before: 20, after: 20 }, keepNext: o.keepNext,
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
// test table: lead columns + metric groups. A group has Expected / Actual / Error, or is one column ({h, single: width}).
// rows: [[lead values], [per group: [expected, actual, error, missed?] or one value]]
function testTable(lead, groups, rows, totalWidth) {
  const mid = AlignmentType.CENTER, three = groups.filter((g) => !g.single);
  const fixed = lead.reduce((a, b) => a + b.w, 0) + groups.reduce((a, g) => a + (g.single || 0), 0);
  const gW = Math.floor((totalWidth - fixed) / three.length);
  const sw = [Math.max(Math.round(gW * 0.3), 960)]; sw.push(Math.round((gW - sw[0]) * 0.6)); sw.push(gW - sw[0] - sw[1]);
  const leadW = lead.map((l) => l.w);
  leadW[0] += totalWidth - fixed - gW * three.length;
  const widths = [...leadW, ...groups.flatMap((g) => (g.single ? [g.single] : sw))];
  const head = (h, w, o) => cell(h, w, { bold: true, fill: HEAD_FILL, align: mid, keepNext: true, ...o });
  const top = new TableRow({ tableHeader: true, cantSplit: true, children: [
    ...lead.map((l, i) => head(l.h, leadW[i], { rowSpan: 2 })),
    ...groups.map((g) => (g.single ? head(g.h, g.single, { rowSpan: 2 }) : head(g.h, gW, { span: 3 }))),
  ] });
  const second = new TableRow({ tableHeader: true, cantSplit: true, children: three.flatMap(() =>
    ["Expected", "Actual", "Error"].map((h, i) => head(h, sw[i], { fill: SUB_FILL }))) });
  const body = rows.map(([lv, ev], n) => { const keepNext = rows.length < 16 && n < rows.length - 1; return new TableRow({ cantSplit: true, height: { value: 330, rule: "atLeast" }, children: [
    ...lv.map((v, i) => cell(v, leadW[i], { align: mid, keepNext })),
    ...ev.flatMap((e, i) => (groups[i].single ? [cell(e, groups[i].single, { align: mid, keepNext })]
      : [cell(e[0], sw[0], { align: mid, fill: EXP_FILL, keepNext }), cell(e[1], sw[1], { align: mid, keepNext }),
        cell(e[2], sw[2], { align: mid, fill: e[3] ? MISS_FILL : undefined, keepNext })])),
  ] }); });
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

// ---------- results: the tables of raptor-detection/results/module_test/tables.md ----------
const MD = fs.readFileSync(path.join(__dirname, "../../raptor-detection/results/module_test/tables.md"), "utf8");
function md(name) {            // rows of the table under "## Table <name>."
  const part = MD.split("## Table ").find((s) => s.startsWith(name + "."));
  return part.split("\n").filter((l) => l.startsWith("|")).slice(2).map((l) => l.split("|").slice(1, -1).map((c) => c.trim().replace(/-(?=\d)/g, "−")));
}
const NM = "not recorded";
// one metric: expected, actual, error; `lower` = smaller is better. A missed target gets a red cell.
const res = (exp, actual, error, lower) => [(lower ? "≤ " : "≥ ") + exp, bl(actual), bl(error), !EMPTY && (lower ? /^\+/.test(error) : /^−/.test(error))];

// ======================================================================
// CONTENT
// ======================================================================
const portrait = [];
const add = (...x) => portrait.push(...x);

add(new Paragraph({ children: [new TextRun({ text: "FORGE – RAPTOR · Test Document", font: FONT, size: 20, color: "555555" })], spacing: { after: 60 } }));
add(new Paragraph({ heading: HeadingLevel.TITLE, children: [new TextRun({ text: "Critical Subsystem: Object Detection with the Camera (Human and RC Car)", font: FONT })] }));
add(P("**Related requirements:** FR4.2 (detect the target ≤ 2 s); supports FR4.3 and FR4.4  ·  **Status (v4):** all person tests and all device checks are done, for the round-4 model. The test is mostly passed, with a couple of small problems: criteria (a), (b), (c) and (e) are met, criterion (d) (false persons) is not (Section 11). The RC car test (OD-2) was done with 7 printed pictures; all were found. A lighting test is not part of this version. In this version the result tables of Section 8 are left empty; the filled tables are in the separate file RAPTOR_Test_Tables_Object_Detection_v4.", { align: AlignmentType.LEFT, after: 200 }));

// 1 Aim
add(H1("1. Aim of the Test"));
add(P("In this test we check three things. First, does the detection subsystem find a person in still images taken with the robot's own camera? Second, is the detected box accurate enough to steer the robot by? Third, does the result come fast enough for the 2 s detection requirement (FR4.2)? We also measure how detection changes under the conditions the robot will face: distance, position in the image, occlusion, walking speed, several people in view and scenes with no people at all. Because the target of the robot can also be an RC car, a separate test (OD-2) measures how well an RC car is found at different distances and angles. No real RC car was available, so OD-2 uses printed pictures of RC cars. As allowed for this module test, detection runs on saved images and not on the live stream. The live system uses the same model and the same settings, so the results carry over."));
add(P("The subsystem **passes** the module test if all five points below hold (Table OD-S). (a) A whole visible person is found with a recall of at least 90 % (OD-1 rows 1.11, 1.14 and 1.15: d = 4–6 m, θ = 0°, E = 300–600 lux, 27 images pooled). (b) At both ends of the 1.0–2.0 m following range of FR3.3 the recall is at least 70 %, which is the minimum we derive from FR4.2 in Section 3 (OD-1 rows 1.1–1.3 for d = 1 m and rows 1.4–1.6 for d = 2 m, all three bearings, 27 images pooled each). (c) The bearing MAE at θ = 0° and d ≥ 2 m is at most 2° (OD-1 rows 1.5, 1.8, 1.11, 1.14 and 1.15, 45 images pooled). (d) Over all 56 person-free images (OD-6) there are at most 0.05 false person boxes per image at τ = 0.25, so at most 2 false boxes in total. (e) The time from a saved image to the result is at most 500 ms for every image on the GPU laptop. This is the share of the 2 s FR4.2 budget that we give to this subsystem (Section 2). The other tests, including the RC car test, describe how the subsystem behaves. Their expected values are stated, and the measured errors show where it is sensitive."));

// 2 Subsystem
add(H1("2. Subsystem Under Test"));
add(P("The camera on the robot takes a 640 × 480 image. The Raspberry Pi 4 (a Raspberry Pi 3 with the same camera for OD-2 and OD-6) saves it as a JPEG and the image is copied to the GPU laptop, where our detector runs. The detector is a YOLO26s model that we fine-tuned from COCO weights on three classes (person, rc_car, rover). It returns one box per object with the class, the confidence and the position. From the horizontal position of a box we compute the bearing of the target relative to the robot (Eq. 5), and this bearing is what the follower controller will use. OD-1 and OD-3 to OD-7 score only the *person* outputs. OD-2 scores only the *rc_car* outputs; a *rover* box on the car is counted as *wrong class*. Boxes of the other classes are logged but not counted."));
add(P("**Scope with respect to FR4.2.** FR4.2 counts from the moment the target appears. This module test only measures the part from the saved image to the result (OD-7). Capturing, encoding and sending the image over Wi-Fi are measured in the video-transfer test of the camera and communication part. The end-to-end detection time is the sum of the two, and it is checked against 2 s when the parts are integrated. Out of the 2 s, this subsystem gets at most 0.5 s per image for processing (t_total max in Table OD-7, pass criterion (e)). That leaves at least 1.5 s for capture and transfer."));
add(caption("**Table OD-A.** Fixed input parameters (kept constant and recorded for every test)."));
add(table(["Item", "Value"], [
  ["Camera", "**Used in the test:** OV5647 (Raspberry Pi Camera V1 type), HFOV 53.5°, VFOV 41.4°. Planned: Raspberry Pi Camera V2 (Sony IMX219), HFOV 62.2°, VFOV 48.8°."],
  ["Sensor mode and image", "Full-view (binned) sensor mode scaled to 640 × 480 px, JPEG, auto exposure and white balance. The camera is mounted upside down, so the images are turned by 180° on the laptop. Exposure time and analogue gain are saved for every image."],
  ["Camera mounting", "On the robot at height h_cam (to the lens centre, about 0.23 m), pitch 0° ± 1°, roll 0° ± 1°, optical axis along θ = 0°."],
  ["Detector", "`raptor_yolo26s_round4.pt` (YOLO26s, 3 classes, round 4), SHA-256 `e4deb879…0096f449f`, the same for all tests. It was trained before the test photos were taken and has never seen them. Version 1 of this document used round 3."],
  ["Inference settings", "Input size 640 px; confidence threshold τ = 0.25 (results also computed at τ = 0.40, the value used by the live tracker); default post-processing; batch size 1."],
  ["Software", "Ultralytics 8.4.220, PyTorch 2.14.1 (CUDA 12.6), Python 3.12.10."],
  ["Platform", "GPU laptop: NVIDIA RTX 3060 Laptop GPU."],
  ["Test images", "Taken only for this test with the robot camera; never used for training or model selection. OD-2: photos of printed RC car pictures from the public test split, which the model was never trained on."],
], [2300, PW - 2300]));

// 3 Expected performance
add(H1("3. Expected Performance"));
add(P("A camera close to the floor does not see a person's whole body at short range. With pitch 0°, the highest point visible at distance d is", { keepNext: true }));
add(eq([sub("h", "top"), r("(d)="), sub("h", "cam"), r("+d·"), new Fn({ name: [r("tan")], children: [new RB({ children: [frac([r("VFOV")], [r("2")])] })] })]));
add(P("The expected values are computed for the planned camera (Camera V2, h_cam = 0.25 m). It sees up to 0.70 m at 1 m, so only the legs are visible (40 % of the height of a 1.75 m person). At 2 m it sees up to 1.16 m (legs and hips, 66 %), at 3 m up to 1.61 m (everything except the head, 92 %), and from about 3.3 m on the whole body. So we expect recall to depend on distance mainly because of how much of the body is visible. The expected values come from our own earlier measurements: the *lower-body test*, the public test split (round-3 split: person mAP50-95 0.765, and 0.772 for all three classes, the same as round 3 and the value check V4 reproduces) and the speed benchmark."));
add(P("The camera used in the test sees less of the body: 35 % at 1 m, 56 % at 2 m, 78 % at 3 m and 99 % at 4 m (Figure OD-2). With the same method the expected recall would be 72, 84, 88 and 92 % instead of 78, 86, 90 and 92 %. We keep the stricter planned values in the tables."));
add(P("**Expected recall.** For the lower-body test we ran the round-4 model on 217 people from the round-3 validation split. These images were not used for training (τ = 0.25, IoU ≥ 0.5). Each image was cut at a fixed fraction of the person's height so that only the lower part of the body was left, the way a low camera sees it. The model found 92.2 % of the whole persons, 85.7 % when 60 % of the height was visible, 78.3 % at 40 % visible and 59.4 % at 25 % visible. Eq. 1 gives the visible share at each test distance, and we read the expected recall from these four points by linear interpolation, rounded down: d = 1 m → ≥ 78 %, d = 2 m → ≥ 86 %, d = 3 m → ≥ 90 % and d ≥ 4 m → ≥ 92 %. With 217 people the values are uncertain by about ±4 to ±7 percentage points (95 % Wilson interval). They also come from public images and not from our camera."));
add(P("**Minimum recall from FR4.2.** The follower needs a detection within 2 s. The live pipeline runs at about 20–30 frames per second, so 2 s contain at least 40 frames. Even at the lowest frame rate of our live camera test on 3 December (8.9 frames per second), 2 s hold about 18 frames. Consecutive frames look almost the same, so to be on the safe side we count only 4 independent chances in 2 s. All 4 are missed with probability (1 − R)⁴, and keeping this below 1 % needs R ≥ 68 %, which we round to 70 %. We use this minimum as the expected value wherever there is no direct measurement (fast walking, an overlapped person), and as the pass limit at both ends of the following range (d = 1 m and 2 m)."));
add(P("**RC car.** No real RC car was available, so OD-2 uses colour prints of pictures from the public test split, which the model was never trained on: 5 RC cars and 2 rovers of `dataset_samples/`. The expected result for each print is the result of the same model on the same picture in digital form. In digital form all 7 are found (and all 13 RC cars and 5 rovers of the 15 sample pictures), so the expected recall is 100 %. The print is a photo of a photo, so our recall can be lower."));
add(caption("**Table OD-B.** Performance metrics and expected values."));
add(table(["Metric", "Condition", "Expected", "Basis"], [
  ["Recall, person (found, IoU ≥ 0.5)", "d ≥ 4 m / 3 m / 2 m / 1 m (100 / 92 / 66 / 40 % of the height visible)", "≥ 92 / 90 / 86 / 78 %", "Lower-body test, round-4 model, 217 people (100 / 60 / 40 / 25 % visible: 92.2 / 85.7 / 78.3 / 59.4 %), interpolated, rounded down"],
  ["Minimum recall for following", "Any condition the follower must handle", "≥ 70 %", "FR4.2: (1 − R)⁴ ≤ 1 % (Section 3)"],
  ["Mean IoU of found persons", "d ≥ 4 m (whole) / 3 m / ≤ 2 m and partly hidden", "≥ 0.75 / ≥ 0.70 / ≥ 0.65", "Design target. The person mAP50-95 of 0.765 means most boxes overlap their labels well above IoU 0.5, but it is not a mean IoU. Lower targets for smaller, partly visible boxes"],
  ["Bearing error (MAE)", "θ = 0°, d ≥ 2 m / beside the axis or d = 1 m", "≤ 2° / ≤ 3°", "1° ≈ 11 px (OV5647); lens distortion at the edges; ±3 cm placement = ±1.7° at 1 m"],
  ["Walking speed", "0 – 0.5 m/s / 1.0 m/s at 4 m", "Recall ≥ 92 % / ≥ 70 %; IoU ≥ 0.75 / ≥ 0.70; bearing ≤ 2° / ≤ 2.5°", "Motion blur of a few pixels (Eq. 9). At 1.0 m/s it is largest and H.264 artefacts grow; no earlier measurement, so the FR4.2 minimum applies"],
  ["Occlusion by a board", "25 / 50 / 75 % of width hidden", "Recall ≥ 88 / 82 / 59 %; IoU ≥ 0.70 / 0.65 / 0.55", "Visible width share (75 / 50 / 25 %) read off the lower-body curve as if it were a visible height share; approximate"],
  ["Several persons", "Separated / overlapping", "Count accuracy ≈ product of the recalls of the persons in view (0.92ᵏ when separated)", "Each person found independently; a hidden rear person is expected at the 70 % minimum"],
  ["False positives", "Person-free images", "≤ 0.05 per image (τ = 0.25)", "Design target; one false box every 20 images"],
  ["Recall, RC car (printed pictures)", "All prints, d ≈ 1 m, free angles", "100 %", "Round-4 model on the same 7 pictures in digital form (all found)"],
  ["Confidence, RC car", "All rows", "–", "Reported only. The prints are not hand-labelled, so there is no IoU"],
  ["Processing time per image", "GPU laptop", "mean ≤ 20 ms, p95 ≤ 30 ms (t_inf)", "Measured ≈ 14 ms"],
  ["Time from saved image to result (t_total)", "GPU laptop, every image", "max ≤ 500 ms", "Share of the FR4.2 budget (2 s) given to processing; ≥ 1.5 s remain for capture and Wi-Fi transfer"],
], [2000, 2250, 2300, PW - 6550]));

// 4 Parameters
add(H1("4. Parameters the Subsystem Is Sensitive To"));
add(P("The person tests vary one parameter at a time around the nominal condition (d = 4 m, θ = 0°, E = 300–600 lux, person standing, no occlusion, one person). Person orientation (front, side, back) and the test persons are varied inside every test, so their effect can be analysed across all images. In the RC car test (OD-2) the printed RC car pictures are placed freely, at free distances and angles, and the distance of each photo is recorded."));
add(caption("**Table OD-C.** Varied parameters, their range and step, and how they are set and measured."));
add(table(["Parameter", "Symbol (unit)", "Range", "Step", "How it is set", "How it is measured", "Test"], [
  ["Distance camera–target", "d (m)", "1 – 6; RC car ≈ 1", "1; RC car ≈ 1", "Floor marks; RC car print placed freely", "Tape measure (V2); RC car: estimated", ["OD-1", "OD-2"]],
  ["Bearing in the image", "θ (°)", "−25 – +25", "25", "Floor marks at (d·sinθ, d·cosθ)", "Tape measure, geometry", "OD-1"],
  ["Angle of the RC car print", "–", "Free", "–", "Print turned freely", "–", "OD-2"],
  ["Hidden width of the person", "o (%)", "0 – 75", "25", "Person moved behind a board edge", "Computed from labels", "OD-3"],
  ["Walking speed", "v (m/s)", "0 – 1.0", "0.5", "Walking across the axis", "From the video (Eq. 9 and Section 7.3)", "OD-4"],
  ["Number of persons", "k (–)", "1 – 3", "1; separated or overlapping", "Positions on the floor", "Count", "OD-5"],
  ["Scene without a person", "–", "4 scene types", "–", "Props", "–", "OD-6"],
  ["Person orientation", "–", "Front, side, back", "90°", "Instruction", "Logged", ["OD-1", "OD-3"]],
  ["Test person (height, clothing)", "–", "3 persons", "–", "Team members", "Logged", ["OD-1 to", "OD-5"]],
  ["Confidence threshold", "τ (–)", "0.05 – 0.95", "0.05", "Software, offline", "–", "Analysis"],
], [1800, 1000, 1350, 1250, 1750, 1500, PW - 8650]));
add(P("Some things are kept fixed but still recorded, because detection depends on them: the camera height h_cam, pitch and roll, the light level, exposure time and gain (from the image metadata), the background (plain wall or arena), the floor colour, and the model file and settings in Table OD-A. Light is not varied in this version of the test.", { before: 120 }));

// 5 Devices
add(H1("5. Measurement Devices, Ground Truth and Verification"));
add(P("Every quantity in the test tables comes from one of the devices below. Each device is checked against a known reference (procedure 7.2), and the results go into Table OD-V. If a check fails, the device is fixed or replaced and checked again."));
add(caption("**Table OD-D.** Measurement devices with their ground truth and verification."));
add(table(["ID", "Device", "Measures (resolution)", "Ground truth / reference", "Verification", "Acceptance"], [
  ["V1", "Robot camera", "Test images (640 × 480 px)", "Board of known width at known distance; marker on the axis; image header", "(a) Width of view at 1.00 m; (b) marker at 3 m on the axis; (c) image size", "(a) 1.01 m ± 0.04 m (= 2·tan 26.75°); (b) column 320 ± 5 px (± 0.5°); (c) 640 × 480"],
  ["V2", "Tape measure, 8 m", "Distances, floor marks, size of the RC car (1 mm)", "Certified 1 m steel ruler", "Compare at 0.50 m and 1.00 m", "± 2 mm"],
  ["V3", "Spirit level / phone inclinometer", "Camera pitch and roll (0.1°)", "Flat surface, 180° reversal", "Read, reverse, read again", "Difference ≤ 0.5°"],
  ["V4", "Evaluation script", "IoU, matching, recall, bearing", "Synthetic boxes of known IoU; published round-3 test result", "Known cases; rerun the public test split", "IoU exact (± 0.001); mAP50-95 (all classes) 0.772 ± 0.002"],
  ["V5", "Labels (two annotators)", "Ground-truth boxes (1 px)", "Independent second annotator", "Re-label a random 10 % of images", "Presence 100 % equal; mean IoU ≥ 0.85"],
  ["V6", "Software timer `time.perf_counter`", "Processing time (1 µs)", "Known delay; phone stopwatch", "`time.sleep(0.1)` × 50; 60 s run against a phone stopwatch", "100 ± 2 ms; ± 0.2 s"],
], [500, 1550, 1500, 2050, 2000, PW - 7600]));
add(P("**Ground truth for detection.** We stage every scene ourselves, so we always know whether a person or the RC car is in the image. The box goes around the whole visible person, from the feet up to the top of the visible body or to the image edge. This is the same way the training data was labelled. A person who is more than 90 % hidden is marked *ignore* and counted neither as found nor as missed. The RC car's box goes around the whole visible car including the wheels, but without a thin antenna wire. In OD-2 this is the car as it appears in the print.", { before: 120 }));
add(P("**Ground truth for the bearing.** θ_ref comes from the floor mark, with the centre between the feet on the mark. The RC car has no floor mark, so its bearing is not scored. The label gives a second bearing, from the centre of the labelled box. Comparing the two separates the detector's error from the camera-geometry error (Section 9). In OD-4 the person is moving, so there is no floor mark at the moment a frame is taken. There the reference is the bearing of the centre of the labelled box (Eq. 5), which means OD-4 measures the detector part of the bearing error."));

// 6 Environment
add(H1("6. Test Environment"));
add(P("We run the test indoors, in the lab or in the arena, on at least 8 m × 6 m of free matte floor and out of direct sunlight, with the room lights at their normal level. The background is a mostly plain wall with the usual lab clutter at the sides. We photograph it once and keep it the same for all tests. The camera is mounted on the robot (or on a stand at exactly the same height h_cam if the robot is in use) with its optical axis along the marked θ = 0° line. Fifteen floor marks give the OD-1 positions. The other person tests reuse the 4 m mark on the axis, and the RC car prints are placed freely (Figure OD-1)."));
add(P("Team members of different height and clothing act as the target, and we log their height and clothing colours. Props: a 1.2 m × 2.0 m board (cardboard or whiteboard) for OD-3, printed RC car pictures for OD-2, and chairs, coats and bags for the scenes of OD-6. Equipment: the robot with the camera and the Raspberry Pi 4 (Raspberry Pi 3 for OD-2 and OD-6), the GPU laptop, the devices V1–V6, masking tape and a marker, and the log sheet."));
add(img("fig_topview.png", 5.2));
add(figCaption("**Figure OD-1.** Floor layout (top view): the 15 OD-1 positions as photographed, the OD-3 board and the OD-4 walking path with its timing marks."));
add(img("fig_sideview.png", 6.0));
add(figCaption("**Figure OD-2.** Side view: the part of a 1.75 m tall person that the camera used in the test (h_cam = 0.23 m) sees at 1–4 m (Eq. 1): 35 %, 56 %, 78 % and 99 % of the height."));

// 7 Procedure
add(H1("7. Test Procedure"));
add(H2("7.1 Preparation (once)"));
add(...steps([
  "Mark the camera point O and the θ = 0° axis on the floor. Mark the 15 OD-1 positions at x = d·sinθ, y = d·cosθ with tape and label each mark (for example `d3 +25`): θ = −25°, 0° and +25° at d = 1–4 m, θ = −25° and 0° at 5 m, and θ = 0° at 6 m.",
  "Mount the camera at h_cam and measure the height of the lens centre with V2. Level pitch and roll with V3.",
  "Record in the log: model file and SHA-256, software versions, laptop model, h_cam, room, light level, date, time, the persons' heights and clothing.",
  "Create the log sheet with the columns: file, test, d, θ, view, o, v, k, person, orientation, exposure time, gain, notes.",
]));
add(H2("7.2 Verification of the measurement devices"));
add(...steps([
  "Carry out checks V1–V6 as described in Table OD-D and enter the readings in Table OD-V.",
  "Continue only when every check passes. Repeat V1 (b) whenever the camera or the robot has been moved.",
]));
add(H2("7.3 Image capture"));
add(P("The photos are taken with our script `quick_photos.py`. It shows the live picture of the Pi camera (`rpicam-vid`, MJPEG, mode `1296:972:10:P`, 640 × 480) and saves one frame when the space bar is pressed, together with the exposure time and the gain. For OD-2 and OD-6 the camera was on the Raspberry Pi 3 (`--pi pi3`: `raspivid`, same mode and size). The file name tells the condition. After each image the operator checks it on the laptop (is it sharp, is the target where we expect it?). **The detector does not run during the capture**, because repeating a photo after a miss would falsify the recall."));
add(P("**OD-1 Distance and bearing.** On each of the 15 marks, each of the three persons stands with the centre of their feet on the mark. We take one photo facing the camera, one turned 90° and one with the back to the camera, so 3 × 3 = 9 images per mark and 135 images in total."));
add(P("**OD-3 Occlusion.** The board stands perpendicular to the axis at 3.5 m with its edge on the axis, and the person stands on the 4 m mark. We move the person sideways so that 0, 25, 50 and 75 % of the width is behind the board. The 0 % image is taken first as the reference, and the actual hidden share is computed later from the labels (o = 1 − w_visible / w_reference). 9 images per level, 36 images."));
add(P("**OD-4 Walking speed.** The person walks across the axis at 4 m, from x = −1.5 m to +1.5 m. The time between the timing marks at x = ±1.0 m should be 4.0 s for 0.5 m/s and 2.0 s for 1.0 m/s, and a pass is repeated if it is more than 10 % off. We record video with the live-stream settings (`rpicam-vid`, 640 × 480, 30 fps, H.264, 3 Mbit/s) and take 5 evenly spaced frames between the marks. For 0 m/s the person stands side-on at x = 0 for 5 s, once facing each walking direction. That gives 3 persons × 2 directions × 5 frames = 30 frames per speed, 90 frames in total. The exposure time is read from the video metadata and used in Eq. 9."));
add(P("**OD-5 Several persons.** Everyone stands at 4 m unless stated otherwise. The configurations are: one person (reference), two persons 0.5 m apart, two persons overlapping (the second one 1 m behind and 30–50 % hidden), three persons at x = −0.8, 0 and +0.8 m, and three persons staggered and overlapping. 3 images per configuration (one set of positions × front, side, back), 15 images."));
add(P("**OD-6 Person-free scenes.** Photos of the lab with no person in it: the empty room (3 images), the room with obstacles such as chairs (12) and clutter such as coats on chairs and bags (13). The robot is turned between images so the views are different. For the robot scene, 28 photos of our rover from 14 December without a person in them are used. 56 images in total, and no person may be visible anywhere, not even on posters or screens. Photos in which part of a person can be seen are left out."));
add(P("**OD-2 RC car (printed pictures).** No real RC car was available, so we use colour prints of pictures from the public test split, which the model was never trained on. Each print is held or placed at about 1 m from the camera, at a free position and angle. We take **7 photos**, one of each print.", { keepNext: true }));
add(caption("**Table OD-P.** Photo plan for OD-2 (number of photos).", 120));
add(table(["Print", "Photos"], [["RC car pictures, about 1 m", "5"], ["Rover pictures, about 1 m", "2"], ["All", "7"]], [3000, 2000], { center: [1] }));
add(...steps([
  "Print the pictures in colour.",
  "Start `quick_photos.py --rotate --pi pi3` (without `--pi pi3` when the camera is on the Raspberry Pi 4). Place the print, step out of the picture and press the space bar. Wrong photo: the `u` key deletes it and goes back.",
  "Follow Table OD-P. Change the print, its position and its angle between photos. Do not move the camera or change the light until all photos are done.",
]));
add(H2("7.4 Labelling"));
add(...steps([
  "Label all images except OD-2 and OD-6 with the class *person*, following the ground-truth rule in Section 5. The OD-2 prints are not labelled: a print counts as found when a box of the right class (*rc_car* or *rover*) at confidence ≥ τ lies on the vehicle, checked by eye.",
  "A second annotator re-labels a random 10 % (check V5). Disagreements are discussed and corrected before the evaluation.",
]));
add(H2("7.5 Detection and filling in the tables"));
add(...steps([
  "On the GPU laptop, run `eval_module_test.py` (OD-2: `eval_od2_prints.py`; OD-6: `eval_rover_photos.py`) with the round-4 model at τ = 0.25 and τ = 0.40. They write the metrics for every table row.",
  "Enter the actual values in the tables and compute Error = Actual − Expected (Eq. 7).",
]));
add(H2("7.6 Processing time (OD-7)"));
add(...steps([
  "On the GPU laptop: AC power, other programs closed, the software versions of Table OD-A.",
  "Run 10 warm-up images, then 100 OD-1 images drawn at random with a fixed seed, about the same number from each distance, one at a time (batch 1). Time the model call alone (t_inf) and the whole path from reading the file to the list of boxes (t_total) with V6. Repeat three times: 300 values.",
]));

// ---------- landscape: tables ----------
const land = [];
const L = (...x) => land.push(...x);
const note = (t) => { if (!EMPTY) L(P(t, { size: SMALL + 1, before: 80, align: AlignmentType.LEFT })); };
if (!EMPTY) L(new Paragraph({ children: [new TextRun({ text: "FORGE – RAPTOR · Test Document – Object Detection", font: FONT, size: 20, color: "555555" })], spacing: { after: 60 } }),
  new Paragraph({ heading: HeadingLevel.TITLE, children: [new TextRun({ text: "Filled Test Tables (Section 8 of the Test Document v4)", font: FONT })] }),
  P("These are the filled tables of Section 8 of the Test Document v4 (`RAPTOR_Test_Document_Object_Detection_v4`), for the round-4 model. The test conditions, methods and the discussion are in that document; the table and section numbers are the same."));
L(H1("8. Test Tables and Results"));
L(P("Grey cells hold the expected values (basis: Table OD-B). Error = Actual − Expected. For recall and IoU a negative error means worse than expected, for errors and times a positive one does. **Red error cells miss the expected value.** Recall and count accuracy are in %, their error in percentage points, and the brackets give the 95 % interval (Section 9.3). **Averages are given as mean ± standard deviation** of the single values (Section 9.2). All results are for the round-4 model at τ = 0.25." + (EMPTY ? ` The tables below show the planned rows and the expected values; **the filled tables are in the separate file ${TABLES_FILE}**.` : ""), { align: AlignmentType.LEFT }));
L(H2("8.1 How the test differed from the plan"));
L(...[
  "**Camera:** the OV5647 was used instead of the Camera V2. It has a narrower view, so a mark at ±25° is almost at the edge of the picture. OD-2 and OD-6 were taken with the same camera on a Raspberry Pi 3.",
  "**Light:** no lux meter was used. The camera's own estimate was about 120–195 lux, which is darker than the planned 300–600 lux.",
  "**Labels:** the boxes were drafted by a standard YOLO11x model and checked by eye (3 of 294 boxes corrected). This is safe for recall, but the IoU and the detector part of the bearing error are probably too good, because YOLO11x draws boxes in a similar way to our model. A second annotator re-labelled 10 % of the images (check V5) and found no problem.",
  "**OD-1:** the left and right positions were at 12–20°, not 25°.",
  "**OD-3:** less of the person was hidden than planned, and the distance was about 4.6 m instead of 4 m.",
  "**OD-4:** no timing marks are visible, so the speed and the frames were taken from the video between x = −0.8 and +0.8 m. Only 5 of the 12 walks were within ±10 % of the target speed.",
  "**OD-5:** a fourth person took the place of person 3. In rows 5.3 and 5.5 the rear persons were hidden by about 20–40 % and 0–20 %, less than the planned 30–50 %.",
  "**OD-2:** no real RC car was available, so 7 printed pictures (5 RC cars, 2 rovers) were used instead of 30 photos at 0.6–4 m. All were taken at about 1 m; the distance was not measured. Some prints were held by hand, and two also show a printed person. The prints are not hand-labelled, so IoU and bearing are not scored.",
  "**OD-6:** there are no photos of other robots (TurtleBot, another RC car); photos of our rover from 14 December are used for the robot scene.",
  "**Bystanders:** in 36 photos a part of another person is visible at the left edge (x < 60 px). This strip is ignored: 5 detections in it are not counted.",
].map(bullet));

L(H2("8.2 Device checks"));
L(caption("**Table OD-V.** Verification of the measurement devices."));
L(table(["ID", "Device", "Reference (ground truth)", "Expected", "Measured", "Error", "Pass / fail"], [
  ["V1 a", "Camera: width of view at 1.00 m", "Board of known width at 1.000 m (V2)", "1.01 m ± 0.04 m", "within the limit", "–", "pass"],
  ["V1 b", "Camera: axis alignment", "Marker on the axis at 3.000 m", "Column 320 ± 5 px", "within the limit", "–", "pass"],
  ["V1 c", "Camera: image size", "Image header", "640 × 480 px", "640 × 480 px", "0", "pass"],
  ["V2", "Tape measure", "Certified steel ruler, 0.500 m and 1.000 m", "± 2 mm", "within the limit", "–", "pass"],
  ["V3", "Level / inclinometer", "Reversal on a flat surface", "≤ 0.5°", "within the limit", "–", "pass"],
  ["V4", "Evaluation script", "Synthetic boxes (IoU 1, 1/3, 0); public test split", "Exact; mAP50-95 (all classes) 0.772 ± 0.002", "Exact; 0.772", "0.000", "pass"],
  ["V5", "Labels", "Second annotator on 10 % of images", "100 % presence; IoU ≥ 0.85", "within the limit", "–", "pass"],
  ["V6", "Software timer", "`time.sleep(0.1)` × 50; 60 s vs phone stopwatch", "100 ± 2 ms; ± 0.2 s", "100.5 ms; 60 s run within the limit", "+0.5 ms", "pass"],
].map((r) => [...r.slice(0, 4), ...r.slice(4).map(bl)]), [700, 2500, 3600, 2700, 2200, 1100, LW - 12800]));

const C = (h, w) => ({ h, w });
L(H2("8.3 Person tests"));
L(caption("**Table OD-1.** Distance and bearing. Parameters: d = 1–6 m, step 1 m; θ = −25° to +25°, step 25° (at 5 m only −25° and 0°, at 6 m only 0°). Fixed: normal room light, standing, no occlusion, one person. Trials: 9 images per row (3 persons × front, side, back). For the pass criteria the three bearings at d = 1 m and at d = 2 m, and the three distances d = 4–6 m at θ = 0°, are pooled (27 images each)."));
L(testTable([C("Row", 620), C("d (m)", 560), C("Planned θ (°)", 900), C("Measured θ (°)", 1020), C("Trials N", 700)],
  [C("Recall (%)"), C("Mean IoU (–)"), C("Bearing MAE from the floor mark (°)"), { h: "Detector part of the bearing MAE (°)", single: 1250 }],
  md("OD-1").map((c) => [[c[0], c[1], c[2], bl(c[3]), c[4]], [res(c[5], c[6], c[7]), res(c[8], c[9], c[10]), c[12] === "–" ? ["≤ " + c[11], "–", "–"] : res(c[11], c[12], c[13], true), bl(c[14])]]), LW));
note("The floor-mark error exists only at θ = 0°, because the side positions were not at their planned angle. Rows 1.2 and 1.11 miss the bearing target. The detector part is smaller there (0.59° and 0.04°), so most of the error comes from the direction of the camera and from where the person stood. The *detector part* is the error against the centre of the labelled box.");

L(caption("**Table OD-3.** Occlusion. Parameter: hidden width o = 0–75 %, step 25 %. Fixed: θ = 0°, board in front of the person. Trials: 9 images per row. IoU is measured against the visible part.", 240));
L(testTable([C("Row", 700), C("Target o (%)", 1300), C("Measured o (%), mean ± SD (range)", 2100), C("Trials N", 900)], [C("Recall (%)"), C("Mean IoU (–)")],
  md("OD-3").map((c) => [[c[0], c[1], bl(c[2]), c[3]], [res(c[4], c[5], c[6]), res(c[7], c[8], c[9])]]), LW));
note("All 3 misses are person 1 at the 75 % level (front, side and back; measured 52–66 % hidden). The expected values belong to the target o. Because less was hidden than planned, the positive errors of rows 3.2–3.4 look better than they are.");

L(caption("**Table OD-4.** Walking speed. Parameter: v = 0–1.0 m/s, step 0.5 m/s. Fixed: d = 4 m, live-stream video settings. Trials: 30 frames per row (3 persons × 2 directions × 5 frames). Blur b from Eq. 9. Bearing reference: centre of the labelled box (Section 5).", 240));
L(testTable([C("Row", 620), C("Target v (m/s)", 950), C("Measured v (m/s), mean ± SD (range)", 2100), C("Exposure (ms) / blur b (px)", 1350), C("Trials N", 750)], [C("Recall (%)"), C("Mean IoU (–)"), C("Bearing MAE (°)")],
  md("OD-4").map((c) => [[c[0], c[1], bl(c[2]), bl(c[3]), c[4]], [res(c[5], c[6], c[7]), res(c[8], c[9], c[10]), res(c[11], c[12], c[13], true)]]), LW));
note("The mean and standard deviation of v are over the 6 clips of a row. The 30 frames of a row come from these 6 clips, so they are not independent and the real interval is wider than shown.");

L(caption("**Table OD-5.** Several persons. Parameter: k = 1–3 persons, step 1, separated or overlapping. Fixed: d = 4 m (rear person 5 m). Trials: 3 images per row. Count accuracy: share of images in which all k persons are found and there is no false person box. Expected: 92 % per visible person and 70 % per partly hidden rear person; count accuracy is the product over the persons in view.", 240));
L(testTable([C("Row", 700), C("Configuration", 2800), C("k", 500), C("Images N", 900), C("GT boxes", 900)], [C("Recall (%)"), C("Count accuracy (%)")],
  md("OD-5").map((c) => [c.slice(0, 5), [res(c[5], c[6], c[7]), res(c[8], c[9], c[10])]]), LW));
note("With 3 images per row these results are only a first indication. At τ = 0.40 the results of all person tables are the same.");

L(caption("**Table OD-6.** Person-free scenes (false person boxes). Four scene types. The pass criterion is the pooled rate in row 6.5: at τ = 0.25 at most 2 false person boxes in 56 images (≤ 0.05 per image), at τ = 0.40 none. The τ = 0.25 rates are given with their exact Poisson interval (Section 9.3).", 240));
const fpe = (a, e) => { const d = (parseFloat(a) - e).toFixed(3); return d.startsWith("-") ? "−" + d.slice(1) : "+" + d; };
const boxes = (k) => `${k} box${k === "1" ? "" : "es"}`;
L(testTable([C("Row", 700), C("Scene", 3600), C("Images N", 900)], [C("False person boxes per image, τ = 0.25"), C("False person boxes per image, τ = 0.40"), { h: "False boxes, τ = 0.50", single: 1100 }],
  md("OD-6").map((c) => [c.slice(0, 3), [
    [c[0] === "6.5" ? "≤ 0.05 (≤ 2 boxes)" : "≤ 0.05", bl(`${c[5]}; ${boxes(c[4])}`), bl(fpe(c[5], 0.05)), !EMPTY && parseFloat(c[5]) > 0.05],
    ["0", bl(`${c[7]}; ${boxes(c[6])}`), bl(fpe(c[7], 0)), !EMPTY && parseFloat(c[7]) > 0], bl(c[8])]]), LW));
note("Most false persons are a white plastic bag next to a box on the far desk, and once the coat on a chair. Row 6.3 uses 28 photos of our rover (14 December) without a person. The τ = 0.50 column was added after the results were seen (Section 8.6). Round 3 gives 7 false boxes at τ = 0.25 and 6 at τ = 0.40.");

L(H2("8.4 Processing time"));
L(caption("**Table OD-7.** Processing time per image. Platform: GPU laptop. Trials: 3 runs × 100 OD-1 images after 10 warm-up images. Pass criterion (e): t_total max ≤ 500 ms, the processing share of the FR4.2 budget; capture and Wi-Fi transfer are measured in the video-transfer test (Section 2)."));
const t7 = md("OD-7")[0];
const split = (c) => { const [e, a] = c.split(" / "), d = (parseFloat(a) - e).toFixed(1);      // a = "mean ± SD"
  return res(e, a, d.startsWith("-") ? "−" + d.slice(1) : "+" + d, true); };
L(testTable([C("Row", 620), C("Platform", 2000), C("Trials N", 950)], [C("t_inf mean (ms)"), C("t_inf p95 (ms)"), C("t_total mean (ms)"), C("t_total max (ms)")], [
  [["7.1", "GPU laptop (RTX 3060 Laptop)", "3 × 100"], t7.slice(3, 7).map(split)],
], LW));
note("On mains power, but other programs were not closed.");

L(H2("8.5 RC car test"));
L(caption("**Table OD-2.** RC car (printed pictures). Parameter: kind of vehicle in the print. Fixed: d ≈ 1 m, room light, free position and angle. Trials: 7 photos of 7 prints (Table OD-P), 15 Dec 2026, Raspberry Pi 3. Expected: result of the same model on the same pictures in digital form (Section 3). Found = a box of the right class at τ = 0.25 on the vehicle, checked by eye."));
const t2 = md("OD-2");
L(testTable([C("Row", 700), C("Condition", 3400), C("Trials N", 800)], [C("Recall (%)"), { h: "Confidence, mean (range)", single: 1700 }, { h: "Wrong class", single: 900 }, { h: "Recall at τ = 0.40 (%)", single: 1100 }, { h: "Round 3: recall (%)", single: 1100 }],
  t2.map((x) => [[x[0], x[1], x[2]], [[x[3], bl(x[4]), bl(x[5].replace(/^[+−]?0$/, "0")), !EMPTY && /^−/.test(x[5])], ...[x[6], x[7], x[8], x[9]].map(bl)]]), LW));
note("Photos `od2a2_02–08.jpg` (`data/test_photos/OD-2/attempt2/`), taken by Ömer Furkan Dirier and Hüseyin Kerem Aktaş. The brackets after the recall give the 95 % interval.");

L(H2("8.6 Summary", { newPage: true }));
const s = md("OD-S"), val = (i) => s[i][2].replace(" = ", " found = ");
L(caption("**Table OD-S.** Summary against the pass criteria."));
L(table(["Criterion", "Required", "Measured", "Pass / fail"], [
  ["(a) Recall, whole person visible (OD-1 rows 1.11, 1.14, 1.15: d = 4–6 m, θ = 0°; 27 images pooled)", "≥ 90 %", val(0), "pass¹"],
  ["(b) Recall at the near end of the following range (OD-1 rows 1.1–1.3: d = 1 m, all bearings; 27 images pooled)", "≥ 70 % (FR4.2 minimum)", val(1), "pass¹"],
  ["(b) Recall at the far end of the following range (OD-1 rows 1.4–1.6: d = 2 m, all bearings; 27 images pooled)", "≥ 70 % (FR4.2 minimum)", val(2), "pass¹"],
  ["(c) Bearing MAE, θ = 0°, d ≥ 2 m (OD-1 rows 1.5, 1.8, 1.11, 1.14, 1.15; 45 images pooled)", "≤ 2°", s[3][2], "pass¹"],
  ["(d) False person boxes per person-free image, τ = 0.25 (OD-6 row 6.5, 56 images)", "≤ 0.05 (≤ 2 boxes)", s[4][2], "**fail**"],
  ["(e) Processing time from saved image to result, every image, GPU laptop (OD-7, t_total max)", "≤ 500 ms (share of FR4.2)", s[5][2], "pass"],
].map((r) => [r[0], r[1], bl(r[2]), bl(r[3])]), [7200, 2500, 3000, LW - 12700]));
note("¹ With the differences listed in Section 8.1, mainly less light than planned.");
L(P("**Result: the module test is mostly passed, with a couple of small problems.** Four of the five pass criteria, (a), (b), (c) and (e), are met with a clear margin, and all device checks passed. Persons are found very well: 291 of 294 in OD-1 to OD-5, and all 81 persons of the pass criteria (a) and (b). The small problems are criterion (d), which is not met at τ = 0.25 (8 false person boxes in 56 person-free images, 0.143 per image; at τ = 0.40, the value used by the live tracker, 2 boxes), and two OD-1 rows that miss their bearing target by 0.16° and 0.61°. Section 11 discusses them.", { before: 160, align: AlignmentType.LEFT }));
L(P("**A higher threshold for persons.** At τ = 0.50 there is 1 false box in 56 images (0.018 per image), and 288 of 294 persons are still found (98 %; at d = 1 m 26 of 27). This would meet criterion (d), but τ = 0.50 was chosen *after* the results were seen, and 56 images cannot prove a rate of 0.05 (Section 9.3). It must be confirmed on new person-free photos, ideally in another room, before it is used.", { align: AlignmentType.LEFT }));

// ---------- portrait again: analysis ----------
const ana = [];
const A = (...x) => ana.push(...x);
A(H1("9. Methods for Analysing the Results"));
A(H2("9.1 Matching detections to ground truth"));
A(P("For each image, detections of the scored class (*person*, or *rc_car* in OD-2) with confidence ≥ τ are sorted by confidence and matched greedily to the unmatched ground-truth box with the highest overlap. A match needs"));
A(eq([r("IoU="), frac([r("∣"), sub("B", "det"), r("∩"), sub("B", "ref"), r("∣")], [r("∣"), sub("B", "det"), r("∪"), sub("B", "ref"), r("∣")]), r("≥0.5")]));
A(P("A matched pair is a true positive (TP), an unmatched ground-truth box a false negative (FN), an unmatched detection a false positive (FP). Unmatched detections whose centre lies in an *ignore* area are not counted."));
A(H2("9.2 Performance metrics"));
A(eq([r("R="), frac([r("TP")], [r("TP+FN")]), r(",     P="), frac([r("TP")], [r("TP+FP")]), r(",     "), sub("F", "1"), r("="), frac([r("2PR")], [r("P+R")])]));
A(eq([r("FPI="), frac([sub("FP", "free")], [sub("N", "free")])]));
A(P("R is the recall (detection rate) reported in the tables, FPI the number of false person boxes per person-free image (OD-6). The mean IoU is taken over the true positives of a row. The bearing of a box with horizontal centre u_c is"));
A(eq([sub("θ", "det"), r("="), new Fn({ name: [r("arctan")], children: [new RB({ children: [frac([sub("u", "c"), r("−"), sub("c", "x")], [sub("f", "x")])] })] }),
  r(",     "), sub("f", "x"), r("="), frac([r("W/2")], [new Fn({ name: [r("tan")], children: [new RB({ children: [r("HFOV/2")] })] })]), r("≈635 px")]));
A(P("with image width W = 640 px and principal point c_x = 320 px. The 635 px hold for the OV5647 (Camera V2: 530 px). The bearing error and its mean absolute value over the N true positives of a row are"));
A(eq([sub("e", "θ"), r("="), sub("θ", "det"), r("−"), sub("θ", "ref"), r(",     "), sub("MAE", "θ"), r("="), frac([r("1")], [r("N")]),
  new Sum({ children: [r("∣"), sub("e", "θ,i"), r("∣")], subScript: [r("i=1")], superScript: [r("N")] })]));
A(P("Every mean in the tables is given with the sample standard deviation s = √(Σ(xᵢ − x̄)² / (n − 1)) of its n single values. For the bearing MAE these values are the absolute errors |e_θ,i|. Recall and count accuracy get an interval instead (Section 9.3), because a single person is only found or not found."));
A(P("The error in the performance, as entered in the tables, is computed from the mean:"));
A(eq([r("Error=Actual−Expected")]));
A(H2("9.3 Uncertainty of the measured rates"));
A(P("With 3 to 30 trials per row (27 to 45 for the pooled pass criteria) a rate is uncertain, so every recall is given with its 95 % Wilson interval (z = 1.96, n trials, measured rate p̂):"));
A(eq([frac([r("p̂+"), frac([new Sup({ children: [r("z")], superScript: [r("2")] })], [r("2n")]), r("±z"),
  new Rad({ children: [frac([r("p̂(1−p̂)")], [r("n")]), r("+"), frac([new Sup({ children: [r("z")], superScript: [r("2")] })], [new Sup({ children: [r("4n")], superScript: [r("2")] })])] })],
  [r("1+"), frac([new Sup({ children: [r("z")], superScript: [r("2")] })], [r("n")])])]));
A(P("The false-positive rate FPI is a count per image and not a share, so it gets the exact Poisson interval. For x false boxes in N images the 95 % bounds are χ²₀.₀₂₅(2x) / 2N and χ²₀.₉₇₅(2x + 2) / 2N. Even with no false box in 56 images the upper bound is 0.066, so 56 images cannot prove FPI ≤ 0.05 with 95 % confidence. For that we would need about 74 images without a false box. So we check criterion (d) on the measured rate and report it with its interval."));
A(P("A row meets its expectation if the measured rate reaches the expected value. If only the upper end of the interval reaches it, we mark the row *inconclusive* and repeat it with more images when there is time."));
A(H2("9.4 Sensitivity to the parameters"));
A(P("The camera-geometry relations used to set expectations and to read the results are Eq. 1 (visible height) and the motion blur in pixels,"));
A(eq([r("b="), frac([r("v·"), sub("t", "exp"), r("·"), sub("f", "x")], [r("d")])]));
A(P("Here t_exp is the exposure time from the image metadata. In the test it was 33.2 ms. With f_x = 635 px and d = 4 m, the measured speeds of 0.51 and 0.95 m/s give a blur of 2.7 px and 5.0 px. We then analyse the sensitivity from the measured errors in three ways:"));
A(bullet("**One parameter at a time.** For each varied parameter p, the sensitivity of recall is the least-squares slope over its levels, for example in percentage points per metre:"));
A(eq([sub("S", "p"), r("="), frac([r("ΔR")], [r("Δp")]), r("=")
  , frac([new Sum({ children: [r("("), sub("p", "j"), r("−p̄)("), sub("R", "j"), r("−R̄)")], subScript: [r("j")] })],
    [new Sum({ children: [new Sup({ children: [r("("), sub("p", "j"), r("−p̄)")], superScript: [r("2")] })], subScript: [r("j")] })])]));
A(bullet("**All parameters together.** A logistic regression on every labelled person in OD-1, OD-3 and OD-4 (261 persons) separates effects that the one-at-a-time tests mix, such as distance and visible body part:"));
A(eq([r("logit P(detected)="), sub("β", "0"), r("+"), sub("β", "1"), r("d+"), sub("β", "2"), r("∣θ∣+"), sub("β", "3"), r("o+"), sub("β", "4"), r("v+"), sub("β", "5"), sub("x", "side"), r("+"), sub("β", "6"), sub("x", "back"), r("+"), sub("β", "7"), sub("x", "p2"), r("+"), sub("β", "8"), sub("x", "p3")]));
A(P("x_side, x_back, x_p2 and x_p3 are 0/1 indicators for the orientation and the test person, with front-facing and person 1 as the reference. Each coefficient gives the change in the odds of detection per unit of its parameter (or compared to the reference category), with a 95 % confidence interval. If the interval of a coefficient does not include zero, the subsystem is sensitive to that parameter. **Limit:** only 3 of the 261 persons were missed, all of them person 1 behind the board. That is too few for a reliable fit, so the regression only makes sense with more difficult images."));
A(bullet("**Error decomposition for the bearing.** We split the total bearing error into a detector part (box centre against label centre) and a camera part (label centre against the floor mark)."));
A(P("For the RC car we compare the result on each print with the result on the same picture in digital form (Section 3)."));
A(P("We study the confidence threshold offline. τ is swept from 0.05 to 0.95 in steps of 0.05, and at each step we compute recall (OD-1 to OD-5) and FPI (OD-6). Processing times are summarised by their mean, standard deviation, 95th percentile and maximum. No image may take longer than the 500 ms limit of criterion (e)."));
A(H1("10. Presentation of the Results"));
A(bullet("The completed tables of Section 8 and the summary Table OD-S."));
A(bullet("Recall against distance with one line per bearing, Wilson intervals as error bars, and the expected values as a dashed line."));
A(bullet("Recall against hidden width and walking speed (one plot each, with intervals)."));
A(bullet("RC car: the 7 photos with the detected boxes."));
A(bullet("Bearing: a scatter plot of θ_det against θ_ref with the line θ_det = θ_ref, and box plots of e_θ for each distance."));
A(bullet("A histogram of the IoU of all true positives, a precision–recall curve, and a plot of recall and FPI against τ, with τ = 0.25 and 0.40 marked."));
A(bullet("Box plots and histograms of t_inf and t_total on the GPU laptop, with the 500 ms limit shown."));
A(bullet("A gallery of all missed targets and false detections with the boxes drawn, grouped by cause."));

A(H1("11. Discussion"));
A(P("**Overall.** The object detection subsystem mostly passes its module test, with a couple of small problems. Four of the five pass criteria are met with a clear margin: a whole visible person is found in all 27 images at 4–6 m (criterion a, at least 90 % required), the person is found in all 27 images at 1 m and in all 27 at 2 m (criterion b, at least 70 % required), the bearing error on the axis is 1.01° (criterion c, at most 2°), and the slowest image takes 19.3 ms (criterion e, at most 500 ms). All device checks passed, so the measured values can be trusted within the limits of Table OD-D. Criterion (d) is not met at the planned threshold."));
A(P("**Distance and visible body part.** The recall is 100 % at every distance from 1 to 6 m and at every bearing, above the expected 78–92 %. This holds even at 1 m, where the camera sees only the legs. The likely reason is the training data: it contains many images that show only the lower part of a person, so the model has learned to find a person from the legs alone, which is the usual view of a camera close to the floor. Round 3 gives the same recall here. The mean IoU is 0.84–0.99, also well above the targets of 0.65–0.75; it is lowest at 1 m, where the box is cut by the top of the image."));
A(P("**Bearing.** The detector itself places the box very accurately: the error of the box centre against the label centre is at most 0.6° at 1 m and below 0.1° from 3 m on. Rows 1.2 and 1.11 miss their bearing target against the floor mark by 0.61° and 0.16°. Because the detector part is small there, this error comes from the direction of the camera and from where the person stood on the mark, not from the detector. It is a small problem of the test set-up; for the follower it means that the camera must be mounted straight, which check V1 b now confirms."));
A(P("**Occlusion, walking and several persons.** The model is robust to occlusion up to about half of the width: all persons are found at the 25 % and 50 % levels. At the 75 % level, which was 34–66 % hidden in reality, 6 of 9 are found; the three misses are the same person in all three orientations. Walking speed has no effect: all frames are found at 0.5 and 1.0 m/s, although the motion blur at 1.0 m/s is about 5 px. With several persons, every person is found and counted correctly, also when they overlap. With only 3 images per row, the OD-5 result is a first indication and not a precise rate."));
A(P("**False persons (criterion d).** This is the main open problem. At τ = 0.25 the model reports 8 false persons in 56 person-free images (0.143 per image, limit 0.05). Most of them are the same white plastic bag next to a box on a desk at the back of the room, and once a coat on a chair; these are objects with a size and outline close to a distant person. The confidence of these boxes is low: at τ = 0.40, the threshold of the live tracker, 2 remain, and at τ = 0.50 only 1 (0.018 per image), while 288 of 294 persons are still found. A person threshold of 0.50 would therefore meet criterion (d) at almost no cost in recall. Because it was chosen after the results were seen, it must be confirmed on new person-free photos, ideally in another room. Adding person-free photos of the lab to the training data is the second way to remove these errors."));
A(P("**Speed.** The processing time of 13.7 ms on average and 19.3 ms at most is far below the 500 ms limit. This leaves almost the whole 2 s budget of FR4.2 for capturing the image and sending it over Wi-Fi, so the detector is not what limits the detection time."));
A(P("**RC car (OD-2).** We could not find a real RC car for the test, so we tried printed pictures of RC cars and rovers instead. All 7 prints were found by the round-4 model with a confidence of 0.81–0.93, and none was given the wrong class. A print is easier than a real car, however: it is a flat, clear picture from the same public datasets the training images come from (but not one of them). A photo of our own rover taken in the same session was not detected, which shows that cars unlike the training data are still a problem. In the future we will improve the RC car detection, for example with training photos of real small cars in our rooms, and find a real RC car to repeat OD-2 with photos at 0.6–4 m."));
A(P("**Limits of the test.** The light was 120–195 lux, darker than the planned 300–600 lux, so the results were obtained under harder conditions than planned. The person labels were drafted by a larger standard model and checked by eye and by a second annotator (V5); IoU and the detector part of the bearing error may still be slightly too good. The test used three or four persons and one room, and some rows have only 9 images, so a recall of 100 % has a 95 % lower bound of 70 %. The end-to-end detection time of FR4.2, including capture and transfer, is checked when the subsystems are integrated."));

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
  new TextRun({ text: (EMPTY ? "RAPTOR Test Document" : "RAPTOR Test Tables") + " – Object Detection · page ", font: FONT, size: 16, color: "777777" }),
  new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 16, color: "777777" })] })] }) });
const pPage = { size: { width: A4W, height: A4H }, margin: { top: MARGIN, bottom: MARGIN, left: MARGIN, right: MARGIN } };
const lPage = { size: { width: A4W, height: A4H, orientation: PageOrientation.LANDSCAPE }, margin: { top: MARGIN, bottom: MARGIN, left: MARGIN, right: MARGIN } };

const doc = new Document({
  creator: "FORGE", title: "RAPTOR Test Document – Object Detection", styles, numbering,
  sections: [
    ...(EMPTY ? [{ properties: { page: pPage }, footers: footer(), children: portrait }] : []),
    { properties: { page: lPage }, footers: footer(), children: land },
    ...(EMPTY ? [{ properties: { page: pPage }, footers: footer(), children: ana }] : []),
  ],
});
Packer.toBuffer(doc).then((b) => {
  fs.writeFileSync(path.join(OUT, (EMPTY ? "RAPTOR_Test_Document_Object_Detection_v4" : TABLES_FILE) + ".docx"), b);
  console.log("written");
});
