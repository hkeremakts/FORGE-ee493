# MehmetAliAkinci – Work Log

Newest entry at the top. Format is defined in [RULEBOOK.md](../RULEBOOK.md).

### 2026-12-07 - Add a live 2D UWB map in the browser
- **Record ID:** maa-2026-12-07-uwb-live-map
- **Source:** Claude Code; user specification of 2026-12-07.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Added `uwb_cli.py map live|replay|demo|check` and `live_map.ps1`. The Pi runs the existing LocalizationEngine on the tag's serial stream and serves a self-contained page with the arena, anchors, tag, trail and failure states. Live sessions save the serial log, fixes and arena file. Moved the serial reader from `uwb_cli.py` to `communication/serial_source.py` so the map shares it. Usage: [raptor/UWB/livemap/README.md](raptor/UWB/livemap/README.md).
- **Decisions:**
  - **Decision:** Python standard library with Server-Sent Events. **Alternatives considered:** WebSockets or a web framework; polling. **Reason:** The Pi has no pip or internet, and the data flows one way.
  - **Decision:** Write unmeasured anchors as TODO and never use them. **Alternatives considered:** Numeric placeholder positions with a warning. **Reason:** A placeholder position would produce a fix that looks real.
  - **Decision:** Serve only on the Pi's Tailscale address. **Alternatives considered:** All interfaces. **Reason:** The page has no login, the Pi is on the campus network and its firewall is off.
  - **Decision:** Blank the x and y numbers and leave only a dashed ring when there is no current fix. **Alternatives considered:** Keep the last position on screen. **Reason:** An old position must not look current.
  - **Decision:** Publish a `pose` message that names its source. **Alternatives considered:** Send the UWB engine record to the page. **Reason:** IMU, odometry or fused poses can be added without changing the page.
- **Results / measurements:**
  - **Observed:** On the Pi, T2 with A1 powered: A1 answered, A2-A4 timed out, 4.99 packets/s over 64 s, 13.6% of one CPU core (the existing `localize live` uses about 15% including start-up). Updates reached the PC browser every 200 ms on average, 214 ms at most, over 20 s. Every result was NO_FIX, because only A1 has a position. A1 read 0.91-0.94 m although the arena file puts it 1.10 m above the tag, which is impossible, so z or tag_z does not match the current placement. Ctrl+C, `-Stop` and closing the window each stopped the map on the Pi and completed its session files. The suite passed with 119 tests on Windows (6 skipped).
  - **Simulation:** Noise-free synthetic positions in all four quadrants were recovered within 5 mm. The page was inspected in headless Edge with synthetic data: fix, three anchors, no fix, stale, outside the arena, connection lost, calibrated ranges and a second pose source.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** The A1 position and the arena limits are as given by the user.
- **Problems / open questions:** No real position has been shown yet. Positions of A2-A4 and the T2 height are not measured.
- **Next steps:** Measure A1-A4 and the T2 height, replace the TODOs, power all four anchors and compare the map with taped positions.

### 2026-12-07 - Add per-link UWB range calibration and connect it to localization
- **Record ID:** maa-2026-12-07-uwb-link-calibration
- **Source:** Claude Code; user specification of 2026-12-07; local T2-A1 captures of Stages A and B.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Added a calibration stage that corrects each set-tag-anchor link with its own model, usable alone (`uwb_cli.py ranges correct|replay|live`) and in localization (`range_method: calibrated`). Added field-run import, held-out evaluation and versioned training, trained Set 1 / T2 / A1, and copied the workspace to a new Pi folder, `~/raptor/uwb_cal`. Usage: [raptor/UWB/ranging/README.md](raptor/UWB/ranging/README.md).
- **Decisions:**
  - **Decision:** Subtract a constant 48.97 mm for T2-A1. **Alternatives considered:** Raw; affine. **Reason:** Offset had lower held-out RMSE than raw in 3 of 3 rounds; affine beat offset in only 2 of 3, by 0.3 mm overall.
  - **Decision:** Train on Stage B only. **Alternatives considered:** Stage A, or both. **Reason:** Stage B uses the deployment heights, and a Stage A model raises Stage B RMSE from 59.3 to 157.4 mm.
  - **Decision:** Give the solver the corrected slant range. **Alternatives considered:** Convert to horizontal range first. **Reason:** The solver already models anchor and tag heights, so converting would count height twice.
  - **Decision:** Pass the raw range with a status where a link has no model. **Alternatives considered:** Reuse the A1 model; drop the range. **Reason:** Only T2-A1 has been measured, and the solver needs at least three anchors.
  - **Decision:** Point ACTIVE_PROFILE at `deployment.yaml`. **Alternatives considered:** Keep `profile_v001.json`. **Reason:** One arena setting then enables calibration. The older `--range offset` and `--range affine` comparisons now need `--profile config/calibration/profiles/profile_v001.json`.
- **Results / measurements:**
  - **Observed:** Stage A has 12 runs, 7,159 valid and 38 unavailable ranges; Stage B has 18 runs, 10,715 valid and 83 unavailable. Stage B held out by round, raw to offset: bias +49.0 to +0.0 mm, MAE 50.0 to 27.8, RMSE 59.3 to 34.5, P95 107.0 to 64.2, maximum 266.9 to 213.2. Three of 18 runs got worse (B_022, B_023, B_029). A 10 s live check on the Pi corrected 48 of 49 T2-A1 packets and kept one timeout unavailable; live localization reported the A1 distance and NO_FIX. The true live distance was not measured. With calibration off, output matched the previous code on 56,685 replayed records. The suite passed with 89 tests on Windows (6 skipped, because the 3 December captures now sit in Old_tests) and on the Pi (7 skipped).
  - **Simulation:** Four synthetic anchors through the real solver: A1 corrected once, A2-A4 unchanged, known XY recovered within 2 mm without noise. With 20 mm noise and a 49 mm A1 bias, position RMSE fell from 5.6-5.7 cm to 3.4-3.7 cm over three seeds. With the same bias on all four anchors and only A1 corrected, it fell from 8.9 to 8.0 cm while the maximum error rose from 14.2 to 16.5 cm.
  - **Theoretical expectations:** At 25 cm horizontal and 110 cm height difference, a 42 mm slant error becomes 148 mm horizontally.
  - **Unverified imported claims:** The T2 antenna height of 0 cm is operator-entered; each centimetre higher adds about 7 mm to the fitted bias.
- **Problems / open questions:** Stage B covers one day, one room and no motion. Stage A reads 105 mm short while Stage B reads 49 mm long, and the cause is unknown. Physical four-anchor XY accuracy is unmeasured.
- **Next steps:** Measure the T2 antenna height; check T2-A1 live at an unused, tape-measured distance; calibrate A2-A4; measure XY error at surveyed points.

### 2026-12-04 - Review existing UWB work for GitHub publication
- **Record ID:** maa-2026-12-04-uwb-publication-review
- **Source:** Codex local review on 2026-12-04 of the existing 2026-12-03 implementation and artifacts; follows maa-2026-12-03-uwb-calibration-localization-handoff.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Reviewed CLI, capture reader, ranging/calibration pipeline, localization solvers, arena/profile configuration, tests, generated summaries, documentation and five removed draft modules. Preserved existing work and LOG history. Removed trailing whitespace from the synthetic benchmark text only; did not rebuild the feature or run hardware experiments.
- **Decisions:**
  - **Decision:** Publish code, configuration, test source and compact evaluation summaries; retain capture datasets, packet-bearing JSON reports and per-packet fixes locally. **Alternatives considered:** Include the small capture files with the tests. **Reason:** RULEBOOK excludes datasets regardless of their size. No verified Drive link is available; capture-dependent tests explicitly skip without local inputs.
  - **Decision:** Leave access notes, credentials, vendor package, installers and the unrelated personal .gitignore change outside this commit. **Alternatives considered:** Publish all pending personal-folder changes. **Reason:** This task authorizes the reviewed UWB workflow; existing LOG records are preserved as history.
- **Results / measurements:**
  - **Observed:** git pull --ff-only succeeded (already up to date); main tracks origin/main, with no initially staged changes or outgoing commits. From raptor/UWB, python -m unittest discover -s tests ran 61 tests, all passing. git diff --check passed on tracked changes. No Python references to the five deleted module names remain under UWB. All 96 stored calibration result records were loaded; their 18 pooled summaries, decision flags and Markdown rendering agree. Worklog guard returned exit 1 solely for three pre-existing local J-Link artifacts over 50 MB, with no history or duplicate-ID finding. The two files under .local are ignored; JLink_Windows_V998_x86_64.exe is untracked and is not ignored. All three are preserved and excluded from publication.
  - **Simulation:** Reviewed stored synthetic four-anchor results: clean NLS RMSE 32.4 mm; corrupted-range NLS RMSE 297.8 mm and robust RMSE 240.2 mm. No new benchmark run was performed during publication review.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** The physical provenance of the stored Pi smoke artifact was not independently re-observed; its 100 NO_FIX records agree with offline replay tests and the documented single-anchor setup.
- **Problems / open questions:** Physical four-anchor accuracy and verified dataset hosting remain pending. Earlier FETCH_HEAD permission failures are historical; this session's pull succeeded. The guard is not reported as passing because it scans oversized local files even when unstaged.
- **Next steps:** Complete explicit-path staged review and normal Git publication; then obtain measured four-anchor reference-position data and verified team Drive links.

### 2026-12-03 - Verify and document the UWB calibration and localization handoff
- **Record ID:** maa-2026-12-03-uwb-calibration-localization-handoff
- **Source:** Claude Code local implementation, stored UWB evaluation and smoke-test artifacts, and Codex local verification.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Reviewed the generated range evaluation, solver benchmark and live smoke summary; reran the UWB test suite and documented entry points.
- **Decisions:**
  - **Decision:** Document raw ranges and nonlinear least squares as the example baseline. **Alternatives considered:** Default to a fitted range correction. **Reason:** No correction met the decision rule in both held-out evaluations.
- **Results / measurements:** 61 local tests passed. The existing live artifact reports 100 packets, all no-fix with the single-anchor setup. The synthetic benchmark reports clean NLS RMSE of 32.4 mm and corrupted-range RMSE of 297.8 mm for NLS and 240.2 mm for the robust solver. No new hardware run was performed.
- **Problems / open questions:** Physical four-anchor accuracy remains untested. Startup pull failed because FETCH_HEAD was not writable; no commit or push was performed.
- **Next steps:** Verify four-anchor fixes at measured reference positions and collect measured calibration runs per tag-anchor pair.

### 2026-12-03 - Verify post-obstruction open-view recovery at 2 m
- **Record ID:** maa-2026-12-03-uwb-02m-los-recovery
- **Source:** T2_A1_02m_LOS_after_20261203_221737.json; follows maa-2026-12-03-uwb-02m-human-obstruction.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Compared the post-obstruction report with the preceding open and obstructed runs.
- **Decisions:** No engineering decision made.
- **Results / measurements:** All three runs recorded 300 valid samples. RMSE was 44.32 mm before obstruction, 213.20 mm during obstruction, and 31.89 mm after obstruction. Open-view bias changed from +19.84 to -19.60 mm. Post-obstruction maximum absolute error was 85 mm.
- **Problems / open questions:** Cause of the open-view bias shift is unknown. Git pull failed because FETCH_HEAD was not writable. No commit or push performed.
- **Next steps:** Repeat the 3 m open-view condition with measured antenna separation and documented orientation.

### 2026-12-03 - Compare open and human-obstructed UWB ranging at 2 m
- **Record ID:** maa-2026-12-03-uwb-02m-human-obstruction
- **Source:** T2_A1_02m_LOS_before_20261203_220527.json and T2_A1_02m_NLOS_person_20261203_220833.json under raptor/UWB/tests/uwb_single_distance; analysed by Codex.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Compared the 2.000 m open and human-obstructed captures, including status counts and nearest-rank 95th percentile absolute error.
- **Decisions:** No engineering decision made.
- **Results / measurements:** Both runs had 300 OK A1 measurements and zero timeouts. Open to obstructed: bias +19.84 to +57.80 mm; RMSE 44.32 to 213.20 mm; sample standard deviation 39.69 to 205.56 mm; absolute error P95 93 to 461 mm. Signed error bounds changed from -55 to +213 mm to -372 to +778 mm.
- **Problems / open questions:** A post-obstruction open capture is pending. Git pull failed because FETCH_HEAD was not writable; no commit or push performed.
- **Next steps:** Record open visibility again without moving the devices and compare repeatability.

### 2026-12-03 - Compare static T2-A1 range captures
- **Record ID:** maa-2026-12-03-uwb-static-range-comparison
- **Source:** Local packet captures in raptor/UWB/tests/uwb_single_distance; analysed by Codex.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Recomputed error statistics and nearest-rank 95th percentile absolute error from four existing captures.
- **Decisions:**
  - **Decision:** Repeat the 3 m setup before applying calibration. **Alternatives considered:** Fit a correction from the current single run per distance. **Reason:** The large mean shift at 3 m is confounded with unrecorded setup changes.
- **Results / measurements:** For references 0.5, 1, 2 and 3 m respectively, valid counts were 146, 298, 300 and 300; bias was +24.89, +17.07, +21.64 and +81.31 mm; RMSE was 37.99, 26.72, 44.13 and 82.80 mm; absolute error P95 was 63, 53, 90 and 110 mm. The 3 m run had only positive errors (+24 to +128 mm). The 2 m run was more dispersed (-166 to +194 mm).
- **Problems / open questions:** One capture per distance and unknown setup repeatability. The 0.5 m reference is nominal. Git pull failed because .git/FETCH_HEAD is not writable; no commit or push.
- **Next steps:** Repeat 3 m with verified antenna separation and fixed orientation, then recheck 2 m under the same conditions.

### 2026-12-03 - Plan UWB range error characterization
- **Record ID:** maa-2026-12-03-uwb-range-error-plan
- **Source:** Codex; existing 0.50 m and 1.00 m records; Murata Type 2AB Hardware Design Guide Rev. F, section 10.2.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Compared existing static results and proposed repeatable line-of-sight, orientation, obstruction and motion tests.
- **Decisions:**
  - **Decision:** Evaluate a per-pair constant offset first, then a distance-dependent model only if it lowers error on held-out runs. **Alternatives considered:** Fit a line immediately or smooth raw data alone. **Reason:** Two static runs do not establish repeatability or a reliable slope.
- **Results / measurements:** Existing records report mean error of +24.9 mm at nominal 0.50 m and +17.1 mm at 1.00 m. No new physical or simulated measurements.
- **Problems / open questions:** Setup repeatability is unknown. Git pull failed because .git/FETCH_HEAD was not writable. No commit or push performed.
- **Next steps:** Capture repeated static runs and compare raw and corrected bias, RMSE, percentile error and availability before choosing filter parameters.

### 2026-12-03 - Set the output directory for static UWB tests
- **Record ID:** maa-2026-12-03-uwb-static-test-output
- **Source:** Codex; work date 2026-12-03; user request and existing test artifacts.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Documented the existing static-distance test directory in the UWB README and verified the 1 m raw capture and JSON report are present there.
- **Decisions:**
  - **Decision:** Save future static-distance captures and JSON reports in tests/uwb_single_distance with matching timestamped names. **Alternatives considered:** Continue using the host temporary directory. **Reason:** Keep corresponding test inputs and reports together across sessions.
- **Results / measurements:**
  - **Observed:** Both 1 m artifacts are present in the test directory. No new measurement was taken.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Git pull failed because .git/FETCH_HEAD is not writable. No commit or push performed.
- **Next steps:** Use the documented directory for the next distance capture and report.

### 2026-12-03 - UWB ranging result at 1.00 m reference (A1-T2)
- **Record ID:** maa-2026-12-03-uwb-ranging-100cm
- **Source:** Claude chat session; work date 2026-12-03; JSON report supplied by the user. References maa-2026-12-03-uwb-distance-sweep and maa-2026-12-03-uwb-ranging-50cm.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Recomputed the statistics from the packets in raptor/UWB/tests/uwb_single_distance/T2_A1_01m_partial_20261203_210638.json.
- **Decisions:** No engineering decision made.
- **Results / measurements:**
  - **Observed:** 299 packets, sequence 745-1043 with no gaps, 59.6 s. A1: 298 OK, 1 TIMEOUT. Against the 1.000 m reference: mean 1017.1 mm, median 1018 mm, bias +17.1 mm, sample std 20.6 mm, MAE 21.5 mm, RMSE 26.7 mm, min 943 mm, max 1080 mm. Recomputed bias, std, MAE and RMSE match the report. The report lists 2 invalid lines (not inspected).
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** File is named "partial"; the reason is not recorded. Antenna height, orientation and environment not recorded. Two distances are not enough to establish a distance-dependent error.
- **Next steps:** Capture at 2 m and 3 m with the same setup and fit measured = a*true + b.

### 2026-12-03 - Prepare one-metre UWB distance sweep
- **Record ID:** maa-2026-12-03-uwb-distance-sweep
- **Source:** Codex; work date 2026-12-03; follows maa-2026-12-03-uwb-first-ranging.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Added a JSON range report for static serial captures and documented the capture procedure in the UWB README.
- **Decisions:**
  - **Decision:** Record each static distance separately and require an explicit reference when generating JSON. **Alternatives considered:** Combine all distances in one capture. **Reason:** Prevent movement samples from entering static error metrics and associate each packet with a measured reference.
- **Results / measurements:**
  - **Observed:** Offline check of the existing 75-packet capture preserved all packets and produced the expected signed extrema with an assumed 1 m input. That input validates the calculation only. Physical reference for the existing capture remains unknown.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** About 300 packets in 60 s at the previously observed 5 Hz.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Pi Ethernet SSH connection was denied before login, so no new hardware capture was started. Startup git pull failed because .git/FETCH_HEAD was not writable. No commit or push performed.
- **Next steps:** Measure and capture each static distance on Pi, then generate JSON reports using the measured references.

### 2026-12-03 - UWB ranging test at nominal 0.50 m (A1-T2)
- **Record ID:** maa-2026-12-03-uwb-ranging-50cm
- **Source:** Claude chat session; work date 2026-12-03; capture run by the user. References maa-2026-12-03-uwb-first-ranging.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Analysed a 30 s T2 capture over SSH, saved as raptor/UWB/logs/2026-12-03_T2_A1_50cm.jsonl. A1-T2 nominal separation 0.50 m (user-set; height, orientation and environment not recorded).
- **Decisions:** No engineering decision made.
- **Results / measurements:**
  - **Observed:** 150 cycles, sequence 10251-10400 with no gaps, 29.8 s. A1: 146 OK, 3 TIMEOUT, 1 SYNC_LOST (97.3% OK). OK distances: mean 524.9 mm, median 526 mm, sample std 28.8 mm, min 442 mm, max 592 mm, approx. 5th-95th percentile 469-563 mm. Mean error against nominal 500 mm: +24.9 mm.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Single distance only; distance-dependent error is unknown. Spread is much lower than in the first capture (std 90 mm); the cause of the difference is unknown.
- **Next steps:** Capture at 1, 2 and 3 m with the same setup and fit measured = a*true + b.

### 2026-12-03 - First UWB ranging between A1 and T2
- **Record ID:** maa-2026-12-03-uwb-first-ranging
- **Source:** Claude chat session; work date 2026-12-03; serial output run and pasted by the user. References maa-2026-12-03-uwb-host-readonly-attempt.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Read the T2 tag (J-Link 000760231265, /dev/ttyACM0) on the Raspberry Pi over SSH for 15 s (`stty -F $P 115200 raw -echo && timeout 15 cat $P`). A1 anchor planned on the Windows PC USB (J-Link 760226117), Set 1. Raw lines saved to raptor/UWB/logs/2026-12-03_T2_A1_first_ranging.jsonl.
- **Decisions:** No engineering decision made.
- **Results / measurements:**
  - **Observed:** 75 JSON cycles, sequence 7576-7650 with no gaps, 14.8 s between first and last (200 ms period, about 5 Hz). A1: 75/75 OK; distance mean 1186 mm, median 1189 mm, sample std 90 mm, min 924 mm, max 1521 mm. A2-A4: TIMEOUT in all cycles (not powered/not available).
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** True antenna separation, height, orientation and environment were not recorded, so bias and accuracy cannot be evaluated. The spread (597 mm peak to peak) is large; its cause is unknown.
- **Next steps:** Repeat with a tape-measured line-of-sight distance, antennas fixed and away from metal and people; record 30-60 s at several distances.

### 2026-12-03 - Document RAPTOR access with separate private credentials
- **Record ID:** maa-2026-12-03-raptor-access-guide
- **Source:** Codex documentation task; user-provided SSH conversation excerpt and connection details; existing maa-2026-12-03-pi-network-persistence record; official Tailscale installation and sharing documentation reviewed on 2026-12-03. Import date: 2026-12-03.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Created RAPTOR_ERISIM_REHBERI.md in Turkish as explicitly requested, covering Windows/Linux installation, Ethernet fallback, SSH aliases, meturoam, authorized sharing/invites, local AI access and security. Created a separate private local credential note, excluded its directory through the personal .gitignore, and linked the password-free guide from README. Preserved pre-existing local work.
- **Decisions:**
  - **Decision:** Separate the shareable guide from the explicitly requested plaintext credential note. **Alternatives considered:** A single password-bearing repository guide. **Reason:** Meet the user's access-documentation request without putting credentials in Git; ignore rules are not encryption.
  - **Decision:** Describe existing OpenSSH over Tailscale without enabling Tailscale SSH or changing host configuration. **Alternatives considered:** Reconfigure authentication/networking during documentation. **Reason:** The request is for a guide, and existing access should be preserved.
  - **Decision:** Deliver local files without staging, commit or push after the startup pull permission failure. **Alternatives considered:** Request broader Git write access. **Reason:** The current permission profile permits only reading .git; local documentation can be delivered without changing repository history or including pre-existing LOG work.
- **Results / measurements:**
  - **Observed:** git check-ignore -v identifies the personal /private-local/ rule for the private note; git ls-files lists no private-note paths. git diff --cached --name-only is empty. git diff --check passed before this record. The worklog guard reports only three pre-existing local J-Link files exceeding 50 MB, with no history, duplicate-ID or staged-scope finding. Final history/diff checks follow this insertion.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Authorized Tailscale connectivity plus valid OpenSSH credentials should permit access; not a live test result.
  - **Unverified imported claims:** Supplied host/user/IP/credential details were not live-tested here. The earlier LOG reports recovered meturoam and Tailscale SSH but leaves reboot persistence untested; the guide preserves that distinction.
- **Problems / open questions:** git pull --ff-only failed with cannot open .git/FETCH_HEAD: Permission denied; remote freshness is unknown. No staging, commit or push performed. No installation, SSH login, invitation, reboot or local-AI acceptance test performed. Three existing oversized J-Link artifacts remain untouched; the guard is not reported as passing.
- **Next steps:** Owner runs the guide's acceptance checklist with Ethernet recovery available, rotates the weak SSH password and grants individual access as needed. Review the existing local LOG work separately and complete scoped Git publication from an authorized environment, excluding private-local and large artifacts.

### 2026-12-03 - Diagnose post-reboot meturoam failure and remote-access state (in progress)
- **Record ID:** maa-2026-12-03-pi-network-persistence
- **Source:** Claude Code; work date 2026-12-03; read-only inspection of the Pi over Ethernet SSH (192.168.77.2, existing `raptor_logger` ED25519 key, no sudo) and of the Windows host. Follows maa-2026-12-03-pi-meturoam-wifi.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Inspected the OS/kernel, brcmfmac driver/firmware, the journal of all six recorded boots, the netplan/networkd/wpa_supplicant units, chrony, Tailscale, ufw, rfkill and resources. On Windows: SSH config/keys, ssh-agent, Tailscale install/PATH/service/status and the PowerShell execution policy. No configuration was changed on either machine. Root access on the Pi is pending a temporary sudoers rule that the user will create, to be removed at session end.
- **Decisions:**
  - **Decision:** Treat the missing clock persistence as the primary cause of the post-reboot failure and fix it before touching the kernel, firmware or Wi-Fi settings. **Alternatives considered:** Disable certificate time checks (`tls_disable_time_checks`); change the kernel or firmware first. **Reason:** The journal directly shows the EAP failure caused by the wrong clock. Disabling time checks weakens the validation the user requires kept.
  - **Decision:** Persist time with chrony's own `-s` option (restore from the driftfile mtime), and order the supplicant after chrony. **Alternatives considered:** Install fake-hwclock (no internet at the time); write a custom save/restore timer; `tls_disable_time_checks=1`. **Reason:** It is built into the installed NTP client, adds no runtime process, and keeps full certificate validation. The restored time is at most about an hour stale after a power cut, which is far after the certificate's notBefore.
  - **Decision:** Restore internet with runtime-only actions first, before any disruptive change. **Alternatives considered:** Go straight to supplicant consolidation and reboot tests. **Reason:** The user asked for internet first so other people can work.
  - **Decision:** Do not change the Windows execution policy (LocalMachine = AllSigned). **Alternatives considered:** Set RemoteSigned/Bypass so the profile loads. **Reason:** SSH does not depend on the profile, and the user asked not to weaken the system policy.
- **Results / measurements:**
  - **Observed:** Ubuntu 26.04.1, kernel 7.0.0-1017-raspi, brcmfmac firmware BCM4345/6 7.45.265 (FWID 01-b677b91b). No RTC, and timesyncd is absent (chrony 4.8 is the NTP client, `DAEMON_OPTS="-F 1"`, no `-s`). All six boots start the clock at 2026-07-27 23:44:02 +03. In boots -1 and 0, every PEAP attempt fails with `certificate is not yet valid` for `border.metu.edu.tr` (chain to DigiCert Global Root G2), then EAP-FAILURE and disconnect reason 23, so the clock can never be synced. Boot -3 shows MSCHAPv2 error 691 (credential problem, since fixed per the user). `reason -52` counts per boot: 0, 0, 272, 132, 976, 164. They are always chanspecs 0xd022/0xd026/0xd02a/0xd02e (5 GHz channels 34/38/42/46). They arrive about every 11 s with wpa_supplicant's `Failed to initiate sched scan`, about 224 per 10 min during the auth-failure loop. Both `netplan-wpa-wlan0.service` (override uses `/etc/wpa_supplicant/raptor-wlan0.conf`) and the D-Bus `wpa_supplicant.service` are running. The latter manages no interface. ufw is enabled and active (rules not yet read). sshd listens on 0.0.0.0:22 and [::]:22. Runtime console loglevel is 1; persistent default is `kernel.printk = 4 4 1 7` (/usr/lib/sysctl.d/55-console-messages.conf). rfkill phy0 is soft=0 hard=0. Power save is enabled by the driver. `iw`/`rfkill` tools are not installed. Tailscale 1.106.3 shows NoState with no network. The Windows tailnet lists `forge-pi 100.67.246.121` (last seen 6 min), so the node record is intact. Windows: tailscale.exe is on the Machine PATH and the service is Automatic/Running. ssh-agent is Disabled. Existing keys include `raptor_logger` (ED25519), which logs in with BatchMode.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Channels 34-46 are not allowed in TR, and the firmware rejects them (EBADE). The `-52` lines are expected to be scan-side noise that stops once the link authenticates. This is not yet verified by an A/B test. "tailscale not found" is expected in PowerShell sessions opened before the winget install updated the Machine PATH.
  - **Unverified imported claims:** None.
  - **Observed (after the user granted temporary sudo, rule `/etc/sudoers.d/90-claude-temp`):** Backed up the network, SSH, ufw, chrony, cloud-init and Tailscale state to root-only `/var/backups/raptor-net/20260727T205440Z-preclockfix/etc-net.tgz` (the folder name carries the wrong pre-fix clock). `raptor-wlan0.conf` holds the `e2...@metu.edu.tr` identity with `ca_cert` = system bundle and `domain_match="border.metu.edu.tr;netlogin.metu.edu.tr"`. The netplan-generated meturoam block has no server validation and is unused because of the override. ufw is installed but inactive. sshd has `PasswordAuthentication yes` (cloud-init drop-in) and `PermitRootLogin prohibit-password`. The chrony driftfile mtime is 2026-12-03 20:07:06 +03 (last clean shutdown). **Runtime recovery at the user's request (internet first):** set the clock from host UTC (17:18:46 UTC) and cleared meturoam's TEMP-DISABLED state (`wpa_cli disable_network 1; enable_network 1; reassociate`). Result: EAP-SUCCESS at 20:20:41 +03, COMPLETED/Authorized, 2.462 GHz BSS 34:3a:20:25:68:41, DHCP 144.122.247.148/22, default route via 144.122.244.1 metric 600, `ping -c 5 1.1.1.1` 0% loss with 12.865 ms average, `ubuntu.com` resolves, chrony synced (Leap Normal). Tailscale came back as `forge-pi` 100.67.246.121 with no re-registration. SSH from Windows to 100.67.246.121 with the key worked. `tailscale ping forge-pi` from Windows got no reply (8 attempts) even though TCP over Tailscale worked. **Persistent clock fix:** `/etc/default/chrony` DAEMON_OPTS `-F 1` changed to `-F 1 -s` (original kept at `/var/backups/raptor-net/chrony.default.orig`). Added `/etc/systemd/system/netplan-wpa-wlan0.service.d/10-after-clock.conf` (`After=chrony.service`). `systemd-analyze verify` reported no cycle. After the chrony restart, it resynced to 185.125.190.122 while Wi-Fi stayed connected. Not yet tested across a reboot.
- **Problems / open questions:** The clock fix is not yet tested across a reboot. Why `tailscale ping` fails while TCP works is unexplained (UDP on meturoam is suspected but unverified). Local guard findings: three ignored J-Link installers/archives over 50 MB stay outside Git and are not staged.
- **Next steps:** Back up configurations. Persist time across reboots (chrony `-s` from the driftfile, start wpa after chrony). Consolidate to one supplicant. Make eth0 static and non-default. Verify Tailscale. Harden SSH and ufw with rollback. Run the acceptance tests and record them as a follow-up under this ID.

### 2026-12-03 - Configure Raspberry Pi Wi-Fi for meturoam (in progress)
- **Record ID:** maa-2026-12-03-pi-meturoam-wifi
- **Source:** Claude Code; work date 2026-12-03; live Pi inspection and changes over Ethernet SSH (192.168.77.2); METU FAQ https://faq.cc.metu.edu.tr/node/2917. The user provided credentials in the conversation; they are not recorded here.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** At the user's request, began connecting the Pi (Ubuntu 26.04.1, netplan + systemd-networkd + wpasupplicant 2.11) to meturoam. Backed up `/etc/netplan/50-cloud-init.yaml` to `/var/backups/` and left it unchanged. Added root-only `/etc/netplan/55-eth0-static.yaml` (eth0 192.168.77.2/24). That address was present but not defined in netplan, so this keeps SSH after `netplan apply`. Added `/etc/netplan/60-meturoam.yaml` (PEAP/MSCHAPv2, anonymous identity, password stored as an NT hash). Ran `netplan generate` (OK) and `netplan apply`. Set the Pi clock from the host UTC (2026-12-03 16:38:30); before that it read 2026-07-27. Then disabled the meturoam network at runtime with `wpa_cli disable_network 1` to stop repeated failed logins.
- **Decisions:**
  - **Decision:** Persist the eth0 address before applying netplan. **Alternatives considered:** Apply netplan unchanged. **Reason:** networkd could drop the unmanaged address and cut the only SSH path.
  - **Decision:** Stop and ask the user instead of editing the pre-existing wpa_supplicant configuration. **Alternatives considered:** Overwrite it with the user's account. **Reason:** It was created earlier today, outside this session, and holds a different METU account. Its owner and intent are unknown.
- **Results / measurements:**
  - **Observed:** First EAP attempt: TLS failed with "certificate is not yet valid" for server `border.metu.edu.tr` (chain to DigiCert Global Root G2), caused by the wrong Pi clock. After the clock fix, TLS passed, but MSCHAPv2 returned error 691 (authentication failed). A pre-existing `netplan-wpa-wlan0.service.d/override.conf` (2026-12-03 17:02 +03) runs wpa_supplicant with `/etc/wpa_supplicant/raptor-wlan0.conf`. That file holds a different METU account, a plaintext password, CA validation and a server `domain_match`. So the 691 failure was for that account. My netplan Wi-Fi file is not used while the override exists. wlan0 has no IP and there is no default route. The existing "mali" PSK network was not changed.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** The Pi has no RTC. If the clock is wrong again after power loss, EAP-TLS validation will fail again until the time is corrected.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Who created the override, and which account should be used? The pre-existing file stores a plaintext password; both passwords were exposed in the chat and should be changed. The meturoam network stays disabled only until wpa_supplicant restarts.
- **Next steps:** After the user decides, put the chosen account into one configuration, keeping CA + domain_match validation. Remove the unused duplicate (likely `60-meturoam.yaml`). Verify DHCP, the default route, DNS, ping and NTP sync, then record the outcome as a new entry that references this ID.

### 2026-12-03 - Attempt read-only J-Link inspection of the Windows DWM3001CDK
- **Record ID:** maa-2026-12-03-uwb-host-readonly-attempt
- **Source:** Claude Code; work date 2026-12-03; live Windows inspection; user-reported serial observations. References maa-2026-12-03-uwb-closeout-audit (Windows flash unknown).
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Read-only inspection planned for the Windows-connected board (COM3, J-Link serial 760226117); Pi powered off and not used. Found `C:/Users/memoa/SEGGER/JLink_V998/JLink.exe` (V9.98, per-user install). Ran `exec DisableAutoUpdateFW` + `ShowEmuList USB` in a new folder `raptor/UWB/logs/hardware_discovery/host_readonly_20261203T144730Z/` (ignored by Git). No probe was listed, so I stopped before target access. Wrote the read-only command file (Connect, Halt, SaveBin flash/UICR/FICR, Go) but did not run it. Recorded USB driver state. Summary: `raptor/UWB/hardware/evidence/host_readonly_20261203T144730Z.md`.
- **Decisions:**
  - **Decision:** Stop after the failed probe listing and do not install the SEGGER USB driver. **Alternatives considered:** Install `USBDriver/x64/JLink.inf` with pnputil, or re-run the installer as administrator. **Reason:** It needs administrator rights and changes the system, which this read-only task did not authorize. The user should install it.
- **Results / measurements:**
  - **Observed:** `ShowEmuList USB` printed no probes (Commander exit code 0). `Get-PnpDevice`: COM3 serial interface OK, composite device `000760226117` OK, **BULK interface (MI_02) Error, ProblemCode 28** (driver not installed), no DriverInfPath. `pnputil /enum-drivers` showed no SEGGER package. Shell not elevated. No Connect/Halt/SaveBin/Go, erase, unlock, recover, load, write or probe firmware update was executed. No flash, UICR or FICR data obtained. Second read/SHA-256 comparison, FICR PART check, all-0xFF check and HEX comparison were not performed.
  - **User-reported (not re-observed by me):** COM3 returned no data in two 20 s listens with SW1/SW2 pressed. The BULK interface showed Error before the J-Link pack was installed. My check found it still Error after the per-user V9.98 install.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** A per-user install that skipped the USB driver would explain the missing probe and the earlier `USB 760226117 ... FAILED`. Not yet confirmed by installing the driver.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Windows board firmware, role, set and bias are still unknown. COM3 silence does not prove a blank flash.
- **Next steps:** User installs the J-Link USB driver with administrator rights (for example, run the J-Link installer for all users, or right-click `C:\Users\memoa\SEGGER\JLink_V998\USBDriver\x64\JLink.inf` > Install), then replugs J9 and confirms the BULK interface shows OK. Then re-run `ShowEmuList USB` and the prepared read-only script into a new timestamped folder. Read flash twice and compare SHA-256, check FICR PART = 0x52833, check for all-0xFF, and if not blank, compare offline against the 32 package HEX images. No flashing.

### 2026-12-03 - Close UWB session with qualified flash evidence and incomplete software status
- **Record ID:** maa-2026-12-03-uwb-closeout-audit
- **Source:** User-requested stop; existing flash/FICR files, J-Link transcripts, live read-only process/file inspection, local source inspection; Codex; work date 2026-12-03. References maa-2026-12-03-uwb-blank-flash and maa-2026-12-03-uwb-discovery.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Stopped new development, found no active experiment/J-Link process, closed the assistant's interactive SSH shell and preserved unrelated sessions. Copied all Pi experimental logs and console records into a separate host closeout folder without deleting originals. Created SESSION_REPORT.md with all fourteen hardware answers and explicit unfinished-work status, current README, exact transcripts, hash audit and file inventory. Recorded draft localization code created before interruption.
- **Decisions:**
  - **Decision:** Qualify the earlier erased-flash claim as a single successful all-FF read strongly consistent with empty application flash. **Alternatives considered:** Treat the first read as conclusive physical erasure proof. **Reason:** Protection status and a second independent read were not checked; cause/time of erasure is unknown.
  - **Decision:** Stop hardware changes and feature development, preserving existing evidence. **Alternatives considered:** Continue synthetic validation and benchmark implementation. **Reason:** User explicitly requested closeout and a pause before work on the physical modules.
  - **Decision:** Commit source/documentation and compact evidence, retaining raw logs/dumps/installers locally and on Pi. **Alternatives considered:** Commit all acquired artifacts. **Reason:** Repository forbids datasets/large files; no verified Drive link is available.
- **Results / measurements:**
  - **Observed:** Recounted 524288 flash bytes, all FF; original Pi and two host copies hash identically. Previously captured FICR gives PART=0x52833, page size 4096 bytes, 128 pages, INFO.FLASH=512 KiB. No new target access was performed during closeout. Transcript/visible command audit found no issued erase/unlock/recover/program/protection operation; Pi Halt/SaveBin/Go did run, and J-Link initialization internals were not independently instrumented. Host J-Link failed before target connection. Pi initial serial test: 30.073 s, zero bytes, 0.1227% one-core process CPU. Reopen test: 35.103 s, zero bytes, three scheduled reopens, 0.1099% one-core process CPU. Host: 30.063 s, zero bytes. No RSS/localization CPU benchmark. Offline checksum checks passed for 32/32 HEX images, HEX/config parsing succeeded, 13 Python sources passed syntax-only AST parsing; three deployed Python hashes match host. These are not algorithm correctness tests.
  - **Simulation:** Not performed. No synthetic localization validation, benchmark, filter/calibration comparison or graphs exist. Five solver variants and support modules are untested drafts on host only. No localization CLI/config was delivered.
  - **Theoretical expectations:** All-FF vector table and captured HardFault support absence of runnable application, subject to unverified read/protection alternatives.
  - **Unverified imported claims:** DWM3001CDK board/DW3110 identity is documentation-based; physical markings/radio ID not inspected. Firmware protocol/rate/DS-TWR not demonstrated.
- **Problems / open questions:** Corrections to prior entries: flash emptiness is not independently confirmed, and the pure-Python Pi decision was not realized as a deployed/tested localization application. No evidence supports continuous three-hour experiment execution. Windows flash and cause of silence remain unknown. Initial closeout remote command had quoting errors; corrected subprocess invocation succeeded. Log clocks differ by months. Main flash/FICR dump is not a full UICR/OTP backup. Worklog guard returned exit 1 only for two ignored local SEGGER archives larger than 50 MB; neither is staged, and both are preserved. Tracked transcript copies normalize encoding/trailing blank lines; originals remain untouched.
- **Next steps:** After this requested pause, confirm physical board labels and plan read-only protection/flash verification; obtain explicit authorization before any provisioning. No firmware erase/write/protection change now. Complete scoped worklog/Git validation and report actual commit/push outcomes.

### 2026-12-03 - Diagnose blocked physical UWB ranging
- **Record ID:** maa-2026-12-03-uwb-blank-flash
- **Source:** Live serial tests and read-only SWD capture; Codex; work date 2026-12-03; follows maa-2026-12-03-uwb-discovery.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Deployed bounded recording code to Pi and ran 30-second initial serial acquisition. Downloaded official SEGGER V9.98 tools on host and transferred ARM64 archive offline. Disabled probe auto firmware update, read Pi module flash/FICR, then resumed core; did not flash/reset/erase. Saved capture and SHA-256 in UWB/hardware/discovery.json and local ignored logs.
- **Decisions:**
  - **Decision:** Mark physical ranging blocked and preserve erased flash. **Alternatives considered:** Program supplied tag image. **Reason:** User explicitly requires reporting necessary firmware changes and continuing other safe work.
  - **Decision:** Use dependency-light pure Python localization on Pi. **Alternatives considered:** Transfer NumPy binary wheels. **Reason:** Small two-dimensional systems can be solved without offline installation complexity; benchmark before expanding dependencies.
- **Results / measurements:**
  - **Observed:** Pi 30.073 s acquisition received zero bytes/packets/ranges; CPU 0.123% of one core. SWD identifies nRF52833 Cortex-M4; complete 524288-byte flash is all 0xFF, SHA-256 043e238a765f7cfbc62596a50e53c8ffb6b188a99357b0ebede251725d67589f. Halt showed HardFault PC FFFFFFFE; Go executed after capture. Windows J-Link connection failed while COM3 remains accessible. Linux probe device group access was temporarily granted to dialout; no persistent udev/network changes.
  - **Simulation:** Not performed yet.
  - **Theoretical expectations:** No valid ranges can be obtained from this erased Pi application without firmware provisioning.
  - **Unverified imported claims:** Installed host application, tag/anchor identity, DS-TWR implementation and adjustable ranging frequency remain unknown.
- **Problems / open questions:** T01/T02 cannot produce measurements; T03-T06/T08/T09 physical analysis blocked. No bias, RMSE or covariance is claimed. SEGGER user installer ignores custom directory for per-user install and installed at ~/SEGGER/JLink_V998; source edits remain personal-folder only.
- **Next steps:** Finish software reconnect check, synthetic localization and replay/filter tests, Pi benchmark/deployment and manual physical procedures. User must confirm board roles/labels and approve provisioning after return.

### 2026-12-03 - Inspect UWB package and establish Pi access
- **Record ID:** maa-2026-12-03-uwb-discovery
- **Source:** Local repository, supplied RAPTOR_UWB_GUIDE package, live Windows/Pi inspection; Codex; work date 2026-12-03.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Read required instructions and package Python readers/flash tooling. Preserved pre-existing untracked package. Verified password SSH then authorized existing public key; added Pi user to dialout for serial access. Inspected USB, ports and Pi resources.
- **Decisions:**
  - **Decision:** Use existing lowercase raptor/UWB workspace and one portable Python source tree. **Alternatives considered:** New uppercase RAPTOR tree and separate Pi implementation. **Reason:** Preserve actual layout and avoid divergent implementations.
  - **Decision:** Preserve installed firmware and use passive serial discovery before any configuration. **Alternatives considered:** Flash supplied HEX files. **Reason:** User prohibits unnecessary firmware changes; current firmware is unidentified.
- **Results / measurements:**
  - **Observed:** Startup pull succeeded to be1898e. Pi reports Raspberry Pi 4 Model B Rev 1.5, aarch64, 3.7 GiB RAM. Windows COM3 J-Link serial 000760226117; Pi ttyACM0 J-Link serial 000760231265. BatchMode SSH with explicit existing raptor_logger key succeeds. Initial reads at documented 115200 8N1 and newline probes return zero bytes on both devices. Initial Pi permission failure resolved via dialout membership/new SSH session. Pi UTC date is July 2026 while host date is December 3; clocks are not synchronized.
  - **Simulation:** Not performed yet.
  - **Theoretical expectations:** Package documents approximately 5 JSON cycles/s and four links per selected set; not measured.
  - **Unverified imported claims:** Package identifies DWM3001CDK hardware; connected USB bridges alone do not establish installed application identity or DS-TWR support.
- **Problems / open questions:** No ranging yet; firmware version/roles/set unknown. Pi has no default network route, NumPy or pip. SEGGER Commander not installed in inspected locations (Java jlink is unrelated). No IMU/VO implementation exists in inspected personal folder.
- **Next steps:** Record bounded serial tests, investigate safe firmware identification, develop offline-capable processing/localization and deploy to Pi. Preserve physical reference at user-reported 0.80 m; orientation/environment unknown.

### 2026-11-26 - Establish shared AI work-record workflow
- **Record ID:** maa-2026-11-26-work-record-setup
- **Source:** Local repository inspection and Codex; work date 2026-11-26; user-provided subsystem scope. No external work summary imported.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Fully read RULEBOOK.md, GUIDE.md, personal README.md and LOG.md; inspected personal Git history; pulled successfully. Added shared AGENTS.md, importing CLAUDE.md, WORKFLOW.md, personal Codex/Claude hook settings, a Python guard and tests. Updated README to the assigned localization/state-estimation/sensor-fusion scope without claiming prior implementations.
- **Decisions:**
  - **Decision:** Keep shared instructions in AGENTS.md and import them from CLAUDE.md. **Alternatives considered:** Independent instruction copies per tool. **Reason:** Reduce conflicting or drifting rules across AI tools.
  - **Decision:** Use agent-authored structured records with startup and bounded Stop hooks. **Alternatives considered:** Append a generic record after every tool call or at process shutdown. **Reason:** Preserve meaningful evidence and avoid duplicate records, invented outcomes, and stop loops.
  - **Decision:** Keep hook configuration and helper files inside the personal folder; require normal host trust review. **Alternatives considered:** Global settings, repository-root hooks, or Git hook installation. **Reason:** Respect folder ownership and keep setup portable without bypassing host trust.
  - **Decision:** Pull with --ff-only and preserve conflicting work. **Alternatives considered:** Automatic merge/rebase, stash, or reset. **Reason:** Avoid implicit history changes and loss of records; report divergence for deliberate resolution.
  - **Decision:** Compare historical log content after normalizing Git LF/CRLF conversion. **Alternatives considered:** Compare checkout bytes directly with Git blob bytes. **Reason:** Direct comparison produced a false failure on this Windows checkout; actual historical content must remain intact.
- **Results / measurements:**
  - **Observed:** git pull --ff-only succeeded (already up to date). Seven Python unit tests passed, covering history preservation/removal, checkout line endings, duplicate IDs, Stop loop prevention, pull failure/retry/deduplication, and staged scope/size rejection. Both JSON hook configurations were invoked directly: SessionStart, Stop, and repeated Stop passed six protocol checks. Original LOG content was verified intact before insertion. Guard and git diff --check passed before this record was inserted; final staged validation is part of closeout.
  - **Simulation:** Not performed; no localization simulation was implemented or evaluated.
  - **Theoretical expectations:** Not assessed; no localization performance claims made.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Codex CLI 0.153.4 is available, but host-loaded hook execution/trust is not verified by direct script tests. Claude Code is absent from PATH, so its runtime loading remains unverified. Hooks require Python, Git, host support/trust, and suitable credentials. FR mapping and sensor/validation details remain unconfirmed.
- **Next steps:** Review/trust hooks in the intended agent host and start it from the personal folder. Verify Proposal Report mappings and agree on sensor interfaces and validation criteria. Complete scoped Git closeout and report its observed outcome to the user.

### 2026-11-14 – Folder created
- **What I did:** Folder, README.md and LOG.md created from the team template.
- **Decisions:** –
- **Results / measurements:** –
- **Problems / open questions:** –
- **Next steps:** Fill in README.md (subsystem, related FR codes) and start logging work.
