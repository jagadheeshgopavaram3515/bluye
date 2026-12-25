# Complete Windows Laptop Performance & Storage Forensic Audit

**System:** Lenovo IdeaPad L340 Gaming (`LENOVO 81LK`)  
**OS:** Microsoft Windows 11 Home Single Language (`10.0.26300`, Build `26300`, 64-bit)  
**Audit Date:** December 6, 2026  
**Audit Mode:** STRICTLY READ-ONLY (Zero files deleted, zero services disabled, zero registry edits)

---

## Executive Summary: Why Your Laptop Freezes During Coding

Your laptop is **not** slow because the CPU or NVMe SSD is failing. Your NVMe SSD (`EVMNV/256GB`) is healthy (`2,385.8 MB/s` sequential read, `339.5 MB/s` random read). Instead, **four compounding bottlenecks** cause system-wide freezes:

1. **The Pagefile (`D:\pagefile.sys`, 9.50 GB) Is on Your Slow 5400 RPM Mechanical HDD (`D:\`) Instead of Your NVMe SSD (`C:\`)!**  
   With only **8 GB single-channel RAM** (`7.88 GiB` usable) and **11.87 GiB committed memory** at idle/coding, Windows is forced to page ~4–6 GB of active memory onto `D:\pagefile.sys` (a 5400 RPM SATA HDD). Every alt-tab, VS Code spike, or Docker allocation triggers hard page faults (`5,909–29,331/sec`) hitting a mechanical hard drive.
2. **Heavy Boot-Time Background Load Eating 8 GB RAM:**  
   - **Docker Desktop (`vmmemWSL`)** starts on boot and runs `bluye-dashboard` + `bluye-backend` continuously (**2.17 GB Private RAM**).
   - **Windows Update (`TiWorker.exe` + `DoSvc`)** is stuck in a retry loop for `KB5132057` / `KB5137006` (`0x80240034` / `0x80242014`), consuming **894 MB RAM** and writing **5.49 GB** to disk within 33 minutes of boot.
   - **PostgreSQL 17** runs 7 background processes on auto-start.
   - **Ollama**, **OneDrive**, **Chrome**, and **Edge** all auto-launch at startup.
3. **Critical `C:\` SSD Space Exhaustion (~18.75 GiB Free / 237.5 GiB):**  
   `C:\` is 92% full, triggering `Volsnap` Event ID 36 shadow-copy aborts and hurting NVMe SLC write caching.
   - `docker_data.vhdx` alone consumes **54.37 GB** (including **27.71 GB** build cache and 61 unused local volumes).
   - Chrome consumes **11.23 GB** (including a **3.98 GB** local Gemini Nano model `OptGuideOnDeviceModel` + 10 profiles).
   - Android SDK + AVD Emulator consume **10.27 GB** (`4.01 GB` system image + `4.32 GB` AVD).
4. **Single-Channel 8 GB RAM Hardware Ceiling:**  
   `Win32_PhysicalMemory` shows **1x 8 GB Ramaxel DDR4-2666** running at **2400 MHz** in `ChannelB-DIMM0` (`MemoryDevices: 1` on-board/single-slot reported by SMBIOS).

---

## A. Hardware Health Assessment

| Component | Exact Specification | Status / Health |
|---|---|---|
| **Laptop Model** | Lenovo `81LK` (IdeaPad L340-15IRH Gaming), BIOS `LENOVO BGCN34WW` (5/21/2021) | Normal |
| **CPU** | Intel Core i5-9300H @ 2.40 GHz (4 Cores, 8 Logical Processors) | Healthy (~25% load during audit) |
| **RAM** | 8 GB (`8,072 MB` usable), 1x Ramaxel `RMSA3260ME78HAF-2666` DDR4-2666 @ 2400 MHz, Single-Channel | **Bottleneck** (Only ~754–990 MB free) |
| **GPU 1 (Discrete)** | NVIDIA GeForce GTX 1650 (4,096 MiB VRAM), Driver `27.21.14.5749`, 47°C, 0% util, 134 MiB used | Healthy |
| **GPU 2 (Integrated)** | Intel UHD Graphics 630 (1 GB shared), Driver `27.20.100.8729` | Healthy |
| **Disk 1 (OS SSD)** | `EVMNV/256GB` NVMe SSD (GPT, 256.06 GB / 238.47 GiB), `HealthStatus: Healthy` | **Healthy & Fast** (`2,385.8 MB/s` seq read, `339.5 MB/s` rand read) |
| **Disk 0 (Data HDD)** | `WDC WD10SPZX-24Z10` 1 TB SATA HDD (GPT, 1,000.20 GB / 931.51 GiB), `HealthStatus: Healthy` | Healthy, **but 5400 RPM slow** |
| **Power Plan** | Balanced (`381b4222-f694-41f0-9685-ff5bb260df2e`) | Normal |
| **Pagefile** | `D:\pagefile.sys` — Allocated: `9,728 MB` (`9.50 GiB`), Current: `1,686 MB`, Peak: `1,967 MB` | **CRITICAL MISCONFIGURATION** (On HDD instead of SSD) |

> **Note on SMART Counters:** `Get-StorageReliabilityCounter` and `MSStorageDriver_FailurePredictStatus` returned `Access Denied` (requires elevated Administrator PowerShell). However, Windows `Get-PhysicalDisk` reports `Healthy / OK` on both drives and System Event Logs show **zero** `Disk`, `Ntfs`, `stornvme`, or `storahci` errors in the last 7 days.

---

## B. Storage Consumption Breakdown

### 1. Drive & Partition Overview

| Drive | Physical Disk | Filesystem | Total Size | Free Space | Used Space | Notes |
|---|---|---|---|---|---|---|
| **`C:\`** | `EVMNV/256GB` (NVMe SSD) | NTFS | 237.49 GiB (255.0 GB) | **18.76 GiB** (20.14 GB) | **218.73 GiB** (92.1%) | Active Windows 11 OS |
| **`D:\`** (`Windows`) | `WDC WD10SPZX` (SATA HDD) | NTFS | 832.61 GiB (894.0 GB) | **437.24 GiB** (469.5 GB) | **395.37 GiB** (47.5%) | Contains active `pagefile.sys`, `hiberfil.sys`, old `D:\Windows`, & dev projects |
| **`E:\`** (`local disk`) | `WDC WD10SPZX` (SATA HDD) | NTFS | 97.66 GiB (104.9 GB) | **37.69 GiB** (40.47 GB) | **59.97 GiB** (61.4%) | Media (`shoot gym` 33.99 GB, `mine` 13.59 GB, `videos` 5.65 GB) |

### 2. Category Breakdown (`C:\` SSD & `E:\` HDD)

| Category | Exact Path(s) | Measured Size |
|---|---|---|
| **Docker Desktop (WSL2 VHDX)** | `C:\Users\Jagadheesh\AppData\Local\Docker` | **54.51 GB** (`docker_data.vhdx` = 54.37 GB) |
| **Windows Component Store** | `C:\Windows\WinSxS` (includes NTFS hardlinks) | **23.16 GB** (144,134 files) |
| **Program Files (64-bit)** | `C:\Program Files` (Adobe 6.62 GB, Docker 4.12 GB, Android 3.26 GB, Office 2.99 GB, Postgres 1.00 GB) | **23.23 GB** |
| **Program Files (x86)** | `C:\Program Files (x86)` (Microsoft/Edge 6.11 GB, VS 3.43 GB, Windows Kits 1.65 GB, Team ATH 1.26 GB, stray `.cache` 1.11 GB) | **15.43 GB** |
| **Chrome User Data & AI Model** | `C:\Users\Jagadheesh\AppData\Local\Google\Chrome` | **11.23 GB** (`OptGuideOnDeviceModel` = 3.98 GB, 10 profiles) |
| **Windows System32** | `C:\Windows\System32` | **10.62 GB** |
| **Android SDK + AVD Emulator** | `AppData\Local\Android` (5.95 GB) + `\.android` (4.32 GB) | **10.27 GB** |
| **AppData\Local\Programs** | `C:\Users\Jagadheesh\AppData\Local\Programs` (Ollama 3.13 GB, Python 1.91 GB, VS Code 1.13 GB) | **6.18 GB** |
| **Windows Update Cache** | `C:\Windows\SoftwareDistribution` | **5.36 GB** (88,292 files) |
| **npm Cache** | `C:\Users\Jagadheesh\AppData\Local\npm-cache` | **5.04 GB** (17,305 files) |
| **VS Code AppData** | `C:\Users\Jagadheesh\AppData\Roaming\Code` (`WebStorage` 1.64 GB, `CachedExtensionVSIXs` 0.89 GB, `chatDictationModels` 0.74 GB) | **5.02 GB** |
| **HuggingFace Cache** | `C:\Users\Jagadheesh\.cache\huggingface` (+ `Program Files (x86)\.cache` 1.11 GB) | **5.18 GB** |
| **Antigravity / Gemini** | `C:\Users\Jagadheesh\.gemini` (`antigravity` 1.09 GB, `antigravity-backup` 0.88 GB, `antigravity-ide` 0.88 GB, `browser-profile` 0.41 GB) | **3.54 GB** |
| **ProgramData** | `C:\ProgramData` (Microsoft 2.56 GB, Package Cache 0.67 GB) | **3.39 GB** |
| **WSL Ubuntu Distro** | `C:\Users\Jagadheesh\AppData\Local\wsl` | **3.26 GB** (`ext4.vhdx`) |
| **VS Code Extensions** | `C:\Users\Jagadheesh\.vscode\extensions` | **3.07 GB** (37,424 files) |
| **User Temp** | `C:\Users\Jagadheesh\AppData\Local\Temp` | **2.67 GB** (6,349 files) |
| **pip Cache** | `C:\Users\Jagadheesh\AppData\Local\pip` | **2.40 GB** (4,144 files) |
| **Ollama Models** | `C:\Users\Jagadheesh\.ollama` (`qwen2.5-coder:3b`) | **1.80 GB** |
| **Windows.old** | `C:\Windows.old` / `D:\Windows.old` | **0.00 GB** (Not present) |

---

## C. Top Largest Folders & Files (`C:\` & `E:\`)

### Top Largest Individual Files Found on `C:\` (`>= 500 MB`)

| Size | Path | Category / Purpose |
|---|---|---|
| **54.37 GB** | `C:\Users\Jagadheesh\AppData\Local\Docker\wsl\disk\docker_data.vhdx` | Docker Desktop WSL2 virtual disk (32.34 GB images + 27.71 GB build cache) |
| **4.01 GB** | `C:\Users\Jagadheesh\AppData\Local\Android\Sdk\system-images\android-34\google_apis\x86_64\system.img` | Android 34 Emulator OS image |
| **3.98 GB** | `C:\Users\Jagadheesh\AppData\Local\Google\Chrome\User Data\OptGuideOnDeviceModel\2025.8.8.1141\weights.bin` | Chrome local Gemini Nano AI model |
| **3.26 GB** | `C:\Users\Jagadheesh\AppData\Local\wsl\{c2f3c1ff-65b8-4137-b574-1c515552d1a3}\ext4.vhdx` | Ubuntu WSL2 virtual disk |
| **3.00 GB** | `C:\Users\Jagadheesh\.android\avd\styra_test.avd\snapshots\default_boot\ram.img` | Android Emulator RAM snapshot |
| **2.28 GB** | `C:\Windows\SoftwareDistribution\Download\e793876420eade2f\Windows11.0-KB5132057-x64_psf.rng` | Stuck/retrying Windows Update package |
| **1.80 GB** | `C:\Users\Jagadheesh\.ollama\models\blobs\sha256-4a1881...` | Ollama `qwen2.5-coder:3b` model |
| **1.14 GB** | `C:\Users\Jagadheesh\.android\avd\styra_test.avd\userdata-qemu.img.qcow2` | Android Emulator user data image |
| **1.04 GB** | `C:\Users\Jagadheesh\.cache\huggingface\hub\models--papluca--xlm-roberta-base-language-detection\...\model.safetensors` | HuggingFace model |
| **0.80 GB** | `C:\Program Files\Docker\Docker\resources\wsl\docker-wsl-cli.iso` | Docker WSL2 CLI ISO (required by Docker) |
| **0.70 GB** | `C:\Program Files\Docker\Docker\resources\docker-desktop.iso` | Docker Desktop ISO (required by Docker) |
| **0.64 GB** | `C:\Users\Jagadheesh\AppData\Local\Programs\Ollama\lib\ollama\cuda_v12\cublasLt64_12.dll` | Ollama CUDA library |
| **0.64 GB** | `C:\Users\Jagadheesh\AppData\Roaming\Code\chatDictationModels\Microsoft\nemotron-3.5-asr-streaming-0.6b-generic-cpu-3\v3\encoder.onnx.data` | VS Code speech dictation model |
| **0.62 GB** | `C:\Users\Jagadheesh\.cache\huggingface\hub\models--nlptown--bert-base-multilingual-uncased-sentiment\...\model.safetensors` | HuggingFace model |
| **0.60 GB** | `C:\Users\Jagadheesh\.cache\huggingface\hub\models--convaiinnovations--laya\...\model.safetensors` | HuggingFace model |
| **0.53 GB** | `C:\Program Files\BraveSoftware\Brave-Browser\Application\158.1.100.62\Installer\chrome.7z` | Brave installer archive |
| **0.52 GB** | `C:\Users\Jagadheesh\AppData\Local\Programs\Ollama\lib\ollama\rocm_v7_1\ggml-hip.dll` | Ollama AMD ROCm library (unused on NVIDIA GTX 1650) |
| **0.50 GB** | `C:\Program Files (x86)\Google\GoogleUpdater\crx_cache\d56318d1...` | Chrome updater cache |
| **0.50 GB** | `C:\Users\Jagadheesh\AppData\Local\Microsoft\Windows\Explorer\thumbcache_1280.db` | Windows thumbnail cache |

*(Note: Full `D:\` recursive scan was skipped/aborted to avoid further thrashing your 5400 RPM HDD during the audit, but `D:\` root shows `pagefile.sys` 9.50 GB, `hiberfil.sys` 7.88 GB, `swapfile.sys` 256 MB, and an old Windows installation `D:\Windows`, `D:\Users`, `D:\Program Files`.)*

---

## D. RAM Consumption Breakdown

**Total Physical RAM:** `8,072 MB` (~7.88 GiB) | **Available:** `754–990 MB` | **Committed:** `11.87 GiB / 17.38 GiB`

| Process Group | Instances | Working Set (RAM) | Private Bytes (Committed) | Notes |
|---|---|---|---|---|
| **VS Code (`Code.exe`)** | 14 | **1,325.9 MB** | **2,125.2 MB** | Heavy extension host + Electron renderers |
| **Windows Services (`svchost`)** | 87 | **1,314.7 MB** | 523.1 MB | Includes `DoSvc`, `wuauserv`, `InventorySvc`, `DiagTrack` |
| **Windows Update (`TiWorker`)** | 1 | **893.2 MB** | 247.5 MB | Stuck servicing `KB5132057` / `KB5137006` |
| **Memory Compression** | 1 | **710.4 MB** | 3.8 MB | Kernel compressing RAM pages due to 8 GB limit |
| **Google Chrome** | 11 | **684.3 MB** | 720.4 MB | Auto-starts in background |
| **Edge WebView2 (`msedgewebview2`)**| 13 | **439.0 MB** | 493.9 MB | Used by widgets/apps |
| **Microsoft Edge (`msedge`)** | 7 | **408.4 MB** | 239.5 MB | Auto-starts in background (`--win-session-start`) |
| **WSL2 / Docker VM (`vmmemWSL`)** | 1 | **315.2 MB** | **2,174.3 MB** | **~1.85 GB paged out to `D:\pagefile.sys`!** |
| **Antigravity (`agy`)** | 1 | **265.4 MB** | 249.3 MB | Active IDE |
| **Windows Defender (`MsMpEng`)** | 1 | **180.2 MB** | 353.9 MB | Real-time protection |
| **Docker Desktop** | 4 | **90.0 MB** | 196.7 MB | Running `bluye-dashboard` & `bluye-backend` |
| **PostgreSQL 17 (`postgres`)** | 7 | **50.6 MB** | 20.1 MB | Auto-start background DB server |

---

## E. CPU & Disk I/O Bottlenecks

In the 33 minutes after boot (`1:26 PM` to `2:00 PM`):
- **`svchost.exe` (PID 2376 — `DoSvc` Delivery Optimization):** Wrote **5,493.7 MB (5.49 GB)**!
- **`TiWorker.exe` (Windows Update):** Read **1,939.4 MB (1.94 GB)**!
- **`MsMpEng.exe` (Windows Defender):** Read **1,243.4 MB**, wrote **305.7 MB**.
- **`svchost.exe` (PID 12136 — `InventorySvc`):** Read **1,266.6 MB**.
- **`svchost.exe` (PID 3992 — `wuauserv`):** Read **627.9 MB**, wrote **527.1 MB**.

---

## F. Development Environment Storage Analysis

- **Docker:** 18 images (`32.34 GB` — including `jarvis:latest` 3.7 GB, `bluye-backend` 2.49 GB, `bluye-dashboard` 1.28 GB, `bluyemobile-bluye-mobile` 922 MB, `vidyouth-*` ~1.4 GB), **27.71 GB** build cache, **61 unused volumes** (`1.22 GB`), all inside `docker_data.vhdx` (**54.37 GB**).
- **Python:** Both Python 3.9.13 and 3.10.11 installed; `pip` HTTP cache is **2.40 GB** (4,085 files).
- **Node.js / npm:** `npm-cache` is **5.04 GB** (17,305 files).
- **Android Studio / SDK:** `AppData\Local\Android` (**5.95 GB**) + `\.android\avd` (**4.32 GB**) = **10.27 GB** on `C:\`.
- **HuggingFace / AI Models:** `\.cache\huggingface` (**4.07 GB**) + stray `C:\Program Files (x86)\.cache` (**1.11 GB**) + `\.ollama` (**1.80 GB** `qwen2.5-coder:3b`).
- **VS Code:** `AppData\Roaming\Code` (**5.02 GB**) + `\.vscode\extensions` (**3.07 GB**).

---

## G. Unnecessary Caches, Temporary Files & Cleanup Candidates

| Path | Size | Purpose | Why Removable | Risk | Reversible? | Recommended Method |
|---|---|---|---|---|---|---|
| `docker_data.vhdx` (Build Cache + Unused Volumes/Images) | **~20–30 GB** | Docker build cache (27.71 GB) & 61 unused volumes (1.22 GB) | Old build layers & orphaned volumes | **LOW** | No (re-pulls/rebuilds) | `docker builder prune -a`, `docker volume prune` (after verifying DB volumes), `wsl --shutdown` + `Optimize-VHD` |
| `C:\Windows\SoftwareDistribution\Download` | **5.36 GB** | Windows Update download cache | Stuck/failing preview updates (`KB5132057`) | **LOW** | Yes (re-downloads) | Stop `wuauserv` & `DoSvc`, clear `Download` folder, restart services |
| `C:\Users\Jagadheesh\AppData\Local\npm-cache` | **5.04 GB** | npm package tarball cache | Redownloaded on demand | **LOW** | Yes | `npm cache clean --force` |
| `C:\Users\Jagadheesh\AppData\Local\Google\Chrome\User Data\OptGuideOnDeviceModel` | **3.98 GB** | Chrome local Gemini Nano AI weights | Chrome re-downloads if needed | **LOW** | Yes | Disable on-device model flag or delete folder with Chrome closed |
| `C:\Users\Jagadheesh\AppData\Local\Temp` | **2.67 GB** | Windows/App temporary files | Leftover temp artifacts | **LOW** | No | Disk Cleanup / delete files older than 7 days |
| `C:\Users\Jagadheesh\AppData\Local\pip\cache` | **2.40 GB** | pip HTTP wheel cache | Redownloaded on demand | **LOW** | Yes | `pip cache purge` |
| `C:\Program Files (x86)\.cache` & `.insightface` | **1.70 GB** | Stray HuggingFace/Whisper/InsightFace caches | Created by elevated/misconfigured `HOME` | **LOW** | Yes | Delete stray dot-folders in `Program Files (x86)` |
| Chrome `Cache` / `Code Cache` / `Service Worker` (6 profiles) | **~5.20 GB** | Browser web caches | Rebuilt automatically | **LOW** | Yes | Clear cached images/files in Chrome |
| `C:\Users\Jagadheesh\AppData\Roaming\Code\CachedExtensionVSIXs` + `CachedData` + `Crashpad` | **1.82 GB** | VS Code old VSIX installers & crash dumps | Safe to purge | **LOW** | Yes | Delete contents with VS Code closed |
| `C:\Users\Jagadheesh\.gemini\antigravity-backup` | **0.88 GB** | Backup copy of `antigravity-ide` (6,436 files) | Duplicate backup | **MEDIUM** | No | Verify IDE works, then remove backup |
| `C:\Users\Jagadheesh\.android\avd\styra_test.avd` + `system-images` | **8.33 GB** | Android 34 Emulator & RAM snapshot | Move to `D:\` or delete if using physical phone | **MEDIUM** | Re-downloadable | Move `ANDROID_AVD_HOME` to `D:\` or delete unused AVD |
| `C:\Users\Jagadheesh\.ollama\models` (`qwen2.5-coder:3b`) | **1.80 GB** | Local Ollama LLM | Only remove if unused | **MEDIUM** | Re-pullable | `ollama rm qwen2.5-coder:3b` (requires your approval) |

---

## H. Potentially Removable Applications & Startup Items

- **Startup Apps to Disable (Task Manager -> Startup):**
  - `Docker Desktop` (saves **2.17 GB RAM** on boot; launch manually only when needed)
  - `Ollama` (launch manually when needed)
  - `MicrosoftEdgeAutoLaunch` & `GoogleChromeAutoLaunch`
  - `OneDrive` (if not actively syncing)
- **Services to Switch from `Auto` to `Manual`:**
  - `postgresql-x64-17` (saves 7 background processes when not using local Postgres)
  - `SafeExamBrowser` (only needed during exams)
- **Apps to Review for Uninstall / Move to `D:\`:**
  - `Adobe Premiere Pro 2026` (**7.81 GB**) — if rarely used or can be reinstalled on `D:\`
  - `Safe Exam Browser` (**1.08 GB**) — if no longer needed
  - `E:\_Getintopc.com_Adobe_After_Effects_2019...` (**2.13 GB**) — unofficial/cracked software archive (security risk)

---

## I. Critical System Files That Must NEVER Be Deleted Manually

- `C:\Windows\System32` (**10.62 GB**)
- `C:\Windows\WinSxS` (**23.16 GB** logical — **NEVER delete manually**; only use `DISM /Online /Cleanup-Image /StartComponentCleanup` as Admin)
- `C:\Windows\Installer` (**0.82 GB**)
- `C:\ProgramData\Microsoft` & `Package Cache`
- `D:\pagefile.sys` (currently active! **Must be moved via Windows System Properties -> Virtual Memory**, never deleted manually!)

---

## J. Recommended Optimization Plan (Awaiting Your Approval)

1. **Immediate Performance Fix (Zero Cost, Huge Speedup):**
   - Move Windows `pagefile.sys` **OFF `D:\` (5400 RPM HDD)** and onto **`C:\` (NVMe SSD)** (System Managed, after freeing SSD space).
   - Disable auto-start for `Docker Desktop`, `Ollama`, `Chrome`, `Edge` background pre-launch, and switch `postgresql-x64-17` to Manual start.
   - Stop `DoSvc`/`wuauserv` and clear `C:\Windows\SoftwareDistribution\Download` (**5.36 GB**) to break the stuck Windows Update loop.
2. **Immediate Safe SSD Space Recovery (~25–40 GB Recoverable on `C:\`):**
   - Run `docker builder prune -a` + `pip cache purge` + `npm cache clean --force` + clear `AppData\Local\Temp` + clear Chrome caches/OnDeviceModel + compact `docker_data.vhdx`.
3. **Hardware Recommendation:**
   - Upgrading RAM from **8 GB (1x8 GB) to 16 GB** (if a second SO-DIMM slot is accessible or replacing the 8 GB stick with a 16 GB DDR4-2666 SO-DIMM) will completely eliminate the paging bottleneck during Docker + VS Code + Android/Flutter development.

---

**Next Step:** Please review this report and let me know which cleanup/optimization steps you approve! No files have been modified.
