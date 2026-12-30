import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

import httpx
from manager import QApplication, Manager, QTimer, STYLE, BRIDGE, QMessageBox, STEPS
URL = "http://127.0.0.1:18765/mcp"
import concurrent.futures
import audio
import io
import wave
from unittest.mock import patch


class TestManager(unittest.TestCase):
    def test_audio_without_real_capture(self):
        device = dict(index=0, name="test", isLoopbackDevice=False, maxInputChannels=1, defaultSampleRate=48000)
        with patch.object(audio.pa, "PyAudio") as factory:
            host = factory.return_value.__enter__.return_value
            host.get_device_info_by_index.return_value = device
            host.open.return_value.read.side_effect = lambda n, **kw: bytes(n * 2)
            host.open.return_value.get_read_available.return_value = 1024
            data = audio.pump(device, None, lambda: True, 1)
            with wave.open(io.BytesIO(data), "rb") as wav:
                self.assertEqual(wav.getnframes(), 48000)
            with self.assertRaises(PermissionError):
                audio.pump(device, None, lambda: False, 1)

    def test_transport_and_tray(self):
        app = QApplication.instance() or QApplication([])
        app.setQuitOnLastWindowClosed(False)
        app.setStyleSheet(STYLE)
        with tempfile.TemporaryDirectory() as folder:
            w = Manager(Path(folder), 18765)
            self.addCleanup(w.exit_app)
            w.show()
            end = time.monotonic() + 8
            while not w.server.started and time.monotonic() < end:
                app.processEvents()
            w.tick()
            self.assertTrue(w.server.started)
            self.assertTrue(w.tray.isVisible())
            self.assertEqual(w.tabs.currentIndex(), w.guide_tab)
            with patch("manager.QDesktopServices.openUrl", return_value=True) as launch:
                for i, step in enumerate(STEPS):
                    w.step_menu.setCurrentIndex(i)
                    w.website.click()
                    self.assertEqual(launch.call_args.args[0].toString(), step[5])
                    w.destination.click()
                    self.assertEqual(w.tabs.tabText(w.tabs.currentIndex()), step[3])
                    w.open_guide()
            w.profiles.setCurrentIndex(0)
            w.close()
            app.processEvents()
            self.assertFalse(w.isVisible())
            self.assertTrue(w.thread.is_alive())
            w.open_window()
            self.assertEqual(httpx.post(URL, trust_env=False).status_code, 401)
            w.enabled.click()
            token = w.profile()["token"]
            headers = {"Authorization": "Bearer " + token, "Accept": "application/json, text/event-stream"}
            def call(method, params):
                return httpx.post(URL, headers=headers, trust_env=False,
                                  json=dict(jsonrpc="2.0", id=1, method=method, params=params)).json()["result"]
            def tool(name, **args):
                return call("tools/call", dict(name=name, arguments=args))
            tools = call("tools/list", {})["tools"]
            self.assertEqual(len(tools), 21)
            status = tool("pc_status")
            self.assertFalse(status["isError"], status)
            self.assertFalse(json.loads(status["content"][0]["text"])["master"])
            w.master.click()
            self.assertTrue(tool("text_file", filename="demo.txt", new_text="hello")["isError"])
            w.checks["Files"].click()
            with concurrent.futures.ThreadPoolExecutor() as pool:
                def confirm():
                    if w.prompt:
                        w.prompt.button(choice).click()
                timer = QTimer()
                timer.timeout.connect(confirm)
                timer.start(40)
                for choice in [QMessageBox.No, QMessageBox.Yes]:
                    f = pool.submit(tool, "text_file", filename="demo.txt", new_text="hello")
                    while not f.done():
                        app.processEvents()
                    self.assertEqual(f.result()["isError"], choice == QMessageBox.No)
                timer.stop()
            with patch.object(QMessageBox, "question", return_value=QMessageBox.No):
                w.set_approval(1)
                self.assertFalse(w.profile()["auto"])
            with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
                w.set_approval(1)
            self.assertTrue(w.profile()["auto"])
            with patch.object(w.a, "ask", return_value=False) as ask:
                self.assertEqual(tool("text_file", filename="demo.txt")["content"][0]["text"], "hello")
                self.assertTrue(tool("show_overlay", text="blocked")["isError"])
                ask.assert_not_called()
            w.a.ask = lambda *args: True
            self.assertTrue(tool("text_file", filename="../demo.txt")["isError"])
            w.full.click()
            self.assertEqual(len(json.loads(tool("pc_status")["content"][0]["text"])["available"]), 12)
            w.a.notes = (w.profiles.currentText(), "sample one\nsample two")
            self.assertEqual(tool("meeting_transcript", last_lines=1)["content"][0]["text"], "sample two")
            w.profiles.setCurrentIndex(1)
            self.assertEqual(w.approval_mode.currentIndex(), 0)
            w.enabled.click()
            headers["Authorization"] = "Bearer " + w.profile()["token"]
            w.full.click()
            self.assertTrue(tool("meeting_transcript")["isError"])
            w.full.click()
            self.assertTrue(tool("text_file", filename="demo.txt")["isError"])
            w.profiles.setCurrentIndex(0)
            headers["Authorization"] = "Bearer " + token
            w.stop()
            self.assertEqual(w.approval_mode.currentIndex(), 1)
            self.assertTrue(tool("text_file", filename="demo.txt")["isError"])
            init = {"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"test","version":"1"}}
            messages = [dict(jsonrpc="2.0", id=1,method="initialize",params=init),
                        dict(jsonrpc="2.0",method="notifications/initialized"),
                        dict(jsonrpc="2.0",id=2,method="tools/list",params={})]
            result = subprocess.run([str(BRIDGE), "--test-instance"], input="".join(json.dumps(m)+"\n" for m in messages),
                                    text=True, capture_output=True, timeout=20,
                                    env=dict(os.environ, PC_MANAGER_TOKEN=token), check=True)
            self.assertEqual(len(json.loads(result.stdout.splitlines()[-1])["result"]["tools"]), 21)
            w.enabled.click()
            self.assertEqual(httpx.post(URL, headers=headers, trust_env=False).status_code, 401)


if __name__ == "__main__":
    unittest.main()
