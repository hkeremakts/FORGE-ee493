# RAPTOR UWB Session Report - 2026-12-03

Closeout requested by the user; new development and hardware changes stopped.
Author: Codex. Requirements: Unverified - Proposal Report mapping pending.

Status labels: PASS = observed on physical hardware (with stated scope); SIMULATED = validated using synthetic data; IMPLEMENTED = source exists, relevant physical validation not performed; PARTIAL = incomplete; FAILED = attempted check failed; BLOCKED = external intervention needed; NOT STARTED = no execution or implementation.

## 1. Executive Summary

**PARTIAL / BLOCKED. No UWB range was obtained.** A successful SWD read of the Pi-connected MCU produced a 524,288-byte file containing only 0xFF. FICR independently identifies nRF52833 and 512 KiB flash. This strongly supports an empty application flash, but direct protection-status inspection and an independent second read have not been performed. The earlier unqualified statement that the flash is erased is narrowed to this evidence-based conclusion; the cause and time of erasure are unknown.

No erase, mass erase, recover/unlock, LoadFile/LoadBin, firmware write, protection change, UICR/option-byte write, explicit target Reset, or Pi reboot was requested by the assistant in the visible execution history. J-Link connection initialization, Halt, memory reads and Go were executed. This was not an entirely passive target operation: Halt/Go affected execution state. Probe automatic firmware updating was disabled before selecting either probe. Logs show no erase/unlock/update prompt or operation; they do not expose every internal implementation detail of J-Link InitTarget.

The user returned after approximately three hours of wall time. The saved work consists of discovery, two Pi serial tests, one host serial test and draft source. There is no evidence of three hours of continuous experiments. No synthetic localization test, localization benchmark, calibration, filter comparison or 15-minute stability run was executed. Those planned tasks must not be mistaken for completed work.

## 2. Initial Hardware Configuration

User-provided reference: **0.80 m** between two modules, one on Windows and one on Pi. Antenna orientation, LOS/NLOS, obstacles, height and antenna reference points were not independently verified. Nothing was physically moved.

- Windows USB serial: COM3, VID:PID 1366:0105, J-Link serial **000760226117**.
- Pi USB serial: `/dev/serial/by-id/usb-SEGGER_J-Link_000760231265-if00` -> `/dev/ttyACM0`, J-Link serial **760231265**.
- Pi: `/proc/device-tree/model` returned Raspberry Pi 4 Model B Rev 1.5; aarch64; approximately 3.7 GiB total RAM.
- Pi has no default route in the inspected routing table. Internet package installation was not attempted; official ARM64 SEGGER tools were downloaded on Windows and copied over Ethernet.
- Pi clock reported July 27/28, 2026 while Windows reported December 3, 2026. Original Pi filenames and metadata were preserved; these dates are not the true experiment calendar date. No cross-machine latency inference is valid.

## 3. SSH Connection Status

**PASS:** Password authentication worked. Existing public key `~/.ssh/raptor_logger.pub` was appended only if absent to the Pi user's authorized_keys. No private key or password was stored in project files. No new key was created and no existing key was overwritten. BatchMode access succeeds when `-i` selects that key; the initial command without explicit key failed.

Pi user `raptor` was added to `dialout`; new SSH sessions could open the serial port. The connected USB probe node `/dev/bus/usb/001/003` was temporarily assigned group dialout and group read/write access. No persistent udev rule or network configuration was installed. The permission change may be lost on USB re-enumeration.

The assistant's interactive SSH session was closed with `exit` during closeout. Another pre-existing Windows SSH process was left alone. No active experiment or J-Link process was found; `fuser /dev/ttyACM0` returned no owner. System Python services, fwupd and unrelated user shells were not killed.

## 4. Hardware Discovery

### Answers to the fourteen hardware questions

1. **Exact board model:** The supplied package targets **Qorvo DWM3001CDK**. The observed SEGGER USB interface and nRF52833 match this identification. Board silkscreen, PCB revision and module marking were not visually inspected, so the exact physical board/revision is not independently confirmed. USB ID alone is not a unique board-model proof.
2. **MCU:** The Pi-connected application MCU is **Nordic nRF52833**, verified by captured FICR `INFO.PART` at `0x10000100 = 0x00052833`, not merely by the J-Link selected target name. Cortex-M4 was detected via SWD. The J-Link log's **STM32F072** refers to the on-board debugger, not the UWB application's MCU. The Windows target MCU was not read.
3. **UWB transceiver:** DWM3001C contains **Qorvo DW3110**, according to Qorvo. No direct SPI device-ID read was performed on either board; this is model-based identification, not a measured silicon ID.
4. **Read tool and addresses:** SEGGER **J-Link Commander V9.98**, ARM64 Linux, DLL V9.98; SWD at 4000 kHz, selected nRF52833_xxAA, probe 760231265. Flash command `SaveBin .../pi_flash.bin, 0, 0x80000` reads `0x00000000-0x0007FFFF` inclusive. FICR command `SaveBin .../pi_ficr.bin, 0x10000000, 0x120` reads `0x10000000-0x1000011F`. Exact script and transcript are linked below.
5. **512 KiB capacity evidence:** Original command length came from supplied `tools/image.py` (`FLASH_SIZE=0x80000`). During closeout the already captured FICR was decoded: `CODEPAGESIZE @ 0x10000010 = 0x1000` (4096 bytes), `CODESIZE @ 0x10000014 = 0x80` (128 pages); product = 524288 bytes = 512 KiB. `INFO.FLASH @ 0x10000110 = 0x200` also indicates 512 KiB. File size alone would not have proven physical capacity.
6. **All-FF evidence:** File length 524288; byte count of 0xFF = 524288; count of all other byte values = 0. SHA-256 `043e238a765f7cfbc62596a50e53c8ffb6b188a99357b0ebede251725d67589f`. A freshly fetched copy and the Pi original have the same hash. Matching copies verify transfer integrity; they are not independent hardware reads.
7. **Alternative explanations:** Address zero and length agree with the supplied firmware map and captured FICR capacity. The same connection returned meaningful non-FF FICR data, detected the core and reported successful reads. Halt showed PC `FFFFFFFE`, SP `FFFFFFD8`, HardFault, consistent with invalid erased vectors. These reduce the likelihood of a generic broken read/wrong target but do not prove its absence. Direct CTRL-AP APPROTECTSTATUS/UICR protection checks, repeat read at lower SWD speed, independent tool/probe read and supply/reset investigation were **not performed**. Therefore do not use this dump alone to decide that unlock/recover is needed. Such operations can erase data and are explicitly prohibited now.
8. **Windows card:** **UNKNOWN.** J-Link Commander failed at `USB 760226117`; it never reached target connection or SaveBin. No host flash or FICR dump exists. COM3 opened but returned zero bytes; silence does not imply blank flash. Driver/probe access remains a hypothesis, not a confirmed cause.
9. **Write/erase history:** No assistant-issued erase/mass erase/unlock/recover/flash/write/protection command appears in the visible commands or saved execution transcripts. The vendor `flash.py` source was read, not invoked to write. Its write/restore functions existing in the package are not evidence of execution. Successful Pi script: DisableAutoUpdateFW, USB, Device, SI, Speed, Connect, Halt, SaveBin twice, Go, Exit. Failed Windows script stopped at USB. Newline bytes were sent to each UART during discovery; no configuration commands followed. No claim is made about events before this session or actions outside the assistant's history.
10. **Backup locations:** Original Pi `/home/raptor/raptor/uwb/logs/hardware_discovery/pi_flash.bin`; host `C:/Users/memoa/FORGE-ee493/MehmetAliAkinci/raptor/UWB/logs/hardware_discovery/pi_flash.bin`; closeout copy `UWB/logs/pi_closeout_20261203T1330Z/logs/hardware_discovery/pi_flash.bin`. Corresponding `pi_ficr.bin` and `pi_jlink.txt` are preserved. This is a main-flash dump plus partial FICR capture, **not a complete device backup**: UICR and transceiver OTP/calibration were not captured.
11. **Available firmware:** The existing package contains **32 Intel HEX images**, Python host tools, README and SHA256SUMS. No MCU firmware C/C++ source or build project was found in that supplied tree. All 32 images match supplied checksums; Intel HEX and configuration parsing succeeded offline. Matching hashes verify package consistency, not origin authenticity or runtime correctness.
12. **Required firmware:** For the package JSON protocol, use matching **RAPTOR tag and anchor firmware**, same set/network and correct physical labels. Pi is intended as tag. A Set 1 example, conditional on confirmed group/labels, is `RAPTOR-T3.hex` and normal `RAPTOR-A1.hex` or `RAPTOR-A2.hex`. T3 is an example, not an assigned identity. Set 2 needs the corresponding `RAPTOR-Tn-set2.hex` and A5/A6 beacon anchor. A3/A4 alone cannot start Set 1 synchronization per the package. Avoid bias images for baseline ranging. No image was selected for programming and none was written.
13. **Why physical ranging failed:** No valid JSON or bytes appeared on either serial port. Pi main-flash read contains no application data, strongly indicating no runnable ranging firmware there. Windows application/role/set remain unknown. The pair therefore was never demonstrated to be a compatible active tag/anchor pair. Ethernet access worked and cannot substitute for RF ranging.
14. **Proposed next path (not executed):** Confirm both board labels/revisions and assigned tag ID; resolve Windows debugger access without firmware modification; repeat read-only identification and flash reads, inspect protection state without changing it, capture UICR and preserve original hashes. If protection prevents reading, stop rather than recover/unlock. Obtain owner/package-author confirmation of the correct normal tag/beacon-anchor images and provisioning/calibration procedure. Only after explicit authorization consider programming, preserving reserved calibration/UICR regions and verifying readback. Then test 10 s communication, 30 s initial ranging, and only after valid ranges proceed to 0.80 m static characterization. Do not diagnose RF failure or calibrate from an empty stream.

### Exact executed Pi command

```sh
cd ~/raptor/uwb
timeout 25 .local/JLink_Linux_V998_arm64/JLinkExe -NoGui 1 -ExitOnError 1 -CommandFile inspect_pi.jlink > logs/hardware_discovery/pi_jlink.txt 2>&1
```

The historical script is [inspect_pi.jlink](hardware/inspect_pi.jlink); execution transcript is [pi_jlink.txt](hardware/evidence/pi_jlink.txt) (tracked copies normalize text encoding/trailing blank lines; raw originals remain unchanged). It contains Halt/Go and fixed output paths: **do not re-run it during this pause or overwrite the original evidence**.

Independent sources: [Qorvo DWM3001CDK](https://www.qorvo.com/products/ek/DWM3001CDK), [Qorvo DWM3001C](https://www.qorvo.com/products/p/DWM3001C), [Nordic nRF52833 specification](https://docs-be.nordicsemi.com/bundle/nRF52-Series-PS/raw/resource/enus/nRF52833_PS_v1.4.pdf), [SEGGER command strings](https://kb.segger.com/J-Link_Command_Strings). The Nordic PDF could not be fully opened by the web tool during closeout; register interpretations are cross-supported by captured values and Nordic's published FICR register listing. Detailed dump and image metadata: [closeout_audit.json](hardware/closeout_audit.json).

## 5. UWB Communication Protocol

**IMPLEMENTED / unvalidated with live packets:** package JSON Lines, 115200 baud, 8N1, no flow control; tag_id, set_id, sequence, timestamp_ms and per-anchor distance_mm/status/result timestamp. Package describes about 5 reports/s, four anchors per set; not observed here. Current parser also recognizes the package's older six-link form without set_id.

Device result time is arrival of a result at the tag, not true RF measurement time. RSSI, first-path power and signal quality are unavailable in the documented payload. Receiver timestamps cannot establish end-to-end RF latency. DS-TWR and adjustable sampling frequency were not verified; no RF parameters changed.

## 6. Real Ranging Results

**FAILED acquisition / BLOCKED ranging:**

| Attempt | Duration | Received bytes | Valid ranges | Process CPU, one-core basis |
|---|---:|---:|---:|---:|
| Windows COM3 discovery | 30.063 s | 0 | 0 | 0.0520% |
| Pi T01/T02 initial | 30.073 s | 0 | 0 | 0.1227% |
| Pi T07 software reopen | 35.103 s | 0 | 0 | 0.1099% |

T07 recorded three scheduled close/open events at approximately 10-second intervals. **PASS only for opening/reopening the serial device without reported exceptions; not for RF recovery or data continuity.** A zero missing-sequence counter is meaningless without packets; dropout rate and valid-data ratio are unavailable, not zero-loss/100%-valid results. Evidence summaries are in `hardware/evidence/`.

## 7. 80 cm Static Experiment Results

**BLOCKED:** user reference 0.80 m was recorded. No 120-second valid range run; no mean, bias, variance, RMSE, MAE, quantiles, frequency or covariance can be calculated. Empty CSVs contain headers only. No real-data graphs exist.

## 8. Repeatability Analysis

**NOT STARTED / BLOCKED:** no three-session valid measurement series.

## 9. Long-Term Stability Analysis

**NOT STARTED / BLOCKED:** no 15-minute range run, drift or loss analysis. No unattended experiment remained active during closeout.

## 10. Calibration Results

**NOT STARTED / BLOCKED:** no physical or synthetic calibration experiment. Engine contains a configurable scalar bias subtraction only; no estimator or distance-dependent calibration module exists. No claim of module-pair bias or individual antenna delay calibration.

## 11. Filtering Comparison

**NOT STARTED:** moving average, median, EMA, scalar Kalman, filter comparison and dynamic response tests were not implemented. Engine does not filter measurements and reports filtered ranges as null.

## 12. Localization Algorithms

**IMPLEMENTED drafts only, none validated:** linear least squares; bounded-cache precomputed least squares; damped/line-searched nonlinear least squares; inverse-variance weighted nonlinear least squares; Huber-style robust nonlinear least squares. Pure Python, no NumPy dependency in these modules.

Draft supporting code: SI conversion/config validation; configuration reload with optional audit; anchor heights; stale/future/skew checks; duplicate/invalid range rejection; minimum-three-anchor condition; geometry conditioning; bounded measurement deque with overflow counter; covariance approximation; warm start; iteration/time budget; invalid/low-quality output. These are implementation intentions, not demonstrated guarantees. Bounds and covariance assumptions need tests and review. Bad anchor coordinates and NLOS cannot always be identified with only three/four anchors. The library is not an integrated CLI/service; no example config was created.

## 13. Synthetic Localization Validation

**NOT STARTED.** No synthetic ground-truth errors, dropout/geometry tests or pass counts exist. During closeout only Python AST syntax parsing was performed on 13 source files: all parsed. Syntax success is not correctness or runtime validation. No SIMULATED status is assigned.

## 14. Raspberry Pi Deployment

**PARTIAL:** only `run_ranging.py`, `communication/protocol.py`, `communication/serial_link.py` and historical `inspect_pi.jlink` were transferred. The three Python sources match host SHA-256 exactly; see `hardware/deployed_hashes.txt`. Localization source remains host-only. No run_localization.py/run_benchmark.py, deployment manager, service or systemd unit was created. The bounded acquisition ran via nohup; logs remained on Pi and were copied to a new host closeout directory, without deleting originals.

SEGGER ARM64 tools live under `~/raptor/uwb/.local/JLink_Linux_V998_arm64`. Windows per-user installation is `C:/Users/memoa/SEGGER/JLink_V998` (installer ignored custom directory in per-user mode). Downloaded installers are retained in ignored `UWB/.local/`. No GUI, ROS2, OS upgrade or network change was made.

## 15. Raspberry Pi Benchmark Results

**NOT STARTED:** no localization-only, parsing+localization, load, transfer or 30-minute benchmark. CPU figures in section 6 measure a serial reader waiting for zero bytes; they do not measure productive ranging/localization. System memory snapshots showed approximately 436-443 MiB used of 3.7 GiB during discovery; these are whole-system figures, not runtime RSS. Application RSS, total CPU utilization, temperature, thermal throttling, queue throughput and memory stability were not measured. The 20 Hz/5 ms/10%/100 MB goals remain unverified.

## 16. Optimization Before/After Comparison

**NOT STARTED measurement:** cache and bounded solver/queue code were drafted, but no profiling, baseline comparison or post-optimization correctness suite ran. No speedup or resource target is claimed.

## 17. Automated Test Results

- Physical checks: SSH and serial open succeeded; three scheduled reopen events observed. Ranging acquisition failed (empty streams). First Pi serial open failed due to permission; dialout/new session resolved access.
- Windows J-Link connection failed; Pi J-Link connection and two memory reads succeeded.
- Closeout offline checks: 32/32 supplied HEX SHA-256 checks matched; all 32 HEX/config parsers succeeded; 13/13 Python files passed AST syntax parsing; deployed three Python file hashes and flash/FICR hashes match local copies.
- No new unit tests, synthetic localization tests or Pi localization tests were executed. `tests/` is empty.
- Worklog guard returned exit 1 because two ignored SEGGER installer archives exceed 50 MB locally. Neither is staged or committed; they are preserved at user request. No historical-log/scope/duplicate error was reported. Staged diff whitespace validation passed after normalizing only the tracked transcript copies; original raw transcripts were not changed. Historical LOG content was independently checked against HEAD. These are repository checks, not algorithm validation.
- Initial closeout remote process command had PowerShell/SSH quoting errors; a corrected subprocess argument-list command succeeded. No hardware changes resulted.

## 18. Created and Modified Files

Sources: `run_ranging.py`; `communication/{protocol,serial_link}.py`; `localization/{anchor_manager,coordinate_system,geometry_analysis,linear_least_squares,precomputed_least_squares,nonlinear_least_squares,weighted_least_squares,robust_localization,measurement_manager,localization_engine}.py`.

Evidence/configuration: `.gitignore`; `hardware/inspect_{pi,host}.jlink`; `hardware/discovery.json`; closeout audit, syntax check, deployed hashes, evidence transcripts/summaries, file inventory. Documentation: this report, UWB README, personal README and LOG.

Created directories: UWB, .local, hardware, communication, localization, logs/hardware_discovery, results, docs, tests; closeout log copy and evidence subdirectories. Empty folders are not tracked by Git. No experiments/, calibration/, filters/, deployment/ or complete requested directory scaffold exists. Full inventory: `hardware/file_inventory.tsv` (snapshot before final documentation files).

Pre-existing `RAPTOR_UWB_GUIDE.zip` and extracted package are preserved as user-owned untracked content. No vendor source/HEX was edited. The package includes firmware programming tools; their presence is not authorization to run them. Raw datasets/dumps/installers remain local and ignored, not committed. No Drive upload/link was available; no link was invented.

## 19. Failed Tests and Known Limitations

The main objective of real ranging was not met. Host flash is unknown; Pi all-FF conclusion needs read-only confirmation of protection/read reliability before provisioning. No complete backup of calibration/UICR. No physical board marking or radio ID verification. Clock mismatch, no Pi default route, no NumPy/pip. No automated correctness suite, end-to-end localization application, saved config, benchmarks or GUI. No long-run testing. Current collector finalizes on normal completion/KeyboardInterrupt but has no implemented explicit SIGTERM handler or remote stop manager; do not assume arbitrary termination is lossless. No runtime memory or CPU localization guarantees.

Repository at entry: main at be1898e after startup pull, pre-existing vendor tree untracked. At closeout only scoped work is staged/committed; raw logs and firmware dumps remain local, vendor package untracked. Final commit/push result is verified separately, without a recursive log entry about pushing.

## 20. Blocked Physical Experiments

T01/T02 RF validation failed/blocked. T03 static, T04 repeatability, T05 long-term, T06 rate changes, T08 filters and T09 calibration were not performed. T07 only serial reopen was partially verified. Distance/orientation/height/NLOS/dynamic/anchor-failure/geometry experiments and physical four-anchor localization require additional setup. Two boards cannot validate four-anchor localization. No firmware action is authorized during this pause.

## 21. Manual Test Commands

These existing commands are documented for later use, **not executed again during closeout**. Empty streams currently cause exit code 2.

Windows SSH check:

```powershell
ssh -i "$env:USERPROFILE/.ssh/raptor_logger" -o BatchMode=yes -o ConnectTimeout=10 raptor@192.168.77.2 "hostname; whoami; uname -m; free -h"
```

Pi (pyserial is already available):

```sh
cd ~/raptor/uwb
python3 run_ranging.py --seconds 30 --reference 0.80 --name initial --live
python3 run_ranging.py --seconds 120 --reference 0.80 --name static
python3 run_ranging.py --seconds 35 --reopen-every 10 --reference 0.80 --name reconnect
```

Windows, from `MehmetAliAkinci/raptor/UWB`:

```powershell
python run_ranging.py --port COM3 --seconds 30 --reference 0.80 --name host_check
```

Each run creates a unique directory and preserves raw bytes. Use only one application per port. No runnable localization/benchmark command exists yet; do not use previously proposed command examples as if delivered.

Offline dump check, from UWB:

```python
from pathlib import Path
import hashlib, struct
b = Path('logs/hardware_discovery/pi_flash.bin').read_bytes()
f = Path('logs/hardware_discovery/pi_ficr.bin').read_bytes()
print(len(b), b.count(255), len(b)-b.count(255), hashlib.sha256(b).hexdigest())
print(struct.unpack_from('<I', f, 0x10)[0] * struct.unpack_from('<I', f, 0x14)[0])
```

## 22. Recommended Next Steps

Prioritize evidence-based recovery of the two physical modules, following section 4 question 14. No new feature work, firmware write, erase, unlock, protection change or option-byte change is performed after the user's stop instruction. Confirm physical labels first, then plan a read-only recheck. Keep these dumps immutable. Programming, if eventually authorized, is a separate deliberate step after backup/protection/role review.

**Decision:** Stop development and preserve evidence. **Alternatives considered:** Continue implementing the planned algorithms/tests while investigating firmware. **Reason:** User explicitly changed priority to closeout and physical hardware diagnosis.

**Decision:** Report the all-FF dump as strong but qualified evidence rather than definitive proof of erasure cause. **Alternatives considered:** Treat a successful single SaveBin as conclusive. **Reason:** Independent read and protection checks are missing, and Windows state is unknown.
