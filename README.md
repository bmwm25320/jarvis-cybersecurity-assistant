# JARVIS Cybersecurity Assistant (STEAM Fest & Tech Carnival Edition)

A local-first **JARVIS** desktop AI companion upgraded with an **unlimited local neural voice bridge** and an **11-module personal cybersecurity defense suite**, built for live demonstrations at **STEAM Fest** and **Tech Carnival**.

---

## Quick One-Command Install (Windows 10/11)

Run this single command in Windows PowerShell to install the Jarvis desktop runtime, isolated Python environment, Voice Bridge, 11-Module Cybersecurity Shield, Standalone Cyber Console, and Creator Credits section:

```powershell
irm https://raw.githubusercontent.com/bmwm25320/jarvis-cybersecurity-assistant/main/install.ps1 | iex
```

Or using `curl.exe`:

```powershell
curl.exe -fsSL https://raw.githubusercontent.com/bmwm25320/jarvis-cybersecurity-assistant/main/install.ps1 | powershell -NoProfile -ExecutionPolicy Bypass -Command -
```

To uninstall extensions and shortcuts:

```powershell
& "$env:USERPROFILE\Jarvis\scripts\uninstall.ps1"
```

---

## Creator Credits & Bio Section

JARVIS includes a dedicated **Creator & Credits** profile (`Data/creator.json`, initialized from [config/creator.template.json](config/creator.template.json)):

- **From the System Tray:** Right-click the JARVIS tray icon and select **Creator & Credits…** to open the dark-mode profile & credits page (`http://127.0.0.1:3900/creator`).
- **From the Standalone Cyber Console:** Click **Creator & Credits** in the header (`http://127.0.0.1:3910/creator`).
- **Editable Bio & Credits:** Click **Edit Creator Info** on the page to update your name, role, tagline, bio, GitHub/website links, and contributor credits directly in `Data/creator.json`.
- **Voice & Chat Awareness:** Asking JARVIS *"Who made you?"* or *"Show creator credits"* reads your live `Data/creator.json` via `about_jarvis`.

---

## How JARVIS Works (System Architecture)

JARVIS operates as a four-process Windows desktop architecture paired with local Python extensions:

```mermaid
flowchart LR
    U[User Voice / Hotkeys] --> V["jarvis-voice.exe\n(Parakeet TDT 0.6B v3 ONNX)"]
    U --> H["jarvis.exe\n(Transparent Corner Overlay & Audio Player)"]
    V --> N["jarvis-node.exe (sidekick.mjs)\nAI Brain, Skills, Safety & Memory"]
    H <-->|NDJSON IPC| N
    N --> HA["jarvis-hands.exe\n(Windows UI Automation)"]
    N <-->|WS / HTTP :3900| VB["voice_bridge/server.py\n(Edge Neural + Offline SAPI5)"]
    N -->|CLI JSON| CS["cyber_shield/shield.py\n(11-Module Security Suite)"]
    N <-->|HTTPS / Live WS| G["Gemini API & Gemini 3.8 Live"]
```

### Core Components
1. **`jarvis.exe` (Desktop Host & Audio Engine):** Renders the floating transparent companion overlay, system tray menu, global Windows keyboard shortcuts, 24 kHz PCM audio playback, and interactive `draw` canvas.
2. **`jarvis-node.exe` + `sidekick.mjs` (AI Sidecar):** Orchestrates prompts, Gemini Live/API routing, Skills (`skills/`), Second Brain integration, command/URL safety verdicts (`classifyCommand`, `checkOpen`, read-only vault enforcement), and tool execution over NDJSON IPC.
3. **`jarvis-voice.exe` (Local Speech Recognition):** Runs **NVIDIA Parakeet TDT 0.6B v3** (`int8` ONNX) locally for push-to-talk (`Hold Left Ctrl + Left Alt`) and auto-listening, while quick-tapping `Left Ctrl + Left Alt` opens **Gemini Live Mode** for zero-latency streaming voice conversations.
4. **`jarvis-hands.exe` (UI Automation):** Reads window controls (`read_window`) and performs desktop actions (`act_in_app`).
5. **[voice_bridge/server.py](voice_bridge/server.py) (Unlimited Local Voice Bridge):** Implements Jarvis's local `voicestudio` protocol on `http://127.0.0.1:3900` using **Microsoft Edge Neural (`en-GB-RyanNeural`)** decoded via PyAV into unpadded 24 kHz 16-bit LE mono PCM (`to_ndarray()`), with persistent `aiohttp.TCPConnector` keep-alive and automatic offline **Windows SAPI5** fallback (`sapi-local`).
6. **[cyber_shield/shield.py](cyber_shield/shield.py) (11-Module Cybersecurity Suite):** Local defensive engine with SHA-256 hash-chained tamper-evident logging.

---

## How Corner Placement & System Tray Integration Work on Windows

- **No Taskbar Window:** `jarvis.exe` runs without a traditional taskbar window button. Instead, it anchors to the **Windows System Tray** (bottom-right corner next to the clock).
- **Automatic Tray Promotion (`wintray.mjs`):** On Windows, `sidekick.mjs` locates the `jarvis.exe` entry under `HKCU\Control Panel\NotifyIconSettings` and writes `IsPromoted = 1`, promoting the tray icon out of the `^` overflow menu so it remains visible in the corner.
- **Floating Always-On-Top Companion:** An always-on-top transparent overlay renders the Jarvis avatar in top-center capsule (`notch: "drop"`, default here for clear visibility), cursor-pill (`"off"`), or notch (`"spread"`) mode, toggled globally with **`Ctrl + Shift + S`**.

---

## How JARVIS Animations Work

Animations are coordinated in real time via JSON UI events sent from `sidekick.mjs` to `jarvis.exe`:

1. **Avatar Look & Emotion Tags (`LOOKS2` / `TAGS`):** The active character persona (`"look": "jarvis"`) responds to mood cues such as `[calm]`, `[happy]`, `[concerned]`, `[wave]`, and `[hype]` embedded in replies to trigger expressive sprite states.
2. **Tool Action Props (`anim(name, args)`):** When Jarvis runs a tool, `sidekick.mjs` emits structured animation states (`{ tool, variant, label, detail }`)—for example:
   - `take_screenshot` → `look / screen`
   - `read_file` → `read / file`
   - `write_file` / `act_in_app` → `write / edit`
   - `run_command` → `run / progress`
   - `web_search` / `web_fetch` → `web / search` or `web / fetch`
3. **Speech-Synced Playback:** Incoming 24 kHz mono PCM frames (`{"kind":"speech","rate":24000,"pcm":...}`) drive speaking animations synchronized to audio output.
4. **Live `draw` Canvas Overlays:** When illustrating workflows, comparisons, charts, or UI targets (`ring`, `frame`, `arrow`, `bars`, `table`, `flow`), `draw` renders timed visual beats directly on the transparent desktop layer alongside spoken cues.

---

## 11-Module Cybersecurity Shield

| # | Module | Command | Purpose |
| --- | --- | --- | --- |
| 1 | **Prompt & Command Firewall** | `check-input --text ...` | Blocks prompt overrides, jailbreaks, pipe-to-shell (`curl \| bash`), and `-enc` PowerShell (`ALLOW` / `WARN` / `BLOCK`). |
| 2 | **Zero-Touch Phishing Inspector** | `check-url --url ...` | Flags punycode/IDN homoglyphs, leetspeak brand spoofs (`g00gle`), typosquatting, raw IP hosts, `@` tricks, and unsafe schemes offline. |
| 3 | **Secret Leak Guard (DLP)** | `scan-secrets --text/--path` | Detects API keys (`AIza...`, `sk-...`, `ghp_...`, `AKIA...`), JWTs, and private keys with masked previews. |
| 4 | **Real-Time Clipboard Guard** | `check-clipboard` | Scans Windows clipboard contents via Win32 API for pastejacking commands, leaked keys, crypto wallet hijacks, and phishing URLs. |
| 5 | **Startup Persistence Hunter** | `scan-startup` | Audits `HKCU\Run`, `HKLM\Run`, and the Windows Startup folder for suspicious persistence entries. |
| 6 | **File Malware & Spoof Inspector** | `check-file --path ...` | Computes SHA-256, Shannon entropy, magic-byte vs. extension spoofing (e.g., PE `MZ` inside `.pdf`), double extensions, and Mark-of-the-Web. |
| 7 | **SSL/TLS Certificate Inspector** | `check-tls --host ...` | Verifies TLS protocol version (`TLSv1.3`), cipher suite, issuer, SAN count, and days remaining before expiry. |
| 8 | **Zero-Knowledge Password Shield** | `check-password` / `gen-pass` | Computes password entropy bits and brute-force resistance without storing raw passwords, plus CSPRNG generation (`secrets.choice`). |
| 9 | **Forensic Quarantine Vault** | `quarantine-file` | Isolates suspicious files safely into quarantine with SHA-256 tracking and `--restore` support (system directories protected). |
| 10 | **Host & Jarvis Posture Audit** | `audit-pc` | Audits Windows Defender real-time status, Domain/Private/Public Firewall profiles, active TCP listeners, and Jarvis's own safety guards. |
| 11 | **Tamper-Evident Ledger & Report** | `verify-log` / `report` | Verifies the SHA-256 hash chain in `security_audit.jsonl` (`prev_hash` → `entry_hash`) and builds an interactive dark-mode HTML SOC dashboard. |

---

## Live Demo Prompts (STEAM Fest & Tech Carnival)

- *"Jarvis, run a full security audit on my PC, check startup persistence, and generate my cyber showcase report."*
- *"Jarvis, check if `http://g00gle-login.xyz/verify` is safe without opening it."*
- *"Jarvis, check my clipboard for security threats before I paste."*
- *"Jarvis, inspect the SSL certificate of `google.com` and verify your security audit log hash chain."*

---

## Keyboard Shortcuts & Wake Word

- **Say `"Hey Jarvis"` (`wakeWord: true`):** Hands-free wake activation into real-time Live Mode (avoids Windows shortcut collisions)
- **Quick tap `Left Ctrl + Left Shift`:** Start/stop hands-free **Live Mode** (switched from `Ctrl + Alt` to avoid Windows `AltGr` / third-party hotkey collisions)
- **Hold `Left Ctrl + Left Shift` (and circle on screen):** Push-to-talk + screen region highlight capture
- **Quick tap `Ctrl + Alt`:** Open Type-to-Ask input bar
- **`Ctrl + Shift + A`:** Capture rectangular screen region
- **`Ctrl + Shift + S`:** Show or hide JARVIS overlay
- **`Ctrl + Shift + L`:** Toggle reminders & lists
- **`Esc`:** Stop current action/speech or clear overlays

---

## Manual Setup & Usage

1. **Install Python dependencies (Python 3.11+):**
   ```powershell
   pip install -r requirements.txt
   ```
2. **Start the local voice bridge:**
   ```powershell
   python voice_bridge/server.py
   ```
   Verify health at `http://127.0.0.1:3900/health` (`{"status":"ok"}`) and Creator Credits at `http://127.0.0.1:3900/creator`.
3. **Run any Cybersecurity Shield check directly:**
   ```powershell
   python cyber_shield/shield.py audit-pc
   python cyber_shield/shield.py check-url --url "http://g00gle-login.xyz/verify"
   python cyber_shield/shield.py verify-log
   ```
4. **Install Skills & Config into Jarvis:**
   Copy the folders inside `skills/` into `%USERPROFILE%\Jarvis\Skills\`, merge desired options from `config/settings.template.json` into `%USERPROFILE%\Jarvis\Data\settings.json`, and copy `config/creator.template.json` to `%USERPROFILE%\Jarvis\Data\creator.json`.
