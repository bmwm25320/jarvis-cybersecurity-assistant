# JARVIS Cybersecurity Shield — STEAM Fest & Tech Carnival Showcase Guide

Jarvis is a local-first personal AI assistant upgraded into an **11-Module Personal Cybersecurity Defense Suite**, keeping all everyday assistant, voice, routine, and Second Brain features intact.

## Full 11-Module Cyber Defense Architecture

| # | Module | Command | What Judges See Live |
| --- | --- | --- | --- |
| 1 | **Prompt & Command Firewall** | `check-input --text ...` | Blocks jailbreaks, hidden prompt overrides, `curl \| bash`, and encoded PowerShell (`ALLOW` / `WARN` / `BLOCK`). |
| 2 | **Zero-Touch Phishing Inspector** | `check-url --url ...` | Flags punycode/IDN homoglyphs, leetspeak brand spoofs (`g00gle`), typosquats, raw IPs, `@` tricks, and `javascript:` schemes offline. |
| 3 | **Secret Leak Guard (DLP)** | `scan-secrets --text/--path` | Catches leaked API keys (`AIza...`, `sk-...`, `ghp_...`, `AKIA...`), JWTs, and private keys with masked previews. |
| 4 | **Real-Time Clipboard Guard** | `check-clipboard` | Scans copied clipboard data for pastejacking commands, leaked secrets, crypto-clipper addresses, and phishing links. |
| 5 | **Startup Persistence Hunter** | `scan-startup` | Audits Windows Registry `HKCU`/`HKLM` `Run` keys and Startup folder scripts for stealth malware persistence. |
| 6 | **File Malware & Spoof Inspector** | `check-file --path ...` | Computes SHA-256, Shannon entropy (packed binaries), magic-byte vs extension spoofs (`.pdf` containing PE `MZ`), double extensions, and Mark-of-the-Web. |
| 7 | **SSL/TLS Certificate Inspector** | `check-tls --host ...` | Inspects live TLS protocol (`TLSv1.3`), cipher suite strength, issuer, SANs, and expiry days. |
| 8 | **Zero-Knowledge Password Shield** | `check-password` / `gen-pass` | Calculates entropy bits & offline brute-force crack time without storing raw passwords, plus CSPRNG password generation. |
| 9 | **Forensic Quarantine Vault** | `quarantine-file` | Safely isolates suspicious files in `C:\Users\Sumit\Jarvis\cyber_shield\quarantine` with SHA-256 manifest & restore support. |
| 10 | **Host & Jarvis Posture Audit** | `audit-pc` | Checks Windows Defender real-time protection, Domain/Private/Public Firewall profiles, TCP listening ports, confirmation gate (`skipAllow: false`), and read-only `_raw/` vault. |
| 11 | **Tamper-Evident Audit Ledger & Console** | `verify-log` / `report` | Verifies the SHA-256 hash chain in `security_audit.jsonl` and generates the visual HTML console (`cyber_report.html`). |

## Live 2-Minute Demo Script (STEAM Fest & Tech Carnival)

1. **System & Persistence Audit (20s):**
   > *"Jarvis, run a full security audit on my PC, check startup persistence, and generate my cyber report."*
2. **Pastejacking / Clipboard Trap Demo (20s):**
   Copy a suspicious snippet like `powershell -enc UwB0AGEAcgB0AA==`, then ask:
   > *"Jarvis, check my clipboard for security threats before I paste."*
3. **Zero-Touch Phishing Link Defense (20s):**
   > *"Jarvis, inspect `http://g00gle-login.xyz/verify` without opening it."*
4. **Disguised Malware File Check + Quarantine (30s):**
   > *"Jarvis, inspect that suspicious test file's SHA-256, entropy, and magic header, then quarantine it."*
5. **TLS Inspection & Cryptographic Tamper Proof (30s):**
   > *"Jarvis, check the SSL certificate for `google.com`, then verify your SHA-256 security audit log to prove zero tampering."*

## Key Files
- Engine: `C:\Users\Sumit\Jarvis\cyber_shield\shield.py`
- Skill: `C:\Users\Sumit\Jarvis\Skills\cybersecurity-shield\SKILL.md`
- Audit Ledger: `C:\Users\Sumit\Jarvis\Data\security_audit.jsonl`
- HTML Security Console: `C:\Users\Sumit\Jarvis\cyber_shield\cyber_report.html`
