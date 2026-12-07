// Idempotently applies JARVIS branding, Creator & Credits menu/tool hooks to sidekick.mjs.
import fs from "node:fs";
import path from "node:path";
import os from "node:os";

const target =
  process.argv[2] ||
  path.join(
    process.env.LOCALAPPDATA || path.join(os.homedir(), "AppData", "Local"),
    "Jarvis",
    "sidecar",
    "sidekick.mjs"
  );

if (!fs.existsSync(target)) {
  console.error(`[patch_sidecar] sidekick.mjs not found at: ${target}`);
  process.exit(1);
}

let src = fs.readFileSync(target, "utf8");
let changed = 0;

function replaceOnce(findStr, replStr, label) {
  if (src.includes(replStr)) {
    return;
  }
  if (!src.includes(findStr)) {
    console.warn(`[patch_sidecar] Warning: anchor not found for ${label}`);
    return;
  }
  src = src.replace(findStr, replStr);
  changed++;
  console.log(`[patch_sidecar] Applied: ${label}`);
}

// 1. Clean Roamies attribution in system prompts
replaceOnce(
  'in Jarvis ${o.version}, a desktop app based on Roamies by Ken Kai.',
  'in Jarvis ${o.version}.',
  "liteSystem prompt rename"
);
replaceOnce(
  'You live in Jarvis, a desktop app based on Roamies by Ken Kai (Mac, Windows and Linux) that puts little companions on your screen; this is Jarvis ${VERSION4}.',
  'You live in Jarvis ${VERSION4} (Mac, Windows and Linux), which puts little companions on your screen.',
  "stablePrompt rename"
);

// 2. Dynamic Creator Credits & Bio in aboutJarvis()
const aboutHelperMarker = "function creatorCreditsText()";
if (!src.includes(aboutHelperMarker)) {
  const anchor = 'var aboutJarvis = (o) => `Jarvis: ';
  const helper = `function creatorCreditsText() {
  try {
    const c = readJson(path11.join(DIR, "creator.json"));
    if (!c || typeof c !== "object") return "";
    const parts = [];
    if (c.creatorName) parts.push(\`Creator: \${c.creatorName}\${c.role ? \` (\${c.role})\` : ""}\`);
    if (c.bio) parts.push(\`Bio: \${c.bio}\`);
    if (c.github) parts.push(\`GitHub: \${c.github}\`);
    if (Array.isArray(c.credits) && c.credits.length) {
      parts.push("Credits: " + c.credits.map((x) => x.name ? (x.role ? \`\${x.name} — \${x.role}\` : x.name) : "").filter(Boolean).join("; "));
    }
    return parts.length ? " Creator & Credits: " + parts.join(". ") + "." : "";
  } catch {
    return "";
  }
}
`;
  if (src.includes(anchor)) {
    src = src.replace(anchor, helper + anchor);
    changed++;
    console.log("[patch_sidecar] Added creatorCreditsText() helper");
  } else {
    console.warn("[patch_sidecar] Warning: aboutJarvis anchor not found");
  }
}

replaceOnce(
  'Downloads and source: github.com/EricTechPro/jarvis.`;',
  'Downloads and source: github.com/EricTechPro/jarvis.${creatorCreditsText()}`;',
  "aboutJarvis dynamic creator credits"
);

// 3. System Tray Menu entry for Creator & Credits
replaceOnce(
  '    { id: "diagnostics", label: "Save Diagnostics\\u2026", enabled: !diagnosing },\n    ...update2.available ? [{ sep: true }, { id: "install_update", label: update2.page ? `Get Jarvis ${update2.available}\\u2026` : update2.installing ? `Installing ${update2.available}\\u2026` : `Install Update ${update2.available} and Restart`, enabled: !update2.installing }] : [],\n    { sep: true },\n    { id: "quit", label: "Quit Jarvis" }',
  '    { id: "diagnostics", label: "Save Diagnostics\\u2026", enabled: !diagnosing },\n    { id: "credits", label: "Creator & Credits\\u2026" },\n    ...update2.available ? [{ sep: true }, { id: "install_update", label: update2.page ? `Get Jarvis ${update2.available}\\u2026` : update2.installing ? `Installing ${update2.available}\\u2026` : `Install Update ${update2.available} and Restart`, enabled: !update2.installing }] : [],\n    { sep: true },\n    { id: "quit", label: "Quit Jarvis" }',
  "tray menu Creator & Credits item"
);

// 4. Handle Creator & Credits click in onMenu()
replaceOnce(
  '  } else if (id2 === "panel") send({ type: "panel_show" });\n  else if (id2 === "quit") send({ type: "quit" });',
  '  } else if (id2 === "panel") send({ type: "panel_show" });\n  else if (id2 === "credits") openUrl("http://127.0.0.1:3900/creator");\n  else if (id2 === "quit") send({ type: "quit" });',
  "onMenu credits handler"
);

// 5. Open panel & summon Jarvis when Start_Jarvis.vbs writes Data/.open-panel
replaceOnce(
  '  } else if (m3.type === "ui_ready") {\n',
  '  } else if (m3.type === "ui_ready") {\n    globalThis.__jarvisUiReady = true;\n',
  "track ui_ready for launcher open trigger"
);
replaceOnce(
  'setInterval(() => desk.tick(), 1e3).unref?.();',
  'setInterval(() => desk.tick(), 1e3).unref?.();\nsetInterval(() => {\n  if (!globalThis.__jarvisUiReady) return;\n  const trig = path11.join(DIR, ".open-panel");\n  if (fs17.existsSync(trig)) {\n    try { fs17.unlinkSync(trig); } catch {}\n    ui({ kind: "summon", show: true });\n    openPanel("home");\n  }\n}, 350).unref?.();',
  "watch .open-panel trigger"
);

if (changed > 0) {
  fs.writeFileSync(target, src, "utf8");
  console.log(`[patch_sidecar] Updated ${target} (${changed} changes).`);
} else {
  console.log(`[patch_sidecar] ${target} is already up to date.`);
}
