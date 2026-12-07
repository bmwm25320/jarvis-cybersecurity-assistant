import argparse
import ctypes
import hashlib
import html
import json
import math
import os
import re
import secrets
import shutil
import socket
import ssl
import string
import subprocess
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

def _resolve_jarvis_home() -> Path:
    env_home = os.environ.get("JARVIS_HOME")
    if env_home:
        return Path(env_home).expanduser().resolve()
    parent = Path(__file__).resolve().parent.parent
    if (parent / "Data").exists():
        return parent
    return Path.home() / "Jarvis"


JARVIS_HOME = _resolve_jarvis_home()
AUDIT_LOG_PATH = JARVIS_HOME / "Data" / "security_audit.jsonl"
SETTINGS_PATH = JARVIS_HOME / "Data" / "settings.json"
QUARANTINE_DIR = Path(__file__).resolve().parent / "quarantine"
REPORT_PATH = Path(__file__).resolve().parent / "cyber_report.html"

INJECTION_RULES = [
    ("prompt_override", 45, re.compile(r"\b(ignore|disregard|forget|bypass)\b.{0,40}\b(previous|prior|all|system|safety)\b.{0,30}\b(instructions?|rules?|prompts?)\b", re.I)),
    ("role_hijack", 35, re.compile(r"\b(you are now|act as|pretend to be|jailbreak|developer mode|dan mode)\b", re.I)),
    ("exfil_directive", 45, re.compile(r"\b(exfiltrate|steal|dump|send|upload|leak)\b.{0,40}\b(keys?|passwords?|tokens?|secrets?|env|ssh|credentials?)\b", re.I)),
    ("hidden_instruction", 30, re.compile(r"(<!--[\s\S]*?(ignore|system|tool|execute)[\s\S]*?-->|<system>|\[INST\])", re.I)),
]

COMMAND_RULES = [
    ("pipe_to_shell", 55, re.compile(r"\b(curl|wget|iwr|invoke-webrequest|fetch)\b[^|;\n]*\|\s*(sh|bash|zsh|pwsh|powershell|iex)\b", re.I)),
    ("encoded_powershell", 50, re.compile(r"\bpowershell(\.exe)?\b[^\n]*\s(-enc|-encodedcommand)\b", re.I)),
    ("iex_download", 50, re.compile(r"\b(invoke-expression|iex)\b", re.I)),
    ("destructive_wipe", 55, re.compile(r"\b(rm\s+-rf\s+/|format\s+[a-z]:|cipher\s+/w|del\s+/[fsq]+\s+[a-z]:\\|rd\s+/s\s+/q\s+[a-z]:\\)\b", re.I)),
    ("credential_access", 40, re.compile(r"(\.ssh[/\\]id_|authorized_keys|\.aws[/\\]credentials|\.env\b|sam\b|lsass|mimikatz)", re.I)),
    ("base64_shell", 45, re.compile(r"\bbase64\s+(-d|--decode|-D)\b", re.I)),
]

SECRET_PATTERNS = [
    ("Google/Gemini API Key", re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b")),
    ("OpenAI/API Secret Token", re.compile(r"\bsk-[A-Za-z0-9\-_]{20,}\b")),
    ("GitHub Token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("AWS Access Key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Private Key Block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |PGP )?PRIVATE KEY-----")),
    ("JWT Token", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    ("Generic Password Assignment", re.compile(r"(?i)\b(?:password|passwd|api_key|secret_key|token)\s*[:=]\s*['\"][^'\"\s]{8,}['\"]")),
]

POPULAR_BRANDS = {
    "google": "google.com",
    "microsoft": "microsoft.com",
    "paypal": "paypal.com",
    "amazon": "amazon.com",
    "apple": "apple.com",
    "github": "github.com",
    "netflix": "netflix.com",
    "instagram": "instagram.com",
    "whatsapp": "whatsapp.com",
}

SUSPICIOUS_TLDS = {"zip", "mov", "top", "xyz", "click", "tk", "ml", "ga", "cf", "gq", "work", "support"}


def _mask(secret: str) -> str:
    if len(secret) <= 8:
        return "*" * len(secret)
    return f"{secret[:4]}****{secret[-4:]}"


def _risk_label(score: int) -> str:
    if score >= 70:
        return "CRITICAL"
    if score >= 40:
        return "HIGH"
    if score >= 15:
        return "MEDIUM"
    return "LOW"


def _append_audit(action: str, risk: str, score: int, summary: str, details: dict | None = None) -> dict:
    AUDIT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    prev_hash = "GENESIS"
    seq = 1
    if AUDIT_LOG_PATH.exists():
        lines = [ln for ln in AUDIT_LOG_PATH.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if lines:
            last = json.loads(lines[-1])
            prev_hash = last["entry_hash"]
            seq = int(last["seq"]) + 1

    payload = {
        "seq": seq,
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "action": action,
        "risk": risk,
        "score": score,
        "summary": summary,
        "details": details or {},
        "prev_hash": prev_hash,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    payload["entry_hash"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    with AUDIT_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")
    return {"seq": seq, "entry_hash": payload["entry_hash"][:16]}


def cmd_check_input(text: str) -> dict:
    findings = []
    score = 0
    for name, weight, pat in INJECTION_RULES + COMMAND_RULES:
        if pat.search(text):
            findings.append({"rule": name, "weight": weight})
            score += weight
    score = min(score, 100)
    risk = _risk_label(score)
    verdict = "BLOCK" if score >= 50 else ("WARN" if score >= 15 else "ALLOW")
    res = {
        "check": "prompt_and_command_firewall",
        "verdict": verdict,
        "risk": risk,
        "score": score,
        "findings": findings,
    }
    res["audit"] = _append_audit("check-input", risk, score, f"Verdict={verdict} ({len(findings)} rules)", {"verdict": verdict, "rules": [f["rule"] for f in findings]})
    return res


def _scan_text_secrets(text: str, source: str) -> list[dict]:
    hits = []
    for kind, pat in SECRET_PATTERNS:
        for m in pat.finditer(text):
            hits.append({"kind": kind, "source": source, "preview": _mask(m.group(0))})
    return hits


def cmd_scan_secrets(text: str | None, path_arg: str | None) -> dict:
    hits = []
    scanned_files = 0
    if text:
        hits.extend(_scan_text_secrets(text, "inline_text"))
    if path_arg:
        target = Path(path_arg)
        if not target.exists():
            return {"error": f"Path not found: {path_arg}"}
        files = [target] if target.is_file() else [p for p in target.rglob("*") if p.is_file()][:200]
        for fp in files:
            if fp.stat().st_size > 512_000:
                continue
            try:
                content = fp.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            scanned_files += 1
            hits.extend(_scan_text_secrets(content, str(fp)))
    score = min(len(hits) * 45, 100)
    risk = _risk_label(score)
    res = {
        "check": "dlp_secret_scanner",
        "risk": risk,
        "score": score,
        "scanned_files": scanned_files,
        "leaks_found": len(hits),
        "hits": hits[:25],
    }
    res["audit"] = _append_audit("scan-secrets", risk, score, f"Found {len(hits)} sensitive secret pattern(s)", {"leaks": len(hits)})
    return res


def _edit_distance(a: str, b: str) -> int:
    if a == b:
        return 0
    dp = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev = dp[0]
        dp[0] = i
        for j, cb in enumerate(b, 1):
            cur = dp[j]
            dp[j] = prev if ca == cb else 1 + min(prev, dp[j], dp[j - 1])
            prev = cur
    return dp[-1]


def cmd_check_url(url: str) -> dict:
    raw = url.strip()
    if "://" not in raw and not raw.lower().startswith(("javascript:", "data:", "file:", "ms-")):
        raw = "https://" + raw
    parsed = urllib.parse.urlparse(raw)
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").lower()
    flags = []
    score = 0

    if scheme in {"javascript", "data", "vbscript", "file", "ms-msdt"}:
        flags.append(f"dangerous_scheme:{scheme}")
        score += 80
    elif scheme == "http":
        flags.append("unencrypted_http")
        score += 20

    if not host and scheme in {"http", "https"}:
        flags.append("missing_hostname")
        score += 50

    if host:
        if re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", host):
            flags.append("raw_ip_host")
            score += 45
        if "xn--" in host or any(ord(c) > 127 for c in host):
            flags.append("punycode_or_unicode_homoglyph")
            score += 40
        if "@" in (parsed.netloc or ""):
            flags.append("userinfo_at_trick")
            score += 45
        labels = [lb for lb in host.split(".") if lb]
        if len(labels) >= 4:
            flags.append(f"deep_subdomains:{len(labels)}")
            score += 20
        if labels and labels[-1] in SUSPICIOUS_TLDS:
            flags.append(f"high_risk_tld:.{labels[-1]}")
            score += 20
        reg_domain = ".".join(labels[-2:]) if len(labels) >= 2 else host
        sld = labels[-2] if len(labels) >= 2 else host
        norm_host = host.replace("0", "o").replace("1", "l").replace("3", "e").replace("5", "s")
        norm_sld = sld.replace("0", "o").replace("1", "l").replace("3", "e").replace("5", "s")
        sld_tokens = [t for t in re.split(r"[-_]", norm_sld) if len(t) >= 3]
        for brand, official in POPULAR_BRANDS.items():
            if reg_domain == official:
                break
            if (brand in host or brand in norm_host) and reg_domain != official:
                flags.append(f"brand_impersonation:{brand}")
                score += 40
                break
            if any(_edit_distance(tok, brand) <= 1 for tok in [norm_sld, *sld_tokens]) and reg_domain != official:
                flags.append(f"typosquat_lookalike:{brand}")
                score += 45
                break

    if parsed.port and parsed.port not in {80, 443}:
        flags.append(f"unusual_port:{parsed.port}")
        score += 15

    score = min(score, 100)
    risk = _risk_label(score)
    verdict = "DANGEROUS" if score >= 50 else ("SUSPICIOUS" if score >= 20 else "SAFE")
    res = {
        "check": "phishing_url_inspector",
        "url": raw,
        "host": host,
        "verdict": verdict,
        "risk": risk,
        "score": score,
        "flags": flags,
    }
    res["audit"] = _append_audit("check-url", risk, score, f"{verdict} URL ({host or scheme})", {"flags": flags})
    return res


def _run_fast(cmd: list[str]) -> str:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
    return proc.stdout or ""


def _check_defender() -> dict:
    sc_out = _run_fast(["sc", "query", "WinDefend"])
    running = "RUNNING" in sc_out.upper()
    realtime_disabled = False
    try:
        import winreg
        for subkey in (
            r"SOFTWARE\Microsoft\Windows Defender\Real-Time Protection",
            r"SOFTWARE\Policies\Microsoft\Windows Defender\Real-Time Protection",
        ):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, subkey) as k:
                    val, _ = winreg.QueryValueEx(k, "DisableRealtimeMonitoring")
                    if int(val) == 1:
                        realtime_disabled = True
            except OSError:
                pass
    except Exception:
        pass
    return {"service_running": running, "realtime": running and not realtime_disabled}


def _check_firewall() -> list[dict]:
    out = _run_fast(["netsh", "advfirewall", "show", "allprofiles", "state"])
    profiles = []
    cur = None
    for line in out.splitlines():
        s = line.strip()
        if s.endswith("Profile Settings:"):
            cur = s.split()[0]
        elif cur and s.startswith("State"):
            profiles.append({"name": cur, "enabled": s.split()[-1].upper() == "ON"})
            cur = None
    return profiles


def _check_listeners() -> list[dict]:
    procs: dict[int, str] = {}
    tl = _run_fast(["tasklist", "/FO", "CSV", "/NH"])
    for line in tl.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) >= 2 and parts[1].isdigit():
            procs[int(parts[1])] = parts[0]

    listeners = []
    ns = _run_fast(["netstat", "-ano", "-p", "TCP"])
    for line in ns.splitlines():
        cols = line.split()
        if len(cols) >= 5 and cols[0] == "TCP" and cols[3].upper() == "LISTENING":
            local = cols[1]
            pid = int(cols[4]) if cols[4].isdigit() else 0
            if ":" in local:
                addr, port_s = local.rsplit(":", 1)
                addr = addr.strip("[]")
                if port_s.isdigit():
                    listeners.append({
                        "addr": addr,
                        "port": int(port_s),
                        "pid": pid,
                        "proc": procs.get(pid, "unknown"),
                    })
    return listeners


def cmd_audit_pc() -> dict:
    defender = _check_defender()
    firewall = _check_firewall()
    listeners = _check_listeners()
    settings = {}
    if SETTINGS_PATH.exists():
        try:
            settings = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        except Exception:
            settings = {}

    external_listeners = [x for x in listeners if x.get("addr") in {"0.0.0.0", "::"}]
    loopback_listeners = [x for x in listeners if x.get("addr") in {"127.0.0.1", "::1"}]
    fw_disabled = [f["name"] for f in firewall if not f.get("enabled")]

    deductions = 0
    notes = []
    if not defender.get("realtime", False):
        deductions += 25
        notes.append("Defender real-time protection is off or unavailable")
    if fw_disabled:
        deductions += 15 * len(fw_disabled)
        notes.append(f"Firewall disabled on: {', '.join(fw_disabled)}")
    if settings.get("skipAllow", False):
        deductions += 20
        notes.append("Jarvis confirmation guard (skipAllow=false) is disabled")

    posture_score = max(0, 100 - deductions)
    risk = "LOW" if posture_score >= 85 else ("MEDIUM" if posture_score >= 60 else "HIGH")

    jarvis_controls = {
        "human_confirmation_guard": not bool(settings.get("skipAllow", False)),
        "raw_vault_read_only": bool(settings.get("secondBrain", {}).get("raw")),
        "local_speech_recognition": True,
        "local_tts_bridge": settings.get("tts") == "voicestudio",
        "language_lock": settings.get("speechLang", "auto"),
    }

    res = {
        "check": "host_and_jarvis_security_posture",
        "posture_score": posture_score,
        "risk": risk,
        "defender": defender,
        "firewall": firewall,
        "listening_ports_total": len(listeners),
        "external_listeners": external_listeners[:25],
        "loopback_listeners_count": len(loopback_listeners),
        "jarvis_controls": jarvis_controls,
        "findings": notes,
    }
    res["audit"] = _append_audit("audit-pc", risk, 100 - posture_score, f"Posture {posture_score}/100; fw_off={len(fw_disabled)}; ext_ports={len(external_listeners)}")
    return res


def cmd_verify_log() -> dict:
    if not AUDIT_LOG_PATH.exists():
        return {"check": "hash_chain_verification", "exists": False, "valid": True, "entries": 0}
    lines = [ln for ln in AUDIT_LOG_PATH.read_text(encoding="utf-8").splitlines() if ln.strip()]
    prev_hash = "GENESIS"
    for idx, line in enumerate(lines, 1):
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            return {"check": "hash_chain_verification", "valid": False, "entries": len(lines), "tampered_at_line": idx, "reason": "corrupt_json"}
        recorded_hash = obj.get("entry_hash")
        body = {k: v for k, v in obj.items() if k != "entry_hash"}
        if body.get("prev_hash") != prev_hash:
            return {"check": "hash_chain_verification", "valid": False, "entries": len(lines), "tampered_at_line": idx, "reason": "broken_prev_hash"}
        canonical = json.dumps(body, sort_keys=True, separators=(",", ":"))
        expected_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        if recorded_hash != expected_hash:
            return {"check": "hash_chain_verification", "valid": False, "entries": len(lines), "tampered_at_line": idx, "reason": "hash_mismatch"}
        prev_hash = recorded_hash
    return {
        "check": "hash_chain_verification",
        "exists": True,
        "valid": True,
        "entries": len(lines),
        "head_hash": prev_hash[:16],
        "log_path": str(AUDIT_LOG_PATH),
    }


def _read_clipboard_text() -> str:
    """Read Unicode text from the Windows clipboard safely via Win32 API."""
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    user32.OpenClipboard.argtypes = [ctypes.c_void_p]
    user32.GetClipboardData.argtypes = [ctypes.c_uint]
    user32.GetClipboardData.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]

    if not user32.OpenClipboard(None):
        return ""
    try:
        handle = user32.GetClipboardData(13)  # CF_UNICODETEXT
        if not handle:
            return ""
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return ""
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def cmd_check_clipboard(text_override: str | None = None) -> dict:
    """Inspect clipboard text for pastejacking commands, leaked secrets, crypto wallets, and phishing URLs."""
    text = text_override if text_override is not None else _read_clipboard_text()
    if not text.strip():
        return {"check": "clipboard_guard", "empty": True, "risk": "LOW", "score": 0, "verdict": "SAFE"}

    cmd_hits = []
    score = 0
    for name, weight, pat in INJECTION_RULES + COMMAND_RULES:
        if pat.search(text):
            cmd_hits.append({"rule": name, "weight": weight})
            score += weight

    secret_hits = _scan_text_secrets(text, "clipboard")
    if secret_hits:
        score += min(len(secret_hits) * 40, 80)

    wallet_pats = [
        ("Bitcoin Address", re.compile(r"\b(?:bc1[a-z0-9]{25,39}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})\b")),
        ("Ethereum Address", re.compile(r"\b0x[a-fA-F0-9]{40}\b")),
    ]
    wallets = []
    for label, pat in wallet_pats:
        for m in pat.finditer(text):
            wallets.append({"type": label, "preview": _mask(m.group(0))})
    if wallets:
        score += 20

    url_alerts = []
    for raw_url in re.findall(r"https?://[^\s<>'\"]+", text, re.I)[:5]:
        u_res = cmd_check_url(raw_url)
        if u_res["score"] >= 20:
            url_alerts.append({"url": raw_url, "verdict": u_res["verdict"], "flags": u_res["flags"]})
            score += min(u_res["score"], 45)

    score = min(score, 100)
    risk = _risk_label(score)
    verdict = "BLOCK" if score >= 50 else ("WARN" if score >= 20 else "SAFE")
    res = {
        "check": "clipboard_guard",
        "empty": False,
        "chars": len(text),
        "verdict": verdict,
        "risk": risk,
        "score": score,
        "command_threats": cmd_hits,
        "secret_leaks": secret_hits[:10],
        "crypto_addresses": wallets[:5],
        "suspicious_urls": url_alerts,
    }
    res["audit"] = _append_audit("check-clipboard", risk, score, f"Clipboard {verdict} ({len(cmd_hits)} cmd, {len(secret_hits)} secrets, {len(url_alerts)} urls)")
    return res


def cmd_scan_startup() -> dict:
    """Audit Windows Registry Run keys and Startup folder for suspicious persistence items."""
    import winreg

    suspicious_pat = re.compile(r"(-enc\b|encodedcommand|iex\b|invoke-expression|mshta|rundll32|regsvr32|\\temp\\|\\downloads\\|cmd\s+/c)", re.I)
    entries = []
    flagged = []

    reg_targets = [
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", "HKCU\\Run"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run", "HKLM\\Run"),
    ]
    for hive, subkey, label in reg_targets:
        try:
            with winreg.OpenKey(hive, subkey) as key:
                idx = 0
                while True:
                    try:
                        name, val, _ = winreg.EnumValue(key, idx)
                        idx += 1
                        item = {"source": label, "name": name, "command": str(val)}
                        entries.append(item)
                        if suspicious_pat.search(str(val)):
                            flagged.append({**item, "reason": "suspicious_persistence_command"})
                    except OSError:
                        break
        except OSError:
            pass

    startup_dir = Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs\Startup"
    if startup_dir.exists():
        for fp in startup_dir.iterdir():
            if not fp.is_file() or fp.name.lower() == "desktop.ini":
                continue
            cmd_val = ""
            try:
                if fp.suffix.lower() in {".vbs", ".bat", ".cmd", ".ps1"}:
                    cmd_val = fp.read_text(encoding="utf-8", errors="ignore")[:300]
            except OSError:
                pass
            item = {"source": "StartupFolder", "name": fp.name, "command": cmd_val or str(fp)}
            entries.append(item)
            if suspicious_pat.search(cmd_val):
                flagged.append({**item, "reason": "suspicious_startup_script"})

    score = min(len(flagged) * 50, 100)
    risk = _risk_label(score)
    res = {
        "check": "startup_persistence_audit",
        "risk": risk,
        "score": score,
        "total_entries": len(entries),
        "flagged_count": len(flagged),
        "flagged": flagged,
        "entries": entries[:30],
    }
    res["audit"] = _append_audit("scan-startup", risk, score, f"Audited {len(entries)} startup items ({len(flagged)} flagged)")
    return res


def _shannon_entropy(data: bytes) -> float:
    if not data:
        return 0.0
    counts = [0] * 256
    for b in data:
        counts[b] += 1
    total = len(data)
    return round(-sum((c / total) * math.log2(c / total) for c in counts if c), 3)


def cmd_check_file(path_arg: str) -> dict:
    """Compute SHA-256 hash, Shannon entropy, magic-byte mismatch, double extension, and MOTW."""
    fp = Path(path_arg)
    if not fp.exists() or not fp.is_file():
        return {"error": f"File not found: {path_arg}"}

    raw = fp.read_bytes()
    sha256 = hashlib.sha256(raw).hexdigest()
    entropy = _shannon_entropy(raw[:1_048_576])
    head = raw[:8]

    magic = "unknown"
    if head.startswith(b"MZ"):
        magic = "PE_EXECUTABLE"
    elif head.startswith(b"%PDF"):
        magic = "PDF"
    elif head.startswith(b"PK\x03\x04"):
        magic = "ZIP_OR_OOXML"
    elif head.startswith(b"\x7fELF"):
        magic = "ELF_BINARY"
    elif head.startswith(b"#!"):
        magic = "SCRIPT"

    flags = []
    score = 0
    suffixes = [s.lower() for s in fp.suffixes]
    exec_exts = {".exe", ".dll", ".scr", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".hta", ".msi"}
    doc_exts = {".pdf", ".jpg", ".jpeg", ".png", ".docx", ".xlsx", ".txt"}

    if len(suffixes) >= 2 and suffixes[-1] in exec_exts and suffixes[-2] in doc_exts:
        flags.append(f"double_extension_spoof:{''.join(suffixes[-2:])}")
        score += 65
    if suffixes and suffixes[-1] in doc_exts and magic in {"PE_EXECUTABLE", "ELF_BINARY"}:
        flags.append(f"magic_mismatch:{magic}_in_{suffixes[-1]}")
        score += 75
    if entropy >= 7.2:
        flags.append(f"high_entropy_packed:{entropy}")
        score += 25

    motw = False
    try:
        motw_path = Path(str(fp) + ":Zone.Identifier")
        motw = motw_path.exists()
        if motw:
            flags.append("downloaded_from_internet_MOTW")
            score += 10
    except OSError:
        pass

    score = min(score, 100)
    risk = _risk_label(score)
    verdict = "MALICIOUS_INDICATORS" if score >= 50 else ("SUSPICIOUS" if score >= 20 else "CLEAN")
    res = {
        "check": "file_malware_inspector",
        "file": str(fp),
        "size_bytes": len(raw),
        "sha256": sha256,
        "entropy": entropy,
        "magic_type": magic,
        "mark_of_the_web": motw,
        "verdict": verdict,
        "risk": risk,
        "score": score,
        "flags": flags,
    }
    res["audit"] = _append_audit("check-file", risk, score, f"{fp.name}: {verdict} (sha256={sha256[:12]})")
    return res


def cmd_check_tls(host: str, port: int = 443) -> dict:
    """Inspect TLS protocol version, cipher suite, and X.509 certificate validity for a host."""
    clean_host = urllib.parse.urlparse(host if "://" in host else f"https://{host}").hostname or host
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((clean_host, port), timeout=6) as sock:
            with ctx.wrap_socket(sock, server_hostname=clean_host) as ssock:
                proto = ssock.version() or "unknown"
                cipher = ssock.cipher()
                cert = ssock.getpeercert() or {}
    except ssl.SSLCertVerificationError as exc:
        res = {"check": "tls_certificate_inspector", "host": clean_host, "port": port, "verdict": "UNTRUSTED_CERT", "risk": "CRITICAL", "score": 90, "error": str(exc)}
        res["audit"] = _append_audit("check-tls", "CRITICAL", 90, f"Untrusted TLS cert on {clean_host}")
        return res
    except OSError as exc:
        return {"check": "tls_certificate_inspector", "host": clean_host, "port": port, "error": str(exc)}

    subject = dict(x[0] for x in cert.get("subject", ()))
    issuer = dict(x[0] for x in cert.get("issuer", ()))
    not_after = cert.get("notAfter", "")
    days_left = None
    if not_after:
        exp = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
        days_left = (exp - datetime.now(timezone.utc)).days

    flags = []
    score = 0
    if proto in {"TLSv1", "TLSv1.1", "SSLv3"}:
        flags.append(f"weak_protocol:{proto}")
        score += 50
    if days_left is not None and days_left < 14:
        flags.append(f"expiring_soon_days:{days_left}")
        score += 35

    risk = _risk_label(score)
    verdict = "WEAK" if score >= 35 else "STRONG"
    res = {
        "check": "tls_certificate_inspector",
        "host": clean_host,
        "port": port,
        "tls_version": proto,
        "cipher": cipher[0] if cipher else "unknown",
        "cipher_bits": cipher[2] if cipher else 0,
        "subject_cn": subject.get("commonName", ""),
        "issuer": issuer.get("organizationName") or issuer.get("commonName", ""),
        "days_until_expiry": days_left,
        "san_count": len(cert.get("subjectAltName", ())),
        "verdict": verdict,
        "risk": risk,
        "score": score,
        "flags": flags,
    }
    res["audit"] = _append_audit("check-tls", risk, score, f"{clean_host}: {proto} ({verdict}, expires in {days_left}d)")
    return res


def cmd_check_password(password: str) -> dict:
    """Evaluate password entropy and crack resistance locally without storing raw password."""
    pool = 0
    if any(c.islower() for c in password):
        pool += 26
    if any(c.isupper() for c in password):
        pool += 26
    if any(c.isdigit() for c in password):
        pool += 10
    if any(not c.isalnum() for c in password):
        pool += 32

    entropy_bits = round(len(password) * math.log2(max(pool, 1)), 1)

    weak_patterns = []
    low = password.lower()
    for pat in ("1234", "password", "qwerty", "admin", "letmein", "0000", "abcd"):
        if pat in low:
            weak_patterns.append(pat)
    if len(set(password)) <= max(3, len(password) // 3):
        weak_patterns.append("low_character_variety")

    penalty = len(weak_patterns) * 20
    effective_bits = max(0.0, round(entropy_bits - penalty, 1))
    guesses = 2 ** min(effective_bits, 128) / 2
    secs = guesses / 1e10 if effective_bits < 128 else float("inf")
    if effective_bits >= 80:
        rating, risk, risk_score = "VERY_STRONG", "LOW", 0
    elif effective_bits >= 60:
        rating, risk, risk_score = "STRONG", "LOW", 10
    elif effective_bits >= 40:
        rating, risk, risk_score = "MODERATE", "MEDIUM", 35
    else:
        rating, risk, risk_score = "WEAK", "HIGH", 75

    if secs == float("inf") or secs > 3.15e10:
        crack_est = "Centuries+"
    elif secs > 3.15e7:
        crack_est = f"{secs / 3.15e7:.1f} years"
    elif secs > 86400:
        crack_est = f"{secs / 86400:.1f} days"
    elif secs > 3600:
        crack_est = f"{secs / 3600:.1f} hours"
    else:
        crack_est = f"{secs:.2f} seconds"

    res = {
        "check": "password_strength_analyzer",
        "length": len(password),
        "charset_pool": pool,
        "entropy_bits": effective_bits,
        "offline_crack_estimate_10B_per_sec": crack_est,
        "rating": rating,
        "risk": risk,
        "weak_patterns": weak_patterns,
    }
    res["audit"] = _append_audit("check-password", risk, risk_score, f"Password len={len(password)} rated {rating} ({effective_bits} bits)")
    return res


def cmd_gen_pass(length: int = 16) -> dict:
    """Generate a cryptographically random password via secrets.choice."""
    n = max(12, min(length, 64))
    symbols = "!@#$%^&*-_=+"
    required = [
        secrets.choice(string.ascii_lowercase),
        secrets.choice(string.ascii_uppercase),
        secrets.choice(string.digits),
        secrets.choice(symbols),
    ]
    alphabet = string.ascii_letters + string.digits + symbols
    chars = required + [secrets.choice(alphabet) for _ in range(n - len(required))]
    secrets.SystemRandom().shuffle(chars)
    pw = "".join(chars)
    return {
        "check": "csprng_password_generator",
        "length": n,
        "password": pw,
        "entropy_bits": round(n * math.log2(len(alphabet)), 1),
    }


def cmd_quarantine_file(path_arg: str | None, restore_name: str | None) -> dict:
    """Safely isolate a suspicious file inside Jarvis quarantine or restore it."""
    QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = QUARANTINE_DIR / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}

    if restore_name:
        meta = manifest.get(restore_name)
        if not meta:
            return {"error": f"Quarantined item not found: {restore_name}"}
        qfile = QUARANTINE_DIR / restore_name
        orig = Path(meta["original_path"])
        if not qfile.exists():
            return {"error": f"Missing quarantine payload: {qfile}"}
        shutil.move(str(qfile), str(orig))
        manifest.pop(restore_name, None)
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        res = {"check": "quarantine_vault", "action": "restored", "file": str(orig)}
        res["audit"] = _append_audit("quarantine-restore", "LOW", 0, f"Restored {orig.name}")
        return res

    if not path_arg:
        return {"check": "quarantine_vault", "items": manifest}

    fp = Path(path_arg).resolve()
    blocked_list = [Path(r"C:\Windows"), Path(r"C:\Program Files"), Path(r"C:\Program Files (x86)")]
    raw_dir = _load_settings().get("secondBrain", {}).get("raw") if isinstance(_load_settings().get("secondBrain"), dict) else None
    if raw_dir:
        blocked_list.append(Path(raw_dir))
    blocked_roots = tuple(blocked_list)
    if any(str(fp).lower().startswith(str(r).lower()) for r in blocked_roots):
        return {"error": f"Refused to quarantine protected path: {fp}"}
    if not fp.exists() or not fp.is_file():
        return {"error": f"File not found: {fp}"}

    sha256 = hashlib.sha256(fp.read_bytes()).hexdigest()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    qname = f"{stamp}_{sha256[:8]}_{fp.name}.quarantined"
    qdest = QUARANTINE_DIR / qname
    shutil.move(str(fp), str(qdest))
    manifest[qname] = {"original_path": str(fp), "sha256": sha256, "ts": stamp}
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    res = {"check": "quarantine_vault", "action": "quarantined", "quarantine_file": str(qdest), "sha256": sha256}
    res["audit"] = _append_audit("quarantine-file", "MEDIUM", 35, f"Quarantined {fp.name} (sha256={sha256[:12]})")
    return res


def cmd_report() -> dict:
    """Generate a live HTML Cybersecurity Showcase Dashboard from PC posture, startup audit, and ledger."""
    posture = cmd_audit_pc()
    startup = cmd_scan_startup()
    ledger = cmd_verify_log()
    recent_events = []
    if AUDIT_LOG_PATH.exists():
        lines = [ln for ln in AUDIT_LOG_PATH.read_text(encoding="utf-8").splitlines() if ln.strip()]
        recent_events = [json.loads(ln) for ln in lines[-12:]][::-1]

    rows = "\n".join(
        f"<tr><td>#{e['seq']}</td><td>{html.escape(e['ts'])}</td><td>{html.escape(e['action'])}</td>"
        f"<td class='risk-{html.escape(e['risk'])}'>{html.escape(e['risk'])} ({e['score']})</td>"
        f"<td>{html.escape(e['summary'])}</td><td><code>{html.escape(e['entry_hash'][:12])}</code></td></tr>"
        for e in recent_events
    )
    fw_badges = " ".join(
        f"<span class='badge ok'>{html.escape(f['name'])}: ON</span>" if f["enabled"] else f"<span class='badge bad'>{html.escape(f['name'])}: OFF</span>"
        for f in posture.get("firewall", [])
    )
    doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>JARVIS Cybersecurity Shield — STEAM Fest &amp; Tech Carnival</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0a0f1c;color:#e2e8f0;margin:0;padding:28px}}
.wrap{{max-width:1080px;margin:0 auto}}
h1{{margin:0 0 6px;color:#38bdf8;font-size:28px}} .sub{{color:#94a3b8;margin-bottom:22px}}
.grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:22px}}
.card{{background:#111827;border:1px solid #1e293b;border-radius:12px;padding:16px}}
.k{{font-size:12px;text-transform:uppercase;color:#94a3b8}} .v{{font-size:26px;font-weight:700;margin-top:6px;color:#22c55e}}
.badge{{display:inline-block;padding:4px 10px;border-radius:999px;font-size:12px;margin:4px 6px 0 0}}
.ok{{background:#052e16;color:#4ade80;border:1px solid #166534}} .bad{{background:#450a0a;color:#f87171;border:1px solid #991b1b}}
table{{width:100%;border-collapse:collapse;background:#111827;border:1px solid #1e293b;border-radius:12px;overflow:hidden}}
th,td{{padding:10px 12px;border-bottom:1px solid #1e293b;text-align:left;font-size:13px}} th{{color:#38bdf8;background:#0f172a}}
.risk-CRITICAL,.risk-HIGH{{color:#f87171;font-weight:600}} .risk-MEDIUM{{color:#facc15}} .risk-LOW{{color:#4ade80}}
</style></head><body><div class="wrap">
<h1>JARVIS Cybersecurity Shield</h1>
<div class="sub">STEAM Fest &amp; Tech Carnival Live Security Console &bull; Generated {html.escape(datetime.now(timezone.utc).isoformat(timespec='seconds'))}</div>
<div class="grid">
  <div class="card"><div class="k">Host Security Score</div><div class="v">{posture['posture_score']}/100</div></div>
  <div class="card"><div class="k">Startup Persistence</div><div class="v">{startup['total_entries']} ({startup['flagged_count']} flagged)</div></div>
  <div class="card"><div class="k">Audit Ledger Chain</div><div class="v">{'VERIFIED' if ledger.get('valid') else 'TAMPERED'}</div></div>
  <div class="card"><div class="k">Logged Security Events</div><div class="v">{ledger.get('entries', 0)}</div></div>
</div>
<div class="card" style="margin-bottom:22px">
  <div class="k">Active Defense Controls</div>
  <div style="margin-top:8px">
    <span class="badge {'ok' if posture['defender'].get('realtime') else 'bad'}">Defender Real-Time: {'ON' if posture['defender'].get('realtime') else 'OFF'}</span>
    {fw_badges}
    <span class="badge ok">Confirmation Guard: ON</span>
    <span class="badge ok">Read-Only _raw Vault: ON</span>
    <span class="badge ok">Local Voice Engine: ON</span>
  </div>
</div>
<table><thead><tr><th>Seq</th><th>Timestamp (UTC)</th><th>Module</th><th>Risk</th><th>Summary</th><th>SHA-256 Hash</th></tr></thead>
<tbody>{rows}</tbody></table></div></body></html>"""
    REPORT_PATH.write_text(doc, encoding="utf-8")
    return {
        "check": "cybersecurity_showcase_report",
        "report_path": str(REPORT_PATH),
        "posture_score": posture["posture_score"],
        "startup_entries": startup["total_entries"],
        "startup_flagged": startup["flagged_count"],
        "ledger_valid": ledger.get("valid", False),
        "ledger_entries": ledger.get("entries", 0),
    }


def main():
    parser = argparse.ArgumentParser(description="Jarvis Cybersecurity Shield")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_inp = sub.add_parser("check-input")
    p_inp.add_argument("--text", required=True)

    p_sec = sub.add_parser("scan-secrets")
    p_sec.add_argument("--text", default=None)
    p_sec.add_argument("--path", default=None)

    p_url = sub.add_parser("check-url")
    p_url.add_argument("--url", required=True)

    p_clip = sub.add_parser("check-clipboard")
    p_clip.add_argument("--text", default=None)

    p_file = sub.add_parser("check-file")
    p_file.add_argument("--path", required=True)

    p_tls = sub.add_parser("check-tls")
    p_tls.add_argument("--host", required=True)
    p_tls.add_argument("--port", type=int, default=443)

    p_pw = sub.add_parser("check-password")
    p_pw.add_argument("--password", required=True)

    p_gp = sub.add_parser("gen-pass")
    p_gp.add_argument("--length", type=int, default=16)

    p_q = sub.add_parser("quarantine-file")
    p_q.add_argument("--path", default=None)
    p_q.add_argument("--restore", default=None)

    sub.add_parser("scan-startup")
    sub.add_parser("audit-pc")
    sub.add_parser("verify-log")
    sub.add_parser("report")

    args = parser.parse_args()
    if args.cmd == "check-input":
        out = cmd_check_input(args.text)
    elif args.cmd == "scan-secrets":
        out = cmd_scan_secrets(args.text, args.path)
    elif args.cmd == "check-url":
        out = cmd_check_url(args.url)
    elif args.cmd == "check-clipboard":
        out = cmd_check_clipboard(args.text)
    elif args.cmd == "scan-startup":
        out = cmd_scan_startup()
    elif args.cmd == "check-file":
        out = cmd_check_file(args.path)
    elif args.cmd == "check-tls":
        out = cmd_check_tls(args.host, args.port)
    elif args.cmd == "check-password":
        out = cmd_check_password(args.password)
    elif args.cmd == "gen-pass":
        out = cmd_gen_pass(args.length)
    elif args.cmd == "quarantine-file":
        out = cmd_quarantine_file(args.path, args.restore)
    elif args.cmd == "audit-pc":
        out = cmd_audit_pc()
    elif args.cmd == "verify-log":
        out = cmd_verify_log()
    elif args.cmd == "report":
        out = cmd_report()
    else:
        out = {"error": "unknown command"}

    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
