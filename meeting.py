"""Local, bounded-memory transcription; no audio is written to disk."""
import queue
import sys
import threading
import time
from pathlib import Path

import audio

ASSETS = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).parent / "build"
TUNNEL = ASSETS / "tunnel" / "tunnel-client.exe"


def tunnel_args(tid, check=False):
    import re
    if not re.fullmatch(r"tunnel_[A-Za-z0-9_-]+", tid):
        raise ValueError("Enter the tunnel ID from OpenAI Platform.")
    return (["doctor", "--json"] if check else ["run"]) + [
        "--control-plane.tunnel-id", tid,
        "--control-plane.api-key", "env:CONTROL_PLANE_API_KEY",
        "--health.listen-addr", "127.0.0.1:0",
        "--mcp.server-url", "http://127.0.0.1:8765/mcp",
        "--mcp.oauth-discovery", "disabled",
        "--mcp.extra-headers", "Authorization: env:PC_MANAGER_AUTH",
        "--mcp.discovery-extra-headers", "Authorization: env:PC_MANAGER_AUTH"]


def recognizer(lang):
    import sherpa_onnx
    folder = ASSETS / "sherpa-onnx-whisper-tiny"
    paths = [folder / ("tiny-" + name) for name in
             ("encoder.int8.onnx", "decoder.int8.onnx", "tokens.txt")]
    if not all(p.is_file() for p in paths):
        raise FileNotFoundError("Missing Whisper model. Extract the full application folder.")
    return sherpa_onnx.OfflineRecognizer.from_whisper(*map(str, paths), language=lang, num_threads=3)


def decode(model, data, rate, channels):
    import numpy as np
    samples = np.frombuffer(data, dtype="<i2").reshape(-1, channels).mean(axis=1, dtype=np.float32)
    samples /= 32768
    if np.mean(samples ** 2) < 0.000004:
        return ""
    stream = model.create_stream()
    stream.accept_waveform(rate, samples)
    model.decode_stream(stream)
    return stream.result.text.strip()


class Meeting:
    def __init__(self):
        self.worker = None
        self.stop = threading.Event()

    def running(self):
        return bool(self.worker and self.worker.is_alive())

    def start(self, device, language, line, finished):
        if self.running():
            return
        self.stop.clear()
        chunks = queue.Queue(4)
        errors = []
        rate = int(device["defaultSampleRate"])
        channels = min(2, device["maxInputChannels"])

        def capture():
            try:
                with audio.pa.PyAudio() as p:
                    src = audio.stream(p, device)
                    while not self.stop.is_set():
                        data = bytearray()
                        stamp = time.strftime("%H:%M:%S")
                        deadline = time.monotonic() + 7
                        while not self.stop.is_set() and time.monotonic() < deadline:
                            size = min(4096, src.get_read_available())
                            if size > 0:
                                data.extend(src.read(size, exception_on_overflow=False))
                            else:
                                self.stop.wait(.015)
                        if not self.stop.is_set() and len(data) >= rate * channels:
                            chunks.put_nowait((stamp, data))
            except queue.Full:
                errors.append("Transcription fell behind. Close CPU-intensive apps and restart.")
            except Exception as exc:
                errors.append(str(exc))
            finally:
                self.stop.set()

        def run():
            reader = threading.Thread(target=capture, daemon=True)
            try:
                model = recognizer(language)
                if self.stop.is_set():
                    return
                reader.start()
                while not self.stop.is_set():
                    try:
                        stamp, data = chunks.get(timeout=.2)
                    except queue.Empty:
                        continue
                    text = decode(model, data, rate, channels)
                    if text and not self.stop.is_set():
                        line(f"{stamp}  {text}")
            except Exception as exc:
                errors.append(str(exc))
            finally:
                self.stop.set()
                if reader.is_alive():
                    reader.join(2)
                finished("; ".join(errors))

        self.worker = threading.Thread(target=run, daemon=True)
        self.worker.start()
