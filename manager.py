import ctypes
import json
import os
import secrets
import meeting
import sys
import threading
import time
import winreg
from pathlib import Path

import win32crypt
from PySide6.QtCore import Qt, Signal, QTimer, QProcess, QProcessEnvironment, QUrl
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QPen, QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QSystemTrayIcon, QMenu, QWidget, QLabel, QPushButton,
    QComboBox, QCheckBox, QTabWidget, QPlainTextEdit, QVBoxLayout, QHBoxLayout,
    QGridLayout, QMessageBox, QFrame, QSpinBox, QFileDialog, QLineEdit
)
import audio
import desktop
import subprocess
from PySide6.QtWidgets import QDialog, QListWidget, QListWidgetItem, QDialogButtonBox
import integrations as ai
from gemini_web import WebLink
from guide import STEPS
from server import Access, create_server, URL, CAPS, PROFILES, displays

HOME = Path(os.environ["LOCALAPPDATA"]) / "MCP Manager"
FROZEN = getattr(sys, "frozen", False)
BRIDGE = (Path(sys._MEIPASS) if FROZEN else Path(__file__).parent / "dist") / "MCP-Bridge.exe"
EXTENSION = Path(__file__).parent / "extension"
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
DOCS = "https://developers.openai.com/api/docs/guides/secure-mcp-tunnels/"

STYLE = """
QWidget {background:#101622;color:#e6edf8;font:10pt 'Segoe UI'}
QLabel {background:transparent}
QLabel#title {font:700 18pt 'Segoe UI'}
QLabel#muted {color:#a5b4cd}
QLabel#status {color:#56dfc6;font-weight:600}
QFrame#panel {background:#192335;border:1px solid #2c3b51;border-radius:12px}
QTabWidget::pane {border:none}
QTabBar::tab {padding:10px 10px;color:#9eacc4;border-bottom:2px solid #293648}
QTabBar::tab:selected {color:#66e6ce;border-color:#51d7bd}
QPushButton,QComboBox,QSpinBox,QLineEdit,QPlainTextEdit {background:#202e44;padding:7px 11px;border:1px solid #344763;border-radius:7px}
QPushButton:hover {background:#304563}
QPushButton#stop {background:#492536;color:#ffb7c0;border-color:#7e3649;font-weight:600}
QPushButton#go {background:#55d6be;color:#101622;font-weight:600}
QCheckBox {spacing:10px;padding:6px;background:transparent}
QCheckBox::indicator {width:16px;height:16px;border:1px solid #546681;background:#101622;border-radius:5px}
QCheckBox::indicator:checked {background:#56dfc6;border:2px solid #328775;width:14px;height:14px}
QWidget:disabled {color:#8392aa}
QMenu::item {padding:8px 24px}
QMenu::item:selected {background:#304563}
"""


def icon():
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#55d6be"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(2, 2, 60, 60, 16, 16)
    p.setPen(QPen(QColor("#101622"), 6, Qt.SolidLine, Qt.RoundCap))
    for x, y in [(17, 19), (32, 43), (47, 19)]:
        p.drawLine(x, y, x, 45 if y == 19 else 42)
        p.drawLine(x, y, 32, 43)
    p.end()
    return QIcon(pix)


def label(text, style="muted"):
    w = QLabel(text)
    w.setObjectName(style)
    w.setWordWrap(True)
    w.setTextFormat(Qt.PlainText)
    return w


def button(text, fn, style=""):
    w = QPushButton(text)
    w.setObjectName(style)
    w.clicked.connect(lambda: fn())
    return w


def row(layout, *items):
    h = QHBoxLayout()
    for w in items:
        if w is None:
            h.addStretch()
        else:
            h.addWidget(w)
    layout.addLayout(h)


class Manager(QMainWindow):
    event_log = Signal(str)
    approval = Signal(object)
    notice = Signal(str)
    recording = Signal(bool)
    routed = Signal(str)
    transcribed = Signal(str)
    meeting_done = Signal(str)
    inventory = Signal(object)
    tested = Signal(str)

    def __init__(self, home=HOME, port=8765):
        super().__init__()
        self.setWindowTitle("MCP Manager")
        self.setWindowIcon(icon())
        self.resize(860, min(810, QApplication.primaryScreen().availableGeometry().height()-48))
        self.test_instance = port == 18765
        self.home = home
        home.mkdir(parents=True, exist_ok=True)
        self.state = home / "settings.dat"
        self.a = a = Access()
        a.folder = home / "Shared"
        a.folder.mkdir(exist_ok=True)
        self.minutes = QSpinBox()
        self.minutes.setRange(1, 480)
        self.minutes.setValue(30)
        self.minutes.setSuffix(" min")
        obj = {}
        if self.state.exists():
            backup = home / "settings.pre-3.0.0.dat"
            if not backup.exists():
                backup.write_bytes(self.state.read_bytes())
            obj = json.loads(win32crypt.CryptUnprotectData(self.state.read_bytes(), None, None, None, 0)[1])
            a.profiles.update(obj["profiles"])
            a.apps = obj.get("apps", {})
            a.folder = Path(obj["folder"])
            self.minutes.setValue(obj["minutes"])
        a.primary_only = {name for name, p in a.profiles.items() if not p.get("all_displays")}
        self.web_link = None
        self.web_client = QProcess(self)
        self.web_client.setProcessChannelMode(QProcess.MergedChannels)
        self.web_client.readyReadStandardOutput.connect(self.web_output)
        self.web_client.finished.connect(self.web_finished)
        self.web_client.errorOccurred.connect(self.web_error)
        self.deadline = 0
        self.prompt = None
        self.capturing = False
        self.router = audio.Router()
        self.meeting = meeting.Meeting()
        self.meeting_profile = None
        self.transcribed.connect(self.add_line)
        self.meeting_done.connect(self.end_meeting)
        self.tunnel = QProcess(self)
        self.tunnel.setProcessChannelMode(QProcess.MergedChannels)
        self.tunnel.readyReadStandardOutput.connect(self.tunnel_output)
        self.tunnel.finished.connect(self.tunnel_done)
        self.tunnel.errorOccurred.connect(lambda: self.event_log.emit(self.tunnel.errorString()))
        a.ask, a.log = self.ask, self.event_log.emit
        a.overlay, a.record = self.notice.emit, self.recording.emit
        self.approval.connect(self.approve)
        self.notice.connect(self.show_notice)
        self.recording.connect(self.record)
        self.routed.connect(self.route_end)
        self.logs = QPlainTextEdit()
        self.logs.setReadOnly(True)
        self.logs.setMaximumBlockCount(500)
        self.event_log.connect(lambda s: self.logs.appendPlainText(time.strftime("%H:%M:%S  ") + s))
        main = QWidget()
        self.setCentralWidget(main)
        v = QVBoxLayout(main)
        v.setContentsMargins(22, 18, 22, 16)
        v.setSpacing(12)
        self.status = label("Starting…", "status")
        row(v, label("MCP Manager", "title"), None, self.status, button("Setup guide", self.open_guide))
        panel = QFrame()
        panel.setObjectName("panel")
        pv = QVBoxLayout(panel)
        self.master = QCheckBox("Master access")
        self.timer_label = label("Locked")
        row(pv, self.master, self.timer_label, None, button("Stop all", self.stop, "stop"))
        v.addWidget(panel)
        self.profiles = QComboBox()
        self.profiles.addItems(PROFILES)
        self.enabled = QCheckBox("Enable profile")
        self.mode_badge = label("", "status")
        row(v, label("AI profile"), self.profiles, self.enabled, None, self.mode_badge)
        self.tabs = QTabWidget()
        v.addWidget(self.tabs)
        access = self.page("Access")
        self.full = QCheckBox("Full control   ·   All listed tools")
        access.addWidget(self.full)
        grid = QGridLayout()
        self.checks = {}
        for i, cap in enumerate(CAPS):
            c = self.checks[cap] = QCheckBox(cap.replace("&", "&&"))
            c.clicked.connect(self.changed)
            grid.addWidget(c, i // 2, i % 2)
        access.addLayout(grid)
        self.scope = QComboBox()
        self.scope.addItems(["Primary only", "All displays", "Choose displays…"])
        self.scope.activated.connect(self.set_scope)
        self.monitors = label("")
        row(access, label("Screen & mouse scope", "status"), self.scope, self.monitors, None, button("Displays", self.pick_displays))
        access.addWidget(label("Ask for monitor 1, 2, 3… or monitor 0 for one combined desktop image."))
        access.addStretch()
        access.addWidget(label("Change task approval in Settings. Mouse, typing and browser actions can affect other apps, even when their own tools are off."))
        self.setup_page()
        self.integration_page()
        self.app_page()
        self.browser_page()
        self.tid.setText(obj.get("tunnel_id", ""))
        self.runtime_key.setText(obj.get("runtime_key", ""))
        self.remember.setChecked(bool(self.runtime_key.text()))
        self.audio_page()
        self.meeting_page()
        self.settings_page()
        activity = self.page("Activity")
        activity.addWidget(self.logs)
        row(activity, label("Current session only • no message contents"), None, button("Clear", self.logs.clear))
        self.guide_page()
        if not obj:
            self.open_guide()
        self.footer = label("Close to tray   •   Exit from tray menu")
        row(v, self.footer, None, label("Ctrl + Alt + F12  /  Stop"))
        self.master.clicked.connect(self.master_changed)
        self.profiles.currentIndexChanged.connect(self.load)
        self.full.clicked.connect(self.changed)
        self.enabled.clicked.connect(self.changed)
        self.minutes.valueChanged.connect(self.save)
        self.load()
        self.save()
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        menu = QMenu(self)
        menu.addAction("Open dashboard", self.open_window)
        menu.addAction("Stop all", self.stop)
        menu.addSeparator()
        menu.addAction("Exit", self.exit_app)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self.activated)
        self.tray.show()
        self.server = create_server(a, port)
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()
        self.hotkey = ctypes.windll.user32.RegisterHotKey(int32handle(self), 1, 0x4003, 0x7B)
        if not self.hotkey:
            v.itemAt(v.count()-1).layout().itemAt(2).widget().setText("Hotkey unavailable")
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.tick)
        self.clock.start(400)
        self.tick()

    def serve(self):
        try:
            self.server.run()
        except BaseException as e:
            self.a.log("Server could not start: " + str(e))

    def page(self, title):
        w = QWidget()
        l = QVBoxLayout(w)
        l.setSpacing(10)
        self.tabs.addTab(w, title)
        return l

    def setup_page(self):
        v = self.page("Connect")
        self.last = label("")
        row(v, label(URL, "status"), None, button("AI integrations", lambda: self.tabs.setCurrentIndex(self.ai_tab)), button("Copy local URL", lambda: self.copy(URL)))
        v.addWidget(self.last)
        self.help = label("")
        v.addWidget(self.help)
        self.local_options = QWidget()
        local = QVBoxLayout(self.local_options)
        local.setContentsMargins(0, 0, 0, 0)
        row(local, button("Copy STDIO config", self.config, "go"), button("Copy token", lambda: self.copy(self.profile()["token"])),
            button("Rotate key", self.rotate))
        local.addWidget(label("Config contains a private token. Keep it local. HTTP clients: use Authorization: Bearer <token>."))
        v.addWidget(self.local_options)
        self.dot = QWidget()
        d = QVBoxLayout(self.dot)
        d.setContentsMargins(0, 0, 0, 0)
        d.addWidget(label("OpenAI Secure MCP Tunnel", "status"))
        self.tid = QLineEdit()
        self.tid.setPlaceholderText("tunnel_…  from OpenAI Platform")
        row(d, label("Tunnel ID"), self.tid, button("Open Platform", lambda: QDesktopServices.openUrl(QUrl("https://platform.openai.com/settings/organization/tunnels"))))
        self.runtime_key = QLineEdit()
        self.runtime_key.setEchoMode(QLineEdit.Password)
        self.runtime_key.setPlaceholderText("Restricted tunnel runtime API key")
        self.remember = QCheckBox("Remember on this PC")
        self.remember.clicked.connect(self.save)
        row(d, label("Runtime API key"), self.runtime_key, button("API Keys", lambda: QDesktopServices.openUrl(QUrl("https://platform.openai.com/settings/organization/api-keys"))))
        self.tid.editingFinished.connect(self.save)
        self.runtime_key.editingFinished.connect(self.save)
        self.tunnel_btn = button("Start tunnel", self.toggle_tunnel)
        self.check_btn = button("Check setup", lambda: self.toggle_tunnel(True))
        row(d, self.remember, self.check_btn, self.tunnel_btn)
        self.tunnel_status = label("Bundled OpenAI client • Offline")
        d.addWidget(self.tunnel_status)
        v.addWidget(self.dot)
        self.web = QWidget()
        web = QVBoxLayout(self.web)
        web.setContentsMargins(0, 0, 0, 0)
        self.web_btn = button("Start Gemini Web", self.toggle_web, "go")
        row(web, self.web_btn, button("Open Gemini Apps ↗", lambda: self.external(ai.GOOGLE)),
            button("Google guide ↗", lambda: self.external(ai.HELP)))
        self.web_url = QLineEdit()
        self.web_url.setReadOnly(True)
        self.web_url.setPlaceholderText("Temporary HTTPS MCP address")
        self.copy_url = button("Copy HTTPS URL", lambda: self.copy(self.web_url.text()))
        self.copy_pin = button("Copy pairing code", self.copy_pairing)
        row(web, self.web_url, self.copy_url)
        self.web_status = label("Offline", "status")
        row(web, self.web_status, None, self.copy_pin)
        web.addWidget(label("In Gemini → Connected Apps → Custom apps, paste the HTTPS URL. Enter the one-time code only on the matching trycloudflare.com pairing page. Never paste the code into chat. Stop all removes this temporary link."))
        v.addWidget(self.web)
        v.addStretch()

    def external(self, url):
        if not QDesktopServices.openUrl(QUrl(url)):
            QMessageBox.information(self, "Open this website", url)

    def integration_page(self):
        v = self.page("Integrations")
        self.ai_tab = self.tabs.count()-1
        row(v, label("AI integrations", "title"), None, button("Scan again", self.scan_clients))
        grid = QGridLayout()
        self.scan_labels = {}
        clients = [("Gemini", "Google Antigravity", ai.LOCAL["Gemini"][1]),
                   (ai.WEB, ai.WEB, ai.HELP), (PROFILES[0], PROFILES[0], DOCS)]
        clients += [(k, *value) for k, value in ai.LOCAL.items() if k != "Gemini"]
        for i, (name, title, url) in enumerate(clients):
            state = self.scan_labels[name] = label("")
            grid.addWidget(label(title, "status"), i, 0)
            grid.addWidget(state, i, 1)
            text = "Auto connect" if name in ai.LOCAL else "Set up"
            grid.addWidget(button(text, lambda n=name: self.connect_ai(n)), i, 2)
            grid.addWidget(button("Steps", lambda n=name: self.ai_steps(n)), i, 3)
            grid.addWidget(button("Guide ↗", lambda u=url: self.external(u)), i, 4)
        v.addLayout(grid)
        self.test_btn = button("Test bridge", self.test_bridge)
        self.tested.connect(self.probe_result)
        self.probe_info = label("Select a profile above to test, disconnect or restore. Web chats: see the Browser tab.")
        row(v, self.test_btn, button("Disconnect", lambda:self.manage_client("remove")),
            button("Restore backup", lambda:self.manage_client("restore")), button("Browser chats", lambda:self.tabs.setCurrentIndex(self.browser_tab)))
        v.addWidget(self.probe_info)
        v.addStretch()
        self.scan_clients()

    def ai_steps(self, name):
        self.profiles.setCurrentText(name)
        self.open_guide()
        self.step_menu.setCurrentIndex(9 if name == ai.WEB else 1 if name == PROFILES[0] else 6)

    def scan_clients(self):
        self.scan_labels[ai.WEB].setText("Browser • HTTPS")
        self.scan_labels[PROFILES[0]].setText("OpenAI tunnel")
        for name, path in ai.paths().items():
            state = self.scan_labels[name]
            state.setToolTip(str(path))
            result = "Folder found" if path.parent.exists() else "No config found"
            if path.is_file():
                try:
                    text = path.read_text(encoding="utf-8-sig")
                    data = ai.scan(text)[0] if text.strip() else {}
                    expected = ai.config(name, BRIDGE, self.a.profiles[name]["token"])
                    keys = ai.server_path(expected)
                    entry = ai.pick(data, keys)
                    old = name=="OpenCode" and ai.pick(data,("mcp","pc-manager"))
                    result = "Configured" if entry == ai.pick(expected,keys) else "Update available" if entry or old else "Config found"
                except (ValueError, OSError, AttributeError, RecursionError):
                    result = "Review file"
            state.setText(result)
            state.setProperty("baseline",result)

    def manage_client(self, action):
        name = self.profiles.currentText()
        if name not in ai.LOCAL:
            if action == "remove":
                self.enabled.setChecked(False)
                self.changed()
                self.probe_info.setText("Profile disabled. Remove the linked app in your provider account if needed.")
            else:
                self.probe_info.setText("Select a local desktop client first.")
            return
        path = ai.paths()[name]
        backup = None
        if action == "restore":
            selected, _ = QFileDialog.getOpenFileName(self, "Restore configuration", str(path.parent), f"Backups ({path.name}.*.bak)")
            if not selected:
                return
            backup = Path(selected)
        text = f"Restore the whole file from {backup.name}? This replaces later edits." if backup else "Remove the pc-manager entry?"
        if QMessageBox.question(self, name, text+f"\n{path}\nThe profile will be disabled.", QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            return
        try:
            result = ai.install(path,ai.config(name,BRIDGE,self.profile()["token"]),action,backup)
        except (ValueError,TypeError,RecursionError,OSError) as error:
            return QMessageBox.warning(self,"Configuration unchanged",str(error))
        self.enabled.setChecked(False)
        self.changed()
        self.scan_clients()
        self.probe_info.setText(result+" • profile disabled")

    def test_bridge(self):
        name = self.profiles.currentText()
        token = self.profile()["token"]
        if not self.profile()["enabled"] or not self.server.started:
            self.probe_info.setText("Enable the selected profile and check server status.")
            return
        self.test_btn.setEnabled(False)
        self.probe_info.setText("Checking the local bridge…")
        def run():
            try:
                count = ai.probe(BRIDGE,token,self.test_instance)
                status = f"{name}: local bridge OK • {count} tools. Ask the client to call pc_status to confirm."
            except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError):
                status = f"{name}: bridge failed. Check the profile, key and executable."
            self.tested.emit(status)
        threading.Thread(target=run,daemon=True).start()

    def probe_result(self,status):
        self.test_btn.setEnabled(True)
        self.probe_info.setText(status)
        self.a.log(status)

    def connect_ai(self, name):
        self.profiles.setCurrentText(name)
        if name not in ai.LOCAL:
            self.tabs.setCurrentIndex(1)
            return
        path = ai.paths()[name]
        answer = QMessageBox.question(self, "Connect " + ai.LOCAL[name][0],
            f"Add or update pc-manager here?\n{path}\n\nThis saves the profile token in the client's local config. "
            "Existing files get a .bak copy alongside them. This also enables this profile with its saved permissions. "
            "If Master is on, access becomes active immediately.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        try:
            if not BRIDGE.is_file():
                raise ValueError("MCP-Bridge.exe is missing. Restore the full app folder.")
            result = ai.install(path, ai.config(name, BRIDGE, self.profile()["token"]))
        except (OSError, ValueError, TypeError, RecursionError) as e:
            return QMessageBox.warning(self, "Setup stopped", f"{path}\n{e}")
        self.enabled.setChecked(True)
        self.changed()
        self.scan_clients()
        self.a.log(f"{name} · local configuration saved")
        hint = "Check /mcps in OpenCode V2. Restart if needed." if name=="OpenCode" else "Restart the client and accept its MCP trust prompt."
        self.test_bridge()
        QMessageBox.information(self, "Configuration ready", f"{result}\n\nProfile enabled. {hint} Ask it to call pc_status. Master can stay locked for this test.")

    def browser_page(self):
        v = self.page("Browser")
        self.browser_tab = self.tabs.count()-1
        v.addWidget(label("Chat companion  /  Chrome & Edge", "title"))
        v.addWidget(label("Use your current AI chat account without a model API key or public tunnel. This panel requires your review for every action. No automatic sending or background page reading."))
        v.addWidget(label("1   Pair the local browser host", "status"))
        row(v, button("Pair this PC", lambda:self.pair(True),"go"), button("Unpair",lambda:self.pair(False)),None)
        self.pair_info = label("Host registered • check panel" if (self.home/"browser.dat").exists() else "Not paired")
        v.addWidget(self.pair_info)
        v.addWidget(label("2   Visit chrome://extensions or edge://extensions. Enable Developer mode → Load unpacked. Choose the extension folder shown below. Pin MCP Manager."))
        row(v, button("Open folder",lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(EXTENSION)))),
            button("Copy folder path",lambda:self.copy(str(EXTENSION))),None)
        v.addWidget(label("3   Open your AI website, click the extension and copy its chat prompt. Select one JSON reply → Use selection → Review & run. Review the result before pasting into chat."))
        row(v,button("Gemini ↗",lambda:self.external("https://gemini.google.com/")),
            button("ChatGPT ↗",lambda:self.external("https://chatgpt.com/")),button("Claude ↗",lambda:self.external("https://claude.ai/")),None)
        v.addStretch()

    def pair(self, enable):
        self.profiles.setCurrentText(ai.BROWSER)
        if enable and QMessageBox.question(self,"Connect browser companion?",
                "Register MCP Manager for Chrome and Edge on this Windows account and enable the Browser extension profile? Only load the extension shipped with this app.",
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            return
        if self.test_instance:
            return
        try:
            ai.pair_browser(self.home,BRIDGE,self.profile()["token"] if enable else None)
        except (ValueError,OSError) as e:
            return QMessageBox.warning(self,"Browser host",str(e))
        self.enabled.setChecked(enable)
        if not enable:
            self.profile()["token"] = secrets.token_urlsafe(32)
        self.changed()
        self.pair_info.setText("Registered • open the extension to check" if enable else "Unpaired")

    def set_scope(self, index):
        if index == 2:
            return self.pick_displays()
        self.profile().pop("devices",None)
        self.changed()

    def pick_displays(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Displays • "+self.profiles.currentText())
        layout = QVBoxLayout(dialog)
        layout.addWidget(label("Allow capture and clicks on these displays. A combined screenshot needs all displays."))
        items = displays()
        allowed = desktop.selected_screens(self.a,self.profiles.currentText(),items)
        boxes = {}
        for d in items:
            box = QCheckBox(f"Display {d['id']}   •   {d['width']} × {d['height']}   •   {d['device']}")
            box.setChecked(d in allowed)
            layout.addWidget(box)
            boxes[d["device"]] = box
        buttons = QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec()==QDialog.Accepted:
            self.profile()["devices"] = [key for key,c in boxes.items() if c.isChecked()]
            self.scope.setCurrentIndex(2)
            self.changed()
        else:
            self.load()

    def app_page(self):
        v = self.page("Apps")
        self.catalog = {}
        self.inventory.connect(self.inventory_ready)
        self.scan_btn = button("Scan installed apps",self.scan_apps,"go")
        row(v,label("Application access","title"),None,self.scan_btn,button("Browse EXE",self.add_app))
        self.restrict = QCheckBox("Only selected apps • block whole-screen captures")
        self.restrict.clicked.connect(self.restrict_apps)
        v.addWidget(self.restrict)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search installed, running, Store or portable apps")
        self.search.textChanged.connect(self.fill_apps)
        self.sources_filter = QComboBox()
        self.sources_filter.addItems(["All sources","Added","Installed","Running","Store","Start menu","Portable"])
        self.sources_filter.currentIndexChanged.connect(self.fill_apps)
        row(v,self.search,self.sources_filter)
        self.apps_list = QListWidget()
        self.apps_list.currentItemChanged.connect(self.load_rule)
        v.addWidget(self.apps_list,1)
        self.target_name = label("Select an app", "status")
        self.target_name.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(self.target_name)
        grid = QGridLayout()
        self.rights = {}
        for i, right in enumerate(desktop.RIGHTS):
            self.rights[right] = QCheckBox(right)
            grid.addWidget(self.rights[right],i//4,i%4)
        v.addLayout(grid)
        row(v,button("Save for profile",self.save_rule,"go"),button("Block",lambda:self.save_rule(True)),
            button("Reset rule",self.reset_rule),None)
        v.addWidget(label("Enable the matching Access permissions too. Use Read UI to find window IDs. Apps run with your Windows account. Full-screen images can show other apps unless you restrict capture to windows."))

    def restrict_apps(self):
        self.profile()["selected_apps"] = self.restrict.isChecked()
        self.a.epoch += 1
        self.save()
        self.fill_apps()

    def scan_apps(self):
        self.scan_btn.setEnabled(False)
        self.scan_btn.setText("Scanning…")
        def run():
            try:
                self.inventory.emit(desktop.discover())
            except Exception as e:
                self.inventory.emit(str(e))
        threading.Thread(target=run,daemon=True).start()

    def inventory_ready(self, items):
        self.scan_btn.setEnabled(True)
        self.scan_btn.setText("Scan installed apps")
        if isinstance(items,str):
            return QMessageBox.warning(self,"Scan failed",items)
        self.catalog = {k:v for k,v in self.catalog.items() if v[2]=="Portable"}
        self.catalog.update({desktop.canonical(p):(n,p,s) for n,p,s in items})
        self.fill_apps()

    def fill_apps(self):
        target = self.apps_list.currentItem()
        chosen = target.data(Qt.UserRole)[1] if target else None
        self.apps_list.clear()
        entries = dict(self.catalog)
        for key,path in {**desktop.defaults(),**self.a.apps}.items():
            entries[desktop.canonical(path)] = (key,path,"Added")
        for key in self.profile().get("app_rules",{}):
            entries.setdefault(key,(Path(key).stem,key,"Added"))
        for key,(name,path,source) in sorted(entries.items(),key=lambda kv:kv[1][0].casefold()):
            if self.search.text().lower() not in (name+" "+path).lower():
                continue
            if self.sources_filter.currentIndex() and self.sources_filter.currentText()!=source:
                continue
            rule = self.profile().get("app_rules",{}).get(key)
            state = ("Default" if not self.restrict.isChecked() else "Blocked") if rule is None else ("Allowed" if rule else "Blocked")
            item = QListWidgetItem(f"{name}    ·    {source}    ·    {state}")
            item.setData(Qt.UserRole,(name,path))
            item.setToolTip(path)
            self.apps_list.addItem(item)
            if path == chosen:
                self.apps_list.setCurrentItem(item)
        if not self.apps_list.currentItem():
            self.apps_list.setCurrentRow(0)

    def load_rule(self, item, old=None):
        if not item:
            self.target_name.setText("Select an application")
            return
        name,path=item.data(Qt.UserRole)
        self.target_name.setText(path)
        rights=self.profile().get("app_rules",{}).get(desktop.canonical(path))
        if rights is None:
            rights=[r for r in desktop.RIGHTS if desktop.allowed(self.profile(),path,r)]
        for key,box in self.rights.items():
            box.setChecked(key in rights)

    def save_rule(self,block=False):
        item=self.apps_list.currentItem()
        if not item:
            return
        name,path=item.data(Qt.UserRole)
        rights=[] if block else [right for right,box in self.rights.items() if box.isChecked()]
        if "Open" in rights and path not in {**desktop.defaults(),**self.a.apps}.values():
            key = name.lower()
            if key in {**desktop.defaults(),**self.a.apps}:
                key += " "+secrets.token_hex(2)
            self.a.apps[key]=path
            self.custom.addItem(key)
            for p in self.a.profiles.values():
                if p is not self.profile():
                    p.setdefault("app_rules",{}).setdefault(desktop.canonical(path),[])
        self.profile().setdefault("app_rules",{})[desktop.canonical(path)] = rights
        self.a.epoch += 1
        self.save()
        self.a.log(f"{self.profiles.currentText()} · app permissions updated")
        self.fill_apps()

    def reset_rule(self):
        item=self.apps_list.currentItem()
        if item:
            self.profile().get("app_rules",{}).pop(desktop.canonical(item.data(Qt.UserRole)[1]),None)
            self.a.epoch += 1
            self.save()
            self.fill_apps()

    def toggle_web(self):
        if self.web_link:
            self.stop_web()
            return
        if not self.a.profiles[ai.WEB]["enabled"] or not self.server.started or not self.thread.is_alive():
            return QMessageBox.warning(self, "Gemini Web", "Enable the Gemini Web profile and verify the local server is online.")
        if QMessageBox.question(self, "Open temporary Gemini Web link?",
                "Start an internet-facing OAuth endpoint via Cloudflare Quick Tunnel for testing? "
                "Google and Cloudflare handle traffic. Only pair your own account. The temporary URL changes on restart. "
                "Manager checks Google DNS and public HTTPS before showing the URL. Pair within 10 minutes of Ready. Stop all closes access.", QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        try:
            self.web_link = WebLink()
        except OSError as e:
            return QMessageBox.warning(self, "Gemini Web", str(e))
        self.web_status.setText("Requesting HTTPS address…")
        self.web_started = time.monotonic()
        self.web_client.setWorkingDirectory(str(self.home))
        self.web_client.setProcessEnvironment(self.client_env())
        self.web_client.start(str(meeting.TUNNEL.with_name("cloudflared.exe")),
            ["tunnel", "--no-autoupdate", "--protocol", "http2", "--url", f"http://127.0.0.1:{self.web_link.port}"])
        self.a.log("Gemini Web · temporary tunnel requested")

    def web_output(self):
        text = bytes(self.web_client.readAllStandardOutput()).decode("utf-8", "replace")
        if self.web_link:
            self.web_link.start(text, self.a)

    def copy_pairing(self):
        if self.web_link and self.web_link.gateway and self.web_link.gateway.pin:
            self.copy(self.web_link.gateway.pin)

    def web_error(self, error):
        if error == QProcess.FailedToStart:
            self.stop_web()
            self.web_status.setText("Cannot start cloudflared. Check installation.")

    def web_finished(self):
        if self.web_link:
            self.stop_web()
            self.web_status.setText("Tunnel ended. Check network and Cloudflare availability.")

    def stop_web(self):
        if self.web_link:
            self.a.epoch += 1
            self.web_link.close()
            self.web_link = None
            self.web_url.clear()
            self.web_status.setText("Offline")
            self.a.log("Gemini Web · link stopped")
        if self.web_client.state() != QProcess.NotRunning:
            self.web_client.kill()

    def web_tick(self):
        link = self.web_link
        gateway = link.gateway if link else None
        self.web_btn.setText("Stop Gemini Web" if link else "Start Gemini Web")
        self.web_btn.setEnabled(bool(link) or self.web_client.state() == QProcess.NotRunning)
        ready = bool(gateway and link.ready)
        if gateway and not ready:
            elapsed = int(time.monotonic() - self.web_started)
            self.web_status.setText(f"{link.reason or 'Checking'} • {elapsed//60}:{elapsed%60:02d} • Auto retry, keep open")
        self.copy_url.setEnabled(ready)
        self.copy_pin.setEnabled(bool(ready and gateway.pin))
        if ready:
            if self.web_url.text() != gateway.resource:
                self.web_url.setText(gateway.resource)
            if gateway.pin:
                self.web_status.setText(f"Ready • Pair within {max(0, int(gateway.pair_until-time.time()))} s")
            else:
                self.web_status.setText("Paired • test pc_status in Gemini" if gateway.bearer else "Completing sign-in…")
        if link and ((not gateway and time.monotonic()-self.web_started > 90) or
                     (gateway and not ready and time.monotonic()-self.web_started > 1800) or
                     (ready and (time.time() >= gateway.session_until or
                                    (not gateway.bearer and time.time() >= gateway.pair_until)))):
            reason = link.reason if gateway and not ready else ""
            self.stop_web()
            self.web_status.setText(f"{reason} • Timed out after 30 min" if reason else "Link expired or timed out. Start again.")

    def audio_page(self):
        v = self.page("Audio")
        self.inputs = {}
        for cap in ("Microphone", "System audio"):
            c = self.inputs[cap] = QComboBox()
            c.currentIndexChanged.connect(self.update_sources)
            row(v, label(cap), c)
        v.addWidget(label("Dot → WhatsApp   /   System audio above → virtual cable", "status"))
        self.out = QComboBox()
        v.addWidget(self.out)
        self.duplex = QCheckBox("Also send WhatsApp playback → Dot microphone")
        v.addWidget(self.duplex)
        self.call_src, self.call_out = QComboBox(), QComboBox()
        for title, c in [("Call playback", self.call_src), ("Second cable", self.call_out)]:
            c.setEnabled(False)
            self.duplex.toggled.connect(c.setEnabled)
            row(v, label(title), c)
        v.addWidget(label("Use separate Dot and WhatsApp playback devices. Select each cable’s Output as the receiving app’s microphone. All audio on each source is shared."))
        self.route_btn = button("Start routing", self.route, "go")
        self.refresh_btn = button("Refresh", self.refresh)
        row(v, self.refresh_btn, button("Virtual cables", lambda: QDesktopServices.openUrl(QUrl("https://vb-audio.com/Cable/"))), button("Sound", lambda: os.startfile("ms-settings:sound")), self.route_btn)
        self.route_info = label("Idle")
        v.addWidget(self.route_info)
        v.addStretch()
        self.indicator = button("●   Audio live   /   Stop all", self.stop, "stop")
        self.indicator.setWindowFlags(Qt.Tool | Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint)
        self.indicator.setAttribute(Qt.WA_ShowWithoutActivating)
        self.indicator.move(24, 24)
        self.refresh()

    def meeting_page(self):
        v = self.page("Meeting")
        v.addWidget(label("Offline transcription   /   Whisper Tiny", "status"))
        self.source_choice = QComboBox()
        self.source_choice.addItems(["System audio", "Microphone"])
        self.language = QComboBox()
        for name, code in [("Auto", ""), ("English", "en"), ("Sinhala", "si"), ("Tamil", "ta"), ("Hindi", "hi")]:
            self.language.addItem(name, code)
        self.meet_btn = button("Start meeting", self.toggle_meeting, "go")
        row(v, self.source_choice, self.language, self.meet_btn)
        self.meet_info = label("Select a device in Audio. Enable its permission and Meeting notes. Results appear every ~7 seconds.")
        v.addWidget(self.meet_info)
        self.notes = QPlainTextEdit()
        self.notes.setReadOnly(True)
        self.notes.setMaximumBlockCount(2000)
        v.addWidget(self.notes)
        row(v, label("Sharing follows profile approval settings."), None, button("Save TXT", self.export_notes), button("Clear", self.clear_notes))

    def toggle_meeting(self):
        if self.meeting.running():
            self.meeting.stop.set()
            return
        profile = self.profiles.currentText()
        cap = self.source_choice.currentText()
        device = self.a.sources.get(cap)
        if not device or not all(self.a.allowed(profile, c) for c in [cap, "Meeting notes"]):
            return QMessageBox.warning(self, "Meeting", f"Choose {cap} in Audio. Enable Master, profile, {cap} and Meeting notes.")
        if QMessageBox.question(self, "Transcribe locally?",
                f"{profile} • {device['name']}\nStart continuous transcription and replace previous notes? Confirm all participants consent. No audio files are saved.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        if not all(self.a.allowed(profile, c) for c in [cap, "Meeting notes"]):
            return
        self.clear_notes()
        self.meeting_profile, self.meeting_cap = profile, cap
        self.meet_info.setText(f"Live • {profile} • {device['name']} • ~7 second chunks")
        self.meet_btn.setText("Stop meeting")
        self.meeting.start(device, self.language.currentData(), self.transcribed.emit, self.meeting_done.emit)
        self.a.log("Meeting started · " + profile)
        self.tick()

    def end_meeting(self, error):
        self.meet_info.setText(error or f"Stopped • {self.meeting_profile} • last partial segment discarded")
        self.meet_btn.setText("Start meeting")
        self.a.log("Meeting stopped" + (" · error" if error else ""))

    def add_line(self, text):
        if not self.meeting.stop.is_set():
            self.notes.appendPlainText(text)
            self.a.notes = (self.meeting_profile, self.notes.toPlainText())

    def clear_notes(self):
        self.a.epoch += 1
        self.notes.clear()
        self.a.notes = (None, "")

    def export_notes(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save transcript", "meeting.txt", "Text files (*.txt)")
        if path:
            try:
                Path(path).write_text(self.notes.toPlainText(), encoding="utf-8")
            except OSError as e:
                QMessageBox.warning(self, "Save", str(e))

    def settings_page(self):
        v = self.page("Settings")
        self.approval_mode = QComboBox()
        self.approval_mode.addItems(["Approve one by one", "Approve all"])
        self.approval_mode.activated.connect(self.set_approval)
        row(v, label("Task approval  /  selected profile", "status"), None, self.approval_mode)
        v.addWidget(label("Remembered per profile. Approve all runs enabled tools without prompts while Master is on."))
        row(v, label("Master session duration (next unlock)"), None, self.minutes)
        self.startup = QCheckBox("Start in tray when I sign in to Windows")
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as k:
                self.startup.setChecked(bool(winreg.QueryValueEx(k, "MCP Manager")[0]))
        except OSError:
            pass
        self.startup.clicked.connect(self.autostart)
        v.addWidget(self.startup)
        v.addWidget(label("Shared text folder", "status"))
        self.folder = label(str(self.a.folder))
        v.addWidget(self.folder)
        row(v, button("Choose folder", self.choose_folder), button("Open folder", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.a.folder)))), None)
        v.addWidget(label("Additional apps available to app_open", "status"))
        self.custom = QComboBox()
        self.custom.addItems(self.a.apps)
        row(v, self.custom, button("Add EXE", self.add_app), button("Remove", self.remove_app))
        v.addWidget(label("Master and full control reset on launch. Profile keys and preferences are protected with Windows DPAPI. Stop all cancels pending approvals, routing and the managed tunnel."))
        v.addStretch()

    def set_approval(self, index):
        p = self.profile()
        name = self.profiles.currentText()
        if index == 1 and not p.get("auto"):
            answer = QMessageBox.question(self, "Approve all enabled tools?",
                f"{name} will be able to use enabled tools without asking again whenever Master is on. "
                "This includes future permissions and may share screen, audio and notes or control other apps. "
                "Only continue with trusted clients and consent from everyone involved. Remember this choice?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                self.load()
                return
        self.a.epoch += 1
        p["auto"] = index == 1
        self.load()
        self.save()
        self.a.log(f"{name} · {self.approval_mode.currentText()}")

    def guide_page(self):
        self.guide_layout = v = self.page("Guide")
        self.guide_tab = self.tabs.count() - 1
        self.step_menu = QComboBox()
        self.step_menu.addItems([f"{i}.  {step[0]}" for i, step in enumerate(STEPS, 1)])
        self.step_count = label("", "status")
        row(v, self.step_menu, None, self.step_count)
        self.step_title = label("", "title")
        self.step_body = label("")
        self.step_body.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(self.step_title)
        v.addWidget(self.step_body)
        v.addStretch()
        self.website = button("", self.open_site)
        self.destination = button("", self.open_destination)
        row(v, self.website, self.destination, None)
        self.previous = button("Back", lambda: self.step_menu.setCurrentIndex(self.step_menu.currentIndex()-1))
        self.following = button("Next", self.next_step, "go")
        row(v, self.previous, None, self.following)
        self.step_menu.currentIndexChanged.connect(self.show_step)
        self.show_step(0)

    def open_guide(self):
        self.tabs.setCurrentIndex(self.guide_tab)

    def show_step(self, i):
        _, title, body, tab, site, _ = STEPS[i]
        self.step_title.setText(title)
        self.step_body.setText(body)
        self.step_count.setText(f"Step {i+1} of {len(STEPS)}")
        self.website.setText(site + "  ↗")
        self.destination.setText("Go to " + tab)
        self.previous.setEnabled(i > 0)
        self.following.setText("Finish" if i == len(STEPS)-1 else "Next")

    def next_step(self):
        i = self.step_menu.currentIndex() + 1
        if i == len(STEPS):
            self.tabs.setCurrentIndex(0)
        else:
            self.step_menu.setCurrentIndex(i)

    def open_site(self):
        url = STEPS[self.step_menu.currentIndex()][5]
        if not QDesktopServices.openUrl(QUrl(url)):
            QMessageBox.information(self, "Open this link", url)

    def open_destination(self):
        i = self.step_menu.currentIndex()
        if 1 <= i <= 4:
            self.profiles.setCurrentIndex(0)
        if i == 9:
            self.profiles.setCurrentText(ai.WEB)
        tab = STEPS[i][3]
        self.tabs.setCurrentIndex(next(j for j in range(self.tabs.count()) if self.tabs.tabText(j) == tab))
        if i in (1, 2):
            (self.tid if i == 1 else self.runtime_key).setFocus()

    def autostart(self, on):
        cmd = f'"{sys.executable}"' if FROZEN else f'"{Path(sys.executable).with_name("pythonw.exe")}" "{Path(__file__).resolve()}"'
        try:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as k:
                if on:
                    winreg.SetValueEx(k, "MCP Manager", 0, winreg.REG_SZ, cmd + " --tray")
                else:
                    winreg.DeleteValue(k, "MCP Manager")
        except OSError as e:
            self.startup.setChecked(not on)
            QMessageBox.warning(self, "Startup", str(e))

    def choose_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Shared folder", str(self.a.folder))
        if path:
            self.a.epoch += 1
            self.a.folder = Path(path)
            self.folder.setText(str(self.a.folder))
            self.save()

    def add_app(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a trusted application", "", "Programs (*.exe)")
        if path and Path(path).suffix.lower() == ".exe":
            name = Path(path).stem.lower()
            self.catalog[desktop.canonical(path)] = (name,path,"Portable")
            self.sources_filter.setCurrentIndex(0)
            self.search.setText(name)
            self.fill_apps()
            self.tabs.setCurrentIndex(self.tabs.indexOf(self.apps_list.parentWidget()))
            for i in range(self.apps_list.count()):
                item=self.apps_list.item(i)
                if desktop.canonical(item.data(Qt.UserRole)[1])==desktop.canonical(path):
                    self.apps_list.setCurrentItem(item)
                    break
            else:
                return
            self.rights["Open"].setChecked(True)
            self.target_name.setText(path+"   •   Review permissions and click Save for profile")

    def remove_app(self):
        self.a.epoch += 1
        self.a.apps.pop(self.custom.currentText(), None)
        self.custom.removeItem(self.custom.currentIndex())
        self.save()
        self.fill_apps()

    def save(self):
        obj = dict(profiles={k: dict(p, full=False) for k, p in self.a.profiles.items()},
                   tunnel_id=self.tid.text().strip(), runtime_key=self.runtime_key.text().strip() if self.remember.isChecked() else "",
                   minutes=self.minutes.value(), folder=str(self.a.folder), apps=self.a.apps)
        data = win32crypt.CryptProtectData(json.dumps(obj).encode(), "MCP Manager", None, None, None, 0)
        temp = self.state.with_suffix(".tmp")
        temp.write_bytes(data)
        temp.replace(self.state)

    def profile(self):
        return self.a.profiles[self.profiles.currentText()]

    def load(self):
        p = self.profile()
        self.approval_mode.setCurrentIndex(int(p.get("auto") is True))
        self.mode_badge.setText(self.approval_mode.currentText())
        self.mode_badge.setStyleSheet("color:#ffbf78" if p.get("auto") else "")
        self.enabled.setChecked(p["enabled"])
        self.scope.setCurrentIndex(2 if "devices" in p else int(bool(p.get("all_displays"))))
        items = displays()
        self.monitors.setText(f"{len(desktop.selected_screens(self.a,self.profiles.currentText(),items))} / {len(items)} allowed")
        self.restrict.setChecked(bool(p.get("selected_apps")))
        self.fill_apps()
        self.full.setChecked(p["full"])
        for cap, c in self.checks.items():
            c.setChecked(p["full"] or cap in p["caps"])
            c.setEnabled(not p["full"])
        name = self.profiles.currentText()
        self.dot.setVisible(name == PROFILES[0])
        self.web.setVisible(name == ai.WEB)
        self.local_options.setVisible(name != ai.WEB)
        self.help.setText({
            PROFILES[0]: "Enter your tunnel ID and runtime key. Check setup and start, then select this tunnel in ChatGPT Plugins. Dot access depends on your workspace.",
            "Claude": "Merge the config into Claude Desktop’s claude_desktop_config.json under Developer settings. Restart Claude.",
            "Gemini": "Google Antigravity: use Integrations → Auto connect, or merge into %USERPROFILE%\\.gemini\\config\\mcp_config.json and restart.",
            ai.WEB: "Enable this profile, then start a temporary Cloudflare link. Use the HTTPS address below in Gemini Web. Localhost works only on your PC.",
            "VS Code": "Use Integrations → Auto connect or merge into %APPDATA%\\Code\\User\\mcp.json. Trust pc-manager in VS Code.",
            "Cursor": "Merge the config into %USERPROFILE%\\.cursor\\mcp.json and enable pc-manager.",
            "OpenCode": "Use Integrations → Auto connect. V2 uses mcp.servers. Check /mcps and restart if needed.",
            ai.BROWSER: "See Browser → Pair this PC and load the unpacked extension. Only the actions you review are run.",
        }.get(name, "Add the STDIO config in your MCP host or use the local Streamable HTTP URL and token."))

    def changed(self):
        p = self.profile()
        self.a.epoch += 1
        if not p["full"] and not self.full.isChecked():
            p["caps"] = [k for k, c in self.checks.items() if c.isChecked()]
        p.update(enabled=self.enabled.isChecked(), full=self.full.isChecked(), all_displays=bool(self.scope.currentIndex()))
        name = self.profiles.currentText()
        if p["all_displays"]:
            self.a.primary_only.discard(name)
        else:
            self.a.primary_only.add(name)
        if not self.a.profiles[ai.WEB]["enabled"]:
            self.stop_web()
        if not self.a.profiles[PROFILES[0]]["enabled"]:
            self.tunnel.kill()
        self.a.log(self.profiles.currentText() + " · permissions updated")
        self.load()
        self.save()

    def master_changed(self):
        if not self.master.isChecked():
            self.stop()
            return
        self.deadline = time.monotonic() + self.minutes.value() * 60
        self.a.master = True
        self.a.log("Master unlocked")
        self.tick()

    def copy(self, text):
        cb = QApplication.clipboard()
        cb.setText(text)
        self.footer.setText("Copied   •   Clipboard clears in 45s")
        QTimer.singleShot(45000, lambda: cb.clear() if cb.text() == text else None)
        QTimer.singleShot(3000, lambda: self.footer.setText("Close to tray   •   Exit from tray menu"))

    def config(self):
        data = ai.config(self.profiles.currentText(), BRIDGE, self.profile()["token"])
        self.copy(json.dumps(data, indent=2))

    def rotate(self):
        if QMessageBox.question(self, "Replace token?", "Existing configurations for this profile will stop working.") == QMessageBox.Yes:
            self.a.epoch += 1
            self.profile()["token"] = secrets.token_urlsafe(32)
            if self.profiles.currentText() == ai.BROWSER:
                self.pair_info.setText("Key changed • pair this PC again")
            if self.profiles.currentIndex() == 0:
                self.tunnel.kill()
            self.save()
            self.a.log("Key rotated · " + self.profiles.currentText())

    def toggle_tunnel(self, check=False):
        if self.tunnel.state() != QProcess.NotRunning:
            self.tunnel.kill()
            return
        if not self.profile()["enabled"] or not self.runtime_key.text().strip() or not self.server.started or not self.thread.is_alive():
            return QMessageBox.warning(self, "Tunnel", "Enable Dot, check the local server and supply a restricted runtime API key.")
        try:
            args = meeting.tunnel_args(self.tid.text().strip(), check)
        except ValueError as exc:
            return QMessageBox.warning(self, "Tunnel", str(exc))
        self.save()
        self.checking = check
        self.output = b""
        env = self.client_env()
        env.insert("PC_MANAGER_AUTH", "Bearer " + self.profile()["token"])
        env.insert("CONTROL_PLANE_API_KEY", self.runtime_key.text().strip())
        self.tunnel.setProcessEnvironment(env)
        self.tunnel_status.setText("Checking…" if check else "Client starting • verify via pc_status from ChatGPT")
        self.tunnel.start(str(meeting.TUNNEL), args)

    @staticmethod
    def client_env():
        env = QProcessEnvironment()
        for key in ("SystemRoot", "WINDIR", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP", "PATH"):
            if key in os.environ:
                env.insert(key, os.environ[key])
        return env

    def tunnel_output(self):
        data = bytes(self.tunnel.readAllStandardOutput())
        if self.checking:
            self.output = (self.output + data)[-128000:]
        elif any(s in data.lower() for s in (b"unauthorized", b"forbidden", b"401", b"403")):
            self.tunnel_status.setText("Access denied • check runtime key, tunnel ID and organization")

    def tunnel_done(self, code, _status):
        self.tunnel_output()
        self.tunnel.setProcessEnvironment(QProcessEnvironment())
        msg = "Client stopped" if not code else "Client stopped • check tunnel ID, key and network"
        if self.checking:
            try:
                result = json.loads(self.output)
                failures = result.get("failed_checks", [])
                msg = ("Check: " + ", ".join(failures)) if failures else "Local checks passed • verify plugin in ChatGPT"
            except ValueError:
                msg = "Setup check stopped or failed"
        self.output = b""
        self.tunnel_status.setText(msg)
        self.a.log("Tunnel · " + msg)

    def refresh(self):
        for c in [*self.inputs.values(), self.out, self.call_src, self.call_out]:
            c.clear()
            c.addItem("Select device…", None)
            c.setMinimumContentsLength(26)
            c.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        try:
            for d in audio.devices():
                c = self.out if d["maxOutputChannels"] else self.inputs["System audio" if d["isLoopbackDevice"] else "Microphone"]
                c.addItem(d["name"], d)
                if d["maxOutputChannels"]:
                    self.call_out.addItem(d["name"], d)
                elif d["isLoopbackDevice"]:
                    self.call_src.addItem(d["name"], d)
            cables = [i for i in range(1, self.out.count()) if "cable" in self.out.itemText(i).lower()]
            self.route_info.setText(f"{len(cables)} cable playback devices detected • two independent cables needed for duplex")
            if cables:
                self.out.setCurrentIndex(cables[0])
            if len(cables) > 1:
                self.call_out.setCurrentIndex(cables[1])
        except Exception as e:
            self.route_info.setText(str(e))

    def update_sources(self):
        self.a.sources = {k: c.currentData() for k, c in self.inputs.items()}
        self.a.epoch += 1

    def route(self):
        if self.router.running():
            self.router.stop.set()
            return
        src, dst = self.a.sources.get("System audio"), self.out.currentData()
        name = self.profiles.currentText()
        if not self.a.allowed(name, "System audio") or not src or not dst:
            return QMessageBox.warning(self, "Audio", "Enable Master, profile and System audio. Select both routing devices.")
        pairs = [(src, dst)]
        if self.duplex.isChecked():
            pairs.append((self.call_src.currentData(), self.call_out.currentData()))
        try:
            audio.check_routes(pairs)
        except ValueError as exc:
            return QMessageBox.warning(self, "Audio", str(exc))
        description = "\n".join(f"{s['name']} → {d['name']}" for s, d in pairs)
        if QMessageBox.question(self, "Share live audio?", f"{description}\nAll sounds on these devices will be shared. Has everyone agreed?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            if not self.a.allowed(name, "System audio"):
                return
            self.route_profile = name
            self.router.start(src, dst, self.routed.emit, pairs[1] if len(pairs) > 1 else None)
            self.route_info.setText(f"Live · {name} · {description}")
            self.route_btn.setText("Stop routing")
            self.a.log("Live routing started")

    def route_end(self, error):
        self.route_btn.setText("Start routing")
        self.route_info.setText(error or "Idle")
        self.a.log("Routing stopped " + error)

    def record(self, active):
        self.capturing = active
        self.tick()

    def ask(self, name, cap, detail):
        req = dict(done=threading.Event(), ok=False, name=name, cap=cap, detail=detail,
                   expiry=time.monotonic() + 45, epoch=self.a.epoch)
        self.approval.emit(req)
        return req["done"].wait(46) and req["ok"]

    def approve(self, r):
        if r["epoch"] != self.a.epoch or time.monotonic() >= r["expiry"]:
            r["done"].set()
            return
        box = QMessageBox(QMessageBox.Question, "MCP Manager • Approve once",
                          "", QMessageBox.Yes | QMessageBox.No)
        box.setTextFormat(Qt.PlainText)
        box.setText(f"{r['name']}  /  {r['cap']}\n\n{r['detail'][:1200]}")
        if len(r["detail"]) > 1200:
            box.setDetailedText(r["detail"])
        box.setDefaultButton(QMessageBox.No)
        box.setWindowFlag(Qt.WindowStaysOnTopHint)
        self.prompt = box
        QTimer.singleShot(45000, box.reject)
        r["ok"] = box.exec() == QMessageBox.Yes and time.monotonic() < r["expiry"]
        self.prompt = None
        QTimer.singleShot(180, r["done"].set)

    def show_notice(self, text):
        self.overlay = label(text, "status")
        self.overlay.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.overlay.setAttribute(Qt.WA_ShowWithoutActivating)
        self.overlay.setStyleSheet("background:#192335;padding:18px;border:1px solid #55d6be")
        self.overlay.setFixedWidth(380)
        self.overlay.adjustSize()
        self.overlay.move(30, 50)
        self.overlay.show()
        QTimer.singleShot(10000, self.overlay.close)

    def tick(self):
        self.web_tick()
        for name, widget in self.scan_labels.items():
            last = self.a.last.get(name)
            if last and self.a.profiles[name]["enabled"]:
                widget.setText("Seen " + time.strftime("%H:%M:%S",time.localtime(last)))
            elif widget.property("baseline"):
                widget.setText(widget.property("baseline"))
        up = self.thread.is_alive() and self.server.started
        self.master.setEnabled(up)
        left = int(self.deadline - time.monotonic())
        if self.a.master and (left <= 0 or not up):
            self.stop()
        self.timer_label.setText(f"{left//60:02}:{left%60:02}" if self.a.master else "Locked")
        live = self.router.running()
        transcribing = self.meeting.running()
        if transcribing and not all(self.a.allowed(self.meeting_profile, cap) for cap in [self.meeting_cap, "Meeting notes"]):
            self.meeting.stop.set()
        self.indicator.setVisible(bool(live or self.capturing or transcribing))
        for c in [self.out, self.duplex, self.call_src, self.call_out]:
            c.setEnabled(not live and (c in (self.out, self.duplex) or self.duplex.isChecked()))
        self.refresh_btn.setEnabled(not (live or transcribing or self.capturing))
        self.inputs["System audio"].setEnabled(not (live or transcribing))
        for c in (self.source_choice, self.language, self.inputs["Microphone"]):
            c.setEnabled(not transcribing)
        for c in (self.tid, self.runtime_key, self.check_btn):
            c.setEnabled(self.tunnel.state() == QProcess.NotRunning)
        if live and not self.a.allowed(self.route_profile, "System audio"):
            self.router.stop.set()
        text = "●  Local server online" if up else ("Starting…" if self.thread.is_alive() else "Offline • check port 8765")
        if self.capturing or live or transcribing:
            text = "●  Transcribing" if transcribing else "●  Recording audio" if self.capturing else "●  Live routing"
            if self.status.text() != text:
                self.tray.showMessage("MCP Manager", text)
        self.status.setText(text)
        automatic = [n for n, p in self.a.profiles.items() if p["enabled"] and p.get("auto")]
        suffix = "\nApprove all: " + ", ".join(automatic) if automatic else ""
        self.tray.setToolTip("MCP Manager • " + text + " • " + self.timer_label.text() + suffix)
        self.tunnel_btn.setText("Stop tunnel" if self.tunnel.state() != QProcess.NotRunning else "Start tunnel")
        last = self.a.last.get(self.profiles.currentText())
        self.last.setText("Last authenticated request: " + (time.strftime("%H:%M:%S", time.localtime(last)) if last else "none this session"))

    def stop(self):
        self.a.master = False
        self.stop_web()
        self.a.epoch += 1
        self.master.setChecked(False)
        self.router.stop.set()
        self.meeting.stop.set()
        if self.prompt:
            self.prompt.reject()
        if self.tunnel.state() != QProcess.NotRunning:
            self.tunnel.kill()
        for p in self.a.profiles.values():
            p["full"] = False
        self.load()
        self.a.log("Stopped · master locked")

    def nativeEvent(self, kind, ptr):
        from ctypes.wintypes import MSG
        if MSG.from_address(int(ptr)).message == 0x312:
            self.stop()
            return True, 0
        return False, 0

    def activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.open_window()

    def open_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        if QSystemTrayIcon.isSystemTrayAvailable():
            event.ignore()
            self.hide()
            self.tray.showMessage("MCP Manager", "Running in the tray. Right-click → Exit to quit.")
        else:
            self.exit_app()

    def exit_app(self):
        self.stop()
        self.server.should_exit = True
        self.tray.hide()
        ctypes.windll.user32.UnregisterHotKey(int32handle(self), 1)
        self.thread.join(2)
        if self.meeting.running():
            self.meeting.worker.join(4)
        self.tunnel.waitForFinished(500)
        self.web_client.waitForFinished(500)
        QApplication.quit()


def int32handle(window):
    return ctypes.c_void_p(int(window.winId()))


if __name__ == "__main__":
    if "--check-model" in sys.argv:
        model = meeting.recognizer("")
        meeting.decode(model, b"\x00\x04" * 16000, 16000, 1)
        sys.exit(0)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(STYLE)
    test_instance = "--test-instance" in sys.argv
    port = 18765 if test_instance else 8765
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, f"Local\\PCManagerTray{port}")
    if ctypes.windll.kernel32.GetLastError() == 183:
        QMessageBox.information(None, "MCP Manager", "Already running. Open MCP Manager from the system tray.")
        sys.exit()
    w = Manager(HOME / "Test" if test_instance else HOME, port)
    if "--tray" not in sys.argv or not QSystemTrayIcon.isSystemTrayAvailable():
        w.show()
    sys.exit(app.exec())
