"""Windows app discovery, per-profile rules, and targeted UI Automation."""
import ctypes
import json
import os
import subprocess
import time
import winreg
from pathlib import Path

import psutil
import pythoncom
import win32api
import win32con
import win32gui
import win32process
from win32com.shell import shell

RIGHTS = ("Open", "Close", "Focus", "Move", "Capture", "Read UI", "Mouse", "Keyboard")


def defaults():
    folder = Path(win32api.GetSystemDirectory())
    return {"notepad": str(folder/"notepad.exe"), "calculator": str(folder/"calc.exe"),
            "paint": str(folder/"mspaint.exe"), "explorer": str(Path(win32api.GetWindowsDirectory())/"explorer.exe")}


def canonical(path):
    return os.path.normcase(os.path.normpath(path))


def app_id(proc):
    handle = win32api.OpenProcess(0x1000, False, proc.pid)
    try:
        length = ctypes.c_uint(512)
        buffer = ctypes.create_unicode_buffer(length.value)
        code = ctypes.windll.kernel32.GetApplicationUserModelId(ctypes.c_void_p(int(handle)), ctypes.byref(length), buffer)
        return "store:" + buffer.value if not code and "!" in buffer.value else ""
    finally:
        handle.Close()


def identity(hwnd):
    if not hwnd or not win32gui.IsWindow(hwnd):
        raise PermissionError("Invalid window")
    pid = win32process.GetWindowThreadProcessId(hwnd)[1]
    if pid == os.getpid():
        raise PermissionError("Manager windows are protected")
    try:
        proc = psutil.Process(pid)
        return proc.exe(), app_id(proc)
    except (OSError, win32api.error, psutil.Error) as exc:
        raise PermissionError("Cannot verify application") from exc


def windows():
    found = []
    def record(hwnd, _):
        try:
            if win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowTextLength(hwnd):
                path, store = identity(hwnd)
                found.append((hwnd, path, store))
        except (OSError, PermissionError, win32gui.error):
            pass
        return True
    win32gui.EnumWindows(record, None)
    return found


def registry_apps():
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for mode in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            for branch in ("App Paths", "Uninstall"):
                try:
                    with winreg.OpenKey(root, r"SOFTWARE\Microsoft\Windows\CurrentVersion"+"\\"+branch,
                                        0, winreg.KEY_READ | mode) as key:
                        for i in range(winreg.QueryInfoKey(key)[0]):
                            try:
                                with winreg.OpenKey(key, winreg.EnumKey(key,i)) as sub:
                                    raw = winreg.QueryValueEx(sub, "DisplayIcon" if branch=="Uninstall" else "")[0]
                                    path = os.path.expandvars(raw.split(",")[0].strip('"'))
                                    yield path
                            except (OSError, AttributeError):
                                continue
                except OSError:
                    continue


def discover():
    """Local-only inventory. No application is started while scanning."""
    found = {}
    def add(path, source, name=None):
        if not path or path.startswith("\\\\"):
            return
        p = Path(path)
        if not path.startswith("store:"):
            if p.suffix.lower() != ".exe" or not p.is_absolute() or not p.is_file():
                return
            if p.stem.lower().startswith(("unins", "uninst", "mcp-manager", "mcp-bridge")):
                return
        found[canonical(path)] = (name or p.stem, path, source)
    for path in registry_apps():
        add(path, "Installed")
    pythoncom.CoInitialize()
    try:
        for base in ("PROGRAMDATA","APPDATA"):
            for shortcut in (Path(os.environ[base])/"Microsoft/Windows/Start Menu/Programs").rglob("*.lnk"):
                try:
                    obj = pythoncom.CoCreateInstance(shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER, shell.IID_IShellLink)
                    obj.QueryInterface(pythoncom.IID_IPersistFile).Load(str(shortcut))
                    target = obj.GetPath(4)[0]
                    if not obj.GetArguments():
                        add(target, "Start menu", shortcut.stem)
                except (OSError, pythoncom.com_error):
                    continue
    finally:
        pythoncom.CoUninitialize()
    try:
        script = "[Console]::OutputEncoding=[Text.UTF8Encoding]::new();Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress"
        powershell = Path(win32api.GetSystemDirectory())/"WindowsPowerShell/v1.0/powershell.exe"
        result = subprocess.run([str(powershell), "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
        for item in json.loads(result.stdout.decode("utf-8-sig")):
            if isinstance(item,dict) and "!" in item["AppID"]:
                add("store:"+item["AppID"], "Store", item["Name"])
    except (ValueError, OSError, subprocess.TimeoutExpired):
        pass
    for _, path, _ in windows():
        add(path, "Running")
    return sorted(found.values(), key=lambda row: row[0].casefold())


def allowed(profile, path, right, store=""):
    rules = profile.get("app_rules", {})
    for candidate in (store, path):
        key = canonical(candidate) if candidate else ""
        if key in rules:
            return right in rules[key]
    return right not in ("Read UI", "Focus", "Move", "Capture") and not profile.get("selected_apps", False)


def check(profile, hwnd, right):
    path, store = identity(hwnd)
    if not allowed(profile, path, right, store):
        raise PermissionError(f"Application permission required: {right}")
    return path


def start(path):
    if path.startswith("store:"):
        os.startfile("shell:AppsFolder\\"+path[6:])
        return "Launch requested"
    p = Path(path)
    if not p.is_absolute() or p.suffix.lower() != ".exe" or not p.is_file():
        raise ValueError("Application missing. Choose a local executable.")
    return str(subprocess.Popen([str(p)], cwd=p.parent).pid)


def selected_screens(access, name, items):
    if name in access.primary_only:
        return items[:1]
    devices = access.profiles.get(name, {}).get("devices")
    if devices is None:
        return items
    return [d for d in items if d["device"] in devices]


def contains(d, x, y):
    return d["left"] <= x < d["left"]+d["width"] and d["top"] <= y < d["top"]+d["height"]


def check_area(hwnd, screens, all_items):
    if win32gui.IsIconic(hwnd):
        raise ValueError("Restore the window first")
    l,t,r,b = win32gui.GetWindowRect(hwnd)
    overlaps = [d for d in all_items if d["left"] < r and d["top"] < b and
                d["left"]+d["width"] > l and d["top"]+d["height"] > t]
    if not overlaps or any(d not in screens for d in overlaps):
        raise PermissionError("Window intersects an excluded display")


def move(hwnd, screen):
    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    l,t,r,b = win32gui.GetWindowRect(hwnd)
    win32gui.MoveWindow(hwnd, screen["left"], screen["top"], min(r-l,screen["width"]),min(b-t,screen["height"]),True)
    return "Moved"


def element_action(hwnd, valid, invoke=None):
    """Bounded UIA walk with an exact, unique button name for Invoke."""
    pythoncom.CoInitialize()
    try:
        from comtypes.client import CreateObject, GetModule
        from comtypes import COMError
        try:
            from comtypes.gen import UIAutomationClient as u
        except ImportError:
            u = GetModule("UIAutomationCore.dll")
        automation = CreateObject(u.CUIAutomation, interface=u.IUIAutomation)
        root = automation.ElementFromHandle(hwnd)
        pid = root.CurrentProcessId
        walker = automation.ControlViewWalker
        items, matches = [], []
        stack = [root]
        deadline = time.monotonic()+5
        seen = 0
        while stack and seen < 240 and time.monotonic() < deadline and valid():
            node = stack.pop()
            seen += 1
            try:
                if node.CurrentProcessId != pid or node.CurrentIsPassword:
                    continue
                title = node.CurrentName or ""
                if title and not node.CurrentIsOffscreen:
                    items.append(dict(name=title[:120], role=node.CurrentLocalizedControlType,
                                      enabled=bool(node.CurrentIsEnabled)))
                    if invoke and title.casefold() == invoke.casefold() and node.CurrentIsEnabled:
                        matches.append(node)
                child = walker.GetFirstChildElement(node)
                while child and len(stack)+seen < 240 and time.monotonic() < deadline and valid():
                    stack.append(child)
                    child = walker.GetNextSiblingElement(child)
            except COMError:
                continue
        if invoke is None:
            return items
        if len(matches)!=1 or not valid():
            raise ValueError("Need one visible enabled control with this exact name")
        node = matches[0]
        pattern = node.GetCurrentPattern(u.UIA_InvokePatternId)
        if not pattern or not valid():
            raise ValueError("Control has no Invoke pattern")
        pattern.QueryInterface(u.IUIAutomationInvokePattern).Invoke()
        return "Invoked"
    finally:
        pythoncom.CoUninitialize()
