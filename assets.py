"""Restore pinned third-party assets for a clean Windows build."""
import hashlib
import shutil
import tarfile
import urllib.request
import zipfile
from pathlib import Path

root = Path("build")
root.mkdir(exist_ok=True)


def download(filename, url, digest):
    file = root / filename
    if not file.is_file():
        with urllib.request.urlopen(url, timeout=90) as src, file.open("wb") as dst:
            shutil.copyfileobj(src, dst)
    with file.open("rb") as data:
        if hashlib.file_digest(data, "sha256").hexdigest() != digest:
            raise ValueError(f"Check failed: {file}")
    return file


with zipfile.ZipFile(download("tunnel.zip",
        "https://github.com/openai/tunnel-client/releases/download/v0.0.23/tunnel-client-v0.0.23-windows-amd64.zip",
        "9a6916c05318ec1eca4caeb2b1706e6f888560476633784aa93b887519bc5e36")) as archive:
    archive.extractall(root / "tunnel")
with tarfile.open(download("whisper.tar.bz2",
        "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-tiny.tar.bz2",
        "c46116994e539aa165266d96b325252728429c12535eb9d8b6a2b10f129e66b1")) as archive:
    archive.extractall(root, filter="data")
urllib.request.urlretrieve("https://raw.githubusercontent.com/openai/whisper/main/LICENSE", root / "whisper-LICENSE.txt")
for name in ("LGPL-3.0-only.txt", "GPL-3.0-only.txt"):
    urllib.request.urlretrieve("https://raw.githubusercontent.com/qt/qtbase/v6.12.1/LICENSES/" + name, root / name)
with zipfile.ZipFile(download("nsis.zip",
        "https://downloads.sourceforge.net/project/nsis/NSIS%203/3.11/nsis-3.11.zip",
        "c7d27f780ddb6cffb4730138cd1591e841f4b7edb155856901cdf5f214394fa1")) as archive:
    archive.extractall(root / "tools")
