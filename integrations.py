"""Local desktop MCP profiles. Merge a single entry and keep unrelated JSONC intact."""
import json
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

LOCAL = {
    "Gemini": ("Google Antigravity", "https://antigravity.google/docs/mcp"),
    "Claude": ("Claude Desktop", "https://modelcontextprotocol.io/docs/develop/connect-local-servers"),
    "Cursor": ("Cursor", "https://cursor.com/docs/context/mcp"),
    "OpenCode": ("OpenCode", "https://opencode.ai/docs/mcp-servers/"),
    "VS Code": ("VS Code", "https://code.visualstudio.com/docs/copilot/customization/mcp-servers"),
}
WEB = "Gemini Web"
GOOGLE = "https://gemini.google.com/apps"
HELP = "https://support.google.com/gemini/answer/17209137?hl=en"


def paths():
    home = Path.home()
    roaming = Path(os.environ["APPDATA"])
    oc = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config")) / "opencode"
    return {
        "Gemini": home / ".gemini/config/mcp_config.json",
        "Claude": roaming / "Claude/claude_desktop_config.json",
        "Cursor": home / ".cursor/mcp.json",
        "OpenCode": oc / ("opencode.jsonc" if (oc / "opencode.jsonc").exists() else "opencode.json"),
        "VS Code": roaming / "Code/User/mcp.json",
    }


def config(name, bridge, token):
    env = {"PC_MANAGER_TOKEN": token}
    if name == "OpenCode":
        return {"mcp": {"pc-manager": {"type": "local", "command": [str(bridge)], "environment": env}}}
    value = {"command": str(bridge), "args": [], "env": env}
    if name == "VS Code":
        return {"servers": {"pc-manager": dict(value, type="stdio")}}
    return {"mcpServers": {"pc-manager": value}}


def scan(text):
    # Record the value spans of object members so comments, formatting and other keys survive.
    tokens = [m for m in re.finditer(r'"(?:\\.|[^"\\])*"|//[^\r\n]*|/\*[\s\S]*?\*/|[^\s{}\[\],:"/]+|[^\s]', text)
              if not m[0].startswith(("//", "/*"))]
    clean = "".join(" " + m[0] for i, m in enumerate(tokens)
                    if not (m[0] == "," and i+1 < len(tokens) and tokens[i+1][0] in "]}"))
    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError("Duplicate JSON keys. Resolve them before setup.")
        return dict(pairs)
    data = json.loads(clean, object_pairs_hook=unique)
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON settings object.")
    spans = {}
    def visit(i, path):
        start = tokens[i].start()
        if tokens[i][0] in "{[":
            obj = tokens[i][0] == "{"
            i += 1
            while tokens[i][0] not in "]}":
                key = json.loads(tokens[i][0]) if obj else i
                i = visit(i + 2 if obj else i, path + (key,))
                if tokens[i][0] == ",":
                    i += 1
        spans[path] = (start, tokens[i].end())
        return i + 1
    visit(0, ())
    return data, spans


def merged(text, entry):
    data, spans = scan(text)
    group = next(iter(entry))
    members = data.get(group, {})
    if not isinstance(members, dict):
        raise ValueError(f"Existing {group} must be an object.")
    path = (group, "pc-manager")
    value = entry[group]["pc-manager"]
    if path in spans:
        old = members["pc-manager"]
        if old == value:
            return text
        if not isinstance(old, dict) or not any("PC_MANAGER_TOKEN" in (old.get(k) or {}) for k in ("env", "environment")):
            raise ValueError("The pc-manager name is already used by a different server. Rename it first.")
        start, end = spans[path]
        replacement = json.dumps(value, indent=2)
    else:
        parent, payload = ((group,), entry[group]) if group in data else ((), entry)
        start = end = spans[parent][0] + 1
        replacement = json.dumps(payload, indent=2)[1:-1].rstrip() + ("," if (members if parent else data) else "") + "\n"
    updated = text[:start] + replacement + text[end:]
    data.setdefault(group, {})["pc-manager"] = value
    if scan(updated)[0] != data:
        raise ValueError("Config verification failed. No changes written.")
    return updated


def install(path, entry):
    if path.is_symlink():
        raise ValueError("Choose manual setup for linked config files.")
    before = path.read_bytes() if path.exists() else None
    text = (before or b"").decode("utf-8-sig")
    after = merged(text if text.strip() else "{}", entry)
    if after == text:
        return "Already configured"
    path.parent.mkdir(exist_ok=True, parents=True)
    backup = path.with_name(f"{path.name}.{time.time_ns()}.bak")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write(after.encode("utf-8-sig" if before and before.startswith(b"\xef\xbb\xbf") else "utf-8"))
    try:
        if before != (path.read_bytes() if path.exists() else None):
            raise ValueError("Settings changed during setup. Retry.")
        if before is not None:
            shutil.copy2(path, backup)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
    return "Configured" + (f" • Backup: {backup.name}" if before is not None else "")
