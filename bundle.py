"""Collect notices and create the portable archive and NSIS uninstall manifest."""
from pathlib import Path
import shutil
import zipfile
import sysconfig

app = Path("release/MCP-Manager")
assert (app / "MCP-Manager.exe").exists()
shutil.copy("README.md", app)
licenses = app / "Notices"
licenses.mkdir(exist_ok=True)
for license_name in ("LGPL-3.0-only.txt", "GPL-3.0-only.txt"):
    shutil.copy(Path("build") / license_name, licenses)
(licenses / "Qt.txt").write_text(
    "Qt and Qt for Python 6.12.1 are dynamically linked under LGPL v3. "
    "You may replace the libraries and reverse engineer to debug your changes.\n"
    "Corresponding sources: https://download.qt.io/archive/qt/6.12/6.12.1/single/ and "
    "https://code.qt.io/cgit/pyside/pyside-setup.git/?h=v6.12.1\n", encoding="utf-8")
site = Path(sysconfig.get_path("purelib"))
for info in site.glob("*.dist-info"):
    for item in info.rglob("*"):
        if item.is_file() and (item.name.lower().startswith(("license", "copying", "notice")) or "licenses" in item.parts):
            target = licenses / item.relative_to(site)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(item, target)
python_license = Path(sysconfig.get_path("stdlib")).parent / "LICENSE.txt"
if python_license.exists():
    shutil.copy(python_license, licenses / "Python.txt")
with open("build/uninstall-files.nsh", "w", encoding="utf-8-sig") as script:
    for path in sorted(app.rglob("*"), reverse=True):
        command = "RMDir" if path.is_dir() else "Delete"
        name = str(path.relative_to(app)).replace("$", "$$")
        print(f'{command} "$INSTDIR\\{name}"', file=script)
archive = shutil.make_archive("release/MCP-Manager-Windows-x64", "zip", "release", app.name)
with zipfile.ZipFile(archive) as check:
    assert check.testzip() is None
