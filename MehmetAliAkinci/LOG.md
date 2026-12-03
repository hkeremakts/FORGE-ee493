# MehmetAliAkinci – Work Log

Newest entry at the top. Format is defined in [RULEBOOK.md](../RULEBOOK.md).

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
