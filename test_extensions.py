import json
import os
import subprocess
import threading
import unittest
import wave
import time
from server import Access, create_server, PROFILES
from unittest.mock import patch
import audio
import meeting


class Extensions(unittest.TestCase):
    def test_duplex_and_stop(self):
        devices = [dict(name=key, defaultSampleRate=48000) for key in "ABCD"]
        pairs = [(devices[0], devices[1]), (devices[2], devices[3])]
        audio.check_routes(pairs)
        with self.assertRaises(ValueError):
            audio.check_routes([pairs[0], (devices[1], devices[2])])
        both = threading.Barrier(3)
        router = audio.Router()
        def fake(src, dst, valid):
            self.assertTrue(valid())
            both.wait(2)
            router.stop.wait(2)
        errors = []
        with patch.object(audio, "pump", side_effect=fake):
            router.start(*pairs[0], errors.append, pairs[1])
            both.wait(2)
            router.stop.set()
            router.worker.join(2)
        self.assertEqual(errors, [""])

    def test_local_speech(self):
        with wave.open("build/sherpa-onnx-whisper-tiny/test_wavs/0.wav") as wav:
            text = meeting.decode(meeting.recognizer(""), wav.readframes(wav.getnframes()),
                                  wav.getframerate(), wav.getnchannels())
            self.assertIn("yellow lamps", text.lower())

    def test_doctor(self):
        # Only local endpoints, no account or real credential.
        args = meeting.tunnel_args("tunnel_0123456789abcdef0123456789abcdef", True)
        args.extend(["--control-plane.base-url", "http://127.0.0.1:8766"])
        access = Access()
        profile = access.profiles[PROFILES[0]]
        profile["enabled"] = True
        server = create_server(access, 18765)
        worker = threading.Thread(target=server.run, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(setattr, server, "should_exit", True)
        end = time.monotonic()+5
        while not server.started and time.monotonic()<end:
            time.sleep(.02)
        self.assertTrue(server.started)
        env = dict(os.environ, CONTROL_PLANE_API_KEY="test", PC_MANAGER_AUTH="Bearer "+profile["token"])
        args = [v.replace(":8765/", ":18765/") for v in args]
        result = subprocess.run([meeting.TUNNEL, *args], capture_output=True, env=env, timeout=15)
        checks = json.loads(result.stdout)
        self.assertFalse(checks.get("failed_checks"), checks.get("failed_checks"))
        # Doctor checks HTTP reachability. Run sends the authenticated MCP initialize.
        cmd = meeting.tunnel_args("tunnel_0123456789abcdef0123456789abcdef")
        cmd.extend(["--control-plane.base-url", "http://127.0.0.1:8766"])
        cmd = [v.replace(":8765/", ":18765/") for v in cmd]
        with subprocess.Popen([meeting.TUNNEL, *cmd], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proc:
            try:
                end = time.monotonic()+5
                while not access.last and time.monotonic()<end:
                    time.sleep(.05)
            finally:
                proc.terminate()
        self.assertIn(PROFILES[0], access.last)

if __name__ == "__main__":
    unittest.main()
