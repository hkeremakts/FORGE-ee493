# SevvalNidaSagir

**Owner:** Şevval Nida Sağır
**Subsystem:** Vehicle Motion – drive system, 3D-printed chassis, low-level motor control (ESP32: encoders, wheel-speed PID, odometry)
**Related requirements:** _FR codes to be added from the Proposal Report (Requirement Analysis)_

## What this part does
Moves the robot. It is a differential-drive base: two JGB37-520 12 V encoder motors, each driven by a BTS7960 board, with Pololu ball casters. An ESP32 counts the encoders, runs a PI speed loop for each wheel and computes odometry. It takes speed commands from the Raspberry Pi 4 over USB serial; the protocol is being defined with Ömer in `OmerFurkanDirier/pi_esp32_link/`. The 3D-printed PETG chassis has two decks and a camera/UWB mast. The top plate takes the Pi 4 (58 × 49 mm, M2.5 holes) and the mast top takes the Pi Camera V2 (21 × 12.5 mm, M2 holes). The same plates support two wheel layouts (A: wheels at the front, B: wheels in the middle).

## Folder contents
| Path | What |
|---|---|
| `docs/RAPTOR_chassis_drawings_v2.pdf` | Dimensioned drawings (9 pages): overall size, layouts A/B, plates, bracket, motor, BOM |
| `docs/RAPTOR_drive_BOM_v2.xlsx` | Bill of materials with links, status and price formulas |
| `docs/RAPTOR_Motor_Secenekleri.pdf` | Motor options comparison (Turkish shops) |
| `chassis/stl/` | Print-ready parts (all fit a 220 × 220 mm bed) |
| `chassis/step/` | Same parts and both assemblies (`montaj_A/B.step`) for editing in CAD |
| `chassis/motor_model/` | JGB37-520 3D model (STEP/STL, drawn from the datasheet) |
| `chassis/cad/` | Parametric CadQuery source and scripts for drawings, BOM and clash check |
| `docs/RAPTOR_plaka_delikleri.png` | Top view of both plates: which hole is for what (brackets, caster, pillars, mast socket) |
| `firmware/test9_odometri_v2/` | **Current robot firmware.** Wi-Fi drive page, PI wheel speed control, encoder odometry, automatic 180°/360° turns and 100–300 cm moves, Wi-Fi cut test |
| `firmware/test9_odometri_450rpm/` | Previous version (450 rpm limit, no automatic moves) |
| `firmware/test9_odometri/`, `test8_wifi/` | Earlier Wi-Fi versions (150 rpm limit; test8 has no odometry) |
| `firmware/test7_pid/` | PI wheel speed control, commands over Serial only |
| `firmware/test6_iki_motor/` | Both motors in open loop (PWM %), wheel rpm printout |
| `firmware/tvm1_encoder_sayim/` | Encoder counts for 10 hand turns (test sheet T-VM1 / device check) |
| `firmware/test5_motor_encoder/`, `bts7960_test/` | Bench tests: one motor + driver + encoder |
| `firmware/pin_*` | Pin and solder-joint checks for the ESP32 (single pins, all pins, reset finder) |
| `firmware/legacy_mdd3a/` | First sketches (written for a Cytron MDD3A) |
| `tests/Vehicle_Motion_Test_Sheet.docx` | Test sheet for the new rubric: device checks + T-VM1 to T-VM4 with empty result tables |
| `tests/bench_test_procedure.pdf` | Bench test procedure and record sheet (Tests 1–5), with wiring diagrams and pinouts |
| `tests/bench_test_procedure_TR.pdf`, `.html` | Turkish version / browser version of the same procedure |
| `tests/hand_notes/` | Original hand-written test sketches |

## How to run it
- **Chassis:** print the STL files in PETG. Print settings and assembly order are in the drawings PDF.
- **Regenerate CAD:** `pip install cadquery`, then in `chassis/cad`: `python3 raptor_chassis.py` (writes `out/`) and `python3 check.py` (clash check).
- **Robot firmware:** Arduino IDE 2, board "ESP32 Dev Module", esp32 core **3.3.x** (not 4.0). No extra libraries. Upload `firmware/test9_odometri_v2/test9_odometri_v2.ino` (battery disconnected). Then join the Wi-Fi network **RAPTOR** (password `raptor123`) and open `192.168.4.1`. Serial Monitor (115200, New Line) also works: `I 60`, `G 60`, `L 60`, `R 60`, `S`, `O` (reset position), `TC <mm>` / `TI <mm>` (calibration).

## Pin map (wiring of 13.12.2026)
| | Left motor | Right motor |
|---|---|---|
| BTS7960 RPWM | GPIO 18 | GPIO 23 |
| BTS7960 LPWM | GPIO 14 | GPIO 19 |
| Encoder A (yellow) | GPIO 21 | GPIO 32 |
| Encoder B (green) | GPIO 22 | GPIO 33 |
- Driver VCC, R_EN, L_EN and the encoder supply (blue) on ESP32 3V3; all grounds common with battery −.
- Motor direction is reversed in firmware for both motors, the right encoder sign too.
- Do not use RX0/TX0 (next to GPIO 21/22): a wire there blocks uploading.

## Current status
- **Vehicle motion works on the robot:** both wheels under PI speed control (20 Hz), Wi-Fi remote control with a 0.5 s stop timeout, encoder odometry (x, y, heading).
- **Calibration:** 825 counts per wheel turn (measured, 10 turns = 8250); effective wheel diameter 60.9375 mm (3 m runs); track width 184 mm (nominal, still to calibrate).
- **Power:** the ESP32 is powered and commanded over the Raspberry Pi USB port; the Pi runs from a power bank for now. Motors run from the 3S battery.
- **Hardware:** second ESP32 (WROOM-32D) in use; the first one had bad header solder joints.

## Open problems
- Calibrate the track width with a 360° turn; test the automatic moves of `test9_odometri_v2` on the robot.
- Fill the test sheet tables (3 trials per row) and analyse mean, std and error.
- Serial command protocol with the Pi (Ömer's `pi_esp32_link`).
- Optional: read the BTS7960 current-sense pins (R_IS / L_IS) for stall detection.

## Large files (Google Drive links)
- None yet.
