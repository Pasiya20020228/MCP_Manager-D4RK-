"""Local desktop MCP profiles. Merge a single entry and keep unrelated JSONC intact."""
import json
import os
import re
import shutil
import tempfile
import time
import subprocess
import winreg
import win32crypt

from bridge import EXT_ORIGIN

BROWSER = "Browser extension"
HOST = "com.d4rk.mcp_manager"


def pair_browser(home, bridge, token=None):
    path = home / "browser-host.json"
    credential = home / "browser.dat"
    if token:
        if not bridge.is_file():
            raise ValueError("Missing MCP-Bridge.exe")
        path.write_text(json.dumps(dict(name=HOST, path=str(bridge), description="MCP Manager",
                                       type="stdio", allowed_origins=[EXT_ORIGIN])), encoding="utf8")
        credential.write_bytes(win32crypt.CryptProtectData(token.encode(), HOST, None, None, None, 0))
    else:
        credential.unlink(missing_ok=True)
        path.unlink(missing_ok=True)
    for product in (r"Google\Chrome", r"Microsoft\Edge"):
        key = rf"Software\{product}\NativeMessagingHosts\{HOST}"
        if token:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as k:
                winreg.SetValueEx(k, "", 0, winreg.REG_SZ, str(path))
        else:
            try:
                if winreg.QueryValue(winreg.HKEY_CURRENT_USER, key) == str(path):
                    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)
            except FileNotFoundError:
                pass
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
        return {"mcp": {"servers": {"pc-manager": {"type": "local", "command": [str(bridge)], "environment": env}}}}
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


def server_path(entry):
    group = next(iter(entry))
    return ("mcp", "servers", "pc-manager") if group == "mcp" else (group, "pc-manager")


def pick(data, path):
    for key in path:
        if not isinstance(data, dict):
            raise ValueError("Unexpected configuration format")
        data = data.get(key, {})
    return data


def managed(value):
    return isinstance(value, dict) and any(isinstance(value.get(k), dict) and "PC_MANAGER_TOKEN" in value[k]
                                           for k in ("env", "environment"))


def without(text, path):
    data, spans = scan(text)
    if path not in spans:
        return text
    if not managed(pick(data, path)):
        raise ValueError("An unrelated server uses this name; no changes made.")
    start, end = spans[path]
    # Remove the member and one comma. Skip JSONC comments when locating separators.
    tokens = [m for m in re.finditer(r'"(?:\\.|[^"\\])*"|//[^\r\n]*|/\*[\s\S]*?\*/|[^\s]', text)
              if not m[0].startswith(("//","/*"))]
    pos = next(i for i, t in enumerate(tokens) if t.start() == start)
    key = tokens[pos-2]
    following = next(t for t in tokens if t.start() >= end)
    before = tokens[pos-3]
    start = key.start()
    if following[0] == ",":
        end = following.end()
    elif before[0] == ",":
        start = before.start()
    result = text[:start] + text[end:]
    del pick(data, path[:-1])[path[-1]]
    if scan(result)[0] != data:
        raise ValueError("Could not safely remove entry.")
    return result


def merged(text, entry):
    path = server_path(entry)
    if path[0] == "mcp":
        text = without(text, ("mcp", "pc-manager"))
    data, spans = scan(text)
    parent = ()
    members = data
    for key in path[:-1]:
        if key not in members:
            break
        members = members[key]
        if not isinstance(members, dict):
            raise ValueError(f"Existing {key} must be an object.")
        parent += (key,)
    value = pick(entry, path)
    if path in spans:
        old = members["pc-manager"]
        if old == value:
            return text
        if not managed(old):
            raise ValueError("The pc-manager name is already used by a different server. Rename it first.")
        start, end = spans[path]
        replacement = json.dumps(value, indent=2)
    else:
        payload = pick(entry, parent)
        start = end = spans[parent][0] + 1
        replacement = json.dumps(payload, indent=2)[1:-1].rstrip() + ("," if (members if parent else data) else "") + "\n"
    updated = text[:start] + replacement + text[end:]
    members.update(pick(entry, parent))
    if scan(updated)[0] != data:
        raise ValueError("Config verification failed. No changes written.")
    return updated


def install(path, entry, action="install", backup_path=None):
    if path.is_symlink():
        raise ValueError("Choose manual setup for linked config files.")
    before = path.read_bytes() if path.exists() else None
    text = (before or b"").decode("utf-8-sig")
    if action == "remove":
        after = without(text or "{}", server_path(entry))
        if "mcp" in entry:
            after = without(after, ("mcp", "pc-manager"))
    elif action == "restore":
        if backup_path.parent != path.parent or not backup_path.name.startswith(path.name+".") or backup_path.suffix != ".bak" or backup_path.is_symlink():
            raise ValueError("Choose a backup created for this config.")
        after = backup_path.read_text(encoding="utf-8-sig")
        scan(after or "{}")
    else:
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
    return {"install":"Configured", "remove":"Disconnected", "restore":"Restored"}[action] + (f" • Backup: {backup.name}" if before is not None else "")


def probe(bridge, token, instance=False):
    """Run only our own bridge; never run commands taken from a client's config."""
    init = dict(protocolVersion="2025-06-18", capabilities={}, clientInfo=dict(name="Manager test", version="3"))
    calls = [dict(jsonrpc="2.0", id=1, method="initialize", params=init),
             dict(jsonrpc="2.0", method="notifications/initialized"),
             dict(jsonrpc="2.0", id=2, method="tools/list", params={})]
    result = subprocess.run([str(bridge), "--probe"] + (["--test-instance"] if instance else []),
        input="".join(json.dumps(c)+"\n" for c in calls), text=True, capture_output=True,
        env=dict(os.environ, PC_MANAGER_TOKEN=token), timeout=15, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    replies = [json.loads(line) for line in result.stdout.splitlines()]
    return len(replies[-1]["result"]["tools"])
