import threading
import time
import wave
import io
import pyaudiowpatch as pa


def devices():
    with pa.PyAudio() as p:
        return [d for d in p.get_device_info_generator()
                if p.get_host_api_info_by_index(d["hostApi"])["type"] == pa.paWASAPI]


def stream(p, device, output=False, rate=None, channels=None):
    d = p.get_device_info_by_index(device["index"])
    if d["name"] != device["name"] or d["isLoopbackDevice"] != device["isLoopbackDevice"]:
        raise ValueError("Device changed. Refresh audio devices.")
    n = min(2, d["maxOutputChannels" if output else "maxInputChannels"])
    if channels and n != channels:
        raise ValueError("Choose devices with matching channel counts.")
    if rate and rate != int(d["defaultSampleRate"]):
        raise ValueError("Match sample rates in Windows sound settings.")
    opts = {"output": True, "output_device_index": d["index"]} if output else {
        "input": True, "input_device_index": d["index"]}
    return p.open(format=pa.paInt16, channels=n, rate=int(d["defaultSampleRate"]),
                  frames_per_buffer=1024, **opts)


def pump(source, sink, valid, seconds=0):
    rate = int(source["defaultSampleRate"])
    n = min(2, source["maxInputChannels"])
    buf = io.BytesIO()
    with pa.PyAudio() as p:
        src = stream(p, source)
        dst = stream(p, sink, True, rate, n) if sink else None
        left = seconds * rate
        deadline = time.monotonic() + seconds + 1
        while valid():
            size = min(1024, left) if seconds else 1024
            if seconds and time.monotonic() > deadline:
                raise TimeoutError("No input audio. Check playback and try again.")
            if src.get_read_available() < size:
                time.sleep(.006)
                continue
            block = src.read(size, exception_on_overflow=False)
            if not valid():
                break
            if dst:
                dst.write(block)
            else:
                buf.write(block)
                left -= size
                if not left:
                    out = io.BytesIO()
                    with wave.open(out, "wb") as wav:
                        wav.setparams((n, 2, rate, 0, "NONE", ""))
                        wav.writeframes(buf.getvalue())
                    return out.getvalue()
    if seconds:
        raise PermissionError("Recording stopped")


class Router:
    def __init__(self):
        self.stop = threading.Event()
        self.worker = None

    def running(self):
        return self.worker and self.worker.is_alive()

    def start(self, source, sink, finished, reverse=None):
        if self.running():
            return
        self.stop.clear()

        errors = []
        def leg(src, dst):
            try:
                pump(src, dst, lambda: not self.stop.is_set())
            except Exception as exc:
                errors.append(str(exc))
            finally:
                self.stop.set()

        def run():
            if reverse:
                back = threading.Thread(target=leg, args=reverse, daemon=True)
                back.start()
            leg(source, sink)
            if reverse:
                back.join()
            finished("; ".join(errors))

        self.worker = threading.Thread(target=run, daemon=True)
        self.worker.start()


def check_routes(pairs):
    endpoints = set()
    for source, sink in pairs:
        if not source or not sink:
            raise ValueError("Select a playback source and destination for each direction.")
        for device in (source, sink):
            name = device["name"].removesuffix(" [Loopback]")
            if name in endpoints:
                raise ValueError("Use separate endpoints for each side to avoid feedback.")
            endpoints.add(name)
        if source["defaultSampleRate"] != sink["defaultSampleRate"]:
            raise ValueError("Match sample rates for each pair in Windows sound settings.")
