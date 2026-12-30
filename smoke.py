"""Launch an isolated packaged instance, check tray mode, then end the test process."""
import os
import subprocess
import tempfile
import time
import struct
from integrations import probe, EXT_ORIGIN, BROWSER
from pathlib import Path

import httpx
import win32con
import win32gui
import win32process
from manager import Access, win32crypt, json
URL = "http://127.0.0.1:18765/mcp"

exe = Path(os.environ.get("MCP_SMOKE_EXE", "release/MCP-Manager/MCP-Manager.exe")).resolve()
with tempfile.TemporaryDirectory() as root:
    home = Path(root) / "MCP Manager" / "Test"
    home.mkdir(parents=True)
    a = Access()
    p = a.profiles["Custom"]
    p["enabled"] = True
    a.profiles[BROWSER]["enabled"] = True
    (home/"browser.dat").write_bytes(win32crypt.CryptProtectData(a.profiles[BROWSER]["token"].encode(),"",None,None,None,0))
    data = json.dumps({"profiles": a.profiles, "minutes": 1, "folder": root}).encode()
    (home / "settings.dat").write_bytes(win32crypt.CryptProtectData(data, "", None, None, None, 0))
    proc = subprocess.Popen([exe, "--test-instance"], env=dict(os.environ, LOCALAPPDATA=root))
    try:
        with httpx.Client(trust_env=False, headers={"Authorization": "Bearer "+p["token"],
                         "Accept":"application/json, text/event-stream"}) as client:
            end = time.monotonic()+20
            while True:
                try:
                    response = client.post(URL, json=dict(jsonrpc="2.0", id=1, method="tools/list", params={}))
                    break
                except httpx.ConnectError:
                    if time.monotonic() > end or proc.poll() is not None:
                        raise
                    time.sleep(.2)
            assert len(response.json()["result"]["tools"]) == 21, response.text
            print("Packaged server: 21 tools")
            windows = []
            def collect(hwnd, _):
                if win32process.GetWindowThreadProcessId(hwnd)[1] == proc.pid and win32gui.GetWindowText(hwnd) == "MCP Manager" and win32gui.IsWindowVisible(hwnd):
                    windows.append(hwnd)
            win32gui.EnumWindows(collect, None)
            win32gui.SendMessage(windows[0], win32con.WM_CLOSE, 0, 0)
            time.sleep(.4)
            assert proc.poll() is None and not win32gui.IsWindowVisible(windows[0])
            bridge = exe.parent / "_internal" / "MCP-Bridge.exe"
            msg = dict(jsonrpc="2.0", id=1, method="tools/call", params={"name":"pc_status","arguments":{}})
            r = subprocess.run([bridge, "--test-instance"], input=json.dumps(msg)+"\n", text=True, capture_output=True,
                               env=dict(os.environ,PC_MANAGER_TOKEN=p["token"]),timeout=15,check=True)
            assert "Custom" in r.stdout and "false" in r.stdout, r.stdout
            print("Tray and bundled STDIO bridge OK")
            assert probe(bridge,p["token"],True)==21
            assert (bridge.parent/"extension"/"manifest.json").is_file()
            for action in ({"list":True},{"tool":"pc_status"}):
                payload=json.dumps(action).encode()
                raw=subprocess.run([bridge,EXT_ORIGIN,"--test-instance"],env=dict(os.environ,LOCALAPPDATA=root),
                    input=struct.pack("<I",len(payload))+payload,capture_output=True,timeout=15,check=True).stdout
                assert struct.unpack("<I",raw[:4])[0]==len(raw)-4
                result=json.loads(json.loads(raw[4:])["chunk"])["result"]
                if "list" in action:
                    assert len(result["tools"])==21
                else:
                    assert not result["isError"], result
                    state=result.get("structuredContent") or json.loads(result["content"][0]["text"])
                    assert state["profile"]==BROWSER
                    assert state["master"] is False
            print("Bridge probe and native messaging OK")
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)
