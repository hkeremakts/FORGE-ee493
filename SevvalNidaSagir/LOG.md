# SevvalNidaSagir – Work Log

Newest entry at the top. Format is defined in [RULEBOOK.md](../RULEBOOK.md).

### 2026-12-15 – Automatic moves, test sheet for the new rubric, calibration
- **What I did:**
  - Wrote `firmware/test9_odometri_v2/`: locked driving panel, a Wi-Fi cut test button, total heading without ±180° wrap, m/s next to rpm, and automatic moves (180°/360° left/right, 100/200/300 cm) based on the encoders.
  - Rewrote the vehicle motion test sheet for the new rubric (`tests/Vehicle_Motion_Test_Sheet.docx`): device checks with ground truth, then T-VM1 speed control, T-VM2 straight line, T-VM3 turn in place, T-VM4 safe stop, each with parameter range and step, procedure and analysis method.
  - Ran the vehicle motion tests on the robot and helped the localization team plan how to use the odometry in the UWB/IMU fusion.
- **Decisions:**
  - **Decision:** Effective wheel diameter 60.9375 mm in the firmware.
    **Alternatives considered:** Nominal 65 mm.
    **Reason:** 3 m straight runs showed the encoder distance was about 6 % too long with 65 mm (tyre compression and gear-ratio tolerance).
  - **Decision:** Automatic moves hold the heading (wheel speeds corrected by 60 rpm/rad of heading error), slow down in the last 15 cm / 20° and brake early by speed × 0.08 s.
    **Alternatives considered:** Plain open-loop moves.
    **Reason:** Less sideways drift and less overshoot; in a simple motor model 300 cm ended within 2 cm and 360° within 2°.
  - **Decision:** Test sheet with 4 system-level tests and 3 trials per setting instead of 5 component tests with 5 trials.
    **Alternatives considered:** Keeping the old T-VM1 to T-VM5.
    **Reason:** The rubric grades completeness of each test (ground truth, range and step, analysis), not the number of tests; no oscilloscope is needed because the encoders and the Wi-Fi page give the data.
- **Results / measurements:**
  - Speed over 3 m (stopwatch, 1 trial, 65 mm assumed): 60 rpm −3.7 %, 90 rpm −0.2 %, 120 rpm −2.1 %.
  - 526 cm drive with several turns: final estimated heading 1.9°.
- **Problems / open questions:**
  - Track width (184 mm) not yet calibrated; automatic moves of v2 not yet tried on the robot.
  - Test results still to be written into the test sheet tables with mean and std.
- **Next steps:**
  1. 360° turn calibration of the track width.
  2. Analyse the test results.
  3. Serial protocol with the Pi.

### 2026-12-14 – PI speed control, Wi-Fi control page and odometry
- **What I did:**
  - `firmware/test7_pid/`: PI wheel speed control (20 Hz loop, feed-forward + PI with anti-windup), commands in rpm.
  - `firmware/test8_wifi/`: the ESP32 opens its own access point (RAPTOR) and serves a drive page; hold a button to drive, release to stop.
  - `firmware/test9_odometri/`: encoder odometry (x, y, heading) with a reset button and path map on the page. The team later raised the limit to 450 rpm and PWM 100 % (`test9_odometri_450rpm/`).
  - The ESP32 now runs from the Raspberry Pi USB port (power + data); the Pi runs from a power bank for now.
- **Decisions:**
  - **Decision:** PI instead of PID.
    **Alternatives considered:** Full PID.
    **Reason:** The encoder speed is quantised (about 1.5 rpm per step at 50 ms); a D term would amplify this noise, and the motor behaves like a first-order system.
  - **Decision:** 50 ms control period.
    **Alternatives considered:** 10 ms or 200 ms.
    **Reason:** At 60 rpm about 41 counts arrive in 50 ms (≈2 % resolution), and 50 ms is still several times shorter than the motor time constant (~0.1 s).
  - **Decision:** ESP32 creates its own Wi-Fi network instead of joining METU-Roam.
    **Alternatives considered:** METU-Roam, a team router.
    **Reason:** METU-Roam needs a personal login (it would have to be stored in the code) and may block device-to-device traffic. In the final system the ESP32 gets commands from the Pi over USB anyway.
  - **Decision:** Stop if no web command arrives for 0.5 s.
    **Alternatives considered:** The 5 s Serial timeout.
    **Reason:** If the Wi-Fi drops the robot must not keep driving.
- **Results / measurements:**
  - Both wheels follow the commanded rpm; manual trim (TS/TR) is no longer needed.
- **Next steps:** automatic test moves and calibration.

### 2026-12-13 – Second ESP32, full wiring, both motors together
- **What I did:**
  - The first ESP32's header pins had bad solder joints; switched to an ESP32-WROOM-32D. Checked the pins with `firmware/pin_test_hepsi/`, `pin_bul/` and `pin_test_sol_sira/`.
  - Wired both BTS7960 boards and both encoders. Before connecting the battery: 3V3 on every VCC/R_EN/L_EN pin, no continuity between B+ and B−, continuity between battery − and ESP32 GND.
  - `firmware/test6_iki_motor/`: both motors in open loop with rpm printout and direction / encoder sign commands.
  - Set up Arduino IDE 2 on the Mac: esp32 core 3.3.13 (not 4.0.0), upload speed 115200.
- **Decisions:**
  - **Decision:** Fix motor and encoder directions in firmware (motorYon / encYon) instead of re-wiring.
    **Alternatives considered:** Swapping motor or encoder wires.
    **Reason:** The motors are mirror-mounted; a sign in the code is faster to change and is documented in one place.
  - **Decision:** Pin map left 18/14/21/22, right 23/19/32/33 (see README).
    **Alternatives considered:** Original plan with 25/26/27.
    **Reason:** Those pins had bad joints on the first board; the wiring was done this way and the code follows it.
- **Results / measurements:**
  - Both encoders give clean quadrature (A/B alternate). Both motors turn the right way after the sign fix.
- **Problems / open questions:**
  - Uploading failed with "serial TX path seems to be down" while the encoder wires were on GPIO 21/22 (next to RX0/TX0). It worked with them unplugged. Keep RX0/TX0 free and check for solder bridges.
  - Setting all outputs high at once reset the first ESP32; one by one it did not.
- **Next steps:** speed control (PI).

### 2026-12-03 – Encoder counts measured, single-motor test passed
- **What I did:**
  - `firmware/test5_motor_encoder/`: one motor + driver + encoder from the Serial Monitor.
  - `firmware/pin_test_19_23/`, `pin_test_all/`, `pin_test_sag/`, `pin_test_21_22/`: pin checks before wiring.
- **Results / measurements:**
  - 10 hand turns = 8250 counts → **825 counts per wheel turn** (datasheet 836; the real gear ratio is about 18.75).
  - 20 % PWM ≈ 50 rpm.
  - LPWM did not work at first: a loose contact on GPIO 19, fixed.
- **Next steps:** second motor and both together.

### 2026-11-26 – First bench tests and test procedure
- **What I did:**
  - Planned the bench tests one part at a time: motor alone, driver without the ESP32, ESP32 alone, encoder with the ESP32, then ESP32 + driver + motor.
  - Wrote the test sketch `firmware/bts7960_test/bts7960_test.ino`: Serial commands set the motor speed in percent, and the sketch prints encoder counts and wheel rpm. It ramps the speed, limits it to 60 % and stops after 5 s without a command.
  - Turned my hand notes into a test procedure and record sheet (`tests/bench_test_procedure.pdf`) with wiring diagrams, pinouts and check boxes.
  - Test 1: the motor turned with its red/white wires directly on the bench supply.
- **Decisions:**
  - **Decision:** Test each part on its own before connecting it to the next one.
    **Alternatives considered:** Wiring the full system and testing it at once.
    **Reason:** When something fails, we know which part is at fault: motor, driver, ESP32 or wiring.
  - **Decision:** Power the BTS7960 logic (VCC) and the EN pins from the ESP32 3V3 pin, not 5 V.
    **Alternatives considered:** 5 V on VCC (common in Arduino examples).
    **Reason:**
    - The board's input buffer runs on VCC. With VCC = 5 V, a 3.3 V ESP32 signal is at the edge of what the buffer reads as high.
    - With VCC = 3.3 V, all levels are in range. The BTS7960 inputs need at most 2.15 V for a high level.
    - Fallback if the driver does not respond: VCC and EN to 5 V.
  - **Decision:** Encoder supply on 3V3.
    **Alternatives considered:** 5 V.
    **Reason:** The encoder outputs follow its supply, and the ESP32 inputs are not 5 V tolerant.
  - **Decision:** PWM at 20 kHz, 10-bit, on RPWM/LPWM. EN pins tied high.
    **Alternatives considered:** PWM on the EN pins with RPWM/LPWM as direction.
    **Reason:**
    - 20 kHz is inaudible and below the BTS7960's 25 kHz limit.
    - PWM on RPWM/LPWM brakes the motor during the off time, which gives a more linear speed response than coasting.
- **Results / measurements:**
  - Test 1: motor M1 turns on the supply directly. The other values (current, counts per turn, start-up %, rpm) are still to be filled in on the record sheet.
- **Problems / open questions:**
  - The real counts per output-shaft turn (836 from the datasheet) must be measured in Test 4.
  - The ESP32 headers must be soldered before Tests 4–5.
- **Next steps:**
  1. Finish Tests 2–5 on both motors and drivers, and record the values.
  2. Test 6: both motors together.
  3. Test 7: wheel-speed PID.

### 2026-11-22 – Raspberry Pi 4 instead of Pi 5
- **What I did:**
  - Switched all my files from Raspberry Pi 5 to Raspberry Pi 4 (README, CAD names and comments, drawings, BOM). Ömer's and Güneş's logs had asked the team to confirm which board is used.
  - Switched the camera from Pi Camera 3 to Pi Camera V2, which the team already owns.
  - Regenerated the drawings, BOM and STEP files and re-ran the clash check.
- **Decisions:**
  - **Decision:** The robot uses the department-supplied Raspberry Pi 4 Model B (4 GB) as the high-level computer.
    **Alternatives considered:** Raspberry Pi 5 (my earlier assumption).
    **Reason:**
    - The department supplied the Pi 4 (see Ömer's log), and the Proposal Report (Table 7) already lists it.
    - It changes nothing mechanical: the Pi 4 and Pi 5 have the same 85 × 56 mm board and the same 58 × 49 mm M2.5 mounting holes.
    - The ESP32/Pi split stays the same: the Pi 4 also has only 2 hardware PWM channels and runs Linux.
    - Power gets easier: a Pi 4 needs 5 V / 3 A, so the XL4015 (5 A) is no longer marginal.
  - **Decision:** The mast-top camera plate stays as it is for the Pi Camera V2.
    **Alternatives considered:** Redesigning the plate.
    **Reason:** Camera V2 and Camera 3 have the same 25 × 24 mm board and the same 21 × 12.5 mm M2 hole pattern.
- **Results / measurements:**
  - Printed parts (STL) are unchanged. Only labels and names in the STEP, PDF and BOM changed.
  - Clash check still passes for both layouts.
- **Problems / open questions:**
  - The UWB board is a DWM3001CDK. Check that it fits the 48 × 48 mm UWB platform on the mast top, and measure its holes when it arrives.
  - FR codes still need to be linked.
- **Next steps:**
  - Agree on the Pi 4 ↔ ESP32 serial protocol with Ömer.
  - The steps from the 2026-11-18 entry still apply.

### 2026-11-18 – Drive system design, parts selection and 3D-printed chassis (v2)
- **What I did:**
  - Chose the drive layout, motor, motor driver, controller split, wheels and casters.
  - Designed a parametric 3D-printed chassis (CadQuery) with dimensioned drawings, BOM and clash check.
  - Wrote my section of the Week 8 progress report.
  - Wrote first ESP32 encoder and motor-control sketches (for a Cytron MDD3A).
  - Started ordering parts.
- **Decisions:**
  - **Decision:** Differential drive (2 driven wheels + ball casters).
    **Alternatives considered:** Ackermann steering.
    **Reason:** Can turn in place, which helps keep the target in the camera's view. Simple kinematics and odometry for UWB/IMU fusion. Ackermann cannot turn in place.
  - **Decision:** The same plates support two layouts. B (preferred): wheels in the middle, casters at front and back (y = ±88 mm). A: wheels at the front (axle at y = +62 mm), one rear caster.
    **Alternatives considered:** A single fixed layout.
    **Reason:** B rotates about the plate center, where the camera mast is. A is more stable against tipping and needs only one caster. Supporting both costs only a second set of bracket holes and a second mast socket. In B, one caster is set 1–2 mm high so the robot does not rock.
  - **Decision:** Motor JGB37-520, 12 V, 530 rpm, 1:19, Hall encoder (2 + 1 spare, Direnc.net, 665.41 TL each).
    **Alternatives considered:** N20 micro-gear motors; 330 rpm and 1000 rpm JGB37 versions; Pololu 25D/37D (out of stock / expensive); ungeared motors.
    **Reason:**
    - Meets my criteria: > 300 rpm, about 1 m/s, 2–2.5 kg robot, 12 V (3S battery), 2-channel encoder, stall > 2 A, available in Turkey.
    - Rated 2.2 kg·cm at 407 rpm, stall 3.1 kg·cm / 2.3 A.
    - N20 motors have too little torque. 1000 rpm gives poor low-speed control and less torque. 330 rpm leaves little speed margin.
  - **Decision:** BTS7960B (IBT-2) driver, one board per motor (Robotzade, 275.40 TL).
    **Alternatives considered:** Cytron MDD3A, TB6612FNG, DRV8874, L298N.
    **Reason:**
    - Large current margin (20 A continuous vs 2.3 A stall).
    - Current-sense outputs.
    - 3.3 V logic compatible, in stock.
    - TB6612 is close to its current limit at stall; L298N drops ~2 V; DRV8874 was not in stock. The MDD3A used in the first sketches has no current sensing.
    - It drives brushed DC motors. A shop note saying otherwise is a typo; the Infineon datasheet confirms it. It has no reverse-polarity protection.
  - **Decision:** ESP32 DevKit V1 does the low-level motor control; Raspberry Pi 5 does the high-level work and sends commands over USB serial.
    **Alternatives considered:** Motors and encoders directly on the Raspberry Pi.
    **Reason:** About 12k encoder edges/s at top speed. The ESP32 hardware counter (PCNT) never misses them; Linux on the Pi can. The Pi also has only 2 hardware PWM channels and we need 4.
  - **Decision:** Wheels 65 × 27 mm smooth rubber (Motorobit) + 6 mm hex coupling (12 mm hex, 30 mm long).
    **Alternatives considered:** 80 mm (design v1, not in stock); 85 × 38 / 85 × 32 off-road wheels; self-printed wheels.
    **Reason:**
    - All 85 mm options found have spiky treads: vibration, worse odometry.
    - The arena is a flat indoor floor, so 14.5 mm ground clearance is acceptable.
    - Smaller wheel: ~23% more push force, finer odometry (~0.24 mm/count).
    - Top speed ~1.7 m/s at 11.1 V, target 1 m/s.
    - Trade-off: obstacles over ~1 cm block the robot.
  - **Decision:** Pololu #953 casters (1/2" metal ball, 13.5 mm) + 1 mm printed shim.
    **Alternatives considered:** Pololu #955 3/4" (20.8 mm) mounted through the plate; W420 (20 mm); Pololu 3/8" #951.
    **Reason:**
    - Plate bottom = wheel radius − 18 mm = 14.5 mm, so the caster must be ≤ 14.5 mm tall.
    - #955 has no flange. Mounting it through the plate needs a 6 mm boss that collides with the battery/driver area.
    - #953 mounts flat under the plate, load 1–1.5 kg each.
  - **Decision:** 3D-printed PETG chassis:
    - Two 136 × 210 × 5 mm plates, 55 mm apart, 6 M3 pillars.
    - 5 mm motor brackets with 6 arc slots.
    - 15 mm M3 grid for modules.
    - 150 mm camera/UWB mast.

    **Alternatives considered:** Ready-made acrylic/aluminum robot kits; PLA; metal L-brackets.
    **Reason:**
    - Fits our exact motors and layouts, prints on a 220 × 220 mm bed, cheap to iterate.
    - PETG instead of PLA because motors reach 40–50 °C and PLA creeps.
    - Bracket stress ~3 MPa, well below PETG layer strength.
    - The arc slots accept any motor hole angle.
  - **Decision (power, with Güneş):** Keep the team's 3S Li-ion pack (3 × Samsung 25R 18650 + BMS).
    **Alternatives considered:** 3S LiPo.
    **Reason:** Already bought, fits the 12 V motors (12.6 V full / 11.1 V nominal) and fits on the bottom deck. Battery voltage is monitored on the ESP32 through a 100k/22k divider, with a software cutoff around 9.9 V.
- **Results / measurements:**
  - CAD clash check passes for both layouts: motor to plate 1.5 mm, motors 9 mm apart, wheel to plate edge ~10 mm.
  - Overall: 211 × 210 mm, height ~278 mm, camera center ~262 mm, ground clearance 14.5 mm.
  - No measurements on real hardware yet.
- **Problems / open questions:**
  - Confirm the wheel/coupling fit with Motorobit.
  - The real motor hole angle and encoder counts per revolution are unverified (datasheet values only).
  - The XL4015 is marginal for the Pi 5.
  - The 3S charger and fuses are not bought yet.
  - FR codes still need to be linked.
- **Next steps:**
  1. Order wheels, couplings, casters and screws. Solder the ESP32 headers.
  2. Print one bracket and test-fit the motor, then print the rest.
  3. Port the firmware to BTS7960 and update its constants. Tune the wheel PID and odometry. Define the serial protocol with the Pi.
  4. When UWB ranges are available, compute the robot's 2D position (x, y).

### 2026-11-14 – Folder created
- **What I did:** Folder, README.md and LOG.md created from the team template.
- **Decisions:** –
- **Results / measurements:** –
- **Problems / open questions:** –
- **Next steps:** Fill in README.md (subsystem, related FR codes) and start logging work.
