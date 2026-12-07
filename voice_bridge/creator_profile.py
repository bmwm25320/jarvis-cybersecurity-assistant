"""Shared Creator Credits & Bio profile manager and HTML renderer for JARVIS."""

from __future__ import annotations

import html
import json
import os
from pathlib import Path
from typing import Any

DEFAULT_PROFILE: dict[str, Any] = {
    "creatorName": "Sumit",
    "role": "Creator & Lead Developer",
    "projectName": "JARVIS Personal AI & Cybersecurity Assistant",
    "tagline": "Local-first voice companion & 11-module personal defense suite",
    "bio": (
        "Built and customized by Sumit for STEAM Fest & Tech Carnival — combining "
        "neural voice synthesis, Second Brain workflows, and real-time Windows "
        "cybersecurity protection."
    ),
    "github": "https://github.com/bmwm25320/jarvis-cybersecurity-assistant",
    "website": "",
    "credits": [
        {
            "name": "Sumit",
            "role": "Creator, Voice Bridge, Cybersecurity Shield & Standalone Console",
            "link": "https://github.com/bmwm25320",
        },
        {
            "name": "EricTechPro/jarvis",
            "role": "Upstream Jarvis Desktop Runtime",
            "link": "https://github.com/EricTechPro/jarvis",
        },
        {
            "name": "Microsoft Edge Neural + NVIDIA Parakeet TDT",
            "role": "Speech Synthesis & Local ONNX Speech Recognition",
            "link": "",
        },
    ],
}


def get_jarvis_home() -> Path:
    """Resolve JARVIS_HOME portably across installed and repo environments."""
    env_home = os.environ.get("JARVIS_HOME")
    if env_home:
        return Path(env_home).expanduser().resolve()
    candidate = Path(__file__).resolve().parent.parent
    if (candidate / "Data").exists() or (candidate / "cyber_shield").exists():
        return candidate
    return Path.home() / "Jarvis"


def _creator_path() -> Path:
    return get_jarvis_home() / "Data" / "creator.json"


def _template_path() -> Path:
    return get_jarvis_home() / "config" / "creator.template.json"


def _normalize_credits(raw_credits: Any) -> list[dict[str, str]]:
    if not isinstance(raw_credits, list):
        return [dict(c) for c in DEFAULT_PROFILE["credits"]]
    cleaned: list[dict[str, str]] = []
    for item in raw_credits:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()[:120]
        role = str(item.get("role") or "").strip()[:240]
        link = str(item.get("link") or "").strip()[:300]
        if name:
            cleaned.append({"name": name, "role": role, "link": link})
    return cleaned or [dict(c) for c in DEFAULT_PROFILE["credits"]]


def _normalize_profile(data: dict[str, Any] | None) -> dict[str, Any]:
    src = data if isinstance(data, dict) else {}
    return {
        "creatorName": str(src.get("creatorName") or DEFAULT_PROFILE["creatorName"]).strip()[:120],
        "role": str(src.get("role") or DEFAULT_PROFILE["role"]).strip()[:160],
        "projectName": str(src.get("projectName") or DEFAULT_PROFILE["projectName"]).strip()[:160],
        "tagline": str(src.get("tagline") or DEFAULT_PROFILE["tagline"]).strip()[:240],
        "bio": str(src.get("bio") or DEFAULT_PROFILE["bio"]).strip()[:2000],
        "github": str(src.get("github") or "").strip()[:300],
        "website": str(src.get("website") or "").strip()[:300],
        "credits": _normalize_credits(src.get("credits")),
    }


def load_creator() -> dict[str, Any]:
    """Load creator profile from Data/creator.json, falling back to template/defaults."""
    for path in (_creator_path(), _template_path()):
        if path.is_file():
            try:
                return _normalize_profile(json.loads(path.read_text(encoding="utf-8")))
            except Exception:
                pass
    return _normalize_profile(DEFAULT_PROFILE)


def save_creator(payload: dict[str, Any]) -> dict[str, Any]:
    """Persist validated creator profile to Data/creator.json."""
    profile = _normalize_profile(payload)
    dest = _creator_path()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(profile, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return profile


def _safe_href(url: str) -> str:
    u = url.strip()
    if u.startswith(("https://", "http://")):
        return html.escape(u, quote=True)
    return ""


def render_creator_html(profile: dict[str, Any] | None = None, back_href: str = "") -> str:
    """Render the dark-mode JARVIS Creator Credits & Bio page with live inline editor."""
    p = _normalize_profile(profile or load_creator())
    initial_json = json.dumps(p, ensure_ascii=False).replace("</", "<\\/")

    credits_cards = []
    for c in p["credits"]:
        href = _safe_href(c["link"])
        link_html = (
            f'<a class="link" href="{href}" target="_blank" rel="noopener noreferrer">{html.escape(c["link"])}</a>'
            if href
            else ""
        )
        credits_cards.append(
            f"""<div class="credit-item">
  <div class="credit-name">{html.escape(c["name"])}</div>
  <div class="credit-role">{html.escape(c["role"])}</div>
  {link_html}
</div>"""
        )

    gh_href = _safe_href(p["github"])
    web_href = _safe_href(p["website"])
    links_html = "".join(
        [
            f'<a class="pill" href="{gh_href}" target="_blank" rel="noopener noreferrer">GitHub Repository</a>'
            if gh_href
            else "",
            f'<a class="pill" href="{web_href}" target="_blank" rel="noopener noreferrer">Website</a>'
            if web_href
            else "",
            f'<a class="pill" href="{html.escape(back_href, quote=True)}">&larr; Back to Console</a>'
            if back_href
            else "",
        ]
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Creator &amp; Credits — {html.escape(p["projectName"])}</title>
<style>
  :root {{ --bg:#060b16; --panel:#0f172a; --card:#0b1222; --border:#1e293b; --cyan:#38bdf8; --emerald:#22c55e; --text:#e2e8f0; --muted:#94a3b8; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:Segoe UI,system-ui,sans-serif; background:radial-gradient(circle at 50% 0%, #0f1f3d, var(--bg) 65%); color:var(--text); min-height:100vh; }}
  .wrap {{ max-width:920px; margin:0 auto; padding:28px 20px 48px; }}
  .hero {{ display:flex; align-items:center; justify-content:space-between; gap:18px; flex-wrap:wrap; background:var(--panel); border:1px solid var(--border); border-radius:16px; padding:24px; margin-bottom:18px; }}
  .badge {{ display:inline-block; font-size:11px; text-transform:uppercase; letter-spacing:1.2px; color:var(--cyan); background:rgba(56,189,248,0.1); border:1px solid rgba(56,189,248,0.3); border-radius:999px; padding:4px 10px; margin-bottom:10px; }}
  h1 {{ margin:0 0 6px; font-size:26px; color:#f8fafc; }}
  .sub {{ color:var(--cyan); font-weight:600; font-size:14px; margin-bottom:6px; }}
  .tagline {{ color:var(--muted); font-size:14px; }}
  .pills {{ display:flex; flex-wrap:wrap; gap:8px; margin-top:14px; }}
  .pill {{ color:var(--text); text-decoration:none; background:#1e293b; border:1px solid #334155; border-radius:999px; padding:7px 14px; font-size:12.5px; font-weight:600; }}
  .pill:hover {{ border-color:var(--cyan); color:var(--cyan); }}
  .card {{ background:var(--panel); border:1px solid var(--border); border-radius:16px; padding:22px; margin-bottom:18px; }}
  h2 {{ margin:0 0 12px; font-size:14px; text-transform:uppercase; letter-spacing:0.8px; color:var(--cyan); }}
  .bio {{ line-height:1.65; font-size:15px; color:#cbd5e1; white-space:pre-wrap; }}
  .credits-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(240px,1fr)); gap:12px; }}
  .credit-item {{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:14px; }}
  .credit-name {{ font-weight:700; font-size:15px; color:#f8fafc; margin-bottom:4px; }}
  .credit-role {{ font-size:13px; color:var(--muted); line-height:1.4; }}
  .link {{ display:inline-block; margin-top:8px; font-size:12px; color:var(--cyan); text-decoration:none; word-break:break-all; }}
  .link:hover {{ text-decoration:underline; }}
  button {{ background:#1d4ed8; color:#fff; border:0; border-radius:9px; padding:9px 16px; font-size:13px; font-weight:600; cursor:pointer; }}
  button:hover {{ background:#2563eb; }}
  button.sec {{ background:#1e293b; border:1px solid #334155; }}
  button.sec:hover {{ background:#334155; }}
  .editor {{ display:none; }}
  .editor.open {{ display:block; }}
  label {{ display:block; font-size:12px; color:var(--cyan); font-weight:600; margin:10px 0 5px; text-transform:uppercase; }}
  input, textarea {{ width:100%; padding:10px 12px; border-radius:9px; border:1px solid #334155; background:#020617; color:var(--text); font-family:inherit; font-size:13.5px; }}
  textarea {{ min-height:92px; resize:vertical; }}
  .row {{ display:grid; grid-template-columns:1fr 1fr; gap:12px; }}
  .status {{ font-size:13px; color:var(--emerald); margin-left:10px; }}
  @media (max-width:640px) {{ .row {{ grid-template-columns:1fr; }} }}
</style>
</head>
<body>
<div class="wrap">
  <section class="hero">
    <div>
      <div class="badge">Creator Credits &amp; Bio</div>
      <h1 id="v-creator">{html.escape(p["creatorName"])}</h1>
      <div class="sub" id="v-role">{html.escape(p["role"])} &bull; {html.escape(p["projectName"])}</div>
      <div class="tagline" id="v-tagline">{html.escape(p["tagline"])}</div>
      <div class="pills">{links_html}</div>
    </div>
    <button class="sec" onclick="toggleEditor()">Edit Creator Info</button>
  </section>

  <section class="card">
    <h2>About the Creator</h2>
    <div class="bio" id="v-bio">{html.escape(p["bio"])}</div>
  </section>

  <section class="card">
    <h2>Credits &amp; Acknowledgments</h2>
    <div class="credits-grid">{"".join(credits_cards)}</div>
  </section>

  <section class="card editor" id="editor">
    <h2>Edit Creator Profile (Saved to Data/creator.json)</h2>
    <div class="row">
      <div><label>Creator Name</label><input id="f-creatorName" /></div>
      <div><label>Role / Title</label><input id="f-role" /></div>
    </div>
    <div class="row">
      <div><label>Project Name</label><input id="f-projectName" /></div>
      <div><label>Tagline</label><input id="f-tagline" /></div>
    </div>
    <div class="row">
      <div><label>GitHub URL</label><input id="f-github" /></div>
      <div><label>Website URL</label><input id="f-website" /></div>
    </div>
    <label>Bio</label>
    <textarea id="f-bio"></textarea>
    <label>Credits (one per line: Name | Role | Link)</label>
    <textarea id="f-credits"></textarea>
    <div style="margin-top:14px; display:flex; align-items:center;">
      <button onclick="saveProfile()">Save Creator Info</button>
      <button class="sec" style="margin-left:8px" onclick="toggleEditor()">Cancel</button>
      <span class="status" id="saveStatus"></span>
    </div>
  </section>
</div>

<script>
const profile = {initial_json};
function populate() {{
  document.getElementById('f-creatorName').value = profile.creatorName || '';
  document.getElementById('f-role').value = profile.role || '';
  document.getElementById('f-projectName').value = profile.projectName || '';
  document.getElementById('f-tagline').value = profile.tagline || '';
  document.getElementById('f-github').value = profile.github || '';
  document.getElementById('f-website').value = profile.website || '';
  document.getElementById('f-bio').value = profile.bio || '';
  document.getElementById('f-credits').value = (profile.credits || [])
    .map(c => [c.name || '', c.role || '', c.link || ''].join(' | '))
    .join('\\n');
}}
populate();
function toggleEditor() {{
  document.getElementById('editor').classList.toggle('open');
}}
async function saveProfile() {{
  const lines = document.getElementById('f-credits').value.split(/\\r?\\n/).map(s => s.trim()).filter(Boolean);
  const credits = lines.map(line => {{
    const parts = line.split('|').map(s => s.trim());
    return {{ name: parts[0] || '', role: parts[1] || '', link: parts[2] || '' }};
  }}).filter(c => c.name);
  const payload = {{
    creatorName: document.getElementById('f-creatorName').value,
    role: document.getElementById('f-role').value,
    projectName: document.getElementById('f-projectName').value,
    tagline: document.getElementById('f-tagline').value,
    github: document.getElementById('f-github').value,
    website: document.getElementById('f-website').value,
    bio: document.getElementById('f-bio').value,
    credits
  }};
  const res = await fetch('/api/creator', {{
    method: 'POST',
    headers: {{ 'Content-Type': 'application/json' }},
    body: JSON.stringify(payload)
  }});
  if (res.ok) {{
    document.getElementById('saveStatus').textContent = 'Saved! Reloading...';
    setTimeout(() => location.reload(), 400);
  }} else {{
    document.getElementById('saveStatus').textContent = 'Error saving profile.';
  }}
}}
</script>
</body>
</html>
"""
